"""Mishti, the pixel cat: an original sprite set generated from a tiny 2-D rig (no copied art).

Each pose places a body, haunch, head, ears, four legs, a tail and a scarf in pixel space; the
rasteriser fills them without anti-aliasing and draws a dark outline around every layer, which is
what gives hand-made pixel art its look. Output: data/cat/sheet.png (+ mirrored frames) and
data/cat/sheet.json (frame rects + animations). Only the standard library is used.
"""
from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path

W, H = 40, 34          # frame size in pixels
GROUND = 32            # paws touch this row
OUT = Path(__file__).parent / "data" / "cat"

PAL = {
    "K": (43, 29, 20), "O": (242, 165, 65), "o": (214, 128, 45), "s": (183, 98, 32),
    "C": (251, 233, 204), "c": (236, 208, 166), "P": (244, 150, 160), "W": (255, 255, 255),
    "T": (58, 166, 160), "t": (40, 122, 118), "Y": (255, 209, 102), "L": (108, 117, 132),
    "l": (160, 170, 186), "B": (88, 196, 220), "R": (229, 72, 77), "r": (178, 40, 52),
}


# ------------------------------------------------------------------ geometry
def ellipse(cx, cy, rx, ry, rot=0.0, n=40):
    a = math.radians(rot)
    pts = []
    for k in range(n):
        t = 2 * math.pi * k / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a)))
    return pts


def _inside(px, py, poly):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi:
            c = not c
        j = i
    return c


def _seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


class Layer:
    def __init__(self):
        self.px: dict[tuple[int, int], str] = {}

    def poly(self, pts, c):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        for y in range(max(0, int(min(ys)) - 1), min(H, int(max(ys)) + 2)):
            for x in range(max(0, int(min(xs)) - 1), min(W, int(max(xs)) + 2)):
                if _inside(x + 0.5, y + 0.5, pts):
                    self.px[(x, y)] = c

    def stroke(self, pts, r, c, tip=None, tip_len=0):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        for y in range(max(0, int(min(ys) - r) - 1), min(H, int(max(ys) + r) + 2)):
            for x in range(max(0, int(min(xs) - r) - 1), min(W, int(max(xs) + r) + 2)):
                d = min(_seg_dist(x + 0.5, y + 0.5, pts[i], pts[i + 1]) for i in range(len(pts) - 1))
                if d <= r:
                    self.px[(x, y)] = c
        if tip:  # recolour the last stretch (paw, tail tip)
            ex, ey = pts[-1]
            for (x, y) in list(self.px):
                if math.hypot(x + 0.5 - ex, y + 0.5 - ey) <= tip_len and self.px[(x, y)] == c:
                    self.px[(x, y)] = tip

    def dot(self, x, y, c):
        if 0 <= x < W and 0 <= y < H:
            self.px[(int(x), int(y))] = c


def compose(layers: list[Layer], outline: bool = True) -> list[list[str]]:
    """Paint layers back to front; each layer gets its own 1-px outline (pixel-art style)."""
    grid = [["." for _ in range(W)] for _ in range(H)]
    for lay in layers:
        if outline:
            for (x, y) in lay.px:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in lay.px:
                        grid[ny][nx] = "K"
        for (x, y), c in lay.px.items():
            grid[y][x] = c
    return grid


