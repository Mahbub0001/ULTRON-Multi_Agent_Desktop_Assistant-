"""Repeatable benchmark for ULTRON's Python vs ultron_native hot paths."""

from __future__ import annotations

import sys
import time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import echo as echo_mod
from core.avatar import HoloAvatar
from core.echo import EchoGuard, band_energies


def main() -> None:
    backend = f"ultron_native v{echo_mod._NATIVE.__version__}" if echo_mod._NATIVE else "Python/NumPy fallback"
    print(f"Backend: {backend}")

    sr = 16000
    t = np.linspace(0, 0.064, 1024, endpoint=False, dtype=np.float32)
    sig = 0.4 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * 1200 * t)
    other = 0.4 * np.sin(2 * np.pi * 600 * t) + 0.2 * np.sin(2 * np.pi * 2800 * t)

    n = 2000
    t0 = time.perf_counter()
    for _ in range(n):
        band_energies(sig, sr)
    dt_be = time.perf_counter() - t0
    print(f"band_energies(1024): {dt_be / n * 1e6:.1f} us/call ({n / dt_be:.0f} calls/s)")

    g = EchoGuard()
    for i in range(10):
        g.note_output(sig, sr, 0.4, when=float(i) * 0.06)
    t0 = time.perf_counter()
    for i in range(n):
        g.is_user_speech(other, sr, 0.4, when=1.0 + i * 0.001)
        if i % 10 == 0:
            g.note_output(sig, sr, 0.4, when=1.0 + i * 0.001)
    dt_eg = time.perf_counter() - t0
    print(f"EchoGuard.is_user_speech (+10% note_output): {dt_eg / n * 1e6:.1f} us/call ({n / dt_eg:.0f} calls/s)")

    av = HoloAvatar()
    av._mouth = 0.5
    av._brow = 0.4
    av._wide = 0.3
    av._yaw = 0.2
    av._pitch = 0.05
    m = 2000
    t0 = time.perf_counter()
    for _ in range(m):
        verts, norms, xs, ys = av._pose_project(200.0, 200.0, 120.0)
        av._surface_geometry(xs, ys, norms, verts, amp=0.5)
    dt_av = time.perf_counter() - t0
    print(f"HoloAvatar pose+project+surface: {dt_av / m * 1e6:.1f} us/call ({m / dt_av:.0f} calls/s)")


if __name__ == "__main__":
    main()
