"""Tests for design_studio (graphics, SVG diagrams, canvas strokes) and outcome_memory."""

from __future__ import annotations

from pathlib import Path
from PIL import Image

from actions.design_studio import (
    TOOL,
    create_diagram_svg,
    create_graphic,
    design_studio,
    shape_strokes,
)
from core.action_loader import _validate
from core import outcome_memory


def test_design_studio_tool_validates():
    rec = _validate(TOOL, "design_studio.py")
    assert rec.valid, rec.error
    assert rec.name == "design_studio"


def test_create_graphic_presets(tmp_path: Path, monkeypatch):
    import actions.design_studio as ds
    monkeypatch.setattr(ds, "_out_dir", lambda _d="": tmp_path)
    for preset, expected_size in (
        ("poster", (1080, 1350)),
        ("thumbnail", (1280, 720)),
        ("logo", (1024, 1024)),
        ("banner", (1500, 500)),
    ):
        out = create_graphic(
            title="ULTRON Launch",
            subtitle="Fast Smart Assistant",
            preset=preset,
            theme="cyber",
            badge="NEW",
            output_dir=str(tmp_path),
            open_after=False,
        )
        assert out.exists()
        with Image.open(out) as im:
            assert im.size == expected_size


def test_create_diagram_svg(tmp_path: Path):
    # Redirect _out_dir via monkeypatch in test? Wait: pass directly and verify file contents.
    import actions.design_studio as ds
    orig = ds._out_dir
    ds._out_dir = lambda _d="": tmp_path
    try:
        out = create_diagram_svg("Auth Flow", ["Login", "Verify", "Token", "Ready"], open_after=False)
        assert out.exists()
        txt = out.read_text(encoding="utf-8")
        assert "<svg" in txt and "Auth Flow" in txt and "Verify" in txt
    finally:
        ds._out_dir = orig


def test_shape_strokes_cover_core_shapes():
    for name in ("circle", "square", "triangle", "star", "heart", "spiral", "house", "flower"):
        strokes = shape_strokes(name, 500.0, 500.0, 120.0)
        assert len(strokes) >= 1
        assert all(len(s) >= 2 for s in strokes)


def test_unknown_action_returns_helpful_error():
    assert "Unknown action" in design_studio({"action": "bogus"})


def test_outcome_memory_records_and_ranks(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(outcome_memory, "_STORE", tmp_path / "outcomes.json")
    outcome_memory.record_outcome("youtube", "volume", "uia_slider", True)
    outcome_memory.record_outcome("youtube", "volume", "uia_slider", True)
    outcome_memory.record_outcome("youtube", "volume", "blind_click", False)
    outcome_memory.record_outcome("youtube", "volume", "blind_click", False)

    hint = outcome_memory.suggest_method("youtube", "volume")
    assert hint["preferred"] == "uia_slider"
    assert "blind_click" in hint["avoid"]
