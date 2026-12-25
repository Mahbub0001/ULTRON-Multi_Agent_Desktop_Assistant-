"""Tests for autonomous Tic Tac Toe solver, loop, and game_control wiring."""

from __future__ import annotations

import threading
import numpy as np

from actions.game_control import TOOL, game_control
from actions.tictactoe_player import best_move, check_winner, infer_turn, play_tictactoe_loop
from core.action_loader import _validate


def test_game_control_tool_still_valid():
    rec = _validate(TOOL, "game_control.py")
    assert rec.valid, rec.error
    assert "play_tictactoe" in TOOL["parameters"]["properties"]["action"]["enum"]
    assert "auto_play" in TOOL["parameters"]["properties"]["action"]["enum"]
    assert "stop_auto" in TOOL["parameters"]["properties"]["action"]["enum"]


def test_minimax_blocks_immediate_threat():
    # Exact board state from user's Google Tic Tac Toe screenshot!
    board = [
        [None, "O", "O"],
        [None, None, "X"],
        [None, None, "X"],
    ]
    assert infer_turn(board) == "X"
    assert best_move(board, "X") == (0, 0)


def test_minimax_takes_immediate_win():
    board = [
        ["X", "X", None],
        ["O", "O", None],
        [None, None, None],
    ]
    assert best_move(board, "X") == (0, 2)


def test_check_winner_detects_win_and_draw():
    assert check_winner([["X", "O", "X"], ["O", "X", None], ["O", None, "X"]]) == "X"
    assert check_winner([["X", "O", "X"], ["X", "O", "O"], ["O", "X", "X"]]) == "draw"
    assert check_winner([[None, None, None], [None, "X", None], [None, None, None]]) is None


def test_play_tictactoe_loop_plays_to_win_without_live_screen(monkeypatch):
    # Simulate a board where X wins immediately on (0, 2) via a fake Google detector.
    state = [
        ["X", "X", None],
        ["O", "O", None],
        [None, None, None],
    ]
    centers = [[(c * 100 + 50, r * 100 + 50) for c in range(3)] for r in range(3)]
    clicks: list[tuple[int, int]] = []

    monkeypatch.setattr(
        "actions.tictactoe_player.detect_google_board",
        lambda _img: ([row[:] for row in state], centers, (0, 0, 300, 300)),
    )

    def fake_click(x: int, y: int) -> None:
        clicks.append((x, y))
        state[(y - 50) // 100][(x - 50) // 100] = "X"

    res = play_tictactoe_loop(
        until_win=False,
        capture_fn=lambda: np.zeros((300, 300, 3), dtype=np.uint8),
        click_fn=fake_click,
    )
    assert clicks == [(250, 50)]
    assert "Won Tic Tac Toe" in res


def test_stop_auto_action_returns_cleanly():
    out = game_control({"action": "stop_auto"})
    assert "Stopped" in out


def test_stop_event_halts_loop_immediately():
    ev = threading.Event()
    ev.set()
    res = play_tictactoe_loop(
        stop_event=ev,
        capture_fn=lambda: np.zeros((10, 10, 3), dtype=np.uint8),
    )
    assert "Stopped" in res
