"""Design & Art Studio for ULTRON: graphics, posters, logos, SVG diagrams,
AI art generation, live canvas drawing, and visual design critique.
"""
from __future__ import annotations

import base64
import io
import math
import os
import re
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

_DESIGNS_DIR = Path(__file__).resolve().parent.parent / "data" / "designs"

_PRESETS: dict[str, tuple[int, int]] = {
    "poster": (1080, 1350),
    "thumbnail": (1280, 720),
    "logo": (1024, 1024),
    "banner": (1500, 500),
    "card": (1080, 1080),
    "slide": (1920, 1080),
}

_THEMES: dict[str, dict[str, tuple[int, int, int]]] = {
    "dark": {"bg1": (15, 23, 42), "bg2": (30, 41, 59), "accent": (56, 189, 248), "text": (248, 250, 252), "muted": (148, 163, 184)},
    "cyber": {"bg1": (8, 10, 22), "bg2": (34, 12, 62), "accent": (0, 245, 212), "text": (240, 255, 255), "muted": (167, 139, 250)},
    "light": {"bg1": (248, 250, 252), "bg2": (226, 232, 240), "accent": (37, 99, 235), "text": (15, 23, 42), "muted": (71, 85, 105)},
    "minimal": {"bg1": (252, 252, 252), "bg2": (242, 242, 240), "accent": (17, 17, 17), "text": (17, 17, 17), "muted": (107, 114, 128)},
    "sunset": {"bg1": (45, 18, 48), "bg2": (180, 58, 72), "accent": (253, 186, 116), "text": (255, 247, 237), "muted": (254, 215, 170)},
    "ocean": {"bg1": (12, 42, 64), "bg2": (16, 104, 128), "accent": (94, 234, 212), "text": (240, 253, 250), "muted": (153, 246, 228)},
}


def _safe_name(name: str, default: str = "design") -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "").strip()).strip("_")
    return (clean or default)[:48]


def _out_dir(dest: str = "") -> Path:
    if dest and dest.lower() in ("desktop", "ডেস্কটপ"):
        d = Path.home() / "Desktop"
        if not d.exists():
            d = Path.home() / "OneDrive" / "Desktop"
    else:
        d = _DESIGNS_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["segoeuib.ttf", "arialbd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else ["segoeui.ttf", "arial.ttf", "calibri.ttf", "DejaVuSans.ttf"]
    )
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for name in candidates:
        for base in (win_fonts, Path("/usr/share/fonts/truetype/dejavu")):
            fp = base / name
            if fp.exists():
                try:
                    return ImageFont.truetype(str(fp), size=size)
                except Exception:
                    pass
    return ImageFont.load_default()


def _gradient_bg(w: int, h: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (w, h), c1)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    return img


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        trial = f"{cur} {word}"
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


def _open_file(path: Path) -> None:
    try:
        if os.name == "nt":
            os.startfile(str(path))  # noqa: S606
    except Exception:
        pass


