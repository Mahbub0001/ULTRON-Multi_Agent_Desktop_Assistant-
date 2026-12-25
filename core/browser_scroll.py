"""Scroll the foreground browser's content and require evidence of movement."""
from __future__ import annotations

import time

from core.tool_result import VerifiedResult


def content_rect(active):
    """Use the visible document, with a window-relative fallback for missing UIA."""
    left, top, right, bottom = active.rect
    try:
        from pywinauto import Desktop
        window = Desktop(backend="uia").window(handle=active.hwnd).wrapper_object()
        documents = []
        for doc in window.descendants(control_type="Document"):
            rect = doc.rectangle()
            if doc.is_visible() and rect.width() > 250 and rect.height() > 200:
                if left <= rect.left < rect.right <= right and top <= rect.top < rect.bottom <= bottom:
                    documents.append((rect.width() * rect.height(), (rect.left, rect.top, rect.right, rect.bottom)))
        if documents:
            return max(documents, key=lambda item: item[0])[1]
    except Exception:
        pass
    return left + 20, top + 140, right - 20, bottom - 45


def movement(before, after, direction):
    """Require coherent vertical translation; animation alone is insufficient."""
    import numpy as np
    if before.size != after.size:
        return None
    width = min(320, before.width)
    height = max(1, round(before.height * width / before.width))
    a = np.asarray(before.convert("L").resize((width, height)), dtype=np.int16)
    b = np.asarray(after.convert("L").resize((width, height)), dtype=np.int16)
    baseline = float(np.abs(a - b).mean())
    if baseline < 2.0:
        return None
    limit = min(8.0, baseline * 0.55)
    # Ignore 1-scaled-px jitter on wide desktop captures (prevents bogus "4px" matches).
    min_shift = 2 if before.width > 400 else 1
    max_shift = max(min_shift + 1, height - max(80, height // 4))
    best = None
    for shift in range(min_shift, max_shift):
        if direction == "down":
            error = float(np.abs(a[shift:] - b[:height - shift]).mean())
        else:
            error = float(np.abs(a[:height - shift] - b[shift:]).mean())
        if error < limit and (best is None or error < best[0]):
            best = (error, shift)
    return round(best[1] * before.width / width) if best else None


def scroll_native(direction="down", amount=500, speed="normal"):
    import pyautogui
    from core.universal_operator import get_active_window
    direction = str(direction).strip().lower()
    if direction not in ("down", "up"):
        return "Error: Scroll direction must be down or up."
    speed_norm = str(speed or "normal").strip().lower()
    fast = speed_norm == "fast"
    try:
        amount = max(120, min(3600, abs(int(amount))))
        if amount >= 800:
            fast = True
        active = get_active_window()
        if active.app_category != "browser":
            return "Error: Focus the intended browser before scrolling."
        left, top, right, bottom = content_rect(active)
        # Capture the central feed, excluding sticky top headers, fixed sidebars and chrome.
        width, height = right - left, bottom - top
        if width < 250 or height < 200:
            return "Error: Browser content is not sufficiently visible to scroll."
        top_skip = min(110, max(20, int(height * 0.16)))
        region = (left + int(width * .32), top + top_skip, int(width * .36), max(80, height - top_skip - 40))
        remaining = max(1, min(30, round(amount / 120)))
        if fast:
            chunk = max(3, min(6, (height - 40) // 140))
            fractions = (0.90, 0.10)  # avoid hovering YouTube center video previews
            settle_s = 0.22
        else:
            chunk = max(1, min(2, (height - 40) // 240))
            fractions = (0.5, 0.6)
            settle_s = 0.30
        total_pixels = 0
        while remaining:
            clicks = min(chunk, remaining) * (-1 if direction == "down" else 1)
            pixels = _scroll_chunk(
                active, region, left, top, width, height, clicks, direction,
                fractions=fractions, settle_s=settle_s,
            )
            if isinstance(pixels, str):
                return pixels
            total_pixels += pixels
            remaining -= abs(clicks)
        return VerifiedResult(f"Verified browser content moved {direction} (approximately {total_pixels}px).",
                              {"direction": direction, "content_movement_px": total_pixels})
    except Exception as exc:
        return f"Error: Browser scroll could not be verified: {exc}."


def _scroll_chunk(active, region, left, top, width, height, clicks, direction,
                  fractions=(.5, .6), settle_s=0.30):
    import pyautogui
    from PIL import ImageChops
    from core.universal_operator import get_active_window

    for fraction in fractions:
        current = get_active_window()
        if current.hwnd != active.hwnd or current.rect != active.rect or current.title != active.title:
            return "Error: Browser target changed; inspect before retrying."
        pyautogui.moveTo(left + int(width * fraction), top + height // 2)
        time.sleep(.05)
        before = pyautogui.screenshot(region=region)
        pyautogui.scroll(clicks)
        time.sleep(settle_s)
        after = pyautogui.screenshot(region=region)
        current = get_active_window()
        if current.hwnd != active.hwnd or current.rect != active.rect or current.title != active.title:
            return "Error: Browser target changed during scrolling; outcome uncertain."
        pixels = movement(before, after, direction)
        if pixels:
            return pixels
        if ImageChops.difference(before.convert("RGB"), after.convert("RGB")).getbbox():
            return ("Error: Browser content changed but scroll direction could not be verified. "
                    "Inspect the current page before another scroll; no automatic repeat was sent.")
    return ("Error: Scroll movement could not be verified. The page may be at its boundary, "
            "a popup may block it, or the content may need inspection. Do not report it scrolled.")
