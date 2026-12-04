"""Score every source 0–100 and say, in plain words, why it should (or shouldn't) be trusted."""
from __future__ import annotations

import math
from datetime import datetime, timezone

from wren.sources import now_year


def _age(year) -> int | None:
    return (now_year() - int(year)) if year else None


def score(src: dict) -> dict:
    s = src.get("signals", {})
    kind = src.get("kind")
    pts, why, warn = 30, [], []
    age = _age(src.get("year"))

    if kind == "paper":
        c = s.get("citations")
        if c is not None:
            pts += min(30, int(8 * math.log10(1 + c)))
            why.append(f"cited {c}×") if c else warn.append("not cited yet")
        if s.get("peer_reviewed"):
            pts += 15
            why.append(f"peer-reviewed ({s.get('venue')})" if s.get("venue") else "peer-reviewed")
        else:
            warn.append("preprint — not peer-reviewed")
        if age is not None:
            if age <= 3:
                pts += 10
                why.append("recent")
            elif age > 10:
                pts -= 10
                warn.append(f"{age} years old — check it still holds")
    elif kind == "repo":
        stars = s.get("stars", 0)
        pts += min(30, int(9 * math.log10(1 + stars)))
        why.append(f"{stars}★ on GitHub")
        if s.get("archived"):
            pts -= 25
            warn.append("archived — abandoned")
        pushed = s.get("pushed_at")
        if pushed:
            try:
                d = datetime.fromisoformat(pushed.replace("Z", "+00:00"))
                days = (datetime.now(timezone.utc) - d).days
                if days < 180:
                    pts += 15
                    why.append("actively maintained")
                elif days > 730:
                    pts -= 10
                    warn.append(f"no commits for {days // 365} years")
            except ValueError:
                pass
        if s.get("license") and s["license"] != "NOASSERTION":
            pts += 5
            why.append(f"{s['license']} licensed")
        else:
            warn.append("no clear license — can't reuse safely")
    elif kind == "discussion":
        p = s.get("points", 0)
        pts += min(20, int(7 * math.log10(1 + p)))
        why.append(f"{p} points, {s.get('comments', 0)} comments")
        warn.append("opinion, not evidence — use for real-user pain points")
    elif kind == "hackathon-project":
        if s.get("winner"):
            pts += 15
            why.append("won a hackathon")
        warn.append("hackathon prototype — shows competition, not proof it works")

    pts = max(0, min(100, pts))
    tier = "strong" if pts >= 65 else "usable" if pts >= 45 else "weak"
    return {**src, "credibility": pts, "tier": tier, "why_trust": why, "caveats": warn}


def rank(sources: list[dict]) -> list[dict]:
    return sorted((score(s) for s in sources), key=lambda s: -s["credibility"])
