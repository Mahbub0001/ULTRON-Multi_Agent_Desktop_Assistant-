"""Unit tests for universal multi-action game agent and visual form filler."""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from PIL import Image

from actions.browser_control import TOOL as BROWSER_TOOL, browser_control
from actions.computer_control import TOOL as COMPUTER_TOOL
from actions.form_filler import _box_center, _parse_bool, fill_form_visual
from actions.game_control import _execute_game_action, _frame_changed
from core.action_loader import _validate


def test_browser_and_computer_tools_expose_fill_form_and_speed():
    b_rec = _validate(BROWSER_TOOL, "browser_control.py")
    c_rec = _validate(COMPUTER_TOOL, "computer_control.py")
    assert b_rec.valid, b_rec.error
    assert c_rec.valid, c_rec.error
    b_props = BROWSER_TOOL["parameters"]["properties"]
    c_props = COMPUTER_TOOL["parameters"]["properties"]
    assert "fields" in b_props and "submit" in b_props and "speed" in b_props
    assert "fields" in c_props and "submit" in c_props
    assert "fill_form" in c_props["action"]["description"]


def test_execute_game_action_supports_all_primitives():
    fake_gui = MagicMock()
    assert _execute_game_action({"action": "click", "box_2d": [400, 400, 600, 600]}, 1000, 1000, fake_gui).startswith("click")
    fake_gui.click.assert_called_with(500, 500, button="left", clicks=1)

    assert _execute_game_action({"action": "drag", "from_box": [0, 0, 100, 100], "to_box": [200, 200, 300, 300]}, 1000, 1000, fake_gui).startswith("drag")
    fake_gui.dragTo.assert_called_once()

    assert _execute_game_action({"action": "press", "key": "up"}, 1000, 1000, fake_gui) == "press up"
    fake_gui.press.assert_called_with("up")

    assert _execute_game_action({"action": "press", "key": "ctrl+z"}, 1000, 1000, fake_gui) == "press ctrl+z"
    fake_gui.hotkey.assert_called_with("ctrl", "z")

    assert _execute_game_action({"action": "hold", "key": "space", "seconds": 0.1}, 1000, 1000, fake_gui).startswith("hold space")
    fake_gui.keyDown.assert_called_with("space")
    fake_gui.keyUp.assert_called_with("space")

    assert _execute_game_action({"action": "type", "text": "hello", "enter": True}, 1000, 1000, fake_gui) == "type 'hello'"
    fake_gui.write.assert_called_with("hello", interval=0.03)

    assert _execute_game_action({"action": "scroll", "direction": "down", "amount": 5}, 1000, 1000, fake_gui) == "scroll down"
    fake_gui.scroll.assert_called_with(-5)


def test_frame_changed_detects_static_vs_moved():
    a = Image.new("RGB", (64, 64), (10, 10, 10))
    b = Image.new("RGB", (64, 64), (10, 10, 10))
    c = Image.new("RGB", (64, 64), (200, 200, 200))
    assert _frame_changed(a, b) is False
    assert _frame_changed(a, c) is True


def test_form_filler_handles_text_checkbox_radio_select_and_no_auto_submit():
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    clicks: list[tuple[int, int]] = []
    pasted: list[str] = []
    selected: list[str] = []

    def fake_detect(_img, pending, _inc_submit):
        matches = []
        if "Name" in pending:
            matches.append({"field": "Name", "kind": "text", "box_2d": [100, 100, 140, 500]})
        if "Agree" in pending:
            matches.append({"field": "Agree", "kind": "checkbox", "box_2d": [200, 100, 240, 140], "state": "unchecked"})
        if "Gender" in pending:
            matches.append({"field": "Gender", "kind": "radio", "box_2d": [300, 100, 340, 200]})
        if "Country" in pending:
            matches.append({"field": "Country", "kind": "select", "box_2d": [400, 100, 440, 400]})
        return {"matches": matches, "submit_box": [900, 100, 950, 300]}

    out = fill_form_visual(
        fields={"Name": "Nibir", "Agree": True, "Gender": "Male", "Country": "Bangladesh"},
        submit=False,
        max_scrolls=1,
        detect_fn=fake_detect,
        capture_fn=lambda: img,
        click_fn=lambda x, y: clicks.append((x, y)),
        paste_fn=lambda s: pasted.append(s),
        scroll_fn=lambda: None,
        select_fn=lambda val, _c, _k: (selected.append(val) or True),
    )
    assert "Filled (4):" in out
    assert "Submitted" not in out
    assert pasted == ["Nibir"]
    assert selected == ["Bangladesh"]
    assert (200, 925) not in clicks  # submit button NOT clicked!


def test_form_filler_scrolls_to_find_below_the_fold_field_and_submits_when_requested():
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    scrolls = []
    clicks = []
    pasted = []

    def fake_detect(_img, pending, _inc_submit):
        if not scrolls:
            return {"matches": [{"field": "Email", "kind": "text", "box_2d": [100, 100, 140, 500]}]}
        out = {}
        if "Bio" in pending:
            out["matches"] = [{"field": "Bio", "kind": "textarea", "box_2d": [200, 100, 300, 500]}]
        out["submit_box"] = [800, 100, 860, 300]
        return out

    out = fill_form_visual(
        fields={"Email": "a@b.com", "Bio": "Hello"},
        submit=True,
        max_scrolls=2,
        detect_fn=fake_detect,
        capture_fn=lambda: img,
        click_fn=lambda x, y: clicks.append((x, y)),
        paste_fn=lambda s: pasted.append(s),
        scroll_fn=lambda: scrolls.append(1),
    )
    assert len(scrolls) == 1
    assert pasted == ["a@b.com", "Hello"]
    assert "Submitted." in out
    assert (200, 830) in clicks


def test_native_browser_fill_form_routes_to_visual_filler():
    with patch("actions.browser_control._native_browser_window", return_value=True), \
            patch("actions.form_filler.fill_form_visual", return_value="Filled (1): Name") as ff:
        res = browser_control({"action": "fill_form", "fields": {"Name": "Nibir"}})
    assert res == "Filled (1): Name"
    ff.assert_called_once()


def test_helpers():
    assert _parse_bool("yes") is True
    assert _parse_bool("হ্যাঁ") is True
    assert _parse_bool(False) is False
    assert _box_center([0, 0, 100, 200], 1000, 500) == (100, 25)
    assert _box_center([500, 500, 400, 600], 1000, 500) is None
