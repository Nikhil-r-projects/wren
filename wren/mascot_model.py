"""Mascot geometry + animation, free of any GUI toolkit so it's testable and reusable
(Tk mascot, SVG logo, website)."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from wren.config import clamp_size

DATA = Path(__file__).parent / "data" / "mascots.json"
CHARACTERS = ("wren", "owl", "cat")


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def character(name: str) -> dict:
    d = _data()
    return d[name if name in CHARACTERS else "wren"]


def shade(hex_color: str, factor: float = 0.72) -> str:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(v * factor))) for v in (r, g, b)))


def colors(accent: str) -> dict:
    p = _data()["palette"]
    return {"body": accent, "shade": shade(accent), "light": p["light"], "ink": p["ink"]}


def pose(t: float, working: bool = False, size: int = 96) -> dict:
    """Animation state at time t (seconds). Units are pixels for the given size."""
    s = clamp_size(size) / 100
    blink_phase = t % 4.2
    blink = 0.12 if blink_phase < 0.14 else 1.0          # quick blink every ~4 s
    bob = math.sin(t * (5.0 if working else 2.0)) * (3 if working else 2) * s
    tilt = math.sin(t * 0.7) * 2.5 if not working else 0.0   # idle head tilt (degrees)
    dots = int(t * 3) % 4 if working else 0                # "thinking…" dots
    return {"dy": bob, "eye_scale": blink, "tilt": tilt, "dots": dots}


def render_shapes(name: str, accent: str, size: int, p: dict) -> list[dict]:
    """Shapes scaled to pixels with the pose applied. Each item is draw-ready."""
    s = clamp_size(size) / 100
    col = colors(accent)
    out = []
    for sh in character(name)["shapes"]:
        dy = p["dy"]
        fill = col[sh["fill"]]
        if sh["type"] in ("circle", "ellipse"):
            rx = sh.get("rx", sh.get("r"))
            ry = sh.get("ry", sh.get("r"))
            cy = sh["cy"]
            if sh.get("role") == "eye":
                ry = max(0.6, ry * p["eye_scale"])
            out.append({"kind": "oval", "fill": fill,
                        "bbox": [(sh["cx"] - rx) * s, (cy - ry) * s + dy, (sh["cx"] + rx) * s, (cy + ry) * s + dy]})
        elif sh["type"] == "polygon":
            pts = sh["points"]
            out.append({"kind": "polygon", "fill": fill,
                        "points": [v * s + (dy if i % 2 else 0) for i, v in enumerate(pts)]})
        elif sh["type"] == "line":
            pts = sh["points"]
            out.append({"kind": "line", "fill": fill, "width": max(1, sh.get("width", 2) * s),
                        "points": [v * s + (dy if i % 2 else 0) for i, v in enumerate(pts)]})
    return out


def svg(name: str = "wren", accent: str = "#F2A541", size: int = 100) -> str:
    """Static SVG (used for the logo and the website)."""
    col = colors(accent)
    parts = []
    for sh in character(name)["shapes"]:
        f = col[sh["fill"]]
        if sh["type"] == "circle":
            parts.append(f'<circle cx="{sh["cx"]}" cy="{sh["cy"]}" r="{sh["r"]}" fill="{f}"/>')
        elif sh["type"] == "ellipse":
            parts.append(f'<ellipse cx="{sh["cx"]}" cy="{sh["cy"]}" rx="{sh["rx"]}" ry="{sh["ry"]}" fill="{f}"/>')
        elif sh["type"] == "polygon":
            pts = " ".join(f"{sh['points'][i]},{sh['points'][i + 1]}" for i in range(0, len(sh["points"]), 2))
            parts.append(f'<polygon points="{pts}" fill="{f}"/>')
        elif sh["type"] == "line":
            pts = " ".join(f"{sh['points'][i]},{sh['points'][i + 1]}" for i in range(0, len(sh["points"]), 2))
            parts.append(f'<polyline points="{pts}" fill="none" stroke="{f}" stroke-width="{sh.get("width", 2)}" stroke-linecap="round"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 100 100" '
            f'role="img" aria-label="{character(name)["name"]}">' + "".join(parts) + "</svg>")


def corner_position(corner: str, screen_w: int, screen_h: int, size: int, margin: int = 24) -> tuple[int, int]:
    x = margin if "left" in corner else screen_w - size - margin
    y = margin if "top" in corner else screen_h - size - margin - 48  # keep clear of the taskbar
    return x, y
