"""Loads the specialist playbooks and the real-world constraint library, and routes a task
to only the few entries that matter (that's how 200+ specialists stay cheap)."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
_WORD = re.compile(r"[a-z0-9]+")


def _parse(text: str) -> list[dict]:
    items, cur = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            parts = [p.strip() for p in line[3:].split("|")]
            while len(parts) < 3:
                parts.append("")
            cur = {"id": parts[0], "category": parts[1],
                   "keywords": [k.strip().lower() for k in parts[2].split(",") if k.strip()],
                   "lines": []}
            items.append(cur)
        elif cur is not None and line.strip() and not line.startswith("#"):
            cur["lines"].append(line.strip())
    return items


@lru_cache(maxsize=1)
def playbooks() -> tuple[dict, ...]:
    return tuple(_parse((DATA / "playbooks.txt").read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def realities() -> tuple[dict, ...]:
    out = []
    for it in _parse((DATA / "reality.txt").read_text(encoding="utf-8")):
        r = next((l[2:].strip() for l in it["lines"] if l.startswith("R:")), "")
        d = next((l[2:].strip() for l in it["lines"] if l.startswith("D:")), "")
        out.append({**it, "reality": r, "design": d, "tags": it["category"].split(",")})
    return tuple(out)


def _score(text: str, item: dict) -> float:
    low = text.lower()
    words = set(_WORD.findall(low))
    s = 0.0
    for kw in item["keywords"]:
        if " " in kw or "-" in kw:
            if kw in low:
                s += 2.5
        elif kw in words:
            s += 2.0
        elif len(kw) >= 5 and kw in low:  # prefix / stem match: "diagnos" ~ "diagnosis"
            s += 1.0
    if s > 0 and item["id"].split("-")[-1] in words:
        s += 0.5
    return s


def route(text: str, k: int = 5, categories: tuple[str, ...] | None = None,
          pinned: list[str] | None = None) -> list[dict]:
    pool = [p for p in playbooks() if not categories or p["category"] in categories]
    scored = sorted(((_score(text, p), p) for p in pool), key=lambda x: -x[0])
    chosen = [p for s, p in scored if s > 0][:k]
    for pid in pinned or []:
        p = next((x for x in playbooks() if x["id"] == pid), None)
        if p and p not in chosen:
            chosen.append(p)
    return chosen


def relevant_realities(text: str, k: int = 8) -> list[dict]:
    scored = sorted(((_score(text, r), r) for r in realities()), key=lambda x: -x[0])
    chosen = [r for s, r in scored if s > 0][:k]
    # these apply to every hackathon idea; always keep them in view
    for must in ("partial-adoption", "existing-incumbent", "judges-time"):
        r = next(x for x in realities() if x["id"] == must)
        if r not in chosen:
            chosen.append(r)
    return chosen


def render_playbooks(items: list[dict]) -> str:
    return "\n".join(f"[{p['id']}]\n" + "\n".join(p["lines"]) for p in items)


def render_realities(items: list[dict]) -> str:
    return "\n".join(f"- ({r['id']}) {r['reality']} → {r['design']}" for r in items)
