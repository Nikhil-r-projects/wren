"""Wren ↔ Scaffold: put Wren's hour-1 team plan into a shared Scaffold engine and read the team's state back.

Scaffold (github.com/Nikhil-r-projects/wren_close_team_connector-scaffold-) is the always-on team server:
every teammate's coding agent gets the same tasks, decisions and API contracts over MCP, and real diffs are
reported back. Wren's team mode is the file-based, works-offline version of the same idea. This module joins
them, using Scaffold's own conventions so one setup serves both tools:

  * binding   `.scaffold/project.json`  {version, project_id, engine_url}  — secret-free, committed
  * token     `SCAFFOLD_TOKEN` env, else `~/.config/scaffold/credentials.json` keyed by engine URL
              (written by `scaffold init`; Wren only reads it)

Commands: `wren team connect`, `wren team push`, `wren team pull`. Only frozen Scaffold routes are used:
GET/POST contracts, GET/POST tasks, POST decisions, GET members, GET coordination, POST recommendations/next.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BINDING = Path(".scaffold") / "project.json"
STATE = Path(".wren-team") / "scaffold.json"   # Wren-id → Scaffold-id map, so pushes are idempotent


class ScaffoldError(RuntimeError):
    pass


def config_dir() -> Path:
    if os.environ.get("SCAFFOLD_CONFIG_DIR"):
        return Path(os.environ["SCAFFOLD_CONFIG_DIR"])
    return Path.home() / ".config" / "scaffold"


def read_binding(root: Path) -> dict | None:
    p = root / BINDING
    if not p.exists():
        return None
    try:
        b = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return b if b.get("project_id") and b.get("engine_url") else None


def resolve(root: Path) -> dict:
    b = read_binding(root) or {}
    engine = (os.environ.get("SCAFFOLD_ENGINE_URL") or b.get("engine_url") or "").rstrip("/")
    project = (os.environ.get("SCAFFOLD_PROJECT_ID") or b.get("project_id") or "").strip()
    token = os.environ.get("SCAFFOLD_TOKEN", "").strip()
    if not token and engine:
        cred = config_dir() / "credentials.json"
        if cred.exists():
            try:
                token = (json.loads(cred.read_text(encoding="utf-8")).get("tokens") or {}).get(engine, "")
            except json.JSONDecodeError:
                token = ""
    return {"engine_url": engine, "project_id": project, "token": token, "binding": bool(b)}


def connect(root: Path, engine_url: str, project_id: str, name: str = "") -> Path:
    if not re.match(r"^https?://", engine_url or ""):
        raise ScaffoldError("engine URL must start with http:// or https://")
    if not re.match(r"^[0-9a-fA-F-]{32,36}$", project_id or ""):
        raise ScaffoldError("project id must be the Scaffold project UUID (Dashboard → Settings → Project ID)")
    p = root / BINDING
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"version": 1, "project_id": project_id, "engine_url": engine_url.rstrip("/")}
    if name:
        data["project_name"] = name
    old = read_binding(root) or {}
    data = {**old, **data}
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return p


class Client:
    def __init__(self, engine_url: str, token: str, project_id: str, opener=None, timeout: float = 15):
        if not engine_url or not project_id:
            raise ScaffoldError("not connected — run: wren team connect --engine <url> --project <id>")
        if not token:
            raise ScaffoldError("no Scaffold token — set SCAFFOLD_TOKEN (Dashboard → Projects → Tokens) "
                                "or run `scaffold init` once")
        self.base, self.token, self.pid, self.timeout = engine_url.rstrip("/"), token, project_id, timeout
        self.opener = opener or urllib.request.urlopen

    @classmethod
    def from_root(cls, root: Path, **kw) -> "Client":
        r = resolve(root)
        return cls(r["engine_url"], r["token"], r["project_id"], **kw)

    def call(self, method: str, path: str, body=None):
        url = self.base + path.replace("{pid}", self.pid)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
            "Accept": "application/json", "User-Agent": "wren-scaffold-link"})
        try:
            with self.opener(req, timeout=self.timeout) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read() or b"{}").get("detail", "")
            except (json.JSONDecodeError, AttributeError):
                pass
            hint = {401: "token rejected — mint a new PAT", 403: "you are not a member of this project (or role too low)",
                    404: "unknown project id", 429: "rate limited — try again in a minute",
                    503: "engine auth not configured (SUPABASE_URL / SUPABASE_JWT_SECRET)"}.get(e.code, "")
            raise ScaffoldError(f"{method} {path} → HTTP {e.code} {hint} {detail}".strip()) from None
        except (urllib.error.URLError, OSError) as e:
            raise ScaffoldError(f"can't reach the Scaffold engine at {self.base} ({e})") from None


def _state(root: Path) -> dict:
    p = root / STATE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"tasks": {}, "contracts": {}, "decision": None}


def _save_state(root: Path, st: dict) -> None:
    p = root / STATE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=2), encoding="utf-8")


def _due(plan: dict, due: str) -> str | None:
    m = re.search(r"by ([\d.]+)h", due or "")
    if not m:
        return None
    try:
        start = datetime.fromisoformat(plan["created"]).astimezone(timezone.utc)
    except (KeyError, ValueError):
        start = datetime.now(timezone.utc)
    return (start + timedelta(hours=float(m.group(1)))).strftime("%Y-%m-%dT%H:%M:%SZ")


def _schema(spec) -> dict:
    if isinstance(spec, dict):
        return {"type": "object", "properties": {k: {"type": str(v)} for k, v in spec.items()}}
    if isinstance(spec, str):
        return {"$ref": spec}
    return {}


def push(root: Path, plan: dict, client: Client) -> dict:
    """Idempotent: contracts are matched on METHOD+route, tasks on their Wren id; nothing is duplicated."""
    st = _state(root)
    out = {"contracts_created": 0, "contracts_existing": 0, "tasks_created": 0, "tasks_existing": 0,
           "owners_matched": 0, "decision": False, "warnings": []}
    existing = {(c["method"].upper(), c["route"]) for c in client.call("GET", "/projects/{pid}/contracts") or []}
    for e in plan["endpoints"]:
        key = (e["method"].upper(), e["path"])
        if key in existing:
            out["contracts_existing"] += 1
            continue
        c = client.call("POST", "/projects/{pid}/contracts", {
            "route": e["path"], "method": e["method"].upper(),
            "request_schema": _schema(e.get("request")), "response_schema": _schema(e.get("response"))})
        st["contracts"][f"{key[0]} {key[1]}"] = (c or {}).get("id")
        out["contracts_created"] += 1
    if not st.get("decision"):
        conv = "; ".join(f"{k}: {v}" for k, v in plan["conventions"].items())
        d = client.call("POST", "/projects/{pid}/decisions", {
            "text": f"Team contract v{plan.get('version', 1)} (from Wren): {conv}"[:2000],
            "reasoning": "Fixed in hour 1 so every teammate's agent builds matching halves (snake_case JSON, ISO dates, "
                         "one error shape, cursor pagination)."})
        st["decision"] = (d or {}).get("id")
        out["decision"] = True
    members = client.call("GET", "/projects/{pid}/members") or []
    by_name = {m["name"].strip().lower(): m["id"] for m in members if m.get("name")}
    have = {t["title"] for t in client.call("GET", "/projects/{pid}/tasks") or []}
    prio = {"fe-1": "high", "be-1": "high", "be-2": "urgent", "ml-1": "high", "pi-1": "high"}
    for who, tasks in plan.get("tasks", {}).items():
        owner = by_name.get(who.strip().lower())
        if owner:
            out["owners_matched"] += 1
        else:
            out["warnings"].append(f"{who} hasn't joined the Scaffold project yet — their tasks are unassigned")
        for t in tasks:
            title = f"[{t['id']}] {t['do']}"
            title = re.sub(r"`", "", title)[:200]
            if t["id"] in st["tasks"] or title in have:
                out["tasks_existing"] += 1
                continue
            body = {"title": title, "description": f"From Wren team plan ({who}, {t['due']}):\n{t['do']}",
                    "priority": prio.get(t["id"], "medium")}
            if owner:
                body["owner_id"] = owner
            due = _due(plan, t["due"])
            if due:
                body["due_at"] = due
            created = client.call("POST", "/projects/{pid}/tasks", body)
            st["tasks"][t["id"]] = (created or {}).get("id")
            out["tasks_created"] += 1
            if t.get("done") and st["tasks"][t["id"]]:
                client.call("PATCH", f"/projects/{{pid}}/tasks/{st['tasks'][t['id']]}", {"status": "done"})
    _save_state(root, st)
    return out


def pull(client: Client) -> dict:
    coord = client.call("GET", "/projects/{pid}/coordination") or {}
    nxt = client.call("POST", "/projects/{pid}/recommendations/next", {}) or {}
    return {"coordination": coord, "next": nxt, "markdown": render(coord, nxt)}


def render(coord: dict, nxt: dict) -> str:
    a = (nxt or {}).get("action") or {}
    lines = ["# Team (Scaffold)", ""]
    if a:
        lines += [f"**Next:** {a.get('title', a.get('kind', '?'))}"] + [f"- {r}" for r in a.get("reasons", [])[:3]] + [""]
    s = coord.get("task_states") or {}
    if s:
        lines.append("**Tasks:** " + " · ".join(f"{k.lower().replace('_', ' ')} {v}" for k, v in s.items() if v))
    c = coord.get("conflicts") or {}
    n_conf = sum(len(c.get(k) or []) for k in ("open_contract_conflicts", "contract_collisions", "task_overlaps"))
    if n_conf:
        lines.append(f"**⚠ {n_conf} conflict signal(s)** — contract collisions, overlaps or open contract conflicts")
        for x in (c.get("contract_collisions") or [])[:3]:
            lines.append(f"- two open tasks register `{x.get('method')} {x.get('route')}`")
        for x in (c.get("open_contract_conflicts") or [])[:3]:
            lines.append(f"- {x.get('description', '')[:140]}")
    who = coord.get("who_is_doing_what") or []
    if who:
        lines += ["", "**Who is doing what**"]
        for w in who:
            ts = ", ".join(t.get("title", "")[:50] for t in (w.get("open_tasks") or [])[:2]) or "free"
            lines.append(f"- {w.get('name')}: {ts}")
    rb = coord.get("blocked") or []
    if rb:
        lines += ["", "**Blocked**"] + [f"- {b['title'][:70]} — waiting on "
                                        + ", ".join(w['title'][:40] for w in b.get('waiting_on') or []) for b in rb[:4]]
    return "\n".join(lines)
