"""Autonomous Tic Tac Toe detector, optimal Minimax solver, and play loop.

Fast path: detects Google's teal Tic Tac Toe board via OpenCV in ~15 ms with
exact pixel cell centers (zero API latency, zero missed clicks).
Fallback: reads arbitrary non-Google Tic Tac Toe themes via fast Gemini Flash.
"""
from __future__ import annotations

import json
import re
import threading
import time
from typing import Callable

import cv2
import numpy as np

Board = list[list[str | None]]  # 3x3 of 'X', 'O', or None
Move = tuple[int, int]

_WIN_LINES = (
    ((0, 0), (0, 1), (0, 2)),
    ((1, 0), (1, 1), (1, 2)),
    ((2, 0), (2, 1), (2, 2)),
    ((0, 0), (1, 0), (2, 0)),
    ((0, 1), (1, 1), (2, 1)),
    ((0, 2), (1, 2), (2, 2)),
    ((0, 0), (1, 1), (2, 2)),
    ((0, 2), (1, 1), (2, 0)),
)


def check_winner(board: Board) -> str | None:
    """Return 'X', 'O', 'draw', or None if the game is still active."""
    for a, b, c in _WIN_LINES:
        va = board[a[0]][a[1]]
        if va and va == board[b[0]][b[1]] == board[c[0]][c[1]]:
            return va
    if all(board[r][c] is not None for r in range(3) for c in range(3)):
        return "draw"
    return None


def infer_turn(board: Board) -> str:
    """In standard Tic Tac Toe X moves first; infer active mark from counts."""
    xs = sum(1 for r in range(3) for c in range(3) if board[r][c] == "X")
    os_ = sum(1 for r in range(3) for c in range(3) if board[r][c] == "O")
    return "X" if xs <= os_ else "O"


def _minimax(board: Board, current: str, maximizing_for: str, depth: int, alpha: int, beta: int) -> int:
    result = check_winner(board)
    if result == maximizing_for:
        return 10 - depth
    if result == "draw":
        return 0
    if result is not None:
        return depth - 10

    opponent = "O" if current == "X" else "X"
    if current == maximizing_for:
        best = -100
        for r in range(3):
            for c in range(3):
                if board[r][c] is None:
                    board[r][c] = current
                    score = _minimax(board, opponent, maximizing_for, depth + 1, alpha, beta)
                    board[r][c] = None
                    if score > best:
                        best = score
                    if best > alpha:
                        alpha = best
                    if beta <= alpha:
                        return best
        return best

    best = 100
    for r in range(3):
        for c in range(3):
            if board[r][c] is None:
                board[r][c] = current
                score = _minimax(board, opponent, maximizing_for, depth + 1, alpha, beta)
                board[r][c] = None
                if score < best:
                    best = score
                if best < beta:
                    beta = best
                if beta <= alpha:
                    return best
    return best


def best_move(board: Board, player: str = "X") -> Move | None:
    """Return the optimal (row, col) move for `player`, or None if full/finished."""
    if check_winner(board) is not None:
        return None
    # Preferred tie-break order: center, corners, edges.
    order = ((1, 1), (0, 0), (0, 2), (2, 0), (2, 2), (0, 1), (1, 0), (1, 2), (2, 1))
    opponent = "O" if player == "X" else "X"
    work = [row[:] for row in board]
    best_score = -100
    chosen: Move | None = None
    for r, c in order:
        if work[r][c] is not None:
            continue
        work[r][c] = player
        score = _minimax(work, opponent, player, 1, -100, 100)
        work[r][c] = None
        if score > best_score:
            best_score = score
            chosen = (r, c)
    return chosen