# ------------------------------------------------------------------ the cat
def head(hx, hy, eyes="open", mouth=False, ears="up", look=0) -> Layer:
    """Front-facing head: wide cheeks, two ears, stripes, eyes, nose, scarf goes on the body layer."""
    L = Layer()
    hx, hy = round(hx), round(hy)
    # ears
    ear_h = 6 if ears == "up" else 4
    lx = 0 if ears == "up" else -1
    L.poly([(hx - 8 + lx, hy - 1), (hx - 6.5 + lx, hy - 3 - ear_h), (hx - 1.5, hy - 4.5)], "O")
    L.poly([(hx + 8 - lx, hy - 1), (hx + 6.5 - lx, hy - 3 - ear_h), (hx + 1.5, hy - 4.5)], "O")
    L.poly(ellipse(hx, hy, 8.4, 6.8), "O")
    # inner ears
    L.dot(hx - 5 + lx, hy - 5 - (ear_h - 6) // 2, "P"); L.dot(hx - 5 + lx, hy - 4, "P")
    L.dot(hx + 4 - lx, hy - 5 - (ear_h - 6) // 2, "P"); L.dot(hx + 4 - lx, hy - 4, "P")
    # forehead stripes
    for dx in (-2, 0, 2):
        L.dot(hx + dx, hy - 5, "s")
    L.dot(hx - 1, hy - 4, "s"); L.dot(hx + 1, hy - 4, "s")
    # muzzle + cheeks
    L.poly(ellipse(hx, hy + 3, 4.2, 2.4), "C")
    for dx in (-6, 6):  # blush
        L.dot(hx + dx, hy + 1, "P")
    # eyes (2 wide x 3 tall with a glint), offset by `look`
    ex = (-4 + look, 3 + look)
    for e in ex:
        x = hx + e
        if eyes == "open":
            for yy in (hy - 2, hy - 1, hy):
                L.dot(x, yy, "K"); L.dot(x + 1, yy, "K")
            L.dot(x, hy - 2, "W")
        elif eyes == "wide":
            for yy in (hy - 3, hy - 2, hy - 1, hy):
                L.dot(x, yy, "K"); L.dot(x + 1, yy, "K")
            L.dot(x, hy - 3, "W"); L.dot(x + 1, hy - 3, "W")
        elif eyes == "blink":
            L.dot(x, hy - 1, "K"); L.dot(x + 1, hy - 1, "K")
        elif eyes == "happy":  # ^ ^
            L.dot(x, hy - 1, "K"); L.dot(x + 1, hy - 2, "K"); L.dot(x + 2, hy - 1, "K") if e > 0 else L.dot(x - 1, hy - 1, "K")
        elif eyes == "closed":  # sleepy curve
            L.dot(x - (1 if e < 0 else 0), hy - 1, "K"); L.dot(x, hy, "K"); L.dot(x + 1, hy, "K"); L.dot(x + (2 if e > 0 else 1), hy - 1, "K")
    # nose + mouth
    L.dot(hx, hy + 2, "P")
    if mouth:
        L.dot(hx, hy + 4, "r"); L.dot(hx - 1, hy + 4, "r"); L.dot(hx, hy + 5, "r")
    else:
        L.dot(hx - 1, hy + 3, "K"); L.dot(hx + 1, hy + 3, "K")
    return L


def leg(hip, paw, r=1.6, shade=False) -> Layer:
    L = Layer()
    L.stroke([hip, paw], r, "o" if shade else "O", tip="C", tip_len=1.6)
    return L


def tail(points, r=1.7) -> Layer:
    L = Layer()
    L.stroke(points, r, "O", tip="s", tip_len=2.4)
    return L


def body(cx, cy, rx, ry, rot=0, haunch=None, belly=True, stripes=True) -> Layer:
    L = Layer()
    L.poly(ellipse(cx, cy, rx, ry, rot), "O")
    if haunch:
        L.poly(ellipse(*haunch), "O")
    if belly:
        a = math.radians(rot)
        bx, by = cx + 0.35 * rx * math.cos(a) + 0.25 * ry * -math.sin(a), cy + 0.45 * ry
        L.poly(ellipse(bx, by, rx * 0.5, ry * 0.45, rot), "C")
    if stripes:  # three back stripes along the top of the body
        a = math.radians(rot)
        for k in (-0.4, 0.0, 0.4):
            x = cx + k * rx * math.cos(a) - (ry - 1.2) * -math.sin(a) * -1
            y = cy + k * rx * math.sin(a) - (ry - 1.2) * math.cos(a)
            L.dot(round(x), round(y), "s"); L.dot(round(x), round(y) + 1, "s")
    return L


def scarf(x, y, w=8, flutter=0) -> Layer:
    L = Layer()
    L.stroke([(x - w / 2, y), (x + w / 2, y)], 0.95, "T")
    L.stroke([(x - 2, y + 0.5), (x - 4 - flutter, y + 3)], 0.6, "t")
    L.dot(x + 1, y + 2, "Y")  # bell
    return L


def laptop(x, y) -> Layer:
    L = Layer()
    L.poly([(x - 1, y - 0.6), (x + 10, y - 0.6), (x + 10, y + 1.4), (x - 1, y + 1.4)], "L")  # base
    L.poly([(x + 7.5, y), (x + 9.5, y - 9), (x + 11.8, y - 8.6), (x + 10, y + 0.4)], "l")    # lid, back to us
    L.dot(x + 10, y - 6, "L"); L.dot(x + 6, y - 7, "B"); L.dot(x + 5, y - 5, "B")            # logo + screen glow
    return L


# ------------------------------------------------------------------ poses
def sit(t=0.0, eyes="open", mouth=False, ears="up", tail_phase=0.0, paw_up=0.0, squash=0.0, look=0, puff=False):
    sq = squash
    b = body(19, 23 + sq, 7.5, 8.5 - sq, 0, haunch=(15, 27 + sq / 2, 8, 5.5 - sq / 2))
    sw = math.sin(tail_phase)
    tr = 2.4 if puff else 1.7
    tl = tail([(11, 29), (5, 29), (2.5 + sw, 25), (3 + 2 * sw, 21), (5.5 + 3 * sw, 18.5)], r=tr)
    back = leg((14, 28), (11, 31.5), shade=True)
    fl1 = leg((19, 24), (19, 31.5))
    paw = (24 + 2 * paw_up, 31.5 - 18 * paw_up) if paw_up else (22.5, 31.5)
    fl2 = leg((22, 24 + sq), paw)
    sc = scarf(21, 16.5 + sq)
    hd = head(22, 10.5 + sq * 1.4, eyes, mouth, ears, look)
    return compose([tl, back, b, fl1, sc, hd, fl2] if paw_up else [tl, back, b, fl1, fl2, sc, hd])


def walk(phase=0.0, eyes="open", run=False):
    s = math.sin(phase * 2 * math.pi)
    c = math.cos(phase * 2 * math.pi)
    stride = 4.2 if run else 2.6
    lift = 2.0 if run else 1.4
    bob = 0.6 * abs(c) if not run else 1.2 * abs(c)
    bx, by = 18, 22 - bob
    b = body(bx, by, 11.5 if run else 10.5, 5.8, -4 if run else 0)
    tl = tail([(8, by - 1), (5, by - 5), (4.5 + s, by - 10), (6.5 + s, by - 13)] if not run
              else [(8, by - 1), (3, by - 3), (0.5, by - 4 + s)])

    def lg(hx, phase_off, shade):
        ss = math.sin((phase + phase_off) * 2 * math.pi)
        cc = math.cos((phase + phase_off) * 2 * math.pi)
        px = hx + stride * ss
        py = GROUND - 0.5 - max(0.0, lift * cc)
        return leg((hx, by + 2), (px, py), shade=shade)
    back = [lg(11, 0.5, True), lg(25, 0.0, True)]
    front = [lg(13, 0.0, False), lg(27, 0.5, False)]
    sc = scarf(27, by - 3.5, 6, flutter=1 + s)
    hd = head(30, by - 8.5, eyes)
    return compose([tl, *back, b, *front, sc, hd])


def sleep(breath=0.0):
    b = body(19, 27 - breath * 0.4, 12, 5 + breath * 0.4, 0, belly=False)
    tl = tail([(8, 30), (12, 32), (22, 32), (28, 31)])
    hd = head(27, 24.5, "closed", ears="down")
    fl = leg((24, 29), (30, 31.5))
    return compose([b, tl, fl, hd])


def groom(k=0.0):
    return sit(eyes="closed" if k > 0.5 else "blink", paw_up=0.86 + 0.06 * math.sin(k * math.pi * 2), tail_phase=k * 6)


def stretch():
    b = body(18, 25, 11, 5.2, -16)
    tl = tail([(8, 26), (5, 19), (7, 13), (11, 12)])
    legs = [leg((10, 26), (9, 31.5), shade=True), leg((25, 27), (31, 31.5), shade=True),
            leg((12, 27), (12, 31.5)), leg((26, 28), (33, 31.5))]
    hd = head(30, 21.5, "closed", ears="down")
    return compose([tl, legs[0], legs[1], b, legs[2], legs[3], hd])


def jump(up=True):
    b = body(19, 18, 11, 5.6, -24 if up else 18)
    if up:
        legs = [leg((10, 22), (5, 27), shade=True), leg((26, 13), (32, 8), shade=True),
                leg((12, 23), (7, 29)), leg((27, 14), (34, 10))]
        tl = tail([(8, 22), (3, 26), (1, 30)])
        hd = head(30, 10, "wide")
    else:
        legs = [leg((11, 17), (7, 12), shade=True), leg((26, 22), (31, 29), shade=True),
                leg((13, 18), (9, 13)), leg((27, 23), (32, 30))]
        tl = tail([(8, 15), (4, 10), (2, 5)])
        hd = head(30, 20, "wide")
    return compose([tl, legs[0], legs[1], b, legs[2], legs[3], hd])


def dangle(swing=0.0):
    sx = 2 * math.sin(swing)
    b = body(20 + sx * 0.5, 20, 5.8, 8.5, sx * 3)
    legs = [leg((17 + sx, 25), (16 + sx * 1.6, 32), shade=True), leg((23 + sx, 25), (24 + sx * 1.6, 32), shade=True),
            leg((17, 17), (14 + sx, 22)), leg((23, 17), (26 + sx, 22))]
    tl = tail([(20 + sx, 27), (21 + sx * 1.8, 31), (19 + sx * 2.4, 33)])
    hd = head(20, 8.5, "wide", mouth=True)
    return compose([legs[0], legs[1], tl, b, legs[2], legs[3], hd])


def work(k=0.0):
    b = body(17, 26, 11, 5.5, 0)
    tl = tail([(7, 29), (4, 27), (3.5 + math.sin(k * 6), 23)])
    hd = head(21, 18 + (0.5 if int(k * 8) % 2 else 0), "open", look=1)
    paws = [leg((22, 29), (26, 29.5 - (1 if int(k * 8) % 2 else 0))), leg((24, 29), (28, 29.5 - (0 if int(k * 8) % 2 else 1)))]
    lp = laptop(25, 30.5)
    return compose([tl, b, hd, lp, *paws])


def fx(kind):
    L = Layer()
    if kind == "heart":
        for (x, y) in [(1, 0), (2, 0), (4, 0), (5, 0), (0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 1),
                       (0, 2), (1, 2), (2, 2), (3, 2), (4, 2), (5, 2), (6, 2), (1, 3), (2, 3), (3, 3), (4, 3), (5, 3),
                       (2, 4), (3, 4), (4, 4), (3, 5)]:
            L.dot(x + 16, y + 14, "R")
        L.dot(17, 15, "W")
    elif kind == "yarn":
        L.poly(ellipse(20, 26, 5.5, 5.5), "B")
        L.stroke([(16, 24), (19, 22), (24, 25)], 0.6, "T"); L.stroke([(16, 28), (20, 25), (24, 28)], 0.6, "T")
        L.stroke([(24, 29), (29, 31), (33, 30)], 0.5, "T")
    elif kind == "mouse":  # toy mouse
        L.poly(ellipse(20, 28, 5, 3.2), "l")
        L.poly(ellipse(24, 26.2, 1.6, 1.6), "P")
        L.dot(25, 28, "K"); L.stroke([(15, 29), (11, 30), (9, 28)], 0.5, "P")
    elif kind == "zzz":
        for (x, y) in [(15, 12), (16, 12), (17, 12), (16, 13), (15, 14), (16, 14), (17, 14)]:
            L.dot(x, y, "W")
        for (x, y) in [(20, 7), (21, 7), (22, 7), (23, 7), (22, 8), (21, 9), (20, 10), (21, 10), (22, 10), (23, 10)]:
            L.dot(x, y, "W")
    elif kind == "bang":
        for y in range(8, 15):
            L.dot(20, y, "Y"); L.dot(21, y, "Y")
        L.dot(20, 16, "Y"); L.dot(21, 16, "Y")
    elif kind == "laser":
        L.poly(ellipse(20, 20, 1.6, 1.6), "R")
        L.dot(20, 20, "W")
    return compose([L], outline=kind not in ("laser",))


# ------------------------------------------------------------------ animations
def frames() -> dict[str, list[tuple[list[list[str]], int]]]:
    """animation name -> list of (pixel grid, duration ms)."""
    A = {}
    A["sit"] = [(sit(tail_phase=k * 0.9), 220) for k in range(8)]
    A["blink"] = [(sit(eyes="blink"), 120)]
    A["walk"] = [(walk(k / 6), 110) for k in range(6)]
    A["run"] = [(walk(k / 4, run=True), 80) for k in range(4)]
    A["sleep"] = [(sleep(b), 600) for b in (0.0, 1.0)]
    A["groom"] = [(groom(k / 6), 160) for k in range(6)]
    A["stretch"] = [(stretch(), 900)]
    A["jump"] = [(jump(True), 200)]
    A["fall"] = [(jump(False), 200)]
    A["land"] = [(sit(squash=2.0, eyes="blink"), 90), (sit(squash=1.0), 90)]
    A["dangle"] = [(dangle(k / 4 * 2 * math.pi), 130) for k in range(4)]
    A["happy"] = [(sit(eyes="happy", mouth=True, tail_phase=k * 1.6, squash=(1.5 if k % 2 else 0)), 140) for k in range(4)]
    A["alert"] = [(sit(eyes="wide", puff=True, tail_phase=k * 3.0, ears="up"), 90) for k in range(4)]
    A["meow"] = [(sit(eyes="happy", mouth=True), 500)]
    A["sad"] = [(sit(eyes="closed", ears="down", tail_phase=0.4), 700)]
    A["bat"] = [(sit(paw_up=v, eyes="wide"), 90) for v in (0.3, 0.9, 0.5, 0.0)]
    A["work"] = [(work(k / 8), 120) for k in range(8)]
    A["look_left"] = [(sit(look=-1), 400)]
    A["look_right"] = [(sit(look=1), 400)]
    for k in ("heart", "yarn", "mouse", "zzz", "bang", "laser"):
        A["fx_" + k] = [(fx(k), 100)]
    return A


# ------------------------------------------------------------------ export (stdlib PNG)
def png_bytes(rows: list[list[tuple[int, int, int, int]]]) -> bytes:
    h, w = len(rows), len(rows[0])
    raw = b"".join(b"\x00" + bytes(v for px in row for v in px) for row in rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def png_pixels(data: bytes) -> bytes:
    """Decompressed pixel rows of a PNG we wrote (compression bytes differ between zlib versions)."""
    i, idat = 8, b""
    while i < len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]
        tag = data[i + 4:i + 8]
        if tag == b"IDAT":
            idat += data[i + 8:i + 8 + n]
        i += 12 + n
    return zlib.decompress(idat)


def build(out: Path = OUT) -> dict:
    """Write sheet.png (row 1 = facing right, row 2 = mirrored) and sheet.json."""
    anims = frames()
    flat = [(name, i, g, ms) for name, fr in anims.items() for i, (g, ms) in enumerate(fr)]
    n = len(flat)
    sheet = [[(0, 0, 0, 0)] * (W * n) for _ in range(H * 2)]
    meta = {"frame": [W, H], "ground": GROUND, "count": n, "animations": {}}
    for idx, (name, i, g, ms) in enumerate(flat):
        meta["animations"].setdefault(name, []).append({"i": idx, "ms": ms})
        for y in range(H):
            for x in range(W):
                c = g[y][x]
                rgba = (0, 0, 0, 0) if c == "." else (*PAL[c], 255)
                sheet[y][idx * W + x] = rgba
                sheet[H + y][idx * W + (W - 1 - x)] = rgba
    out.mkdir(parents=True, exist_ok=True)
    (out / "sheet.png").write_bytes(png_bytes(sheet))
    (out / "sheet.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


if __name__ == "__main__":
    m = build()
    print(f"{m['count']} frames, {len(m['animations'])} animations → {OUT}")


# ------------------------------------------------------------------ crisp pixel SVGs (logo, favicon, README)
def _hex(c: str) -> str:
    r, g, b = PAL[c]
    return f"#{r:02x}{g:02x}{b:02x}"


def grid_svg_body(grid, crop=None) -> str:
    """Pixel grid -> SVG rects (one rect per horizontal run of a colour)."""
    x0, y0, x1, y1 = crop or (0, 0, W, H)
    out = []
    for y in range(y0, y1):
        x = x0
        while x < x1:
            c = grid[y][x]
            if c == ".":
                x += 1
                continue
            run = x
            while run < x1 and grid[y][run] == c:
                run += 1
            out.append(f'<rect x="{x - x0}" y="{y - y0}" width="{run - x}" height="1" fill="{_hex(c)}"/>')
            x = run
    return "".join(out)


def logo_svg(size: int = 128, crop=(0, 1, 34, 34), animated: bool = True, badge: bool = False) -> str:
    """Mishti sitting. Animated: tail swish + blink (SMIL frame switching, no JavaScript)."""
    x0, y0, x1, y1 = crop
    w, h = x1 - x0, y1 - y0
    frames = [sit(tail_phase=k * 0.9) for k in range(8)] if animated else [sit()]
    blink = sit(eyes="blink", tail_phase=0)
    pad = 3 if badge else 0
    vb = f"{-pad} {-pad} {w + 2 * pad} {h + 2 * pad}"
    bg = f'<rect x="{-pad}" y="{-pad}" width="{w + 2 * pad}" height="{h + 2 * pad}" rx="7" fill="#151515"/>' if badge else ""
    if not animated:
        body = grid_svg_body(frames[0], crop)
    else:
        n = len(frames) + 1                       # 8 tail frames + 1 blink frame
        dur = 0.22 * n * 2                        # tail loop twice per blink
        seq = list(range(len(frames))) * 2 + [n - 1]
        groups = []
        for k, g in enumerate(frames + [blink]):
            vals = ";".join("inline" if s == k else "none" for s in seq)
            groups.append(f'<g display="{"inline" if k == 0 else "none"}">{grid_svg_body(g, crop)}'
                          f'<animate attributeName="display" values="{vals}" dur="{dur:.2f}s" calcMode="discrete" '
                          f'repeatCount="indefinite"/></g>')
        body = "".join(groups)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size * h // w}" viewBox="{vb}" '
            f'shape-rendering="crispEdges" role="img" aria-label="Mishti the cat">{bg}{body}</svg>')


def favicon_svg() -> str:
    """Just Mishti's face, readable at 16 px."""
    return logo_svg(64, crop=(12, 0, 33, 19), animated=False, badge=True)
