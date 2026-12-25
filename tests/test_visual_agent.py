"""Unit tests for the general closed-loop visual_agent and computer_control wiring."""

from __future__ import annotations

import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

from PIL import Image

from actions.computer_control import TOOL as COMPUTER_TOOL, computer_control
from actions.visual_agent import execute_step, run_visual_agent
from core.action_loader import _validate


def test_computer_control_exposes_agent_run_and_stop_agent():
    rec = _validate(COMPUTER_TOOL, "computer_control.py")
    assert rec.valid, rec.error
    desc = COMPUTER_TOOL["parameters"]["properties"]["action"]["description"]
    assert "agent_run" in desc and "stop_agent" in desc
    assert "goal" in COMPUTER_TOOL["parameters"]["properties"]
    assert "max_steps" in COMPUTER_TOOL["parameters"]["properties"]


def test_execute_step_handles_all_design_and_software_gestures():
    gui = MagicMock()
    assert execute_step({"action": "hover", "box_2d": [100, 100, 200, 200], "seconds": 0.2}, 1000, 1000, gui) == "hover (150,150)"
    gui.moveTo.assert_called_with(150, 150, duration=0.12)

    assert execute_step({"action": "click", "box_2d": [400, 400, 600, 600]}, 1000, 1000, gui) == "click (500,500)"
    gui.click.assert_called_with(500, 500, button="left", clicks=1)

    assert execute_step({"action": "double_click", "box_2d": [100, 200, 200, 400]}, 1000, 1000, gui) == "double_click (300,150)"
    gui.click.assert_called_with(300, 150, button="left", clicks=2)

    assert execute_step({"action": "right_click", "box_2d": [100, 200, 200, 400]}, 1000, 1000, gui) == "right_click (300,150)"
    gui.click.assert_called_with(300, 150, button="right", clicks=1)

    assert execute_step({"action": "drag", "from_box": [0, 0, 100, 100], "to_box": [400, 400, 500, 500]}, 1000, 1000, gui).startswith("drag")
    gui.dragTo.assert_called_once()

    assert execute_step({"action": "hotkey", "keys": "ctrl+d"}, 1000, 1000, gui) == "hotkey ctrl+d"
    gui.hotkey.assert_called_with("ctrl", "d")

    assert execute_step({"action": "press", "key": "escape"}, 1000, 1000, gui) == "press escape"
    gui.press.assert_called_with("escape")

    assert execute_step({"action": "scroll", "direction": "down", "amount": 3, "box_2d": [0, 0, 200, 200]}, 1000, 1000, gui) == "scroll down 3"
    gui.scroll.assert_called_with(-3)


def test_run_visual_agent_completes_multi_step_drawio_task():
    frames = [
        Image.new("RGB", (1000, 1000), (255, 255, 255)),
        Image.new("RGB", (1000, 1000), (240, 240, 240)),
        Image.new("RGB", (1000, 1000), (220, 220, 220)),
    ]
    idx = {"i": 0}

    def fake_capture():
        f = frames[min(idx["i"], len(frames) - 1)]
        idx["i"] += 1
        return f

    plan_seq = [
        {"status": "act", "action": "drag", "from_box": [200, 40, 260, 120], "to_box": [300, 400, 380, 520], "reason": "add start node"},
        {"status": "act", "action": "double_click", "box_2d": [300, 400, 380, 520], "reason": "edit node label"},
        {"status": "done", "summary": "Placed and opened node on draw.io"},
    ]
    p_idx = {"i": 0}

    def fake_plan(_img, _goal, _title, _hist, _stuck):
        d = plan_seq[p_idx["i"]]
        p_idx["i"] += 1
        return d

    gui = MagicMock()
    out = run_visual_agent(
        goal="Add a Start node in draw.io",
        app_hint="draw.io",
        plan_fn=fake_plan,
        capture_fn=fake_capture,
        gui=gui,
        active_win_fn=lambda: SimpleNamespace(hwnd=101, title="draw.io"),
    )
    assert out.startswith("Done (2 step(s))")
    gui.dragTo.assert_called_once()
    gui.click.assert_called_once()


def test_run_visual_agent_stops_on_window_change():
    calls = {"n": 0}

    def fake_win():
        calls["n"] += 1
        return SimpleNamespace(hwnd=1 if calls["n"] <= 2 else 2, title="Other App")

    out = run_visual_agent(
        goal="do something",
        plan_fn=lambda *_a: {"status": "act", "action": "press", "key": "enter"},
        capture_fn=lambda: Image.new("RGB", (200, 200), (calls["n"] * 20, 0, 0)),
        gui=MagicMock(),
        active_win_fn=fake_win,
    )
    assert "active window changed" in out


def test_run_visual_agent_respects_stop_event():
    ev = threading.Event()
    ev.set()
    assert "Stopped" in run_visual_agent("test", stop_event=ev, gui=MagicMock())
    assert "Stopped" in computer_control({"action": "stop_agent"})