def create_graphic(
    title: str,
    subtitle: str = "",
    preset: str = "poster",
    theme: str = "dark",
    badge: str = "",
    output_dir: str = "",
    open_after: bool = True,
) -> Path:
    """Render a crisp, high-res graphic (poster, thumbnail, logo, banner, card, slide)."""
    preset_key = preset.lower().strip()
    w, h = _PRESETS.get(preset_key, _PRESETS["poster"])
    pal = _THEMES.get(theme.lower().strip(), _THEMES["dark"])

    img = _gradient_bg(w, h, pal["bg1"], pal["bg2"])
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle geometric accent shapes for modern editorial look.
    acc = pal["accent"]
    draw.ellipse((-int(w * 0.18), -int(h * 0.18), int(w * 0.55), int(h * 0.55)),
                 fill=(acc[0], acc[1], acc[2], 32))
    draw.ellipse((int(w * 0.65), int(h * 0.58), int(w * 1.25), int(h * 1.25)),
                 fill=(acc[0], acc[1], acc[2], 24))

    pad = int(min(w, h) * 0.08)
    if preset_key == "logo":
        cx, cy = w // 2, h // 2
        rad = int(min(w, h) * 0.28)
        draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad),
                     outline=(acc[0], acc[1], acc[2], 255), width=max(8, w // 48))
        draw.ellipse((cx - int(rad * 0.72), cy - int(rad * 0.72), cx + int(rad * 0.72), cy + int(rad * 0.72)),
                     fill=(acc[0], acc[1], acc[2], 45))
        monogram = "".join(p[0].upper() for p in (title or "U").split()[:2]) or "U"
        mf = _load_font(int(rad * 0.9), bold=True)
        mb = draw.textbbox((0, 0), monogram, font=mf)
        draw.text((cx - (mb[2] - mb[0]) / 2, cy - (mb[3] - mb[1]) / 2 - mb[1]),
                  monogram, font=mf, fill=pal["text"])
        if subtitle:
            sf = _load_font(max(24, w // 22), bold=False)
            sb = draw.textbbox((0, 0), subtitle, font=sf)
            draw.text((cx - (sb[2] - sb[0]) / 2, cy + rad + 28),
                      subtitle, font=sf, fill=pal["muted"])
    else:
        # Accent bar
        draw.rectangle((pad, pad, pad + max(64, int(w * 0.12)), pad + max(6, h // 110)),
                       fill=(acc[0], acc[1], acc[2], 255))
        cur_y = pad + max(28, h // 24)
        if badge:
            bf = _load_font(max(18, min(w, h) // 34), bold=True)
            bb = draw.textbbox((0, 0), badge.upper(), font=bf)
            bw, bh = bb[2] - bb[0] + 32, bb[3] - bb[1] + 18
            draw.rounded_rectangle((pad, cur_y, pad + bw, cur_y + bh), radius=bh // 2,
                                   fill=(acc[0], acc[1], acc[2], 55),
                                   outline=(acc[0], acc[1], acc[2], 220), width=2)
            draw.text((pad + 16, cur_y + 8 - bb[1]), badge.upper(), font=bf, fill=acc)
            cur_y += bh + max(22, h // 28)

        title_size = max(36, int(min(w, h) * (0.11 if preset_key in ("banner", "thumbnail") else 0.085)))
        tf = _load_font(title_size, bold=True)
        for line in _wrap_text(draw, title or "Untitled Design", tf, w - pad * 2)[:4]:
            draw.text((pad, cur_y), line, font=tf, fill=pal["text"])
            cur_y += int(title_size * 1.18)

        if subtitle:
            cur_y += max(12, h // 50)
            sf = _load_font(max(22, int(title_size * 0.42)), bold=False)
            for line in _wrap_text(draw, subtitle, sf, w - pad * 2)[:4]:
                draw.text((pad, cur_y), line, font=sf, fill=pal["muted"])
                cur_y += int(title_size * 0.56)

    out_path = _out_dir(output_dir) / f"{_safe_name(title, preset_key)}_{preset_key}.png"
    img.convert("RGB").save(out_path, format="PNG")
    if open_after:
        _open_file(out_path)
    return out_path


def create_diagram_svg(title: str, steps: list[str], theme: str = "dark",
                       output_dir: str = "", open_after: bool = True) -> Path:
    """Create a crisp horizontal SVG flowchart from a list of node labels."""
    import html
    clean_steps = [str(s).strip() for s in (steps or []) if str(s).strip()][:10]
    if not clean_steps:
        clean_steps = ["Start", "Process", "Verify", "Done"]
    pal = _THEMES.get(theme.lower().strip(), _THEMES["dark"])
    bg1 = "#{:02x}{:02x}{:02x}".format(*pal["bg1"])
    acc = "#{:02x}{:02x}{:02x}".format(*pal["accent"])
    txt = "#{:02x}{:02x}{:02x}".format(*pal["text"])
    mut = "#{:02x}{:02x}{:02x}".format(*pal["muted"])

    box_w, box_h, gap, pad = 200, 84, 56, 48
    total_w = pad * 2 + len(clean_steps) * box_w + (len(clean_steps) - 1) * gap
    total_h = 260
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{total_h}" viewBox="0 0 {total_w} {total_h}">',
        f'<rect width="100%" height="100%" rx="18" fill="{bg1}"/>',
        f'<text x="{pad}" y="54" fill="{txt}" font-family="Segoe UI, Arial, sans-serif" font-size="26" font-weight="700">{html.escape(title or "Diagram")}</text>',
        f'<defs><marker id="arr" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="{acc}"/></marker></defs>',
    ]
    y = 112
    for i, label in enumerate(clean_steps):
        x = pad + i * (box_w + gap)
        parts.append(f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="12" fill="{bg1}" stroke="{acc}" stroke-width="2.5"/>')
        parts.append(f'<text x="{x + box_w // 2}" y="{y + 28}" text-anchor="middle" fill="{mut}" font-family="Segoe UI, Arial, sans-serif" font-size="13">Step {i + 1}</text>')
        parts.append(f'<text x="{x + box_w // 2}" y="{y + 56}" text-anchor="middle" fill="{txt}" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="600">{html.escape(label[:22])}</text>')
        if i < len(clean_steps) - 1:
            parts.append(f'<line x1="{x + box_w + 4}" y1="{y + box_h // 2}" x2="{x + box_w + gap - 8}" y2="{y + box_h // 2}" stroke="{acc}" stroke-width="2.5" marker-end="url(#arr)"/>')
    parts.append("</svg>")
    out_path = _out_dir(output_dir) / f"{_safe_name(title, 'diagram')}.svg"
    out_path.write_text("\n".join(parts), encoding="utf-8")
    if open_after:
        _open_file(out_path)
    return out_path


def _generate_art(prompt: str, name: str = "art", output_dir: str = "", open_after: bool = True) -> str:
    """Generate AI art via Gemini image models, saving PNG to data/designs/."""
    from core import gemini
    from google.genai import types as gtypes

    if not prompt.strip():
        return "Error: 'prompt' is required for generate_art."
    key = gemini.api_key()
    if not key:
        return "Error: GEMINI_API_KEY is required for generate_art."

    c = gemini.client(timeout_ms=30_000, key=key)
    models = ("gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation")
    last_err = ""
    for model in models:
        try:
            resp = c.models.generate_content(
                model=model,
                contents=prompt,
                config=gtypes.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
            )
            candidates = getattr(resp, "candidates", None) or []
            for cand in candidates:
                parts = getattr(getattr(cand, "content", None), "parts", None) or []
                for part in parts:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        raw = inline.data
                        img_bytes = base64.b64decode(raw) if isinstance(raw, str) else raw
                        out_path = _out_dir(output_dir) / f"{_safe_name(name or prompt, 'art')}.png"
                        out_path.write_bytes(img_bytes)
                        if open_after:
                            _open_file(out_path)
                        return f"Generated artwork saved to {out_path}"
        except Exception as exc:
            last_err = str(exc)
    return f"Error: AI art generation unavailable ({last_err[:120] or 'no image returned'}). Use create_graphic for crisp posters/logos/diagrams."


def shape_strokes(shape: str, cx: float, cy: float, size: float) -> list[list[tuple[float, float]]]:
    """Generate normalized stroke polylines for drawing crisp shapes on any canvas."""
    s = shape.lower().strip()
    if s in ("circle", "oval"):
        return [[(cx + size * math.cos(2 * math.pi * i / 36), cy + size * math.sin(2 * math.pi * i / 36)) for i in range(37)]]
    if s in ("square", "rect", "rectangle", "box"):
        return [[(cx - size, cy - size), (cx + size, cy - size), (cx + size, cy + size), (cx - size, cy + size), (cx - size, cy - size)]]
    if s == "triangle":
        return [[(cx, cy - size), (cx + size, cy + size * 0.8), (cx - size, cy + size * 0.8), (cx, cy - size)]]
    if s == "star":
        pts = []
        for i in range(11):
            r = size if i % 2 == 0 else size * 0.42
            ang = -math.pi / 2 + i * math.pi / 5
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        return [pts]
    if s == "heart":
        pts = []
        for i in range(49):
            t = 2 * math.pi * i / 48
            hx = 16 * (math.sin(t) ** 3)
            hy = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((cx + hx * size / 17.0, cy + hy * size / 17.0))
        return [pts]
    if s == "spiral":
        pts = []
        for i in range(60):
            t = i * 0.35
            r = size * (i / 59.0)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        return [pts]
    if s == "house":
        return [
            [(cx - size, cy), (cx + size, cy), (cx + size, cy + size), (cx - size, cy + size), (cx - size, cy)],
            [(cx - size * 1.12, cy), (cx, cy - size * 0.9), (cx + size * 1.12, cy)],
            [(cx - size * 0.25, cy + size), (cx - size * 0.25, cy + size * 0.35), (cx + size * 0.25, cy + size * 0.35), (cx + size * 0.25, cy + size)],
        ]
    if s == "flower":
        strokes = [[(cx + size * 0.28 * math.cos(2 * math.pi * i / 20), cy + size * 0.28 * math.sin(2 * math.pi * i / 20)) for i in range(21)]]
        for k in range(6):
            ang = k * math.pi / 3
            pcx = cx + size * 0.62 * math.cos(ang)
            pcy = cy + size * 0.62 * math.sin(ang)
            strokes.append([(pcx + size * 0.34 * math.cos(2 * math.pi * i / 18), pcy + size * 0.34 * math.sin(2 * math.pi * i / 18)) for i in range(19)])
        return strokes
    # Default: horizontal line
    return [[(cx - size, cy), (cx + size, cy)]]


def _draw_on_canvas(shape: str = "star", strokes: list | None = None) -> str:
    """Draw smooth shapes or custom polylines onto the active canvas window."""
    import pyautogui
    from core.universal_operator import get_active_window

    active = get_active_window()
    l, t, r, b = active.rect
    if r - l < 200 or b - t < 200:
        w, h = pyautogui.size()
        l, t, r, b = int(w * 0.15), int(h * 0.22), int(w * 0.85), int(h * 0.88)
    else:
        # Stay safely inside app toolbars and borders.
        l, t, r, b = l + int((r - l) * 0.18), t + int((b - t) * 0.24), r - int((r - l) * 0.10), b - int((b - t) * 0.10)

    cw, ch = r - l, b - t
    cx, cy = l + cw / 2.0, t + ch / 2.0
    size = min(cw, ch) * 0.32

    if strokes and isinstance(strokes, list):
        paths = []
        for path in strokes:
            if isinstance(path, list) and len(path) >= 2:
                paths.append([(l + float(pt[0]) * cw / 1000.0, t + float(pt[1]) * ch / 1000.0) for pt in path])
    else:
        paths = shape_strokes(shape, cx, cy, size)

    if not paths:
        return "Error: No valid drawing strokes provided."

    for path in paths:
        pyautogui.moveTo(path[0][0], path[0][1])
        pyautogui.mouseDown(button="left")
        try:
            for px, py in path[1:]:
                pyautogui.moveTo(px, py, duration=0.015)
        finally:
            pyautogui.mouseUp(button="left")
        time.sleep(0.04)

    return f"Drew '{shape or 'custom sketch'}' ({len(paths)} stroke(s)) on '{active.title}'."


def _critique_design() -> str:
    """Critique the active design/art/UI window concisely via fast JPEG Gemini Vision."""
    import pyautogui
    from core import gemini
    from google.genai import types as gtypes

    img = pyautogui.screenshot()
    w, h = img.size
    if w > 1280:
        img = img.resize((1280, max(1, int(round(h * 1280 / w)))))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=80)
    prompt = (
        "Critique the design/art/UI on screen in at most 4 short bullet points: "
        "layout/alignment, color/contrast, typography/hierarchy, and the top concrete fix. Be crisp and practical."
    )
    resp = gemini.call(
        [gtypes.Part.from_bytes(data=buf.getvalue(), mime_type="image/jpeg"), prompt],
        tier=gemini.FAST, timeout_ms=12_000,
    )
    return (resp.text or "").strip() if resp else "Could not critique the active design."


def design_studio(parameters: dict, player=None) -> str:
    """Dispatch design & art operations."""
    action = str((parameters or {}).get("action", "")).lower().strip()
    if action == "create_graphic":
        path = create_graphic(
            title=str(parameters.get("title") or "ULTRON Design"),
            subtitle=str(parameters.get("subtitle") or ""),
            preset=str(parameters.get("preset") or "poster"),
            theme=str(parameters.get("theme") or "dark"),
            badge=str(parameters.get("badge") or ""),
            output_dir=str(parameters.get("output_dir") or ""),
            open_after=bool(parameters.get("open_after", True)),
        )
        return f"Created graphic: {path}"
    if action == "create_diagram":
        path = create_diagram_svg(
            title=str(parameters.get("title") or "Workflow"),
            steps=parameters.get("steps") or [],
            theme=str(parameters.get("theme") or "dark"),
            output_dir=str(parameters.get("output_dir") or ""),
            open_after=bool(parameters.get("open_after", True)),
        )
        return f"Created SVG diagram: {path}"
    if action == "generate_art":
        return _generate_art(
            prompt=str(parameters.get("prompt") or parameters.get("title") or ""),
            name=str(parameters.get("title") or "art"),
            output_dir=str(parameters.get("output_dir") or ""),
            open_after=bool(parameters.get("open_after", True)),
        )
    if action == "draw_on_canvas":
        return _draw_on_canvas(
            shape=str(parameters.get("shape") or "star"),
            strokes=parameters.get("strokes"),
        )
    if action == "critique":
        return _critique_design()
    return "Unknown action. Valid: create_graphic, create_diagram, generate_art, draw_on_canvas, critique."


TOOL = {
    "name": "design_studio",
    "description": (
        "Design, graphic, diagram, art, and canvas drawing studio. Actions: "
        "create_graphic (crisp PNG posters, YouTube thumbnails, logos, banners, social cards, slides with exact text), "
        "create_diagram (clean SVG flowcharts/diagrams), "
        "generate_art (AI illustration/artwork via Gemini image generation), "
        "draw_on_canvas (draw shapes like circle/square/triangle/star/heart/spiral/house/flower or custom strokes in Paint/Canva/Figma/Excalidraw), "
        "critique (fast visual review of active design/UI/artwork)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["create_graphic", "create_diagram", "generate_art", "draw_on_canvas", "critique"],
                "description": "What design/art task to perform.",
            },
            "title": {"type": "STRING", "description": "Headline, logo name, diagram title, or artwork filename."},
            "subtitle": {"type": "STRING", "description": "Optional subtitle/tagline for create_graphic."},
            "badge": {"type": "STRING", "description": "Optional small badge label (e.g. 'NEW', 'LIVE')."},
            "preset": {"type": "STRING", "description": "poster | thumbnail | logo | banner | card | slide"},
            "theme": {"type": "STRING", "description": "dark | cyber | light | minimal | sunset | ocean"},
            "prompt": {"type": "STRING", "description": "Detailed art/image prompt for generate_art."},
            "steps": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Ordered step labels for create_diagram."},
            "shape": {"type": "STRING", "description": "Shape to draw for draw_on_canvas: circle | square | triangle | star | heart | spiral | house | flower"},
            "output_dir": {"type": "STRING", "description": "Optional: 'Desktop' to save on Desktop; defaults to data/designs/."},
        },
        "required": ["action"],
    },
    "handler": design_studio,
}
