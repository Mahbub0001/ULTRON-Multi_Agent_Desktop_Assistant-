# ULTRON Hybrid Python + Rust (`ultron_native`) Design

Date: 2026-12-25
Status: Approved (Option A)

## Intent & Why

Keep ULTRON's Python architecture (PyQt6 UI, Gemini Live API, Playwright, Office COM, plugins) untouched while moving **measurably CPU-bound hot paths** into a small, optional Rust PyO3 extension crate (`ultron_native`) for better latency and lower CPU overhead.

## Goals

- Build a minimal, isolated Rust crate (`native/ultron_native/`) using PyO3 (`abi3` where supported for Python 3.11+ / 3.14).
- Measure real Python baselines first; only port functions where Rust beats Python/NumPy on realistic input sizes.
- Provide seamless **pure-Python fallback** whenever `ultron_native` is not built or fails to import.
- Keep parity tests proving Rust outputs match Python outputs within tight float tolerances.
- Commit frequently at each logical milestone.

## Non-Goals / Anti-Goals

- Do **not** rewrite UI (`ui.py`), AI/API glue, Playwright, Windows COM, or `actions/`.
- Do **not** couple or break the existing `human-control-system/` Rust workspace.
- Do **not** keep a Rust port that is slower than NumPy/Python due to FFI overhead.
- Do **not** break `main.py` or existing `pytest` runs when the native module is absent.

## Constraints

- Target machine: Windows, Python 3.14.6 (`.venv`), `numpy 2.5.3`, `PyQt6 6.11.0`.
- `rustup` is installed with no default toolchain; MinGW `gcc.exe` is present, no VS Build Tools (`cl.exe`) detected yet.
- Follow `AGENTS.md`: keep credentials/local state/generated artifacts out of commits; commit and push completed work.

## Approaches Considered

1. **Option A — Targeted PyO3 native crate (`ultron_native`) + Pure-Python fallback (Picked)**
   - Smallest diff, lowest risk, zero impact on non-Rust users, real benchmark-gated speedup.
2. **Option B — Bridge `human-control-system/` gRPC/driver into Python**
   - Does not speed up audio/avatar hot paths and requires MSVC + Windows SDK + `protoc` to build the workspace.
3. **Option C — A + B together**
   - Larger scope and risk; defer B until A proves out.

## Candidate Hot Paths (to Benchmark First)

1. `core/echo.py` — `band_energies(pcm, sr)` (FFT + log-spaced band summation in real-time audio path) and `EchoGuard` projection/residual math.
2. `core/avatar.py` / `core/avatar_mesh.py` — per-frame head mesh pose, rotation, normal transform, and projection (~50 FPS software render).
3. `core/viseme.py` — text-to-viseme sequence generation (only if measurably costly).

## What's Left to the Builder

- Toolchain choice (`x86_64-pc-windows-gnu` vs `x86_64-pc-windows-msvc` depending on what builds cleanly on this host).
- Exact Rust crate layout and PyO3/maturin version compatible with Python 3.14.
- Which candidates pass the benchmark gate and stay in `ultron_native`.