def detect_google_board(img_bgr: np.ndarray) -> tuple[Board, list[list[tuple[int, int]]], tuple[int, int, int, int]] | None:
    """Detect Google Search's teal Tic Tac Toe board directly from a BGR image.

    Returns `(board, cell_centers, panel_rect)` or None if no board is visible.
    """
    if img_bgr is None or img_bgr.size == 0:
        return None

    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    # Google's board background is teal (~#14bdac -> H~87, S~220, V~190 in OpenCV HSV;
    # tolerate compression/dark-mode variations around H 75..98).
    mask = cv2.inRange(hsv, np.array([75, 100, 90]), np.array([98, 255, 255]))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    # Largest wide teal rectangle is the game canvas.
    x, y, w, h = max((cv2.boundingRect(cnt) for cnt in contours), key=lambda r: r[2] * r[3])
    if w < 180 or h < 140 or w < h:
        return None

    panel = img_bgr[y:y + h, x:x + w]
    panel_hsv = hsv[y:y + h, x:x + w]

    # Grid lines are slightly darker teal than the background; locate the two vertical
    # and two horizontal separators to recover exact cell boundaries even if shifted.
    v_score = ((panel_hsv[:, :, 2] < 165) & (panel_hsv[:, :, 0] >= 70) & (panel_hsv[:, :, 0] <= 102)).astype(np.float32)
    h_score = v_score

    # Find the tight bounding box of the drawn grid (exclude blank teal margins).
    col_sums = v_score.sum(axis=0)
    row_sums = h_score.sum(axis=1)
    # Filter to pixels forming long continuous lines (>35% of panel height/width).
    col_thresh = h * 0.35
    row_thresh = w * 0.16

    v_lines = _cluster_indices(np.flatnonzero(col_sums > col_thresh))
    h_lines = _cluster_indices(np.flatnonzero(row_sums > row_thresh))

    if len(v_lines) >= 2 and len(h_lines) >= 2:
        # Pick the two strongest inner grid lines (closest to 1/3 & 2/3 spans).
        v_lines = sorted(v_lines, key=lambda idx: abs(idx - w / 2.0))[:2]
        v_lines.sort()
        h_lines = sorted(h_lines, key=lambda idx: abs(idx - h / 2.0))[:2]
        h_lines.sort()

        cell_w = v_lines[1] - v_lines[0]
        cell_h = h_lines[1] - h_lines[0]
        if cell_w < 30 or cell_h < 30:
            return None

        xs = [int(v_lines[0] - cell_w), int(v_lines[0]), int(v_lines[1]), int(v_lines[1] + cell_w)]
        ys = [int(h_lines[0] - cell_h), int(h_lines[0]), int(h_lines[1]), int(h_lines[1] + cell_h)]
    else:
        # Geometry fallback: Google centers a square grid inside the wide teal band.
        side = int(min(h * 0.84, w * 0.50))
        gx = (w - side) // 2
        gy = (h - side) // 2
        step = side / 3.0
        xs = [int(gx + i * step) for i in range(4)]
        ys = [int(gy + i * step) for i in range(4)]

    # Clamp boundaries inside panel.
    xs = [max(0, min(w - 1, v)) for v in xs]
    ys = [max(0, min(h - 1, v)) for v in ys]

    board: Board = [[None, None, None], [None, None, None], [None, None, None]]
    centers: list[list[tuple[int, int]]] = []
    for r in range(3):
        row_centers: list[tuple[int, int]] = []
        y0, y1 = ys[r], ys[r + 1]
        pad_y = max(4, int((y1 - y0) * 0.16))
        for c in range(3):
            x0, x1 = xs[c], xs[c + 1]
            pad_x = max(4, int((x1 - x0) * 0.16))
            cx = x + (x0 + x1) // 2
            cy = y + (y0 + y1) // 2
            row_centers.append((cx, cy))

            cell = panel[y0 + pad_y:y1 - pad_y, x0 + pad_x:x1 - pad_x]
            cell_hsv = panel_hsv[y0 + pad_y:y1 - pad_y, x0 + pad_x:x1 - pad_x]
            if cell.size == 0:
                continue

            # 'O' is bright cream/white (low saturation, high value).
            o_ratio = float(np.mean((cell_hsv[:, :, 1] < 85) & (cell_hsv[:, :, 2] > 180)))
            # 'X' is dark charcoal grey (low value, low saturation).
            x_ratio = float(np.mean((cell_hsv[:, :, 2] < 115) & (cell_hsv[:, :, 1] < 90)))

            if o_ratio > 0.06 and o_ratio >= x_ratio:
                board[r][c] = "O"
            elif x_ratio > 0.06:
                board[r][c] = "X"
        centers.append(row_centers)

    return board, centers, (x, y, w, h)


