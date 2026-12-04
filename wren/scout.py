"""`wren scout`: find open/upcoming hackathons that fit *you* (free Devpost data, no key).

Score = theme/keyword overlap with your skills (config `skills`) and your project's languages,
plus a boost for online events, soon-but-not-too-soon deadlines and smaller fields.
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse

from wren import net

URL = "https://devpost.com/api/hackathons?{q}status[]=upcoming&status[]=open&order_by=deadline&per_page=40"


def fetch(query: str = "", fetch=None) -> list[dict]:
    fetch = fetch or net.fetch
    q = f"search={urllib.parse.quote_plus(query)}&" if query else ""
    d = json.loads(fetch(URL.format(q=q), cache_hours=6, headers={"Accept": "application/json"}))
    return d.get("hackathons", [])


def _days_left(h: dict) -> float | None:
    t = (h.get("time_left_to_submission") or "").lower()
    m = re.search(r"(\d+)\s*(day|week|month|hour)", t)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return n * {"hour": 1 / 24, "day": 1, "week": 7, "month": 30}[unit]


def score(h: dict, skills: list[str]) -> tuple[float, list[str]]:
    themes = [t.get("name", "") for t in h.get("themes", [])]
    text = " ".join([h.get("title", ""), " ".join(themes)]).lower()
    why, s = [], 0.0
    hits = [k for k in skills if k and k.lower() in text]
    if hits:
        s += 3 * len(hits)
        why.append("matches " + ", ".join(hits[:4]))
    loc = ((h.get("displayed_location") or {}).get("location") or "").lower()
    if "online" in loc:
        s += 2
        why.append("online")
    days = _days_left(h)
    if days is not None:
        if 3 <= days <= 30:
            s += 2
            why.append(f"{int(days)} days to submit")
        elif days < 3:
            s -= 1
            why.append("deadline very close")
    regs = h.get("registrations_count") or 0
    if regs and regs < 400:
        s += 1
        why.append(f"small field ({regs} registered)")
    prize = re.sub(r"<[^>]+>", "", html.unescape(h.get("prize_amount") or "")).strip()
    if prize and prize not in ("$0", "0"):
        s += 0.5
        why.append(f"prizes {prize}")
    return s, why


def rank(hackathons: list[dict], skills: list[str], n: int = 8) -> list[dict]:
    out = []
    for h in hackathons:
        s, why = score(h, skills)
        out.append({"title": h.get("title"), "url": h.get("url"), "score": round(s, 1), "why": why,
                    "dates": h.get("submission_period_dates"), "themes": [t.get("name") for t in h.get("themes", [])],
                    "where": (h.get("displayed_location") or {}).get("location")})
    return sorted(out, key=lambda r: -r["score"])[:n]


WEEKLY_HELP = """Run it every Monday automatically:
  Windows:  schtasks /Create /SC WEEKLY /D MON /TN "Wren scout" /TR "wren scout --save" /ST 18:30
  macOS/Linux (crontab -e):  30 18 * * 1  wren scout --save
Results are saved to ~/.wren/brain/hackathons.md, so Mishti and `wren ask` know about them."""
