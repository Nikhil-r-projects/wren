"""Mascot geometry + animation, independent of any GUI toolkit (tested; reused by the Tk mascot,
the SVG logo, the website and the README).

Shapes live in data/mascots.json in a 100x100 box. Types:
  blob   – smooth closed curve through control points (identical to Tk `smooth=True` polygons)
  poly   – sharp polygon            stroke – smooth open line (Tk smooth line)
  circle – cx, cy, r (or rx/ry)
Each shape belongs to a `part` (body, tail, head, wing, legs) that animations rotate around the
part's pivot. Shapes with role `eye`/`shine` blink and follow the cursor.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from wren.config import clamp_size

DATA = Path(__file__).parent / "data" / "mascots.json"
CHARACTERS = ("wren", "owl", "cat")
STATES = ("idle", "working", "happy", "alert", "sleep")
GROUND = 96.0


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def character(name: str) -> dict:
    return _data()[name if name in CHARACTERS else "wren"]


def shade(hex_color: str, factor: float = 0.72) -> str:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(v * factor))) for v in (r, g, b)))


def colors(accent: str) -> dict:
    p = _data()["palette"]
    return {"body": accent, "shade": shade(accent), "deep": shade(accent, 0.5), "light": p["light"], "ink": p["ink"]}


# ---------------------------------------------------------------- animation
def _pulse(t: float, period: float, length: float, offset: float = 0.0) -> float:
    """0→1→0 bump of `length` seconds once every `period` seconds."""
    x = (t + offset) % period
    return math.sin(math.pi * x / length) if x < length else 0.0


def pose(t: float, state: str = "idle", look: tuple[float, float] = (0.0, 0.0), size: int = 96) -> dict:
    """Animation state at time t. Angles in degrees, offsets in 100-box units.
    look: where the cursor is relative to the mascot, each axis in [-1, 1]."""
    working = state == "working"  # backwards compatible: pose(t, True)
    if state is True:
        state, working = "working", True
    lx, ly = (max(-1.0, min(1.0, v)) for v in look)
    p = {"state": state, "dy": 0.0, "sx": 1.0, "sy": 1.0, "rot": 0.0,
         "parts": {"tail": 0.0, "head": 0.0, "wing": 0.0},
         "eye_scale": 1.0, "look": (lx * 2.2, ly * 1.6),
         "dots": 0, "zzz": None, "sparkles": [], "bang": False}

    # breathing + blink are always on (a still mascot looks dead)
    breathe = math.sin(t * 2.1)
    p["sy"] = 1 + 0.018 * breathe
    p["sx"] = 1 - 0.010 * breathe
    blink = max(_pulse(t, 4.3, 0.16), _pulse(t, 11.0, 0.14, offset=6.7))  # occasional double-blink
    p["eye_scale"] = 1 - 0.9 * blink

    if state == "idle":
        p["parts"]["tail"] = 16 * _pulse(t, 3.1, 0.35)               # tail flick (cocks up)
        p["parts"]["head"] = 4 * math.sin(t * 0.8) + 7 * _pulse(t, 7.0, 1.2, offset=3)  # curious tilt
        p["dy"] = -6 * _pulse(t, 9.5, 0.45, offset=5)                 # occasional little hop
    elif working:
        p["parts"]["head"] = 6 * math.sin(t * 9)                       # nodding over the work
        p["parts"]["tail"] = 8 * abs(math.sin(t * 4.5))
        p["dy"] = -1.5 * abs(math.sin(t * 9))
        p["dots"] = int(t * 3) % 4
        p["look"] = (1.6, 1.2)                                         # eyes down at the work
    elif state == "happy":
        hop = abs(math.sin(t * 6.0))
        p["dy"] = -14 * hop
        p["sy"], p["sx"] = (1 - 0.10 * (1 - hop), 1 + 0.08 * (1 - hop))  # squash on landing
        p["parts"]["wing"] = -30 * abs(math.sin(t * 18))               # flutter
        p["parts"]["tail"] = 18
        p["eye_scale"] = 0.35                                          # happy squint ^ ^
        p["sparkles"] = [((20 + 37 * i + t * 40) % 100, 8 + 10 * ((i * 7) % 3), 0.5 + 0.5 * math.sin(t * 8 + i))
                         for i in range(4)]
    elif state == "alert":
        p["rot"] = 4 * math.sin(t * 22)                                # jitter
        p["parts"]["tail"] = 24
        p["eye_scale"] = 1.25
        p["bang"] = True
    elif state == "sleep":
        p["eye_scale"] = 0.06
        p["sy"] = 1 + 0.035 * math.sin(t * 1.2)
        p["parts"]["head"] = -10
        p["parts"]["tail"] = -10
        p["look"] = (0, 0)
        p["zzz"] = (t * 0.6) % 1.0
    return p


# ---------------------------------------------------------------- geometry
def _rot(x, y, cx, cy, deg):
    if not deg:
        return x, y
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c


def _transform_points(pts, sh, ch, p):
    """Apply eye blink/look → part rotation → body squash → global rotation + hop."""
    part = sh.get("part", "body")
    pivots = ch.get("pivots", {})
    role = sh.get("role")
    out = []
    for i in range(0, len(pts), 2):
        x, y = pts[i], pts[i + 1]
        if role in ("eye", "shine"):
            ex, ey = sh.get("eye_center", (sh.get("cx", x), sh.get("cy", y)))
            y = ey + (y - ey) * p["eye_scale"]
            x, y = x + p["look"][0], y + p["look"][1]
        if part in p["parts"] and part in pivots:
            px, py = pivots[part]
            if sh.get("mirror"):  # right-hand twin of a left part: mirrored pivot, opposite turn
                x, y = _rot(x, y, 100 - px, py, -p["parts"][part])
            else:
                x, y = _rot(x, y, px, py, p["parts"][part])
        # breathe/squash around the feet
        x = 50 + (x - 50) * p["sx"]
        y = GROUND + (y - GROUND) * p["sy"]
        x, y = _rot(x, y, 50, GROUND, p["rot"])
        out += [x, y + p["dy"]]
    return out


def _ellipse_pts(cx, cy, rx, ry, n=20):
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        pts += [cx + rx * math.cos(a), cy + ry * math.sin(a)]
    return pts


def scene(name: str, accent: str, p: dict) -> list[dict]:
    """Draw list in the 100-box with the pose applied. kinds: blob | poly | stroke."""
    ch = character(name)
    col = colors(accent)
    items = []
    for sh in ch["shapes"]:
        fill = col[sh["fill"]]
        t = sh["type"]
        if t == "circle":
            rx, ry = sh.get("rx", sh.get("r")), sh.get("ry", sh.get("r"))
            pts = _ellipse_pts(sh["cx"], sh["cy"], rx, ry)
            sh2 = dict(sh, eye_center=(sh["cx"], sh["cy"]))
            if sh.get("role") == "shine":
                sh2["eye_center"] = tuple(sh.get("eye", (sh["cx"], sh["cy"])))
            items.append({"kind": "poly", "fill": fill, "points": _transform_points(pts, sh2, ch, p), "smooth": True})
        else:
            pts = _transform_points(sh["points"], sh, ch, p)
            if t == "stroke":
                items.append({"kind": "stroke", "fill": fill, "points": pts, "width": sh.get("width", 2)})
            else:
                items.append({"kind": "poly", "fill": fill, "points": pts, "smooth": t == "blob"})
    # extras
    if p.get("dots"):
        for i in range(p["dots"]):
            items.append({"kind": "dot", "fill": col["body"], "cx": 80 + i * 6, "cy": 10, "r": 2.2})
    for (sx, sy, a) in p.get("sparkles", []):
        items.append({"kind": "spark", "fill": col["body"], "cx": sx, "cy": sy, "r": 2 + 2 * a})
    if p.get("zzz") is not None:
        z = p["zzz"]
        items.append({"kind": "text", "fill": col["body"], "x": 76 + 10 * z, "y": 22 - 16 * z, "text": "z", "size": 9 + 7 * z, "alpha": 1 - z})
    if p.get("bang"):
        items.append({"kind": "text", "fill": col["body"], "x": 86, "y": 18, "text": "!", "size": 20, "alpha": 1})
    return items


def render_shapes(name: str, accent: str, size: int, p: dict) -> list[dict]:
    """Pixel-space draw list for a given size (used by the Tk mascot)."""
    s = clamp_size(size) / 100
    out = []
    for it in scene(name, accent, p):
        it = dict(it)
        if "points" in it:
            it["points"] = [v * s for v in it["points"]]
        for k in ("cx", "cy", "r", "x", "y", "size"):
            if k in it:
                it[k] = it[k] * s
        if "width" in it:
            it["width"] = max(1.0, it["width"] * s)
        out.append(it)
    return out


# ---------------------------------------------------------------- SVG (matches Tk smoothing exactly)
def _f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def smooth_closed_path(pts) -> str:
    """Tk smooth polygon == quadratic B-spline: curve through midpoints, vertices as control points."""
    P = [(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)]
    n = len(P)
    mid = lambda a, b: ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)  # noqa: E731
    m0 = mid(P[0], P[1])
    d = f"M{_f(m0[0])},{_f(m0[1])}"
    for i in range(1, n + 1):
        c, nxt = P[i % n], mid(P[i % n], P[(i + 1) % n])
        d += f"Q{_f(c[0])},{_f(c[1])} {_f(nxt[0])},{_f(nxt[1])}"
    return d + "Z"


def smooth_open_path(pts) -> str:
    P = [(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)]
    if len(P) < 3:
        return "M" + " L".join(f"{_f(x)},{_f(y)}" for x, y in P)
    d = f"M{_f(P[0][0])},{_f(P[0][1])}"
    for i in range(1, len(P) - 1):
        end = P[i + 1] if i == len(P) - 2 else ((P[i][0] + P[i + 1][0]) / 2, (P[i][1] + P[i + 1][1]) / 2)
        d += f"Q{_f(P[i][0])},{_f(P[i][1])} {_f(end[0])},{_f(end[1])}"
    return d


def svg_items(items: list[dict]) -> str:
    out = []
    for it in items:
        k = it["kind"]
        if k == "poly":
            if it["smooth"]:
                out.append(f'<path d="{smooth_closed_path(it["points"])}" fill="{it["fill"]}"/>')
            else:
                pts = " ".join(f"{_f(it['points'][i])},{_f(it['points'][i + 1])}" for i in range(0, len(it["points"]), 2))
                out.append(f'<polygon points="{pts}" fill="{it["fill"]}"/>')
        elif k == "stroke":
            out.append(f'<path d="{smooth_open_path(it["points"])}" fill="none" stroke="{it["fill"]}" '
                       f'stroke-width="{_f(it["width"])}" stroke-linecap="round" stroke-linejoin="round"/>')
        elif k in ("dot", "spark"):
            if k == "spark":
                cx, cy, r = it["cx"], it["cy"], it["r"]
                out.append(f'<path d="M{_f(cx)},{_f(cy - r)}L{_f(cx + r * .3)},{_f(cy - r * .3)}L{_f(cx + r)},{_f(cy)}L{_f(cx + r * .3)},{_f(cy + r * .3)}'
                           f'L{_f(cx)},{_f(cy + r)}L{_f(cx - r * .3)},{_f(cy + r * .3)}L{_f(cx - r)},{_f(cy)}L{_f(cx - r * .3)},{_f(cy - r * .3)}Z" fill="{it["fill"]}"/>')
            else:
                out.append(f'<circle cx="{_f(it["cx"])}" cy="{_f(it["cy"])}" r="{_f(it["r"])}" fill="{it["fill"]}"/>')
        elif k == "text":
            out.append(f'<text x="{_f(it["x"])}" y="{_f(it["y"])}" font-size="{_f(it["size"])}" font-weight="800" '
                       f'font-family="Inter,system-ui,sans-serif" fill="{it["fill"]}" opacity="{_f(it["alpha"])}">{it["text"]}</text>')
    return "".join(out)


def svg(name: str = "wren", accent: str = "#F2A541", size: int = 100, state: str = "idle", t: float = 1.0) -> str:
    """Static SVG of one frame (logo, favicon, website)."""
    p = pose(t, state)
    if state == "idle":  # static logo: no blink, neutral tail
        p.update(eye_scale=1.0, dy=0.0, sx=1.0, sy=1.0)
        p["parts"] = {"tail": 0.0, "head": 0.0, "wing": 0.0}
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 100 100" '
            f'role="img" aria-label="{character(name)["name"]}">' + svg_items(scene(name, accent, p)) + "</svg>")


def corner_position(corner: str, screen_w: int, screen_h: int, size: int, margin: int = 24) -> tuple[int, int]:
    x = margin if "left" in corner else screen_w - size - margin
    y = margin if "top" in corner else screen_h - size - margin - 48  # keep clear of the taskbar
    return x, y


# ---------------------------------------------------------------- animated logo + app badge
def animated_svg(name: str = "wren", accent: str = "#F2A541", size: int = 128, badge: bool = False) -> str:
    """Self-animating SVG (SMIL): breathing, blinking and a tail flick. Works in <img>, GitHub READMEs
    and VS Code webviews with no JavaScript."""
    ch = character(name)
    col = colors(accent)
    still = {"state": "idle", "dy": 0.0, "sx": 1.0, "sy": 1.0, "rot": 0.0, "parts": {}, "eye_scale": 1.0,
             "look": (0, 0), "dots": 0, "zzz": None, "sparkles": [], "bang": False}
    groups: dict[str, list[str]] = {}
    order: list[str] = []
    for sh in ch["shapes"]:
        key = "eyes" if sh.get("role") in ("eye", "shine") else sh.get("part", "body")
        one = dict(ch, shapes=[sh])
        items = []
        # draw a single shape with no pose (reuse scene() via a temporary character)
        for it in _scene_for(one, accent, still):
            items.append(it)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(svg_items(items))
    piv = ch.get("pivots", {})
    eye = next((s for s in ch["shapes"] if s.get("role") == "eye"), None)
    ey = eye["cy"] if eye else 40

    def rotate(key, values, times, dur):
        cx, cy = piv.get(key, [50, 50])
        vals = ";".join(f"{v} {cx} {cy}" for v in values)
        return (f'<animateTransform attributeName="transform" type="rotate" values="{vals}" keyTimes="{times}" '
                f'dur="{dur}" repeatCount="indefinite"/>')

    def scale_about(cx, cy, values, times, dur, content):
        return (f'<g transform="translate({cx} {cy})"><g><animateTransform attributeName="transform" type="scale" '
                f'values="{values}" keyTimes="{times}" dur="{dur}" repeatCount="indefinite"/>'
                f'<g transform="translate({-cx} {-cy})">{content}</g></g></g>')

    head_rot = rotate("head", [0, 6, 6, 0, 0], "0;0.12;0.5;0.62;1", "7s")
    inner = ""
    for key in order:
        g = "".join(groups[key])
        if key == "eyes":
            g = scale_about(50, ey, "1 1;1 1;1 .08;1 1;1 1", "0;0.93;0.96;0.99;1", "4.3s", g)
            if "head" in groups:
                g = f"<g>{head_rot}{g}</g>"
        elif key == "tail":
            g = f'<g>{rotate("tail", [0, 0, 18, 0, 0], "0;0.8;0.86;0.94;1", "3.1s")}{g}</g>'
        elif key == "head":
            g = f"<g>{head_rot}{g}</g>"
        inner += g
    body = scale_about(50, 96, "1 1;.99 1.02;1 1", "0;0.5;1", "3s", inner)
    bg = ('<rect x="-6" y="-6" width="112" height="112" rx="26" fill="#151515"/>' if badge else "")
    vb = "-6 -6 112 112" if badge else "0 0 100 100"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="{vb}" role="img" '
            f'aria-label="{ch["name"]}">{bg}{body}</svg>')


def _scene_for(ch: dict, accent: str, p: dict) -> list[dict]:
    col = colors(accent)
    out = []
    for sh in ch["shapes"]:
        fill = col[sh["fill"]]
        if sh["type"] == "circle":
            rx, ry = sh.get("rx", sh.get("r")), sh.get("ry", sh.get("r"))
            out.append({"kind": "poly", "fill": fill, "points": _ellipse_pts(sh["cx"], sh["cy"], rx, ry), "smooth": True})
        elif sh["type"] == "stroke":
            out.append({"kind": "stroke", "fill": fill, "points": list(sh["points"]), "width": sh.get("width", 2)})
        else:
            out.append({"kind": "poly", "fill": fill, "points": list(sh["points"]), "smooth": sh["type"] == "blob"})
    return out


def badge_svg(name: str = "wren", accent: str = "#F2A541", size: int = 128) -> str:
    """App icon: the character on a dark rounded square (favicon, VS Code icon, social image)."""
    return svg(name, accent, size).replace('viewBox="0 0 100 100"', 'viewBox="-6 -6 112 112"').replace(
        'aria-label', 'data-badge="1" aria-label', 1).replace('">', '"><rect x="-6" y="-6" width="112" height="112" rx="26" fill="#151515"/>', 1)


class Mood:
    """Decides what the mascot feels from real signals (testable, GUI-free).
    working: a request or research job is running        happy: a job just finished / milestone passed
    alert:   last hour of the hackathon (a short nudge each minute)
    sleep:   no mouse movement for `sleep_after` seconds   idle: everything else
    Eyes follow the mouse pointer."""

    def __init__(self, sleep_after: float = 300.0):
        self.sleep_after = sleep_after
        self.last_pointer = None
        self.last_move = 0.0
        self.happy_until = 0.0
        self.alert_until = 0.0
        self.last_alert = -1e9
        self.milestone = None
        self.seen_done = set()

    def update(self, now: float, *, busy: bool = False, events=(), hack: dict | None = None,
               pointer: tuple[float, float] | None = None, center: tuple[float, float] = (0, 0)) -> tuple[str, tuple[float, float]]:
        if pointer is not None:
            if pointer != self.last_pointer:
                self.last_move = now
            self.last_pointer = pointer
        for e in events:
            key = (e.get("t"), e.get("kind"))
            if e.get("kind") == "done" and key not in self.seen_done:
                self.seen_done.add(key)
                self.happy_until = now + 3.0
        if hack:
            if self.milestone is not None and hack.get("milestone") != self.milestone:
                self.happy_until = now + 3.0
            self.milestone = hack.get("milestone")
            left = hack.get("left_seconds", 1e9)
            if 0 < left < 3600 and now - self.last_alert > 60:
                self.last_alert, self.alert_until = now, now + 3.0
        look = (0.0, 0.0)
        if pointer is not None:
            look = ((pointer[0] - center[0]) / 400.0, (pointer[1] - center[1]) / 300.0)
        if busy:
            return "working", look
        if now < self.happy_until:
            return "happy", look
        if now < self.alert_until:
            return "alert", look
        if pointer is not None and now - self.last_move > self.sleep_after:
            return "sleep", (0.0, 0.0)
        return "idle", look