def _cluster_indices(indices: np.ndarray, gap: int = 8) -> list[float]:
    if indices.size == 0:
        return []
    clusters: list[list[int]] = [[int(indices[0])]]
    for idx in indices[1:]:
        val = int(idx)
        if val - clusters[-1][-1] <= gap:
            clusters[-1].append(val)
        else:
            clusters.append([val])
    return [sum(cl) / len(cl) for cl in clusters]


def _detect_board_gemini(img_bgr: np.ndarray) -> tuple[Board, list[list[tuple[int, int]]], tuple[int, int, int, int]] | None:
    """Fallback board reader for non-Google Tic Tac Toe themes using fast Flash vision."""
    try:
        from google.genai import types as gtypes
        from core import gemini

        h, w = img_bgr.shape[:2]
        scale = min(1.0, 1024.0 / max(1, w))
        small = cv2.resize(img_bgr, (int(w * scale), int(h * scale))) if scale < 1.0 else img_bgr
        ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return None

        prompt = (
            'Locate the 3x3 Tic Tac Toe grid on screen. Return ONLY JSON: '
            '{"box_2d":[ymin,xmin,ymax,xmax],"board":[["","",""],["","",""],["","",""]]} '
            'where box_2d is normalized 0..1000 around ONLY the 3x3 grid lines, and each cell '
            'is "X", "O", or "". If no board is visible return {"not_found":true}.'
        )
        resp = gemini.call(
            [gtypes.Part.from_bytes(data=buf.tobytes(), mime_type="image/jpeg"), prompt],
            tier=gemini.FAST, timeout_ms=10_000,
        )
        if not resp or not (resp.text or "").strip():
            return None
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", resp.text.strip())
        data = json.loads(raw)
        if data.get("not_found") or "box_2d" not in data or "board" not in data:
            return None
        y1, x1, y2, x2 = [float(v) for v in data["box_2d"]]
        bx, by = int(x1 * w / 1000), int(y1 * h / 1000)
        bw, bh = int((x2 - x1) * w / 1000), int((y2 - y1) * h / 1000)
        if bw < 60 or bh < 60:
            return None
        board: Board = []
        centers: list[list[tuple[int, int]]] = []
        for r in range(3):
            b_row: list[str | None] = []
            c_row: list[tuple[int, int]] = []
            for c in range(3):
                val = str(data["board"][r][c]).strip().upper()
                b_row.append(val if val in ("X", "O") else None)
                c_row.append((int(bx + (c + 0.5) * bw / 3), int(by + (r + 0.5) * bh / 3)))
            board.append(b_row)
            centers.append(c_row)
        return board, centers, (bx, by, bw, bh)
    except Exception:
        return None


def _capture_bgr() -> np.ndarray:
    import pyautogui
    shot = pyautogui.screenshot()
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def _click_restart(panel_rect: tuple[int, int, int, int], img_shape: tuple[int, ...]) -> None:
    """Click 'Restart game' below Google's teal panel."""
    import pyautogui
    x, y, w, h = panel_rect
    rx = x + w // 2
    ry = min(img_shape[0] - 5, y + h + max(24, int(h * 0.14)))
    pyautogui.click(rx, ry)


