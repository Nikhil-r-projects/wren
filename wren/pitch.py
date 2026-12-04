"""`wren pitch`: rehearse your pitch against the clock, section by section.

Default split (from the pitch-time-limit specialist): problem 20% · demo 50% · impact 20% · ask 10%.
Prompts come from your latest Wren research report when there is one. Mishti gets alert in the
final 15 seconds and celebrates when you finish on time.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

DEFAULT = [("Problem — one real person, one painful moment", 0.20),
           ("Demo — the magic moment in the first 60 seconds", 0.50),
           ("Impact — why it survives real life, who pays, what's next", 0.20),
           ("Ask / close — back to your person's 'after' moment", 0.10)]


def plan(minutes: float, sections=DEFAULT) -> list[tuple[str, float]]:
    total = minutes * 60
    out, used = [], 0.0
    for i, (name, frac) in enumerate(sections):
        secs = round(total * frac) if i < len(sections) - 1 else total - used
        out.append((name, float(secs)))
        used += secs
    return out


def cues_from_report(project_root: Path) -> list[str]:
    """Pull the script lines of the newest report's pitch section, if any."""
    d = project_root / ".wren" / "research"
    reports = sorted(d.glob("*.md")) if d.exists() else []
    if not reports:
        return []
    text = reports[-1].read_text(encoding="utf-8")
    m = re.search(r"## 5\. Pitch\s+(.*?)(?=\n## )", text, re.S)
    if not m:
        return []
    return [re.sub(r"\*+", "", l).strip(" -") for l in m.group(1).splitlines() if re.match(r"\s*(\d\.|-)", l)][:8]


def fmt(s: float) -> str:
    s = max(0, int(round(s)))
    return f"{s // 60}:{s % 60:02d}"


def rehearse(minutes: float, cues: list[str] | None = None, clock=time.monotonic, sleep=time.sleep,
             out=sys.stdout, on_mood=None, tick: float = 0.25) -> dict:
    parts = plan(minutes)
    total = sum(s for _, s in parts)
    t0 = clock()
    alerted = False
    log = []
    for idx, (name, secs) in enumerate(parts):
        start = clock()
        out.write(f"\n\a▶ {name}  ({fmt(secs)})\n")
        if cues and idx < len(cues):
            out.write(f"   cue: {cues[idx]}\n")
        out.flush()
        while True:
            now = clock()
            left_sec, left_all = secs - (now - start), total - (now - t0)
            if left_all <= 15 and not alerted and on_mood:
                on_mood("alert", 6)
                alerted = True
            out.write(f"\r   {fmt(left_sec)} left in section · {fmt(left_all)} total   ")
            out.flush()
            if left_sec <= 0:
                break
            sleep(tick)
        log.append(name)
    took = clock() - t0
    out.write(f"\n\n✔ Done in {fmt(took)} (target {fmt(total)}). Rehearse until you finish with 10–15 s spare.\n")
    if on_mood:
        on_mood("happy", 5)
    return {"sections": log, "took": took, "target": total}
