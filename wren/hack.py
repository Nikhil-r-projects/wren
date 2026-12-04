"""Hackathon clock: start a hackathon in a project and always know time left + current milestone."""
from __future__ import annotations

import json
import time

from wren.agents import _hour_plan
from wren.config import project_state


def start(hours: float, track: str = "", project=None, now: float | None = None) -> dict:
    now = now or time.time()
    d = {"start": now, "end": now + hours * 3600, "hours": hours, "track": track}
    (project_state(project) / "hack.json").write_text(json.dumps(d, indent=2))
    return d


def stop(project=None) -> bool:
    p = project_state(project) / "hack.json"
    if p.exists():
        p.unlink()
        return True
    return False


def fmt(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600}h {s % 3600 // 60:02d}m"


def status(project=None, now: float | None = None) -> dict | None:
    p = project_state(project) / "hack.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    now = now or time.time()
    elapsed_h = (now - d["start"]) / 3600
    milestone, nxt = "Submit!", None
    plan = _hour_plan(int(d["hours"]) if d["hours"] >= 6 else d["hours"])
    for window, task in plan:
        end_h = float(window.split("–")[1].rstrip("h"))
        if elapsed_h < end_h:
            milestone, nxt = task, end_h
            break
    return {**d, "left": fmt(d["end"] - now), "left_seconds": max(0, d["end"] - now),
            "elapsed": fmt(now - d["start"]), "milestone": milestone,
            "milestone_due_in": fmt((d["start"] + nxt * 3600) - now) if nxt else "now",
            "over": now >= d["end"], "plan": plan}