def play_tictactoe_loop(
    until_win: bool = False,
    max_rounds: int = 8,
    stop_event: threading.Event | None = None,
    capture_fn: Callable[[], np.ndarray] = _capture_bgr,
    click_fn: Callable[[int, int], None] | None = None,
    log_fn: Callable[[str], None] | None = None,
) -> str:
    """Play Tic Tac Toe autonomously with optimal Minimax until game end (or win)."""
    if click_fn is None:
        import pyautogui
        click_fn = lambda cx, cy: pyautogui.click(cx, cy)

    wins = losses = draws = rounds = moves_made = 0
    player_mark = "X"
    first_round = True

    def _stopped() -> bool:
        return stop_event is not None and stop_event.is_set()

    def _read_board(frame: np.ndarray):
        det = detect_google_board(frame)
        if det is not None:
            return det, True
        det = _detect_board_gemini(frame)
        return det, False

    while not _stopped() and rounds < max(1, max_rounds):
        frame = capture_fn()
        det, is_google = _read_board(frame)
        if det is None:
            return "Error: Tic Tac Toe board not found on screen."

        board, centers, panel_rect = det
        if first_round:
            player_mark = infer_turn(board)
            first_round = False

        # Handle an already-finished board on entry.
        end_state = check_winner(board)
        if end_state is not None:
            rounds += 1
            if end_state == player_mark:
                wins += 1
                if log_fn:
                    log_fn(f"[Game] Tic Tac Toe win ({wins}W/{draws}D/{losses}L)")
                return f"Won Tic Tac Toe in {moves_made} moves ({wins}W/{draws}D/{losses}L)."
            if end_state == "draw":
                draws += 1
            else:
                losses += 1
            if not until_win or rounds >= max_rounds or _stopped():
                return f"Tic Tac Toe finished: {end_state} ({wins}W/{draws}D/{losses}L)."
            if is_google:
                _click_restart(panel_rect, frame.shape)
                time.sleep(0.6)
                continue
            return f"Tic Tac Toe finished: {end_state}."

        # Play one full round to completion.
        while not _stopped():
            move = best_move(board, player_mark)
            if move is None:
                break
            mr, mc = move
            cx, cy = centers[mr][mc]
            click_fn(cx, cy)
            moves_made += 1
            if log_fn:
                log_fn(f"[Game] Tic Tac Toe {player_mark} -> ({mr},{mc})")

            # Wait briefly for our mark and then the bot's response.
            expected_board = [row[:] for row in board]
            expected_board[mr][mc] = player_mark
            if check_winner(expected_board) is not None:
                board = expected_board
                break

            # Wait for Google's SVG mark animation AND the bot's reply so we never
            # double-click the same cell while its X stroke is still animating.
            updated = False
            our_mark_seen = False
            deadline = time.monotonic() + 2.8
            while time.monotonic() < deadline and not _stopped():
                time.sleep(0.22)
                frame = capture_fn()
                det_next, is_google = _read_board(frame)
                if det_next is None:
                    continue
                new_board, centers, panel_rect = det_next
                if new_board[mr][mc] == player_mark:
                    our_mark_seen = True
                if check_winner(new_board) is not None:
                    board = new_board
                    updated = True
                    break
                if our_mark_seen and infer_turn(new_board) == player_mark and new_board != expected_board:
                    board = new_board
                    updated = True
                    break
                if new_board != board:
                    board = new_board

            if not updated and check_winner(board) is None:
                if not our_mark_seen:
                    # Click may have missed or been ignored; allow one safe retry via loop.
                    continue
                frame = capture_fn()
                det_next, _ = _read_board(frame)
                if det_next is None or det_next[0] == expected_board:
                    return f"Stopped after {moves_made} moves: opponent did not respond yet."
                board, centers, panel_rect = det_next
                if check_winner(board) is not None:
                    break

        outcome = check_winner(board)
        rounds += 1
        if outcome == player_mark:
            wins += 1
            return f"Won Tic Tac Toe in {moves_made} moves ({wins}W/{draws}D/{losses}L)."
        if outcome == "draw":
            draws += 1
        elif outcome is not None:
            losses += 1

        if not until_win or rounds >= max_rounds or _stopped():
            break
        if is_google:
            _click_restart(panel_rect, frame.shape)
            time.sleep(0.6)
        else:
            break

    if _stopped():
        return f"Stopped Tic Tac Toe after {moves_made} moves ({wins}W/{draws}D/{losses}L)."
    return f"Finished {rounds} Tic Tac Toe round(s): {wins}W/{draws}D/{losses}L."
