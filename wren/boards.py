"""Diagrams the team draws on the Canvas, kept in .wren-team/boards/<id>.json so they travel with the repo.

Same rules as the online group (cloud/supabase/functions/wren/index.ts): known shapes only, finite numbers,
short text, a size cap, and a version number so two people saving at once don't overwrite each other.
"""
from __future__ import annotations

import json
import math
import re
import secrets
import time
from pathlib import Path

from wren import team

SHAPES = {"rect", "ellipse", "diamond", "cyl", "text", "frame", "draw"}
MAX_BOARDS = 20


class BoardError(Exception):
    def __init__(self, msg: str, status: int = 400, body: dict | None = None):
        super().__init__(msg)
        self.status, self.body = status, body


class Conflict(BoardError):
    pass


def _dir(root) -> Path:
    return team.root(root) / team.TEAM_DIR / "boards"


def _num(v, lo=-1e6, hi=1e6) -> float:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(n):
        return 0
    return round(min(hi, max(lo, n)), 1)


def _id(v) -> str:
    return re.sub(r"[^\w-]", "", str(v or ""))[:24]


def clean(d: dict) -> dict:
    nodes = []
    for n in (d or {}).get("nodes", [])[:400] if isinstance((d or {}).get("nodes"), list) else []:
        if not isinstance(n, dict) or n.get("t") not in SHAPES:
            continue
        c = n.get("c")
        o = {"id": _id(n.get("id")) or secrets.token_hex(3), "t": n["t"], "x": _num(n.get("x")), "y": _num(n.get("y")),
             "w": _num(n.get("w"), 4, 5000), "h": _num(n.get("h"), 4, 5000), "text": str(n.get("text") or "")[:300],
             "c": c if isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 6 else 0}
        if n.get("dash"):
            o["dash"] = True
        if n["t"] == "draw":
            o["pts"] = [[_num(p[0]), _num(p[1])] for p in (n.get("pts") or [])[:2000] if isinstance(p, (list, tuple)) and len(p) >= 2]
        nodes.append(o)
    ids = {n["id"] for n in nodes}
    edges = []
    for e in (d or {}).get("edges", [])[:600] if isinstance((d or {}).get("edges"), list) else []:
        if not isinstance(e, dict) or e.get("a") not in ids or e.get("b") not in ids or e["a"] == e["b"]:
            continue
        o = {"id": _id(e.get("id")) or secrets.token_hex(3), "a": e["a"], "b": e["b"], "text": str(e.get("text") or "")[:120]}
        if e.get("dash"):
            o["dash"] = True
        if e.get("end") is False:
            o["end"] = False
        edges.append(o)
    out = {"nodes": nodes, "edges": edges}
    if len(json.dumps(out)) >= 300_000:
        raise BoardError("This diagram is too big to save. Split it into two.", 413)
    return out


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _load(root, bid: str) -> dict | None:
    p = _dir(root) / f"{_id(bid)}.json"
    return json.loads(p.read_text(encoding="utf-8")) if _id(bid) and p.exists() else None


def _write(root, b: dict) -> None:
    d = _dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{b['id']}.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")


def list_boards(root) -> list[dict]:
    d = _dir(root)
    out = []
    for p in d.glob("*.json") if d.exists() else []:
        try:
            b = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        out.append({k: b.get(k) for k in ("id", "name", "version", "created_by", "updated_by", "updated_at")})
    return sorted(out, key=lambda b: b.get("updated_at") or "", reverse=True)


def get(root, bid: str) -> dict:
    b = _load(root, bid)
    if not b:
        raise BoardError("That diagram was deleted.", 404)
    return b


def save(root, me: str, body: dict) -> dict:
    name = str(body.get("name") or "").strip()[:60] or "Untitled diagram"
    data = clean(body.get("data") or {})
    bid = _id(body.get("id"))
    if not bid:
        if len(list_boards(root)) >= MAX_BOARDS:
            raise BoardError(f"A group can keep {MAX_BOARDS} diagrams. Delete one first.", 403)
        b = {"id": secrets.token_urlsafe(5).replace("-", "x").replace("_", "x"), "name": name, "data": data, "version": 1,
             "created_by": me, "updated_by": me, "updated_at": _now()}
        _write(root, b)
        team.log_activity(team.root(root), me, "group", f"drew a new diagram \u201c{name}\u201d on the Canvas", channel="general")
        return b
    cur = _load(root, bid)
    if not cur:
        raise BoardError("That diagram was deleted.", 404)
    if body.get("version") != cur["version"]:
        raise Conflict(f"{cur.get('updated_by')} changed this diagram while you were editing.", 409,
                       {"error": f"{cur.get('updated_by')} changed this diagram while you were editing.", "board": cur})
    cur.update(name=name, data=data, version=cur["version"] + 1, updated_by=me, updated_at=_now())
    _write(root, cur)
    return {k: cur[k] for k in ("id", "name", "version", "updated_by")}


def delete(root, me: str, bid: str, is_admin: bool) -> dict:
    cur = _load(root, bid)
    if not cur:
        raise BoardError("That diagram was already deleted.", 404)
    if not (is_admin or cur.get("created_by") == me):
        raise BoardError("Only admins or the person who made it can delete a diagram.", 403)
    (_dir(root) / f"{_id(bid)}.json").unlink()
    team.log_activity(team.root(root), me, "group", f"deleted the diagram \u201c{cur.get('name')}\u201d", channel="general")
    return {"ok": True}
