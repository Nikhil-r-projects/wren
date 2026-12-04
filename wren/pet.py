"""Mishti's brain: a GUI-free desktop-pet simulation (physics + behaviour), fully unit-tested.

Coordinates are screen pixels; (x, y) is the point between Mishti's paws. A front-end (Tk desktop
window, or the website's JS twin) feeds in the screen, ledges, pointer and clicks, then draws
`anim`/`frame`/`facing` and the `fx` list.
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

SHEET = json.loads((Path(__file__).parent / "data" / "cat" / "sheet.json").read_text(encoding="utf-8"))
GRAVITY = 2200.0
WALK, RUN = 70.0, 260.0


@dataclass
class Ledge:
    x0: float
    x1: float
    y: float
    kind: str = "floor"   # floor | window

    def holds(self, x: float) -> bool:
        return self.x0 <= x <= self.x1


@dataclass
class Toy:
    kind: str             # yarn | mouse
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    held: bool = False

    def step(self, dt: float, ledges: list[Ledge], screen: tuple[float, float, float, float]):
        if self.held:
            return
        x0, _, x1, _ = screen
        self.vy += GRAVITY * dt
        ny = self.y + self.vy * dt
        self.x += self.vx * dt
        if self.x < x0 + 8 or self.x > x1 - 8:
            self.vx = -self.vx * 0.7
            self.x = min(max(self.x, x0 + 8), x1 - 8)
        for L in ledges:
            if L.holds(self.x) and self.y <= L.y <= ny and self.vy > 0:
                ny = L.y
                self.vy = -self.vy * 0.45 if abs(self.vy) > 160 else 0.0
                self.vx *= 0.92
        self.y = ny
        if abs(self.vx) < 4:
            self.vx = 0.0


@dataclass
class Pet:
    x: float = 300.0
    y: float = 500.0
    scale: int = 3
    seed: int | None = None
    vx: float = 0.0
    vy: float = 0.0
    facing: int = 1
    state: str = "fall"          # sit walk run sleep groom stretch meow jump fall land held happy alert work sad bat
    state_t: float = 0.0
    state_len: float = 0.0
    target_x: float | None = None
    ledge: Ledge | None = None
    play: str | None = None      # None | laser | yarn | mouse
    toy: Toy | None = None
    mood: str = "idle"           # from the engine: idle working happy alert sleep
    hearts: int = 0              # how much it's been petted (lifetime)
    _anim_t: float = 0.0
    _pet_motion: list = field(default_factory=list)
    _drag_hist: list = field(default_factory=list)
    _grab_dx: float = 0.0
    fx: list = field(default_factory=list)

    def __post_init__(self):
        self.rng = random.Random(self.seed)

    # ---------------------------------------------------------------- geometry
    @property
    def size(self) -> tuple[int, int]:
        return SHEET["frame"][0] * self.scale, SHEET["frame"][1] * self.scale

    def bbox(self) -> tuple[float, float, float, float]:
        w, h = self.size
        g = SHEET["ground"] * self.scale
        return self.x - w / 2, self.y - g, self.x + w / 2, self.y - g + h

    def hit(self, px: float, py: float) -> bool:
        x0, y0, x1, y1 = self.bbox()
        # the sprite fills the middle ~70% of its frame
        return x0 + (x1 - x0) * 0.15 <= px <= x1 - (x1 - x0) * 0.15 and y0 + (y1 - y0) * 0.1 <= py <= y1

    # ---------------------------------------------------------------- input
    def grab(self, px: float, py: float):
        self.set("held")
        self._grab_dx = self.x - px
        self._drag_hist = [(px, py, 0.0)]
        self.ledge = None

    def drag(self, px: float, py: float, t: float):
        if self.state != "held":
            return
        self.x = px + self._grab_dx
        self.y = py + 22 * self.scale  # hold by the scruff: paws dangle below the pointer
        self._drag_hist = (self._drag_hist + [(px, py, t)])[-6:]

    def release(self):
        if self.state != "held":
            return
        h = self._drag_hist
        if len(h) >= 2 and h[-1][2] > h[0][2]:
            dt = h[-1][2] - h[0][2]
            self.vx = max(-1600, min(1600, (h[-1][0] - h[0][0]) / dt))
            self.vy = max(-1600, min(1600, (h[-1][1] - h[0][1]) / dt))
        else:
            self.vx = self.vy = 0.0
        self.set("fall")

    def hover(self, px: float, py: float, t: float):
        """Petting = moving the pointer back and forth over Mishti."""
        if not self.hit(px, py) or self.state in ("held", "fall", "jump"):
            self._pet_motion = []
            return
        self._pet_motion = [m for m in self._pet_motion if t - m[1] < 1.0] + [(px, t)]
        travel = sum(abs(self._pet_motion[i + 1][0] - self._pet_motion[i][0]) for i in range(len(self._pet_motion) - 1))
        if travel > 40 * self.scale and self.state not in ("happy",):
            self.hearts += 1
            self.set("happy", 1.6)
            self.vx = 0
            self.fx.append(("heart", self.x + self.rng.uniform(-8, 8) * self.scale, self.y - 30 * self.scale, 1.2))
            self._pet_motion = []

    def poke(self):
        """Single click: Mishti meows (double-click is handled by the front-end: opens chat)."""
        if self.ledge and self.state not in ("held", "sleep"):
            self.set("meow", 0.6)
        elif self.state == "sleep":
            self.set("alert", 0.5)

    def set_play(self, mode: str | None, screen=None):
        self.play = mode
        self.toy = None
        if mode in ("yarn", "mouse") and screen:
            x0, y0, x1, y1 = screen
            self.toy = Toy(mode, self.x + 120 * self.facing, self.y - 200)

    # ---------------------------------------------------------------- state machine
    def set(self, state: str, length: float = 0.0):
        if state != self.state:
            self._anim_t = 0.0
        self.state, self.state_t, self.state_len = state, 0.0, length

    def _ground(self, ledges: list[Ledge]) -> Ledge | None:
        best = None
        for L in ledges:
            if L.holds(self.x) and abs(L.y - self.y) < 1.5:
                if best is None or L.y < best.y:
                    best = L
        return best

    def _choose(self, ledges: list[Ledge], screen):
        """Pick the next idle activity. Weighted, with a bias to visit the active window."""
        r = self.rng.random
        L = self.ledge
        window = next((w for w in ledges if w.kind == "window" and w is not L), None)
        if window and L and L.kind == "floor" and r() < 0.35 and abs(window.y - self.y) < 520:
            self._jump_to(window)
            return
        roll = r()
        if roll < 0.38:
            span = (L.x1 - L.x0) if L else 400
            tx = min(max(self.x + self.rng.uniform(-0.6, 0.6) * min(span, 700), L.x0 + 20), L.x1 - 20) if L else self.x
            self.target_x = tx
            self.set("walk")
        elif roll < 0.62:
            self.set("sit", self.rng.uniform(2.5, 6))
        elif roll < 0.76:
            self.set("groom", self.rng.uniform(2.0, 3.5))
        elif roll < 0.86:
            self.set("stretch", 1.4)
        elif roll < 0.93:
            self.set("meow", 0.7)
        else:
            self.set("sleep", self.rng.uniform(8, 20))

    def _jump_to(self, ledge: Ledge):
        tx = min(max(self.x, ledge.x0 + 40), ledge.x1 - 40)
        dy = ledge.y - self.y               # negative = up
        apex = min(dy, 0) - 60
        vy = -math.sqrt(2 * GRAVITY * max(10.0, -apex))
        t_up = -vy / GRAVITY
        t_down = math.sqrt(2 * max(1.0, (ledge.y - (self.y + apex))) / GRAVITY)
        self.vx = (tx - self.x) / (t_up + t_down)
        self.vy = vy
        self.facing = 1 if self.vx >= 0 else -1
        self.ledge = None
        self.set("jump")

    def step(self, dt: float, ledges: list[Ledge], screen: tuple[float, float, float, float],
             pointer: tuple[float, float] | None = None, mood: str = "idle"):
        dt = min(dt, 0.05)
        self.mood = mood
        self.state_t += dt
        self._anim_t += dt
        self.fx = [(k, x, y - 40 * dt, life - dt) for (k, x, y, life) in self.fx if life - dt > 0]
        x0, y0, x1, y1 = screen

        # ---------- airborne
        if self.state in ("jump", "fall"):
            self.vy += GRAVITY * dt
            ny = self.y + self.vy * dt
            self.x += self.vx * dt
            if self.x < x0 + 20 or self.x > x1 - 20:
                self.vx = -self.vx * 0.5
                self.x = min(max(self.x, x0 + 20), x1 - 20)
            landed = None
            if self.vy > 0:
                for L in sorted(ledges, key=lambda l: l.y):
                    if L.holds(self.x) and self.y <= L.y <= ny:
                        landed = L
                        break
            if self.vy > 0 and self.state == "jump":
                self.state = "fall"
            if landed:
                self.y, self.vy, self.vx, self.ledge = landed.y, 0.0, 0.0, landed
                self.set("land", 0.25)
            else:
                self.y = min(ny, y1 + 400)
                if self.y > y1 + 300:   # fell off-screen somehow: respawn on the floor
                    self.y, self.vy = y1 - 1, 0
            return
        if self.state == "held":
            return

        # ---------- grounded: does the ledge still exist? (window moved/closed)
        g = self._ground(ledges)
        if g is None:
            self.ledge = None
            self.vy = 0
            self.set("fall")
            return
        self.ledge = g

        # ---------- engine moods override idle behaviour
        if mood == "working" and self.state not in ("work",):
            self.set("work")
        elif mood == "alert" and self.state != "alert":
            self.set("alert", 3.0)
            self.fx.append(("bang", self.x, self.y - 34 * self.scale, 1.0))
        elif mood == "happy" and self.state not in ("happy",):
            self.set("happy", 2.5)
            self.fx.append(("heart", self.x, self.y - 34 * self.scale, 1.4))
        elif mood == "sleep" and self.state not in ("sleep", "held"):
            self.set("sleep", 3600)
        elif mood == "sad" and self.state != "sad":
            self.set("sad", 3.0)
        if self.state == "work" and mood != "working":
            self.set("stretch", 1.2)
        if self.state == "sleep" and mood != "sleep" and self.state_len >= 3600:
            self.set("stretch", 1.2)
        if self.state == "sleep" and int(self.state_t * 1.2) != int((self.state_t - dt) * 1.2):
            self.fx.append(("zzz", self.x + 10 * self.scale * self.facing, self.y - 22 * self.scale, 1.6))

        # ---------- play
        if self.play == "laser" and pointer and self.state not in ("sleep",):
            self._chase(pointer[0], pointer[1], dt, ledges, screen)
            return
        if self.play in ("yarn", "mouse") and self.toy:
            self.toy.step(dt, ledges, screen)
            if not self.toy.held and self.state != "sleep":
                self._chase(self.toy.x, self.toy.y, dt, ledges, screen, toy=self.toy)
                return

        # ---------- idle behaviours
        if self.state == "walk" and self.target_x is not None:
            d = self.target_x - self.x
            self.facing = 1 if d > 0 else -1
            stepx = WALK * dt * self.facing
            if abs(d) <= abs(stepx) or not g.holds(self.x + stepx):
                self.target_x = None
                self.set("sit", self.rng.uniform(1.5, 4))
            else:
                self.x += stepx
            return
        if self.state in ("land", "sit", "groom", "stretch", "meow", "happy", "alert", "sad", "bat", "run") and \
                self.state_len and self.state_t >= self.state_len:
            self._choose(ledges, screen)
        elif self.state in ("sleep",) and self.state_t >= self.state_len and mood != "sleep":
            self.set("stretch", 1.2)
        elif self.state == "sit" and not self.state_len:
            self.set("sit", 2.0)

    def _chase(self, tx, ty, dt, ledges, screen, toy: Toy | None = None):
        d = tx - self.x
        near = abs(d) < 14 * self.scale
        if near:
            if self.state != "bat":
                self.set("bat", 0.36)
            if toy and abs(ty - self.y) < 30 * self.scale:   # swat it away
                toy.vx = self.facing * self.rng.uniform(260, 520)
                toy.vy = -self.rng.uniform(250, 520)
                if toy.kind == "mouse" and self.rng.random() < 0.25:
                    self.fx.append(("heart", self.x, self.y - 34 * self.scale, 1.2))
            elif ty < self.y - 60 * self.scale and self.state_t > 0.3:   # dot is high up: pounce
                self.vx, self.vy = self.facing * 120, -900
                self.ledge = None
                self.set("jump")
            return
        self.facing = 1 if d > 0 else -1
        speed = RUN if abs(d) > 60 else WALK * 1.6
        nx = self.x + speed * dt * self.facing
        if ty < self.y - 40 and abs(d) < 260:       # toy/dot is up on a ledge: leap up to it
            up = next((L for L in sorted(ledges, key=lambda l: -l.y) if L.y < self.y - 20 and L.holds(tx) and L.y <= ty + 30), None)
            if up:
                self._jump_to(up)
                return
        if self.ledge and not self.ledge.holds(nx):
            if ty > self.y + 20:                      # it's down below: hop off the edge
                self.x = nx
                self.ledge = None
                self.vx, self.vy = speed * 0.6 * self.facing, -260
                self.set("jump")
            elif self.state != "sit":
                self.set("sit")
            return
        self.x = nx
        if self.state not in ("run", "walk"):
            self.set("run" if speed == RUN else "walk")
        elif self.state == "walk" and speed == RUN:
            self.state = "run"

    # ---------------------------------------------------------------- rendering
    ANIM_FOR = {"sit": "sit", "walk": "walk", "run": "run", "sleep": "sleep", "groom": "groom", "stretch": "stretch",
                "meow": "meow", "jump": "jump", "fall": "fall", "land": "land", "held": "dangle", "happy": "happy",
                "alert": "alert", "work": "work", "sad": "sad", "bat": "bat"}

    def frame(self) -> tuple[str, int, int]:
        """(animation name, sheet index, facing) to draw right now."""
        name = self.ANIM_FOR.get(self.state, "sit")
        if name == "sit" and (self._anim_t % 4.3) < 0.12:
            name = "blink"
        frames = SHEET["animations"][name]
        total = sum(f["ms"] for f in frames) / 1000
        t = self._anim_t % total if total else 0
        acc = 0.0
        for f in frames:
            acc += f["ms"] / 1000
            if t < acc:
                return name, f["i"], self.facing
        return name, frames[-1]["i"], self.facing
