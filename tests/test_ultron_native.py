"""Parity and fallback tests for ULTRON's optional Rust native layer."""

from __future__ import annotations

import numpy as np
import pytest

from core import avatar as avatar_mod
from core import echo as echo_mod
from core.avatar import HoloAvatar
from core.echo import EchoGuard, _BAND_EDGES, _percentile, band_energies


def _ref_band_energies(pcm: np.ndarray, sr: int) -> np.ndarray:
    x = np.asarray(pcm, dtype=np.float32)
    if x.size < 64:
        return np.zeros(len(_BAND_EDGES) - 1, dtype=np.float32)
    x = x - x.mean()
    n = 1 << (int(x.size) - 1).bit_length()
    mag = np.abs(np.fft.rfft(x * np.hanning(x.size), n=n))
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    out = np.empty(len(_BAND_EDGES) - 1, dtype=np.float32)
    for i in range(len(_BAND_EDGES) - 1):
        m = (freqs >= _BAND_EDGES[i]) & (freqs < _BAND_EDGES[i + 1])
        out[i] = float(mag[m].sum())
    return out


def test_band_energies_matches_reference():
    sr = 16000
    t = np.linspace(0, 0.064, 1024, endpoint=False, dtype=np.float32)
    pcm = 0.4 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * 1500 * t)
    got = band_energies(pcm, sr)
    exp = _ref_band_energies(pcm, sr)
    assert got.dtype == np.float32
    assert got.shape == (8,)
    np.testing.assert_allclose(got, exp, rtol=1e-4, atol=1e-3)


def test_band_energies_short_input_returns_zeros():
    out = band_energies(np.ones(32, dtype=np.float32), 16000)
    assert out.shape == (8,)
    assert np.all(out == 0.0)


def test_percentile_matches_numpy():
    rng = np.random.default_rng(42)
    vals = rng.random(47).tolist()
    for q in (0.0, 25.0, 35.0, 50.0, 97.0, 100.0):
        assert _percentile(vals, q) == pytest.approx(float(np.percentile(vals, q)), abs=1e-9)


def test_echo_guard_rejects_echo_and_accepts_distinct_voice():
    sr = 16000
    t = np.linspace(0, 0.064, 1024, endpoint=False, dtype=np.float32)
    ours = 0.4 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * 1100 * t)
    other = 0.4 * np.sin(2 * np.pi * 900 * t) + 0.3 * np.sin(2 * np.pi * 3200 * t)

    g = EchoGuard()
    for i in range(20):
        ts = float(i) * 0.05
        g.note_output(ours, sr, 0.4, when=ts)
        # Warm up on pure echo blocks
        g.is_user_speech(ours * 0.6, sr, 0.25, when=ts + 0.02)

    assert g.is_user_speech(ours * 0.55, sr, 0.25, when=1.02) is False
    assert g.is_user_speech(other, sr, 0.35, when=1.03) is True


def test_avatar_pose_project_and_surface_geometry():
    av = HoloAvatar()
    av._mouth = 0.4
    av._brow = 0.3
    av._wide = 0.2
    av._yaw = 0.15
    av._pitch = -0.05

    verts, norms, xs, ys = av._pose_project(200.0, 200.0, 120.0)
    assert verts.shape == av._v0.shape
    assert norms.shape == av._n0.shape
    assert xs.shape == (av._v0.shape[0],)
    assert ys.shape == (av._v0.shape[0],)

    tris, shades = av._surface_geometry(xs, ys, norms, verts, amp=0.5)
    assert len(tris) > 0
    assert len(tris) == len(shades)
    assert all(len(tri) == 6 for tri in tris)
    assert all(0 <= sh < 192 for sh in shades)


def test_native_module_parity_when_installed():
    native = echo_mod._NATIVE
    if native is None or avatar_mod._NATIVE is None:
        pytest.skip("ultron_native extension not built in this environment")

    sr = 16000
    t = np.linspace(0, 0.064, 1024, endpoint=False, dtype=np.float32)
    pcm = 0.4 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * 2400 * t)
    py_be = _ref_band_energies(pcm, sr)
    rs_be = np.asarray(native.band_energies(pcm.tolist(), sr), dtype=np.float32)
    np.testing.assert_allclose(rs_be, py_be, rtol=1e-4, atol=1e-3)
