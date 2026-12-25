"""Team mode: 4–5 people, one repo, and it still runs as a whole when everyone pushes.

Why (docs/RESEARCH-WINNING.md, team section): about 1 in 5 merges conflict and conflicted code is ~2x as
bug-prone; the worst breaks are *semantic* — a renamed endpoint, `userId` vs `user_id`, a date format — which
git merges cleanly. Interviews at 11 companies found the hard part is knowing who a change affects and telling
them. So Wren:

  1. `wren team init`   writes the hour-1 contract: module owners (CODEOWNERS), one API contract (casing, dates,
                         error shape, ids, pagination), shared types, mocks, `.env.example`, and a step-by-step
                         procedure per teammate with exact file and function names.
  2. `wren team check`  scans the repo for drift against the contract (routes, fields, env vars, ports,
                         lockfiles, duplicate names, files edited outside your module, stale branches) and says
                         which teammate must change what. Runs as a pre-push hook and in CI.
  3. `wren team feature` / `announce` / `sync`  — when one person adds a feature, Wren works out the contract
                         change, tells the owners who must act, and every teammate (and their AI agent, via MCP and
                         AGENTS.md) sees it on their next sync. The feed lives in git, so no server is needed.
  4. `wren team claim` / `review` / `comment` / `post` / `board` / `activity`  — one task board shared by people AND
                         their AI coding agents (idea from ProBu, "your team and AI on the same page"). Tasks move
                         todo → doing → review → done; an agent can claim a task and post updates, but only a person
                         marks it done. Every step lands in `.wren-team/activity.jsonl`, a timeline everyone reads.

Everything is plain files in `.wren-team/` committed to the repo.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

TEAM_DIR = ".wren-team"

ROLES = {
    "frontend": {"paths": ["frontend/"], "does": "UI screens, API client, state, demo flow"},
    "backend": {"paths": ["backend/"], "does": "API routes, data models, database, auth"},
    "ml": {"paths": ["ml/"], "does": "model / AI pipeline behind one predict() function"},
    "mobile": {"paths": ["mobile/"], "does": "mobile app screens using the same API client contract"},
    "devops": {"paths": ["deploy/", ".github/", "docker-compose.yml"], "does": "deploy, CI, env, demo infra"},
    "pitch": {"paths": ["docs/", "pitch/", "README.md"], "does": "research, slides, demo script, video, README"},
    # agent projects (an AI agent team doing a chore unattended, e.g. overnight)
    "agents": {"paths": ["agents/"], "does": "the agent team: roles, prompts, tool calls, hand-offs between agents"},
    "integrations": {"paths": ["integrations/"], "does": "one client per outside tool the agents call (code host, coding agent, "
                     "quality scanner), each with a fake mode"},
    "reliability": {"paths": ["runner/"], "does": "the unattended loop: job queue, checkpoints, resume after a crash, run log"},
}
DEFAULT_ROLES = {"agents": ["agents", "integrations", "reliability", "pitch", "devops"]}

STACKS = {
    "react-fastapi": {
        "frontend": {"dir": "frontend/src", "lang": "ts", "api": "frontend/src/api/client.ts", "types": "frontend/src/api/types.ts",
                     "run": "cd frontend && npm install && npm run dev", "port": 5173},
        "backend": {"dir": "backend/app", "lang": "py", "api": "backend/app/main.py", "types": "backend/app/schemas.py",
                    "run": "cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000", "port": 8000},
        "ml": {"dir": "ml", "lang": "py", "api": "ml/predict.py", "run": "cd ml && python predict.py --selftest"},
    },
    "react-express": {
        "frontend": {"dir": "frontend/src", "lang": "ts", "api": "frontend/src/api/client.ts", "types": "frontend/src/api/types.ts",
                     "run": "cd frontend && npm install && npm run dev", "port": 5173},
        "backend": {"dir": "backend/src", "lang": "js", "api": "backend/src/routes.js", "types": "backend/src/schemas.js",
                    "run": "cd backend && npm install && npm run dev", "port": 8000},
        "ml": {"dir": "ml", "lang": "py", "api": "ml/predict.py", "run": "cd ml && python predict.py --selftest"},
    },
    "nextjs": {
        "frontend": {"dir": "app", "lang": "ts", "api": "lib/api.ts", "types": "lib/types.ts", "run": "npm install && npm run dev", "port": 3000},
        "backend": {"dir": "app/api", "lang": "ts", "api": "app/api", "types": "lib/types.ts", "run": "npm run dev", "port": 3000},
        "ml": {"dir": "ml", "lang": "py", "api": "ml/predict.py", "run": "cd ml && python predict.py --selftest"},
    },
    "agents": {
        "agents": {"dir": "agents", "lang": "py", "api": "agents/graph.py", "run": "python -m agents.graph --dry-run"},
        "integrations": {"dir": "integrations", "lang": "py", "api": "integrations/__init__.py",
                         "run": "python -m integrations --fake --selftest"},
        "reliability": {"dir": "runner", "lang": "py", "api": "runner/main.py", "types": "runner/job.py",
                        "run": "python -m runner.main --resume", "port": 8000},
    },
}

CONVENTIONS = {
    "json_casing": "snake_case",            # Zalando API guideline; pick ONE and enforce it
    "dates": "ISO 8601 / RFC 3339 strings in UTC, e.g. 2026-12-04T09:30:00Z",
    "ids": "string UUIDs (never auto-increment ints in JSON)",
    "errors": '{"error": {"code": "not_found", "message": "human readable"}} with the right HTTP status',
    "pagination": "?limit=20&cursor=<opaque>  → {\"items\": [...], \"next_cursor\": null}",
    "base_url": "/api",
    "money": "integer minor units (paise/cents) + currency code",
    "booleans": "is_/has_ prefix (is_verified)",
    "function_names": "python: snake_case verbs (create_report); ts: camelCase verbs (createReport); "
                      "React components PascalCase; one exported API function per endpoint, named after it",
}

STOP = set("a an the for of to and with in on by app application platform system tool smart ai using that "
           "which users user people help helps based real time realtime".split())


# ---------------------------------------------------------------- helpers
def root(path=None) -> Path:
    p = Path(path or os.getcwd()).resolve()
    for q in (p, *p.parents):
        if (q / ".git").exists() or (q / TEAM_DIR).exists():
            return q
    return p


def plan_path(path=None) -> Path:
    return root(path) / TEAM_DIR / "plan.json"


def load(path=None, raw: bool = False) -> dict | None:
    """The team plan as everyone sees it: plan.json (written once by init) + every change file + every
    teammate's status file. Nothing shared is rewritten after init, so four people pushing at once don't
    conflict: each change, feed entry and status lives in its own file."""
    pp = plan_path(path)
    if not pp.exists():
        return None
    base = json.loads(pp.read_text(encoding="utf-8"))
    return base if raw else effective(base, pp.parent.parent)


def save(plan: dict, path=None) -> Path:
    pp = plan_path(path)
    pp.parent.mkdir(parents=True, exist_ok=True)
    keep = {k: v for k, v in plan.items() if k not in ("status", "tasks", "unapplied_renames")}
    pp.write_text(json.dumps(keep, indent=2), encoding="utf-8")
    return pp


def write_atomic(f: Path, text: str) -> Path:
    """Readers on other processes never see a half-written team file."""
    import tempfile
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=f".{f.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as h:
            h.write(text)
        os.replace(tmp, f)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return f


COORD = ("changes", "status", "feed")   # the team files people publish; everything else in .wren-team/ is generated


def private_dir(r: Path) -> Path:
    """This machine's own team state (read cursors, a copy of main's team files). Never committed."""
    d = r / ".wren"
    d.mkdir(parents=True, exist_ok=True)
    gi = d / ".gitignore"
    old = gi.read_text(encoding="utf-8") if gi.exists() else "index.json\ncache/\n"
    if "team-*" not in old:
        gi.write_text(old + ("" if old.endswith("\n") else "\n") + "team-*\n", encoding="utf-8")
    return d


def snapshot_dir(r: Path) -> Path:
    return private_dir(r) / "team-main"


def _coord_files(r: Path, sub: str, pattern: str) -> dict[str, Path]:
    """name → file, from the checkout and from the last copy of origin/main's team files (the checkout wins).
    So a teammate on a task branch still sees claims and messages published to main."""
    out: dict[str, Path] = {}
    for base in (snapshot_dir(r) / TEAM_DIR / sub, r / TEAM_DIR / sub):
        if base.exists():
            out.update({f.name: f for f in base.glob(pattern)})
    return dict(sorted(out.items()))


def _read_obj(f: Path) -> dict | None:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None
    return d if isinstance(d, dict) else None


def _list(x) -> list:
    return x if isinstance(x, list) else []


_warned: set = set()


def _skipped(f: Path, part: str = "") -> None:
    """Say once which hand-broken team file (or part of one) is being ignored, so nobody wonders where it went."""
    key = f"{f}|{part}"
    if key not in _warned:
        _warned.add(key)
        what = f"broken {part} in" if part else "unreadable"
        print(f"wren: skipping {what} team file {f.name} ({f.parent.name}/) — fix or delete it", file=sys.stderr)


def _keep(f: Path, part: str, items: list, ok) -> list:
    good = [x for x in items if ok(x)]
    if len(good) != len(items):
        _skipped(f, part)
    return good


def _is_str(*xs) -> bool:
    return all(isinstance(x, str) and x for x in xs)


def changes(r: Path, plan_id: str = "") -> list[dict]:
    out = []
    for f in _coord_files(r, "changes", "*.json").values():
        ch = _read_obj(f)
        if not ch or not isinstance(ch.get("id"), str) or not isinstance(ch.get("ops", {}), dict):
            _skipped(f)  # unreadable or hand-broken file: skip it rather than stop the whole team
            continue
        if plan_id and ch.get("plan") != plan_id:
            continue  # belongs to an earlier plan that `wren team init` replaced (or predates plan ids)
        ops = ch.get("ops", {})
        for k in ("add_endpoints", "add_fields", "rename"):
            if k in ops and not isinstance(ops[k], list):
                _skipped(f, k)  # wrong shape: say which file instead of quietly treating it as empty
        if "actions" in ch and not isinstance(ch["actions"], list):
            _skipped(f, "actions")
        for k in ("task_id", "due", "from", "kind"):  # used as text (task ids, file names, labels)
            if k in ch and not isinstance(ch[k], str):
                _skipped(f, k)
                ch.pop(k)
        ch["ops"] = {
            "add_endpoints": _keep(f, "endpoint", _list(ops.get("add_endpoints")), lambda x: isinstance(x, dict)
                                   and _is_str(x.get("id"), x.get("method"), x.get("path"), x.get("owner"))
                                   and bool(re.fullmatch(EID, x["id"]))  # also a file name: no ../
                                   and isinstance(x.get("consumers"), list) and all(_is_str(c) for c in x["consumers"])
                                   and isinstance(x.get("request", {}), dict)),
            "add_fields": _keep(f, "field", _list(ops.get("add_fields")), lambda x: isinstance(x, dict)
                                and _is_str(x.get("name"), x.get("type"))),
            # [old, new] or [old, new, endpoint id]; the id keeps a reused path from catching the wrong endpoint
            "rename": _keep(f, "rename", _list(ops.get("rename")), lambda x: isinstance(x, list) and len(x) in (2, 3)
                            and _is_str(*x))}
        ch["actions"] = _keep(f, "action", _list(ch.get("actions")), lambda a: isinstance(a, list) and len(a) == 2
                              and all(isinstance(y, str) for y in a))
        out.append(ch)
    return out


def status_path(r: Path, name: str) -> Path:
    plan = load(r, raw=True) or {}
    m = member(plan, name)
    return r / TEAM_DIR / "status" / f"{m['handle'] if m else snake(name)}.json"


def _order(d: dict) -> tuple:
    """Which copy of a status file is newer: its edit counter first (bumped past every copy seen when saving),
    then its timestamp for files written before the counter existed."""
    rev = d.get("rev", 0)
    return (rev if isinstance(rev, int) and not isinstance(rev, bool) else 0, str(d.get("seen", "")))


def status_of(r: Path, name: str, plan_id: str = "", main_only: bool = False) -> dict:
    """The newer of the checkout's copy and main's copy (main wins a tie). main_only: main's copy alone."""
    fname = f"{snake(name)}.json"
    best, best_f = None, None
    places = [snapshot_dir(r) / TEAM_DIR / "status" / fname] + ([] if main_only else [r / TEAM_DIR / "status" / fname])
    for f in places:
        d = _read_obj(f) if f.exists() else None
        if d is None and f.exists():
            _skipped(f)
        if d and plan_id and d.get("plan", "") != plan_id:
            continue  # a copy from a replaced plan never outranks a copy of the current one
        if d and (best is None or _order(d) > _order(best)):  # a tie goes to main (listed first)
            best, best_f = d, f
    d = best or {}
    st = {"done": (_skipped(best_f, "done") or []) if best and "done" in d and not isinstance(d["done"], list) else
          _keep(best_f, "done", _list(d.get("done")), lambda x: isinstance(x, str) and x) if best else [],
          "claims": (_skipped(best_f, "claims") or []) if best and "claims" in d and not isinstance(d["claims"], list) else
          _keep(best_f, "claim", _list(d.get("claims")), lambda c: isinstance(c, dict)
                          and isinstance(c.get("what"), str) and isinstance(c.get("task", ""), str)
                          and isinstance(c.get("owner", ""), str) and isinstance(c.get("t", ""), str)) if best else [],
          "review": _keep(best_f, "review", _list(d.get("review")), lambda x: isinstance(x, str) and x) if best else [],
          "review_agent": {k: v for k, v in d.get("review_agent", {}).items() if isinstance(k, str) and isinstance(v, str)}
          if best and isinstance(d.get("review_agent"), dict) else {},
          "rev": _order(d)[0],
          "agent": d.get("agent", "") if isinstance(d.get("agent", ""), str) else "", "seen": str(d.get("seen", "")),
          "plan": d.get("plan", "")}
    if plan_id and st["plan"] != plan_id:  # records from a plan that was replaced, or from before plan ids
        st.update(done=[], claims=[], review=[])
    return st


class _Locked:
    """One read-modify-write of a member's status at a time on this machine (lock file in .wren/)."""

    def __init__(self, r: Path, name: str):
        self.f = private_dir(r) / f"team-lock-{snake(name)}"

    def __enter__(self):
        deadline = time.time() + 15
        while True:
            try:
                os.close(os.open(self.f, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.f.stat().st_mtime > 60:  # left behind by a crashed run
                        self.f.unlink()
                        continue
                except OSError:
                    continue
                if time.time() > deadline:
                    raise ValueError(f"another wren command is updating {self.f.name[10:]}'s status — try again")
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            self.f.unlink()
        except OSError:
            pass


def _restore_parked_status(r: Path, name: str) -> None:
    rel = f"{TEAM_DIR}/status/{snake(name)}.json"
    if (_parking(r) / rel).exists() and _unpark(r, [rel]):  # newer copy (by rev) stays; the other goes to team-kept/
        raise ValueError(f"couldn't restore your parked status ({_parking(r) / rel}) — nothing was changed. Free up "
                         "disk space or fix permissions under .wren/, then try again")


def update_status(r: Path, name: str, change) -> dict:
    """Read your status, apply change(st) and save — under a lock, so two commands can't lose each other's edit."""
    with _Locked(r, name):
        _restore_parked_status(r, name)  # a killed sync may hold your newest status: build on it, not past it
        st = status_of(r, name, (load(r, raw=True) or {}).get("plan_id", ""))
        out = change(st)
        save_status(r, name, st)
        return out if out is not None else st


def save_status(r: Path, name: str, st: dict) -> Path:
    f = r / TEAM_DIR / "status" / f"{snake(name)}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    st = {k: v for k, v in st.items() if k not in ("seen", "rev")}
    st["plan"] = (load(r, raw=True) or {}).get("plan_id", "")
    parked = _parking(r) / TEAM_DIR / "status" / f.name  # a copy a killed sync left parked counts too
    revs = [_order(_read_obj(x) or {})[0] for x in (f, snapshot_dir(r) / TEAM_DIR / "status" / f.name, parked)
            if x.exists()]
    st["rev"] = max(revs, default=0) + 1  # newer than every copy this edit was based on
    t = time.time()
    st["seen"] = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"
    return write_atomic(f, json.dumps(st, indent=2))


def _replay_renames(plan: dict, pending: list) -> None:
    """Apply every waiting rename that can apply now; a rename of a path an earlier rename creates waits for it."""
    progress = True
    while pending and progress:  # a rename of a path an earlier rename creates waits for that rename
        progress = False
        for rn in list(pending):
            if any(norm_path(e["path"]) == norm_path(rn[1]) for e in plan["endpoints"]):
                continue  # target taken (maybe by a rename still waiting): never merge two endpoints into one path
            hit = [e for e in plan["endpoints"] if norm_path(e["path"]) == norm_path(rn[0])
                   and (len(rn) < 3 or e["id"] in rn[2].split(","))]
            for e in hit:
                e["path"] = rn[1]
            if hit:
                pending.remove(rn)
                progress = True


def effective(base: dict, r: Path) -> dict:
    plan = copy.deepcopy(base)
    legacy = plan.pop("tasks", {}) or {}
    pid = base.get("plan_id", "")
    chs = changes(r, pid)
    pending: list[list] = []
    for ch in chs:
        ops = ch.get("ops", {})
        pending += list(ops.get("rename", []))
        have = {e["id"] for e in plan["endpoints"]}
        plan["endpoints"] += [e for e in ops.get("add_endpoints", []) if isinstance(e, dict) and e.get("id") not in have
                              and {"method", "path"} <= set(e)]
        plan.setdefault("entity", {"fields": []})
        names = {f["name"] for f in plan["entity"]["fields"]}
        plan["entity"]["fields"] += [f for f in ops.get("add_fields", []) if isinstance(f, dict) and f.get("name") not in names]
        _replay_renames(plan, pending)  # after this change's additions: a rename may target a just-added endpoint
    plan["unapplied_renames"] = [f"{rn[0]} → {rn[1]}" for rn in pending]
    plan["version"] = base.get("version", 1) + len(chs)
    tasks = make_tasks(plan, STACKS.get(plan["stack"], STACKS["react-fastapi"])) if plan.get("stack") else {}
    for m in plan["members"]:
        tasks.setdefault(m["name"], [])
    done_ids: dict[str, set] = {}
    for name, ts in legacy.items():  # plans written by older Wren kept tasks (and done flags) inside plan.json
        have = {t["id"] for t in tasks.get(name, [])}
        tasks.setdefault(name, []).extend(dict(t) for t in ts if t["id"] not in have)
        done_ids.setdefault(name, set()).update(t["id"] for t in ts if t.get("done"))
    for ch in chs:
        prefix = "asg" if ch.get("kind") == "assign" else "feat"
        for i, (who, what) in enumerate(ch.get("actions", []), 1):
            if not plan.get("stack") and isinstance(who, str):  # a web-app group: keep a leaver's tasks on the board
                tasks.setdefault(who, [])
            if who in tasks and isinstance(what, str):
                tid = ch.get("task_id") if prefix == "asg" and ch.get("task_id") else f"{prefix}-{ch['id']}-{i}"
                tasks[who].append({"id": tid, "due": ch.get("due") or "next merge", "do": what, "done": False,
                                   "from": ch.get("from", "")})
    for ch in chs:  # board edits from the web app: hand a task to someone else, or delete it
        tid = ch.get("task_id")
        if ch.get("kind") not in ("move_task", "delete_task") or not tid:
            continue
        hit = [(o, t) for o, ts in tasks.items() for t in ts if t["id"] == tid]
        for o, t in hit:
            tasks[o].remove(t)
            if ch["kind"] == "move_task" and isinstance(ch.get("to"), str) and ch["to"] in tasks:
                tasks[ch["to"]].append(t)
    plan["status"] = {}
    for m in plan["members"]:
        st = status_of(r, m["name"], pid)
        plan["status"][m["name"]] = st
        done = done_ids.get(m["name"], set()) | set(st["done"])
        for t in tasks.get(m["name"], []):
            t["done"] = t["id"] in done
    held = {}  # task id -> (who, agent, status) from everyone's status file
    for name, st in plan["status"].items():
        for c in st["claims"]:
            if c.get("task"):
                held[c["task"]] = (name, c.get("agent") or "", "doing")
        for tid in st.get("review", []):
            held[tid] = (name, st.get("review_agent", {}).get(tid, ""), "review")
    for ts in tasks.values():
        for t in ts:
            if t["done"]:
                t["status"] = "done"
            elif t["id"] in held:
                who, agent, state = held[t["id"]]
                t.update(status=state, claimed_by=who)
                if agent:
                    t["agent"] = agent
            else:
                t["status"] = "todo"
    plan["tasks"] = tasks
    return plan


def snake(s: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


EID = r"[a-z_][a-z0-9_]{0,80}"   # endpoint ids are also file names (mocks/<id>.json): no ../, bounded length


def endpoint_id(s: str, default: str = "new_endpoint", tag: bool = False, key: str = "") -> str:
    """An endpoint id that change files will accept when they are read back (see EID). When the name had to be
    shortened or prefixed (or tag=True), a short hash of the full input keeps two different paths from sharing an id."""
    base = snake(s) or default
    e = base if re.match(r"[a-z_]", base) else "ep_" + base
    if tag or e != base or len(e) > 81:
        h = hashlib.sha1((key or s).encode("utf-8")).hexdigest()[:8]  # key: the full path, when one exists
        e = f"{e[:72].rstrip('_')}_{h}"
    return e


def camel(s: str) -> str:
    p = snake(s).split("_")
    return p[0] + "".join(w.title() for w in p[1:])


def pascal(s: str) -> str:
    return "".join(w.title() for w in snake(s).split("_"))


def git(*args, cwd=None) -> str:
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def parse_members(spec: str, stack: str = "react-fastapi") -> list[dict]:
    """'Asha:frontend, Ravi:backend, Meera:ml, Kiran:pitch' (role optional; defaults by order)."""
    default_roles = DEFAULT_ROLES.get(stack, ["frontend", "backend", "ml", "pitch", "devops"])
    out = []
    for i, part in enumerate(x.strip() for x in (spec or "").split(",") if x.strip()):
        name, _, role = part.partition(":")
        role = (role or default_roles[min(i, len(default_roles) - 1)]).strip().lower()
        if role not in ROLES:
            role = "frontend" if "front" in role or "ui" in role else "backend" if "back" in role or "api" in role else \
                "ml" if role in ("ai", "data", "model") else "agents" if "agent" in role else \
                "integrations" if "integrat" in role or "tool" in role else \
                "reliability" if role in ("runner", "infra", "sre", "ops-runner") or "reliab" in role else \
                "devops" if role in ("ci", "ops", "quality") else "pitch"
        h = snake(name)
        if not h:
            raise ValueError(f"teammate name {name!r} has no letters or digits")
        mine = {h, name.strip().lower()}
        if any(mine & {x["handle"], x["name"].lower()} for x in out):  # 'Anne-Marie'/'Anne Marie', 'MeeraK'/'meerak'
            raise ValueError(f"two teammates can't be told apart ({name.strip()!r}) — give them distinct names")
        out.append({"name": name.strip(), "role": role, "handle": h})
    return out or [{"name": "You", "role": "backend", "handle": "you"}]


def entity_from(idea: str) -> str:
    """Main noun the product revolves around (reports, orders, posts…). Heuristic; edit plan.json to override."""
    nouns = ["report", "order", "booking", "ticket", "post", "listing", "request", "complaint", "event", "task",
             "appointment", "patient", "farm", "crop", "shipment", "issue", "alert", "donation", "ride", "course",
             "quiz", "claim", "case", "job", "review", "trip", "item", "product", "note", "document", "reading"]
    words = re.findall(r"[a-z]+", idea.lower())
    for w in words:
        if w.rstrip("s") in nouns:
            return w.rstrip("s")
    for w in words:
        if w not in STOP and len(w) > 3:
            return w.rstrip("s")
    return "item"


# ---------------------------------------------------------------- 1. init: the hour-1 plan
def _cadence(hours: float) -> dict:
    """Merge rhythm that fits the event: a 24h sprint merges every 2h, a 6-day online hackathon every 4h."""
    long = hours > 36
    return {"branches": "short-lived: <handle>/<task-id> (e.g. asha/fe-2)", "merge_every_hours": 4 if long else 2,
            "max_branch_age_hours": 12 if long else 4, "freeze_at": round(hours * 0.8, 1)}


MUST_ROLE_WORDS = [
    ("devops", r"sonar|quality gate|\bci\b|lint|coverage|deploy|pipeline"),
    ("reliability", r"restart|resume|plug|crash|unattended|uptime|checkpoint|\blog\b|hours? of|overnight|long run"),
    ("pitch", r"video|demo|slides|readme|pitch|submission|write-?up|blog|deck"),
    ("integrations", r"integrat|api key|sdk|webhook|github|coding agent"),
    ("agents", r"\bagents?\b|framework|orchestr|prompt|llm|multi-agent"),
    ("frontend", r"\bui\b|screen|dashboard|frontend"),
    ("backend", r"endpoint|database|backend|auth"),
    ("ml", r"model|dataset|accuracy|predict"),
]


def plan_must(items: list[str], members: list[dict]) -> list[dict]:
    """Hackathon must-haves ("Sonar gate@Ravi, 3-min video") → one owner each, so nothing that qualifies you is orphaned."""
    out, load_ = [], {m["name"]: 0 for m in members}
    for i, raw in enumerate((x.strip() for x in items if x and x.strip()), 1):
        what, _, who = raw.partition("@")
        owner = next((m["name"] for m in members if who and m["name"].lower() == who.strip().lower()), None)
        if not owner:
            for role, pat in MUST_ROLE_WORDS:
                if re.search(pat, what, re.I):
                    owner = next((m["name"] for m in members if m["role"] == role), None)
                    if owner:
                        break
        owner = owner or min(load_, key=lambda n: load_[n])
        load_[owner] = load_.get(owner, 0) + 1
        out.append({"id": f"must-{i}", "what": what.strip(), "owner": owner})
    return out


DUE_RE = re.compile(r"by (\d+(?:\.\d+)?)h")
MAX_DUE_HOURS = 24 * 30


def due_hours(due: str) -> float | None:
    m = DUE_RE.search(due if isinstance(due, str) else "")
    if not m:
        return None
    h = float(m.group(1))
    return h if h <= MAX_DUE_HOURS else None


def due_clock(plan: dict, due: str) -> str:
    """'by 8.6h' → 'Thu 17 Dec 21:10' using the plan's start time; '' if unknown."""
    h = due_hours(due)
    if h is None:
        return ""
    try:
        start = time.mktime(time.strptime(plan.get("created", ""), "%Y-%m-%dT%H:%M:%S"))
        return time.strftime("%a %d %b %H:%M", time.localtime(start + h * 3600))
    except (ValueError, OverflowError, OSError, TypeError):
        return ""


def make_plan(idea: str, members: list[dict], stack: str = "react-fastapi", hours: int = 24,
              must: list[str] | None = None) -> dict:
    if stack == "agents":
        plan = make_agent_plan(idea, members, hours)
        plan["must"] = plan_must(must or [], members)
        plan["tasks"] = make_tasks(plan, STACKS["agents"])
        return plan
    st = STACKS.get(stack, STACKS["react-fastapi"])
    ent = entity_from(idea)
    E, plural = pascal(ent), snake(ent) + "s"
    roles = {m["role"] for m in members}
    fields = [
        {"name": "id", "type": "string", "note": "uuid"},
        {"name": "title", "type": "string"},
        {"name": "description", "type": "string"},
        {"name": "status", "type": "string", "note": "open | in_progress | done"},
        {"name": "created_at", "type": "datetime"},
        {"name": "created_by", "type": "string", "note": "user id"},
    ]
    if re.search(r"\b(map|location|gps|road|pothole|near|city|route)\b", idea, re.I):
        fields += [{"name": "lat", "type": "number"}, {"name": "lng", "type": "number"}]
    if "ml" in roles:
        fields += [{"name": "score", "type": "number", "note": "0..1 from ml.predict"}, {"name": "label", "type": "string"}]
    endpoints = [
        {"id": "health", "method": "GET", "path": "/api/health", "response": {"ok": "boolean"}},
        {"id": f"list_{plural}", "method": "GET", "path": f"/api/{plural}", "query": ["limit", "cursor"],
         "response": {"items": f"{E}[]", "next_cursor": "string|null"}},
        {"id": f"create_{ent}", "method": "POST", "path": f"/api/{plural}",
         "request": {f["name"]: f["type"] for f in fields if f["name"] in ("title", "description", "lat", "lng")},
         "response": E},
        {"id": f"get_{ent}", "method": "GET", "path": f"/api/{plural}/{{id}}", "response": E},
        {"id": f"update_{ent}_status", "method": "PATCH", "path": f"/api/{plural}/{{id}}",
         "request": {"status": "string"}, "response": E},
    ]
    if "ml" in roles:
        endpoints.append({"id": "predict", "method": "POST", "path": "/api/predict",
                          "request": {"text": "string", "image_url": "string|null"},
                          "response": {"score": "number", "label": "string", "explanation": "string"}})
    for e in endpoints:
        e["owner"] = "backend"
        e["consumers"] = [r for r in ("frontend", "mobile") if r in roles] or ["frontend"]
    modules = []
    for m in members:
        r = m["role"]
        info = st.get(r, {})
        paths = [info["dir"] + "/"] if info.get("dir") else ROLES[r]["paths"]
        modules.append({"name": r, "owner": m["name"], "paths": paths, "does": ROLES[r]["does"]})
    plan = {
        "version": 1, "idea": idea, "stack": stack, "hours": hours, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "members": members, "modules": modules, "entity": {"name": E, "fields": fields},
        "endpoints": endpoints, "conventions": CONVENTIONS,
        "env": [{"name": {"nextjs": "NEXT_PUBLIC_API_BASE_URL"}.get(stack, "VITE_API_BASE_URL"), "used_by": ["frontend"], "example": f"http://localhost:{st['backend']['port']}"},
                {"name": "DATABASE_URL", "used_by": ["backend"], "example": "sqlite:///./dev.db"},
                {"name": "ALLOWED_ORIGINS", "used_by": ["backend"], "example": f"http://localhost:{st['frontend']['port']}"}],
        "ports": {"frontend": st["frontend"]["port"], "backend": st["backend"]["port"]},
        "git": _cadence(hours), "must": plan_must(must or [], members),
    }
    if "ml" in roles:
        plan["env"].append({"name": "MODEL_PATH", "used_by": ["ml", "backend"], "example": "ml/model.onnx"})
    plan["tasks"] = make_tasks(plan, st)
    return plan

def make_agent_plan(idea: str, members: list[dict], hours: int) -> dict:
    """Plan for an agent project: the shared contract is the Job the agents hand each other, the run log and a
    small status API the demo reads, not a CRUD app."""
    roles = {m["role"] for m in members}
    api_role = "reliability" if "reliability" in roles else members[0]["role"]
    fields = [
        {"name": "id", "type": "string", "note": "uuid"},
        {"name": "kind", "type": "string", "note": "the chore, e.g. issue_triage | flaky_test | dependency_update"},
        {"name": "target", "type": "string", "note": "repo, issue or file the job works on"},
        {"name": "status", "type": "string", "note": "queued | running | needs_review | done | failed"},
        {"name": "attempt", "type": "number", "note": "1.. ; resume continues the same attempt"},
        {"name": "agent", "type": "string", "note": "which agent holds it now"},
        {"name": "checkpoint", "type": "string", "note": "last finished step, so a restart resumes here"},
        {"name": "started_at", "type": "datetime"},
        {"name": "finished_at", "type": "datetime"},
        {"name": "result_url", "type": "string", "note": "PR / comment / report link"},
    ]
    endpoints = [
        {"id": "health", "method": "GET", "path": "/api/health", "response": {"ok": "boolean"}},
        {"id": "list_jobs", "method": "GET", "path": "/api/jobs", "query": ["limit", "cursor", "status"],
         "response": {"items": "Job[]", "next_cursor": "string|null"}},
        {"id": "get_job", "method": "GET", "path": "/api/jobs/{id}", "response": "Job"},
        {"id": "list_runs", "method": "GET", "path": "/api/runs", "response": {"items": "Run[]"},
         "note": "one run = one unattended session; read from the run log"},
    ]
    for e in endpoints:
        e["owner"] = api_role
        e["consumers"] = sorted(roles & {"pitch", "agents", "frontend"}) or ["pitch"]
    st = STACKS["agents"]
    modules = []
    for m in members:
        info = st.get(m["role"], {})
        paths = [info["dir"] + "/"] if info.get("dir") else ROLES[m["role"]]["paths"]
        modules.append({"name": m["role"], "owner": m["name"], "paths": paths, "does": ROLES[m["role"]]["does"]})
    return {
        "version": 1, "idea": idea, "stack": "agents", "hours": hours, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "members": members, "modules": modules, "entity": {"name": "Job", "fields": fields}, "endpoints": endpoints,
        "conventions": {**{k: v for k, v in CONVENTIONS.items() if k not in ("money", "pagination")},
                        "run_log": "one JSON object per line: {ts, run_id, job_id, agent, step, action, result, ms}",
                        "checkpoints": "write after every finished step; never hold state only in memory",
                        "agent_io": "agents take a Job and return a Job; no agent edits another agent's prompt file"},
        "env": [{"name": "GITHUB_TOKEN", "used_by": ["integrations"], "example": "ghp_xxx (fine-grained, one repo)"},
                {"name": "SONAR_TOKEN", "used_by": ["devops", "integrations"], "example": "squ_xxx"},
                {"name": "SONAR_HOST_URL", "used_by": ["devops", "integrations"], "example": "https://sonarcloud.io"},
                {"name": "LLM_API_KEY", "used_by": ["agents"], "example": ""},
                {"name": "RUN_LOG_PATH", "used_by": ["reliability"], "example": "logs/run.jsonl"},
                {"name": "CHECKPOINT_DIR", "used_by": ["reliability"], "example": ".checkpoints"}],
        "ports": {"status_api": 8000},
        "git": _cadence(hours),
    }


def make_tasks(plan: dict, st: dict) -> dict:
    E = plan["entity"]["name"]
    ent = snake(E)
    eps = plan["endpoints"]
    h = plan["hours"]
    t = lambda frac: f"by {round(h * frac, 1)}h"  # noqa: E731
    out = {}
    for m in plan["members"]:
        r, steps = m["role"], []
        fe, be, ml = st.get("frontend", {}), st.get("backend", {}), st.get("ml", {})
        if r == "frontend":
            steps = [
                ("fe-1", t(0.06), f"Create `{fe.get('types')}` from `.wren-team/contract.ts` (copy, don't retype). Types: `{E}`, `Page<T>`, `ApiError`."),
                ("fe-2", t(0.1), f"Write `{fe.get('api')}` with ONE function per endpoint: " +
                 ", ".join(f"`{camel(e['id'])}()`" for e in eps) + f". Read `{plan['env'][0]['name']}` from env. Until the backend is up, "
                 "return data from `.wren-team/mocks/` (flag `USE_MOCKS=true`)."),
                ("fe-3", t(0.35), f"Screens: `{E}List`, `{E}Form`, `{E}Detail` — call only the client functions, never `fetch` directly."),
                ("fe-4", t(0.45), "Switch `USE_MOCKS=false`, run against the real backend, fix only your side; anything the API "
                 "lacks → `wren team feature \"…\"` (don't invent fields)."),
                ("fe-5", t(0.65), "Empty, loading and error states (show `error.message`). Feature freeze after this."),
                ("fe-6", t(0.8), "Polish the demo path; record a backup screen video."),
            ]
        elif r == "backend":
            steps = [
                ("be-1", t(0.06), f"Create `{be.get('types')}` from `.wren-team/contract.py` (`{E}`, `{E}Create`, `ApiError`)."),
                ("be-2", t(0.1), f"Stub EVERY route in `{be.get('api')}` returning the mock JSON from `.wren-team/mocks/` so the "
                 f"frontend can integrate in hour 1: " + ", ".join(f"`{e['method']} {e['path']}` → `{e['id']}()`" for e in eps) + "."),
                ("be-3", t(0.15), "CORS from `ALLOWED_ORIGINS`, error handler that returns the contract error shape, `/api/health`."),
                ("be-4", t(0.4), f"Real storage for `{ent}` (sqlite is fine). Keep response keys exactly as the contract (snake_case)."),
                ("be-5", t(0.45), "Call `ml.predict()` behind `/api/predict` (if there is an ML teammate) — import, don't copy."),
                ("be-6", t(0.65), "Seed realistic demo data; feature freeze."),
            ]
        elif r == "ml":
            steps = [
                ("ml-1", t(0.06), f"Create `{ml.get('api')}` with `predict(text: str, image_url: str | None = None) -> dict` returning "
                 "`{\"score\": float, \"label\": str, \"explanation\": str}` — a hard-coded stub first, so backend can wire it."),
                ("ml-2", t(0.3), "Get the real dataset loaded; write the hit rate on 20 messy real samples into `ml/RESULTS.md`."),
                ("ml-3", t(0.5), "Replace the stub with the real model behind the SAME signature. No signature change without "
                 "`wren team announce`."),
                ("ml-4", t(0.65), "Fallback: if the model fails or is slow (>2s), return the stub answer with `label: \"unknown\"`."),
            ]
        elif r == "mobile":
            steps = [("mo-1", t(0.1), "Generate the API client from `.wren-team/openapi.yaml`; same function names as the web client."),
                     ("mo-2", t(0.5), "Build the one core flow on a real phone."), ("mo-3", t(0.65), "Feature freeze; record demo.")]
        elif r == "agents":
            steps = [
                ("ag-1", t(0.04), "Write `agents/graph.py`: one function per agent (e.g. planner → worker → reviewer). Each takes a "
                 f"`{E}` (see `.wren-team/contract.py`) and returns a `{E}`. Stub them to return a fixed result first so the "
                 "runner can wire the loop today."),
                ("ag-2", t(0.25), "Make ONE chore work end to end on a real repo (e.g. triage 5 real issues). Save the prompts and "
                 "outputs as evidence."),
                ("ag-3", t(0.45), "Reviewer agent: rejects a change that fails tests or the quality gate, retries at most N times, then "
                 f"sets `{E}.status = \"failed\"` with the reason. No silent loops."),
                ("ag-4", t(0.6), "Guards: max time and tokens per job, and stop-and-ask instead of guessing on risky actions."),
            ]
        elif r == "integrations":
            steps = [
                ("in-1", t(0.05), "`integrations/`: one client per outside tool, one function per call, each with `fake=True` that "
                 "returns a recorded response, so agents and runner can work before keys arrive."),
                ("in-2", t(0.25), "Real calls with keys from env (see `.env.example`): timeouts, retry with backoff, rate limits."),
                ("in-3", t(0.4), "Record 3 real responses per tool into `.wren-team/mocks/` for tests and the demo."),
            ]
        elif r == "reliability":
            steps = [
                ("re-1", t(0.05), f"`runner/main.py`: loop that takes queued `{E}`s, calls the agents, and writes every step as one "
                 "JSON line to `RUN_LOG_PATH` (format in TEAM.md conventions)."),
                ("re-2", t(0.25), "Checkpoint after each step to `CHECKPOINT_DIR`; `--resume` continues the job that was running. "
                 "Test it: kill -9 mid-job, restart, the same job finishes (pull-the-plug test)."),
                ("re-3", t(0.45), "Unattended 1h rehearsal, fix what broke, then start the full long run early (not on the last "
                 "night). Keep the log file."),
                ("re-4", t(0.6), "Status API from the run log: " + ", ".join(f"`{e['method']} {e['path']}`" for e in eps) + "."),
            ]
        elif r == "devops" and plan.get("stack") == "agents":
            steps = [("op-1", t(0.05), "CI on every push: tests + the quality scan; the build fails when the quality gate fails."),
                     ("op-2", t(0.1), "Secrets only in CI/env (never in git); `.env.example` lists every key."),
                     ("op-3", t(0.4), "A machine for the long run that won't sleep or reboot, plus an alert if the run log goes "
                      "quiet for 15 min.")]
        elif r == "devops":
            steps = [("op-1", t(0.08), "Deploy skeletons of frontend + backend (free tiers) and paste URLs in README."),
                     ("op-2", t(0.1), "CI: run `wren team check --strict` + tests on every push."),
                     ("op-3", t(0.7), "Make the demo environment boring: seeded data, no cold starts, backup video.")]
        else:  # pitch
            steps = [("pi-1", t(0.1), "One-sentence what-it-is + who it's for, agreed by the team (judges remember this line)."),
                     ("pi-2", t(0.3), "Run `wren decide` / `wren research` and put 3 sourced numbers in the deck."),
                     ("pi-3", t(0.6), "Demo script that follows the exact API flow; keep it under 3 minutes."),
                     ("pi-4", t(0.85), "Rehearse 3×; record the fallback video; README with run steps.")]
        out[m["name"]] = [{"id": i, "due": d, "do": x, "done": False} for i, d, x in steps]
    for mu in plan.get("must", []):  # hackathon must-haves: each one is a task with a single owner
        if mu["owner"] in out:
            out[mu["owner"]].append({"id": mu["id"], "due": t(0.9), "do": f"Must-have to qualify: {mu['what']}", "done": False})
    return out


def openapi_yaml(plan: dict) -> str:
    E = plan["entity"]["name"]
    tmap = {"string": "string", "number": "number", "boolean": "boolean", "datetime": "string"}
    lines = ["openapi: 3.0.3", f"info: {{title: \"{plan['idea'][:60]}\", version: \"1\"}}", "paths:"]
    by_path: dict[str, list] = {}
    for e in plan["endpoints"]:
        by_path.setdefault(e["path"], []).append(e)
    for path, eps in by_path.items():
        lines.append(f"  {path}:")
        for e in eps:
            lines += [f"    {e['method'].lower()}:", f"      operationId: {e['id']}", "      responses:",
                      "        '200': {description: ok}", "        default: {$ref: '#/components/responses/Error'}"]
    lines += ["components:", "  schemas:", f"    {E}:", "      type: object", "      properties:"]
    for f in plan["entity"]["fields"]:
        fmt = ", format: date-time" if f["type"] == "datetime" else ""
        lines.append(f"        {f['name']}: {{type: {tmap.get(f['type'], 'string')}{fmt}}}")
    lines += ["    ApiError:", "      type: object", "      properties:", "        error:", "          type: object",
              "          properties: {code: {type: string}, message: {type: string}}",
              "  responses:", "    Error: {description: error, content: {application/json: {schema: {$ref: '#/components/schemas/ApiError'}}}}"]
    return "\n".join(lines) + "\n"


def contract_ts(plan: dict) -> str:
    E = plan["entity"]["name"]
    tm = {"string": "string", "number": "number", "boolean": "boolean", "datetime": "string /* ISO 8601 UTC */"}
    body = "\n".join(f"  {f['name']}: {tm.get(f['type'], 'string')};" for f in plan["entity"]["fields"])
    fns = "\n".join(f"//   {camel(e['id'])}()  →  {e['method']} {e['path']}" for e in plan["endpoints"])
    return (f"// GENERATED by `wren team init` — the single source of truth. Change via `wren team feature`.\n"
            f"// JSON keys are snake_case on the wire. Do NOT convert to camelCase in the client.\n"
            f"export interface {E} {{\n{body}\n}}\n"
            f"export interface Page<T> {{ items: T[]; next_cursor: string | null }}\n"
            f"export interface ApiError {{ error: {{ code: string; message: string }} }}\n"
            f"// Client functions (one per endpoint, these exact names):\n{fns}\n")


def contract_py(plan: dict) -> str:
    E = plan["entity"]["name"]
    tm = {"string": "str", "number": "float", "boolean": "bool", "datetime": "str  # ISO 8601 UTC"}
    body = "\n".join(f"    {f['name']}: {tm.get(f['type'], 'str')}" for f in plan["entity"]["fields"])
    fns = "\n".join(f"#   {e['id']}()  ←  {e['method']} {e['path']}" for e in plan["endpoints"])
    return (f"# GENERATED by `wren team init` — the single source of truth. Change via `wren team feature`.\n"
            f"from typing import TypedDict, Optional, List\n\n\nclass {E}(TypedDict):\n{body}\n\n\n"
            f"class ApiErrorBody(TypedDict):\n    code: str\n    message: str\n\n\nclass ApiError(TypedDict):\n    error: ApiErrorBody\n\n"
            f"# Route handler functions (one per endpoint, these exact names):\n{fns}\n")


def mock_for(plan: dict) -> dict:
    sample = {"string": "example", "number": 0.5, "boolean": True, "datetime": "2026-12-04T09:30:00Z"}
    item = {f["name"]: sample.get(f["type"], "x") for f in plan["entity"]["fields"]}
    item["id"] = "7b0e6c1e-0000-4000-8000-000000000001"
    item["status"] = "queued" if plan.get("stack") == "agents" else "open"
    run = {"run_id": "run-0001", "started_at": "2026-12-04T22:00:00Z", "finished_at": None, "jobs_done": 3, "jobs_failed": 0,
           "log": "logs/run.jsonl"}
    return {f"{e['id']}.json": ({"items": [run]} if e["id"] == "list_runs" and plan.get("stack") == "agents" else
                                {"items": [item], "next_cursor": None} if e["id"].startswith("list_") else
                                {"ok": True} if e["id"] == "health" else
                                {"score": 0.82, "label": "high", "explanation": "stub"} if e["id"] == "predict" else item)
            for e in plan["endpoints"]}


def render_tasks(plan: dict, name: str) -> str:
    m = next(x for x in plan["members"] if x["name"] == name)
    mod = next((x for x in plan.get("modules", []) if x["owner"] == name), None)
    st = STACKS.get(plan.get("stack"), {}).get(m["role"], {}) if plan.get("stack") else {}
    lines = [f"# {name} — {m['role'] or 'member'}", ""]
    if mod:
        lines += [f"**You own:** {', '.join('`' + p + '`' for p in mod['paths'])} — {mod['does']}.",
                  "Edit files outside these only after `wren team announce` (Wren warns you at push).", ""]
    if st.get("run"):
        lines += [f"**Run:** `{st['run']}`", ""]
    lines += ["## Procedure", ""]
    for t in plan["tasks"].get(name, []):
        st_ = task_state(t)
        who = ""
        if st_ in ("doing", "review"):
            who = f" · {STATUS_LABEL[st_]}"
            if t.get("claimed_by"):
                who += f" by {t['agent'] + ' for ' if t.get('agent') else ''}{t['claimed_by']}"
        clock = due_clock(plan, t["due"]) if plan.get("endpoints") else ""
        lines.append(f"- [{STATUS_MARK[st_]}] **{t['id']}** ({t['due']}{' · ' + clock if clock else ''}) — {t['do']}{who}")
    if not plan.get("endpoints"):  # a group without a hackathon API contract (made in the web app)
        return "\n".join(lines) + "\n"
    lines += ["", "## Rules that keep the merge green",
              f"- Branch `{m['handle']}/<task-id>`, merge to main at least every {plan['git']['merge_every_hours']}h; never older than {plan['git']['max_branch_age_hours']}h.",
              f"- Starting something? `wren team claim <task-id> --me {name}` first: it stops you if a teammate is already on it.",
              f"- Give your AI agent `wren team prompt --me {name}` (or the `team_prompt` MCP tool) instead of a hand-written prompt.",
              "- Before every push: `wren team sync` then `wren team check` (the git hook does this for you).",
              "- Need something from another module? `wren team feature \"what you need\"` — never patch their files.",
              f"- Feature freeze at {plan['git']['freeze_at']}h."]
    return "\n".join(lines) + "\n"


def write_files(plan: dict, path=None) -> list[Path]:
    r = root(path)
    d = r / TEAM_DIR
    (d / "mocks").mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def w(p: Path, text: str, overwrite=True):
        if overwrite or not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            written.append(p)

    # generated views: on a merge conflict keep either side, `wren team sync` regenerates them from the source files
    w(d / ".gitattributes", "".join(f"{g} merge={MERGE_DRIVER}\n" for g in GENERATED_IN_TEAM_DIR))
    ga = r / ".gitattributes"
    old_ga = ga.read_text(encoding="utf-8") if ga.exists() else ""
    if MERGE_DRIVER not in old_ga:
        w(ga, old_ga + ("\n" if old_ga and not old_ga.endswith("\n") else "") +
          f"TEAM.md merge={MERGE_DRIVER}\n.github/CODEOWNERS merge={MERGE_DRIVER}\n")
    w(d / "feed" / "README.md", "One file per message. `wren team announce` / `feature` / `assign` add files here; "
      "`wren team sync` shows you the ones addressed to you.\n", overwrite=False)
    if not plan.get("endpoints"):  # a group without a hackathon API contract: task lists only
        for m in plan["members"]:
            w(d / "tasks" / f"{m['handle']}.md", render_tasks(plan, m["name"]))
        return written

    w(d / "openapi.yaml", openapi_yaml(plan))
    w(d / "contract.ts", contract_ts(plan))
    w(d / "contract.py", contract_py(plan))
    mocks = (d / "mocks").resolve()
    for name, body in mock_for(plan).items():
        target = (mocks / name).resolve()
        if target.parent != mocks:  # an endpoint id from a hand-edited plan.json must not write outside mocks/
            _skipped(d / "plan.json", f"endpoint id {name[:40]!r}")
            continue
        w(target, json.dumps(body, indent=2))
    conv = "\n".join(f"- **{k.replace('_', ' ')}:** {v}" for k, v in plan["conventions"].items())
    eps = "\n".join(f"| `{e['method']} {e['path']}` | `{e['id']}` | {e['owner']} | {', '.join(e['consumers'])} |" for e in plan["endpoints"])
    mods = "\n".join(f"| {m['name']} | {m['owner']} | {', '.join(m['paths'])} | {m['does']} |" for m in plan["modules"])
    w(r / "TEAM.md", f"# Team plan — {plan['idea']}\n\n_Generated by `wren team init` · stack `{plan['stack']}` · "
      f"{plan['hours']}h. Source of truth: `.wren-team/plan.json`._\n\n## Who owns what\n| Module | Owner | Paths | Does |\n|---|---|---|---|\n{mods}\n\n"
      f"## API contract\n| Endpoint | Function name | Owner | Consumers |\n|---|---|---|---|\n{eps}\n\n"
      + "".join(f"> ⚠ Rename not applied (its target path is taken): `{x}`\n" for x in plan.get("unapplied_renames", []))
      + ("\n" if plan.get("unapplied_renames") else "") + f"Types: `.wren-team/contract.ts`, "
      f"`.wren-team/contract.py` · OpenAPI: `.wren-team/openapi.yaml` · mocks: `.wren-team/mocks/`\n\n## Conventions (non-negotiable)\n{conv}\n\n"
      f"## Integration rhythm\n- Merge to main every {plan['git']['merge_every_hours']}h · branch age ≤ {plan['git']['max_branch_age_hours']}h · "
      f"freeze at {plan['git']['freeze_at']}h\n- Checkpoints: core flow end-to-end by {round(plan['hours'] * 0.4, 1)}h; "
      f"full demo by {round(plan['hours'] * 0.65, 1)}h\n\n" + must_md(plan) +
      "## Staying in sync\n- `wren team join --me <name> --agent \"<your AI agent>\"` once after cloning\n"
      "- `wren team board` — who is doing what right now, what's unclaimed, must-haves\n"
      "- `wren team claim <task-id>` before you start (blocks duplicate work) · `wren team done <task-id>` after\n"
      "- `wren team prompt` — a ready prompt for your AI agent for your next task\n"
      "- `wren team assign <name> \"<task>\"` — the lead hands out extra work\n\n## Per-person procedures\n" +
      "\n".join(f"- [{m['name']} ({m['role']})](.wren-team/tasks/{m['handle']}.md)" for m in plan["members"]) + "\n")
    for m in plan["members"]:
        w(d / "tasks" / f"{m['handle']}.md", render_tasks(plan, m["name"]))
    owners = "\n".join(f"/{p}  @{m['owner']}" for m in plan["modules"] for p in m["paths"])
    w(r / ".github" / "CODEOWNERS", "# GENERATED by wren team init — replace names with GitHub handles\n/.wren-team/  @"
      + " @".join(sorted({x['name'] for x in plan['members']})) + "\n" + owners + "\n")
    env = "\n".join(f"# used by: {', '.join(e['used_by'])}\n{e['name']}={e['example']}" for e in plan["env"])
    w(r / ".env.example", env + "\n", overwrite=False)
    agents_note = ("\n## Team contract (Wren)\nThis repo is built by a team. Before writing code that calls or serves an API, read "
                   "`.wren-team/contract.ts` / `.wren-team/contract.py` and `TEAM.md`. Use the exact function names and snake_case "
                   "JSON keys listed there. Only edit files in your module. If a change needs another module, run "
                   "`wren team feature \"<what>\"` (or the `team_feature` MCP tool) instead of editing their files. "
                   "Run `wren team check` before you finish.\n")
    for fname in ("AGENTS.md", "CLAUDE.md"):
        p = r / fname
        old = p.read_text(encoding="utf-8") if p.exists() else ""
        if "Team contract (Wren)" not in old:
            w(p, old + agents_note)
    board_note = ("\n## Task board (Wren)\nYou share the task board with the humans. Before starting a task run "
                  "`wren team claim <task-id> --agent \"<your name>\"` (or the `team_claim` MCP tool), post short progress "
                  "notes with `team_post`, and when you finish move it to review with `team_review` — never to done. "
                  "A teammate reviews and marks it done.\n")
    for fname in ("AGENTS.md", "CLAUDE.md"):
        p = r / fname
        old = p.read_text(encoding="utf-8") if p.exists() else ""
        if "Task board (Wren)" not in old:
            w(p, old + board_note)
    return written


MERGE_DRIVER = "wren-generated"
GENERATED_IN_TEAM_DIR = ["contract.ts", "contract.py", "openapi.yaml", "mocks/**", "tasks/**"]


def must_md(plan: dict) -> str:
    if not plan.get("must"):
        return ""
    done = {t["id"] for ts in plan.get("tasks", {}).values() for t in ts if t["done"]}
    rows = "\n".join(f"- [{'x' if m['id'] in done else ' '}] **{m['what']}** — {m['owner']}" for m in plan["must"])
    return f"## Must-haves to qualify\n{rows}\n\n"


def init(idea: str, members: str, stack: str = "react-fastapi", hours: int = 24, path=None,
         must: list[str] | None = None) -> tuple[dict, list[Path]]:
    base = make_plan(idea, parse_members(members, stack), stack, hours, must)
    base["plan_id"] = secrets.token_hex(4)  # status and change files from an older plan won't leak into this one
    r = root(path)
    pp = save(base, r)
    plan = load(r)
    return plan, [pp, *write_files(plan, r)]


# ---------------------------------------------------------------- 2. check: drift and conflict detection
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".dart", ".kt", ".java", ".go"}
SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "dist", "build", ".next", "__pycache__", TEAM_DIR, ".wren"}

ROUTE_PATTERNS = [
    re.compile(r"@(?:app|router|api|bp|blueprint)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)"),           # FastAPI/Flask
    re.compile(r"@(?:app|bp)\.route\(\s*[\"']([^\"']+)[\"'][^)]*methods=\[[\"'](\w+)"),                         # Flask methods=
    re.compile(r"\b(?:app|router|server)\.(get|post|put|patch|delete)\(\s*[\"'`]([^\"'`]+)"),                   # Express/Hono
]
CALL_PATTERNS = [
    re.compile(r"\bfetch\(\s*[`\"']([^`\"']*?/api/[^`\"'?]*)"),
    re.compile(r"\baxios\.(?:get|post|put|patch|delete)\(\s*[`\"']([^`\"']*?/api/[^`\"'?]*)"),
    re.compile(r"\b(?:api|client|http)\.(?:get|post|put|patch|delete)\(\s*[`\"']([^`\"']*?/[a-z][^`\"'?]*)"),
]
ENV_PATTERNS = [
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)"), re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.environ(?:\.get)?\(\s*[\"']([A-Z][A-Z0-9_]+)"), re.compile(r"os\.environ\[\s*[\"']([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.getenv\(\s*[\"']([A-Z][A-Z0-9_]+)"),
]
DEF_PATTERNS = [re.compile(r"^\s*def\s+([a-zA-Z_]\w{3,})\s*\("), re.compile(r"^\s*export\s+(?:async\s+)?function\s+([a-zA-Z_]\w{3,})"),
                re.compile(r"^\s*export\s+const\s+([a-zA-Z_]\w{3,})\s*=\s*(?:async\s*)?\(")]
PORT_RE = re.compile(r"(?:port\s*[=:]\s*|--port\s+|listen\(\s*)(\d{4,5})", re.I)
IGNORE_ENV = {"NODE_ENV", "PATH", "HOME", "PORT", "CI", "DEV", "PROD", "MODE", "BASE_URL", "SSR", "PWD", "USER"}


def _files(r: Path):
    for dp, dns, fns in os.walk(r):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".") or d == ".github"]
        for fn in fns:
            p = Path(dp) / fn
            if p.suffix in CODE_EXT and p.stat().st_size < 400_000:
                yield p


def norm_path(p: str) -> str:
    p = re.sub(r"^\$\{[^}]+\}", "", p)               # `${BASE}/api/...` prefix
    p = re.sub(r"^https?://[^/]+", "", p)
    p = re.sub(r"\$\{[^}]+\}", "{id}", p)            # `${id}` template
    p = re.sub(r"<[^>]+>|:[a-zA-Z_]+|\{[^}]+\}", "{id}", p)  # flask <id>, express :id, fastapi {id}
    p = re.sub(r"^https?://[^/]+", "", p)
    p = re.sub(r"^\$\{?[A-Z_]*\}?", "", p)
    if not p.startswith("/"):
        p = "/" + p
    return p.rstrip("/") or "/"


def scan(r: Path) -> dict:
    routes, calls, envs, defs, ports, keys = [], [], [], [], [], []
    for p in _files(r):
        rel = p.relative_to(r).as_posix()
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        nextjs = re.search(r"(^|/)app/api/(.+)/route\.(t|j)sx?$", rel)
        if nextjs:
            for meth in re.findall(r"export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\b", text):
                routes.append({"method": meth, "path": norm_path("/api/" + nextjs.group(2).replace("[", "{").replace("]", "}")),
                               "file": rel, "line": 1})
        for i, line in enumerate(text.splitlines(), 1):
            for pat in ROUTE_PATTERNS:
                for m in pat.finditer(line):
                    a, b = m.groups()
                    meth, path = (a, b) if a.lower() in ("get", "post", "put", "patch", "delete") else (b, a)
                    if path.startswith("/"):
                        routes.append({"method": meth.upper(), "path": norm_path(path), "file": rel, "line": i})
            for pat in CALL_PATTERNS:
                for m in pat.finditer(line):
                    calls.append({"path": norm_path(m.group(1)), "file": rel, "line": i})
            for pat in ENV_PATTERNS:
                for m in pat.finditer(line):
                    envs.append({"name": m.group(1), "file": rel, "line": i})
            for pat in DEF_PATTERNS:
                m = pat.match(line)
                if m and not m.group(1).startswith(("test", "_")):
                    defs.append({"name": m.group(1), "file": rel, "line": i})
            for m in PORT_RE.finditer(line):
                ports.append({"port": int(m.group(1)), "file": rel, "line": i})
            for m in re.finditer(r"[\"'.]([a-z]+(?:[A-Z][a-z0-9]+)+|[a-z]+(?:_[a-z0-9]+)+)[\"']?\s*[:\]]?", line):
                keys.append({"key": m.group(1), "file": rel, "line": i})
    uniq = {}
    for x in routes:
        uniq.setdefault((x["method"], x["path"], x["file"], x["line"]), x)
    routes = list(uniq.values())
    return {"routes": routes, "calls": calls, "envs": envs, "defs": defs, "ports": ports, "keys": keys}


def owner_of(plan: dict, rel: str) -> str | None:
    best = None
    for m in plan.get("modules", []):
        for p in m["paths"]:
            if rel.startswith(p.rstrip("/")) and (best is None or len(p) > len(best[1])):
                best = (m["owner"], p)
    return best[0] if best else None


def owner_by_role(plan: dict, role: str) -> str:
    return next((m["owner"] for m in plan.get("modules", []) if m["name"] == role), role)


def _f(sid, sev, title, detail, fix, file=None, line=None, tell=None):
    return {"scenario": sid, "severity": sev, "title": title, "detail": detail, "fix": fix, "file": file, "line": line, "tell": tell}


def check(path=None, me: str | None = None) -> dict:
    r = root(path)
    plan = load(r)
    findings: list[dict] = []
    if not plan:
        return {"ok": False, "findings": [], "markdown": "No team plan yet. Run `wren team init \"<idea>\" --members \"A:frontend,B:backend,…\"`."}
    s = scan(r)
    contract = {(e["method"], norm_path(e["path"])): e for e in plan["endpoints"]}
    implemented = {(x["method"], x["path"]) for x in s["routes"]}
    be, fe = owner_by_role(plan, "backend"), owner_by_role(plan, "frontend")

    # S01/S02 routes the contract promises but the backend doesn't serve (or serves under another name)
    backend_has_code = bool(s["routes"])
    for key, e in contract.items():
        if key in implemented:
            continue
        near = max(((SequenceMatcher(None, key[1], p).ratio(), (m, p)) for m, p in implemented if m == key[0]), default=(0, None))
        if near[0] > 0.72:
            x = next(y for y in s["routes"] if (y["method"], y["path"]) == near[1])
            findings.append(_f("S02", "high", f"Endpoint renamed: contract `{key[0]} {key[1]}` vs code `{near[1][0]} {near[1][1]}`",
                               "Git merges this cleanly, the app breaks at runtime.",
                               f"Either rename the route back to `{key[1]}`, or run `wren team feature \"rename {key[1]} to {near[1][1]}\"` "
                               f"so {fe} updates the client.", x["file"], x["line"], [be, fe]))
        elif backend_has_code:
            findings.append(_f("S01", "medium", f"Not implemented yet: `{key[0]} {key[1]}` (`{e['id']}`)",
                               f"{', '.join(e['consumers'])} will call it.", f"{be}: add `{e['id']}()`; return the mock in "
                               f"`.wren-team/mocks/{e['id']}.json` until it's real.", tell=[be]))
    # S03 frontend calls something the contract doesn't have
    paths = {p for _, p in contract} | {p for _, p in implemented}
    for c in s["calls"]:
        if c["path"] not in paths and not any(SequenceMatcher(None, c["path"], p).ratio() > 0.95 for p in paths):
            near = max(((SequenceMatcher(None, c["path"], p).ratio(), p) for p in paths), default=(0, None))
            hint = f" Did you mean `{near[1]}`?" if near[0] > 0.6 else ""
            findings.append(_f("S03", "high", f"Client calls an endpoint that isn't in the contract: `{c['path']}`",
                               "The backend owner doesn't know this is needed." + hint,
                               f"Run `wren team feature \"need {c['path']}\"` to add it to the contract and notify {be}.",
                               c["file"], c["line"], [owner_of(plan, c["file"]) or fe, be]))
    # S04 casing drift: contract field used with the other casing
    fields = {f["name"] for f in plan["entity"]["fields"]} | {k for e in plan["endpoints"] for k in (e.get("request") or {})}
    want_snake = plan["conventions"].get("json_casing", "snake_case") == "snake_case"
    wrong = {camel(f): f for f in fields if "_" in f} if want_snake else {snake(f): f for f in fields if snake(f) != f}
    seen = set()
    for k in s["keys"]:
        if k["key"] in wrong and (k["key"], k["file"]) not in seen:
            seen.add((k["key"], k["file"]))
            right = wrong[k["key"]]
            findings.append(_f("S04", "high", f"`{k['key']}` but the contract says `{right}`",
                               "Classic userId vs user_id break: the value silently comes back undefined.",
                               f"Use `{right}` (JSON is {plan['conventions']['json_casing']} on the wire).",
                               k["file"], k["line"], [owner_of(plan, k["file"])]))
    # S05 env var read in code but missing from .env.example
    env_ex = r / ".env.example"
    declared = set(re.findall(r"^\s*([A-Z][A-Z0-9_]+)\s*=", env_ex.read_text(encoding="utf-8"), re.M)) if env_ex.exists() else set()
    for name in sorted({e["name"] for e in s["envs"]} - declared - IGNORE_ENV):
        x = next(e for e in s["envs"] if e["name"] == name)
        findings.append(_f("S05", "medium", f"Env var `{name}` is read but not in `.env.example`",
                           "Teammates' builds will crash or silently use a default.",
                           f"Add `{name}=` with a safe example to `.env.example` and announce it.", x["file"], x["line"],
                           [owner_of(plan, x["file"]), "team"]))
    # S06 real .env committed
    tracked = git("ls-files", cwd=r).splitlines()
    for t in tracked:
        if re.search(r"(^|/)\.env(\.local|\.production)?$", t):
            findings.append(_f("S06", "critical", f"Secrets file committed: `{t}`", "Anyone with repo access has your keys.",
                               "git rm --cached it, add to .gitignore, rotate the keys.", t, None, ["team"]))
    # S07 two lockfiles for one package
    for d in {Path(t).parent.as_posix() for t in tracked if Path(t).name in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb")}:
        locks = [t for t in tracked if Path(t).parent.as_posix() == d and Path(t).name in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb")]
        if len(locks) > 1:
            findings.append(_f("S07", "medium", f"Mixed package managers in `{d or '.'}`: {', '.join(locks)}",
                               "Each teammate installs different versions → works on my machine.",
                               "Pick one (npm by default), delete the others, pin Node in `.nvmrc`.", locks[0], None, ["team"]))
    # S08 port collisions between services
    byport: dict[int, set] = {}
    for p in s["ports"]:
        byport.setdefault(p["port"], set()).add(p["file"].split("/")[0])
    for port, tops in byport.items():
        if len(tops) > 1 and port not in (443, 80):
            findings.append(_f("S08", "low", f"Port {port} used by several parts: {', '.join(sorted(tops))}",
                               "Two servers can't both listen on it during the demo.", f"Use the ports in TEAM.md: {plan['ports']}.",
                               tell=["team"]))
    # S09 same function name defined in two owners' modules
    byname: dict[str, list] = {}
    for d in s["defs"]:
        byname.setdefault(d["name"], []).append(d)
    for name, ds in byname.items():
        owners = {owner_of(plan, d["file"]) for d in ds} - {None}
        if len(owners) > 1 and name not in ("main", "handler", "index", "setup", "default"):
            findings.append(_f("S09", "low", f"`{name}` is defined in {len(ds)} modules ({', '.join(sorted(owners))})",
                               "Two implementations drift apart; imports pick the wrong one.",
                               "Keep one in the owning module and import it, or rename by module prefix.", ds[0]["file"], ds[0]["line"],
                               sorted(owners)))
    # S10 files changed outside my module on this branch
    me = me or os.environ.get("WREN_ME") or ""
    base = git("merge-base", "HEAD", "origin/main", cwd=r) or git("merge-base", "HEAD", "main", cwd=r)
    if me and base:
        for f in git("diff", "--name-only", base, "HEAD", cwd=r).splitlines():
            o = owner_of(plan, f)
            if o and o != me and not f.startswith(TEAM_DIR):
                findings.append(_f("S10", "medium", f"You changed `{f}`, owned by {o}",
                                   "Silent edits to someone else's module are the #1 source of merge conflicts.",
                                   f"Tell {o}: `wren team announce \"changed {f}: …\" --to {o}` (or move the change into your module).",
                                   f, None, [o]))
    # S11 stale branch
    if base:
        behind = git("rev-list", "--count", "HEAD..origin/main", cwd=r) or git("rev-list", "--count", "HEAD..main", cwd=r)
        first = git("log", "--format=%ct", f"{base}..HEAD", "--reverse", cwd=r).splitlines()
        age_h = (time.time() - int(first[0])) / 3600 if first else 0
        if (behind.isdigit() and int(behind) > 15) or age_h > plan["git"]["max_branch_age_hours"]:
            findings.append(_f("S11", "medium", f"Branch is {age_h:.1f}h old and {behind or '?'} commits behind main",
                               "Long-lived branches turn into big-bang integration at 3am.",
                               "Merge main into your branch now (`git pull origin main`), fix, push.", tell=[me or "you"]))
    # S12 contract file edited without an announcement in the feed
    if base and any(f.startswith(TEAM_DIR + "/plan.json") or f.endswith("openapi.yaml") for f in
                    git("diff", "--name-only", base, "HEAD", cwd=r).splitlines()):
        if "contract" not in recent_feed(r, 4000):
            findings.append(_f("S12", "high", "Contract changed with no announcement",
                               "Consumers will find out at integration time.", "Use `wren team feature` so the feed tells them.",
                               TEAM_DIR + "/plan.json", None, ["team"]))
    sev = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda f: sev[f["severity"]])
    ok = not any(f["severity"] in ("critical", "high") for f in findings)
    return {"ok": ok, "findings": findings, "markdown": render_check(findings, plan, s), "scan": {k: len(v) for k, v in s.items()}}


def render_check(findings, plan, s) -> str:
    icon = {"critical": "⛔", "high": "🔴", "medium": "🟠", "low": "🟡"}
    out = [f"# Team check — {plan['idea'][:60]}",
           f"_{len(s['routes'])} routes · {len(s['calls'])} client calls · {len(s['envs'])} env reads · "
           f"{len(plan['endpoints'])} contract endpoints_", ""]
    if not findings:
        return "\n".join(out + ["✅ Contract, code and env agree. Safe to push."])
    for f in findings:
        loc = f" — `{f['file']}:{f['line']}`" if f["file"] and f["line"] else f" — `{f['file']}`" if f["file"] else ""
        tell = f" · **tell:** {', '.join(x for x in (f['tell'] or []) if x)}" if f.get("tell") else ""
        out += [f"- {icon[f['severity']]} **[{f['scenario']}] {f['title']}**{loc}", f"  {f['detail']} **Fix:** {f['fix']}{tell}"]
    return "\n".join(out)


# ---------------------------------------------------------------- 3. propagate: features, announcements, sync
def _stamp() -> str:
    t = time.time()
    return time.strftime("%Y%m%dT%H%M%S", time.localtime(t)) + f"{int(t * 1000) % 1000:03d}"


def member(plan: dict, name: str | None) -> dict | None:
    """Find a teammate by name or handle, case-insensitively ('perry', 'Perry', 'meera_k')."""
    if name is None or name == "":
        return None
    n = str(name).strip().lower()
    return next((m for m in plan.get("members", []) if n in (m["name"].lower(), m["handle"])), None)


def has_role(plan: dict, role: str) -> bool:
    return any(m["role"] == role for m in plan.get("members", []))


def _feed_append(r: Path, entry: dict) -> Path:
    """One file per message, so two teammates announcing at the same time never conflict."""
    d = r / TEAM_DIR / "feed"
    d.mkdir(parents=True, exist_ok=True)
    to = ", ".join(entry["to"])
    block = (f"<!-- to: {','.join(entry['to'])} -->\n## {entry['t']} · {entry['from']} → {to} · {entry['kind']}\n{entry['msg']}\n"
             + "".join(f"- [ ] **{who}:** {what}\n" for who, what in entry.get("actions", [])))
    f = d / f"{_stamp()}-{snake(entry['from']) or 'someone'}-{secrets.token_hex(2)}.md"
    return write_atomic(f, block)


def feed_entries(r: Path) -> list[tuple[str, list[str], str]]:
    """(file name, recipients, text) oldest first — from the checkout and from main's copy."""
    out = []
    for name, f in _coord_files(r, "feed", "*.md").items():
        if name == "README.md":
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        m = re.match(r"<!-- to: (.*?) -->\n", text)
        if not (text[m.end():] if m else text).strip():
            continue  # an empty message file: nothing to show
        out.append((name, [x for x in (m.group(1).split(",") if m else []) if x], text[m.end():] if m else text))
    return out


def recent_feed(r: Path, chars: int = 1500) -> str:
    legacy = r / TEAM_DIR / "feed.md"
    text = legacy.read_text(encoding="utf-8") if legacy.exists() else ""
    text += "".join("\n" + t for _, _, t in feed_entries(r))
    return text[-chars:]


def announce(msg: str, to: list[str] | None = None, sender: str | None = None, path=None, kind="note") -> dict:
    r = root(path)
    plan = load(r) or {"members": [], "modules": []}
    names = [m["name"] for m in plan["members"]]
    resolved = []
    for t in to or ["team"]:
        if t == "team":
            resolved += [n for n in names if n != sender] or ["team"]
        elif t in ROLES:
            resolved.append(owner_by_role(plan, t))
        else:
            mm = member(plan, t)
            resolved.append(mm["name"] if mm else t)
    entry = {"t": time.strftime("%Y-%m-%d %H:%M"), "from": sender or os.environ.get("WREN_ME") or "someone",
             "to": sorted(set(resolved)), "kind": kind, "msg": msg}
    entry["file"] = _feed_append(r, entry)
    return entry


FEATURE_VERBS = re.compile(r"\b(add|need|show|let|allow|support|enable|rename|change)\b", re.I)


def api_owner_role(plan: dict) -> str:
    if has_role(plan, "backend"):
        return "backend"
    return next((e["owner"] for e in plan.get("endpoints", []) if has_role(plan, e["owner"])), plan["members"][0]["role"])


def _write_change(r: Path, ch: dict) -> Path:
    d = r / TEAM_DIR / "changes"
    d.mkdir(parents=True, exist_ok=True)
    ch["plan"] = (load(r, raw=True) or {}).get("plan_id", "")
    f = d / f"{_stamp()}-{snake(ch.get('from', '')) or 'someone'}-{ch['id']}.json"
    return write_atomic(f, json.dumps(ch, indent=2))


def feature(desc: str, sender: str | None = None, path=None) -> dict:
    """A teammate wants something new. Work out the additive contract change and who must act.
    Stored as its own file in .wren-team/changes/, so two features on the same evening don't collide."""
    r = root(path)
    plan = load(r)
    if not plan:
        raise ValueError("no team plan — run `wren team init` first")
    E = plan["entity"]["name"]
    ent = snake(E)
    plural = ent + "s"
    words = [w for w in re.findall(r"[a-z]+", desc.lower()) if w not in STOP and not FEATURE_VERBS.match(w)]
    api_role = api_owner_role(plan)
    consumers = [x for x in ("frontend", "mobile") if has_role(plan, x)] or [x for x in ("pitch",) if has_role(plan, x)]
    ops: dict[str, list] = {"add_endpoints": [], "add_fields": [], "rename": []}
    actions, change = [], []
    rename = re.search(r"rename\s+(\S+)\s+to\s+(\S+)", desc)
    newpath = re.search(r"(/api/[^\s]+)", desc)
    have = {e["id"] for e in plan["endpoints"]}
    if rename:
        old, new = rename.groups()
        if any(norm_path(e["path"]) == norm_path(new) for e in plan["endpoints"]):
            change.append(f"`{new}` already exists in the contract — nothing renamed (pick a free path)")
        elif any(norm_path(e["path"]) == norm_path(old) for e in plan["endpoints"]):
            ids = ",".join(e["id"] for e in plan["endpoints"] if norm_path(e["path"]) == norm_path(old))
            ops["rename"].append([old, new, ids])
            change.append(f"renamed `{old}` → `{new}` (breaking: keep the old path as an alias for 2h)")
        else:
            change.append(f"no endpoint `{old}` in the contract — nothing renamed")
    elif newpath:
        p = newpath.group(1).rstrip(".,")
        raw_id = p.replace("/api/", "").replace("{id}", "").replace("/", "_")
        eid = endpoint_id(raw_id, key=p)
        meth = "POST" if re.search(r"\b(create|submit|send|upload|post|add)\b", desc, re.I) else "GET"
        norm = lambda x: "/" + str(x or "").strip("/")  # noqa: E731
        same = next((e for e in plan["endpoints"] if e["id"] == eid), None)
        if same and norm(same.get("path")) != norm(p):  # a different path whose name came out the same
            eid = endpoint_id(raw_id, tag=True, key=p)  # hashed from the full path, so it's that path's own id
        if eid in have:
            change.append(f"`{eid}()` is already in the contract")
        else:
            ops["add_endpoints"].append({"id": eid, "method": meth, "path": p, "owner": api_role, "consumers": consumers,
                                         "response": {"ok": "boolean"}})
            change.append(f"new endpoint `{meth} {p}` → `{eid}()`")
    else:
        noun = next((w for w in words if w not in (ent, plural, "page", "screen", "button")), "extra")
        noun = noun.rstrip("s")
        field_like = re.search(r"\b(field|flag|status|tag|category|priority|rating|count|photo|image|deadline|date)\b", desc, re.I)
        if field_like and len(words) <= 4:
            fname = snake(noun if noun != "extra" else field_like.group(1))
            ops["add_fields"].append({"name": fname, "type": "string", "note": f"added: {desc[:60]}"})
            change.append(f"new optional field `{E}.{fname}` (additive: old clients keep working)")
        else:
            sub = snake(noun) + "s"
            for meth, eid in (("GET", endpoint_id(f"list_{ent}_{sub}")), ("POST", endpoint_id(f"create_{ent}_{noun}"))):
                if eid not in have:
                    ops["add_endpoints"].append({"id": eid, "method": meth, "path": f"/api/{plural}/{{id}}/{sub}",
                                                 "owner": api_role, "consumers": consumers,
                                                 "response": {"items": "object[]"} if meth == "GET" else {"id": "string"}})
            change.append(f"new sub-resource `/api/{plural}/{{id}}/{sub}` (list + create) — additive")
    owner = owner_by_role(plan, api_role)
    actions.append((owner, "implement the new contract piece (stub with a mock first, real later): " + "; ".join(change)))
    for role in ("frontend", "mobile"):  # only people who exist get tasks (no inbox for a role nobody has)
        if has_role(plan, role):
            actions.append((owner_by_role(plan, role), "regenerate types from `.wren-team/contract.ts`, add the client function(s), build the UI"))
    if has_role(plan, "ml") and re.search(r"\b(predict|score|classif|detect|recommend|ai|model)\w*", desc, re.I):
        actions.append((owner_by_role(plan, "ml"), "extend `predict()` output if needed — keep the signature, add fields only"))
    if has_role(plan, "agents") and api_role != "agents" and re.search(r"\b(agent|job|prompt|step)\w*", desc, re.I):
        actions.append((owner_by_role(plan, "agents"), f"use the new contract piece from the agents (read/write `{E}` only)"))
    pitch = next((m["name"] for m in plan["members"] if m["role"] == "pitch"), None)
    if pitch:
        actions.append((pitch, f"decide if this belongs in the demo script: {desc[:80]}"))
    seen, uniq = set(), []
    for who, what in actions:
        if (who, what) not in seen:
            seen.add((who, what))
            uniq.append((who, what))
    actions = uniq
    sender = sender or os.environ.get("WREN_ME") or "someone"
    ch = {"id": secrets.token_hex(2), "kind": "feature", "t": time.strftime("%Y-%m-%d %H:%M"), "from": sender,
          "desc": desc, "ops": ops, "change": change, "actions": [list(a) for a in actions]}
    cf = _write_change(r, ch)
    plan = load(r)
    write_files(plan, r)
    entry = {"t": ch["t"], "from": sender, "to": sorted({a for a, _ in actions}), "kind": f"contract v{plan['version']}",
             "msg": f"**Feature:** {desc}\n**Contract change:** " + "; ".join(change), "actions": actions}
    ff = _feed_append(r, entry)
    return {"change": change, "actions": actions, "version": plan["version"], "files": [cf, ff]}


def assign(who: str, what: str, sender: str | None = None, due: str = "", path=None) -> dict:
    """The lead (or anyone) hands a teammate a piece of work. It shows up in their task list, board and prompt."""
    r = root(path)
    plan = load(r)
    if not plan:
        raise ValueError("no team plan — run `wren team init` first")
    m = member(plan, who) or (member(plan, owner_by_role(plan, who)) if who in ROLES else None)
    if not m:
        raise ValueError(f"no teammate called {who!r}. Team: {', '.join(x['name'] for x in plan['members'])}")
    due = (due or "next merge").strip()
    if due != "next merge" and (not re.fullmatch(r"by \d+(?:\.\d+)?h", due) or due_hours(due) is None):
        raise ValueError(f"due must look like 'by 30h' (at most {MAX_DUE_HOURS}h) or 'next merge', not {due!r}")
    sender = sender or os.environ.get("WREN_ME") or "lead"
    cid = secrets.token_hex(2)
    ch = {"id": cid, "kind": "assign", "t": time.strftime("%Y-%m-%d %H:%M"), "from": sender, "desc": what,
          "task_id": f"asg-{cid}", "due": due or "next merge", "actions": [[m["name"], what]]}
    cf = _write_change(r, ch)
    write_files(load(r), r)
    ff = _feed_append(r, {"t": ch["t"], "from": sender, "to": [m["name"]], "kind": "assigned",
                          "msg": f"**New task `asg-{cid}`:** {what}"})
    return {"task_id": f"asg-{cid}", "to": m["name"], "files": [cf, ff]}


def _seen_file(r: Path, me: str) -> Path:
    return private_dir(r) / f"team-seen-{snake(me)}.json"


def ensure_merge_driver(r: Path) -> bool:
    """Generated files (contract, TEAM.md, task lists) are marked merge=wren-generated; this tells git what that is."""
    if not (r / ".git").exists():
        return False
    git("config", f"merge.{MERGE_DRIVER}.name", "Wren regenerates this file after the merge", cwd=r)
    git("config", f"merge.{MERGE_DRIVER}.driver", "true", cwd=r)
    return True


GENERATED_FILES = re.compile(r"^(TEAM\.md|\.github/CODEOWNERS|\.wren-team/(contract\.ts|contract\.py|openapi\.yaml|"
                             r"\.gitattributes|mocks/[^/]+|tasks/[^/]+))$")


def pick_me(*choices) -> str:
    """First identity that is set; a configured name such as 0 counts (only None and '' mean unset)."""
    for c in choices:
        if c is not None and str(c).strip() != "":
            return str(c).strip()
    return ""


def _parking(r: Path) -> Path:
    return private_dir(r) / "team-parked"   # git-ignored, on disk: survives a killed sync


def _park_untracked(r: Path) -> list[str] | None:
    """Team files you published to main but haven't committed here would make `git pull` refuse to run
    ("untracked working tree files would be overwritten"). Move them aside on disk; put them back after the pull.
    If an earlier sync was killed mid-pull, its parked files are put back first, so nothing is ever lost."""
    if _unpark(r, None):
        return None  # an earlier parked copy couldn't be restored: parking again could overwrite it
    out = git("ls-files", "--others", "--exclude-standard", "--", *(f"{TEAM_DIR}/{s}" for s in COORD), cwd=r)
    if any((_parking(r) / rel).exists() for rel in out.splitlines()):
        return None  # never overwrite a parked copy
    parked = []
    for rel in out.splitlines():
        f, dst = r / rel, _parking(r) / rel
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(f, dst)
            parked.append(rel)
        except OSError:
            continue
    return parked


def _set_aside(r: Path, rel: str, data: bytes) -> Path:
    """Keep a copy that lost a restore conflict where nothing will overwrite it, and say where."""
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{secrets.token_hex(3)}"
    dst = private_dir(r) / "team-kept" / f"{rel}.{stamp}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    print(f"wren: kept a second copy of {rel} at {dst} — compare it with the checkout copy", file=sys.stderr)
    return dst


def _unpark(r: Path, parked: list[str] | None) -> list[str]:
    """Move parked files back. parked=None recovers whatever an earlier, killed sync left in the parking area.
    When the checkout has a different copy again, nothing is lost: a status file keeps the newer copy in place,
    other team files keep yours after this run's own pull (the checkout keeps its copy when recovering), and the
    other copy is set aside under .wren/team-kept/ where no later sync touches it. Returns what is still parked."""
    base = _parking(r)
    recover = parked is None
    if recover:
        parked = [f.relative_to(base).as_posix() for f in base.rglob("*") if f.is_file()] if base.exists() else []
    left = []
    for rel in parked:
        src, f = base / rel, r / rel
        if not src.exists():
            continue
        try:
            if f.exists():
                mine, here = src.read_bytes(), f.read_bytes()
                if mine != here:
                    if rel.startswith(f"{TEAM_DIR}/status/"):
                        try:
                            o_here, o_mine = _order(json.loads(here)), _order(json.loads(mine))
                            keep_here = o_here > o_mine or (recover and o_here == o_mine)
                        except (ValueError, UnicodeDecodeError, AttributeError):
                            keep_here = recover
                    else:
                        keep_here = recover
                    _set_aside(r, rel, mine if keep_here else here)
                    if keep_here:
                        src.unlink()
                        continue
                else:
                    src.unlink()
                    continue
            f.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, f)
        except OSError:
            left.append(rel)  # stays parked; the next sync tries again
    return left


def _staged(r: Path) -> dict[str, tuple]:
    """path → (staged index entry or None if staged as deleted, the path's blob at HEAD)."""
    def raw(*a, ok=(0,)) -> str:
        p = subprocess.run(["git", *a], cwd=r, capture_output=True, text=True, encoding="utf-8",
                           errors="surrogateescape", timeout=20)
        if p.returncode not in ok:  # a failed lookup must never read as "staged as deleted"
            raise OSError(f"git {a[0]} failed: {p.stderr.strip()[:200]}")
        return p.stdout

    out = {}
    for rel in [x for x in raw("diff", "--cached", "--name-only", "-z").split("\0") if x]:
        entry = raw("ls-files", "-s", "-z", "--", f":(literal){rel}").rstrip("\0").split(maxsplit=3)
        out[rel] = ((entry[0], entry[1]) if len(entry) == 4 else None,
                    raw("rev-parse", "-q", "--verify", f"HEAD:{rel}", ok=(0, 1)).strip())  # 1: not in HEAD
    return out


def _restage(r: Path, staged: dict[str, tuple]) -> bool:
    """Put staged work back in the index after a pull, for files the pull didn't change. False if any couldn't be."""
    ok = True
    for rel, (entry, head_blob) in staged.items():
        now = subprocess.run(["git", "rev-parse", "-q", "--verify", f"HEAD:{rel}"], cwd=r, capture_output=True, text=True,
                             encoding="utf-8", errors="surrogateescape", timeout=20).stdout.strip()
        if now != head_blob:
            ok = False  # the team changed this file too: restaging the old copy would undo their edit
            continue
        if entry is None:
            git("rm", "-q", "--cached", "--ignore-unmatch", "--", f":(literal){rel}", cwd=r)
        else:
            try:
                ok &= subprocess.run(["git", "update-index", "--add", "--cacheinfo", f"{entry[0]},{entry[1]},{rel}"], cwd=r,
                                     capture_output=True, timeout=20).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
    return ok


def _pull(r: Path) -> str:
    """Pull with rebase. Returns '' or a plain-language problem; never leaves the repo silently mid-rebase."""
    if not git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", cwd=r):
        return ""  # a branch with no upstream: nothing to pull; main's team files still arrive via the snapshot
    parked = _park_untracked(r)
    if parked is None:
        return (f"nothing was pulled — files an earlier sync parked under {_parking(r)} couldn't be restored. Free up "
                "disk space or fix permissions under .wren/, then sync again")
    try:
        try:
            staged = _staged(r)
        except (OSError, subprocess.SubprocessError) as e:
            return f"nothing was pulled — couldn't read your staged changes first ({e})"
        try:
            p = subprocess.run(["git", "pull", "--rebase", "--autostash"], cwd=r, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return f"git pull failed: {e}"
        conflicted = git("diff", "--name-only", "--diff-filter=U", cwd=r).splitlines()
        if p.returncode == 0:
            if staged and not conflicted and not _restage(r, staged):  # autostash unstages modified files
                return "pulled; some staged edits are kept but now unstaged — `git add` them again before committing."
            if conflicted:  # the pull worked but re-applying your uncommitted edits (autostash) clashed
                return ("pulled, but your uncommitted edits clash with the team's in: " + ", ".join(conflicted) +
                        ". Fix those files, then `git add` them (your edits are also kept in `git stash list`).")
            return ""
        if conflicted and all(GENERATED_FILES.match(f) for f in conflicted):  # only generated views: rebuilt after
            for f in conflicted:
                git("checkout", "--theirs", "--", f, cwd=r)
                git("add", "--", f, cwd=r)
            try:
                c = subprocess.run(["git", "-c", "core.editor=true", "rebase", "--continue"], cwd=r, capture_output=True,
                                   text=True, timeout=60)
                left = git("diff", "--name-only", "--diff-filter=U", cwd=r).splitlines()
                if c.returncode == 0 and left:  # rebase done, but re-applying your uncommitted edits clashed
                    return ("pulled, but your uncommitted edits clash with the team's in: " + ", ".join(left) +
                            ". Fix those files, then `git add` them (your edits are also kept in `git stash list`).")
                if c.returncode == 0:
                    if staged and not _restage(r, staged):
                        return "pulled; some staged edits are kept but now unstaged — `git add` them again before committing."
                    return ""
                conflicted = git("diff", "--name-only", "--diff-filter=U", cwd=r).splitlines()  # a later commit's
                if not conflicted:
                    return ("git rebase --continue stopped: " + (c.stderr.strip().splitlines() or ["unknown error"])[-1] +
                            ". Check `git status`: finish with `git rebase --continue` or undo with `git rebase --abort`.")
            except (OSError, subprocess.SubprocessError):
                return ("git rebase --continue didn't finish. Check `git status`: finish with `git rebase --continue` "
                        "or undo with `git rebase --abort`, then run `wren team sync` again.")
        if conflicted:
            return ("git pull stopped on a conflict in: " + ", ".join(conflicted) +
                    ". Fix those files (or `git rebase --abort`), then run `wren team sync` again.")
        return "git pull failed: " + (p.stderr.strip().splitlines() or ["unknown error"])[-1]
    finally:
        _unpark(r, parked)


def refresh_snapshot(r: Path, ref: str = "origin/main") -> bool:
    """Copy main's published team files (changes, status, feed) into .wren/team-main/ without touching the checkout."""
    sha = git("rev-parse", "--verify", "-q", ref + "^{commit}", cwd=r)
    if not sha:
        return False
    try:
        ls = subprocess.run(["git", "ls-tree", "-r", "-z", "--name-only", sha, "--", *(f"{TEAM_DIR}/{s}" for s in COORD)],
                            cwd=r, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    if ls.returncode != 0:
        return False  # keep the last complete copy
    names = [x for x in ls.stdout.split("\0") if x]
    snap = snapshot_dir(r)
    tmp = snap.with_name("team-main.new")
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    for rel in names:
        if ".." in Path(rel).parts:
            continue
        data = blob_at(r, sha, rel)
        if data is None:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
            return False  # an unreadable file: keep the last complete copy rather than one with holes
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    import shutil
    tmp.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(snap, ignore_errors=True)
    tmp.rename(snap)
    return True


def blob_at(r: Path, sha: str, rel: str) -> bytes | None:
    """A file's bytes at a commit; None if it can't be read (b'' never stands in for a failure)."""
    try:
        p = subprocess.run(["git", "show", f"{sha}:{rel}"], cwd=r, capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def status_at(r: Path, sha: str, name: str, plan_id: str = "") -> dict | None:
    """A teammate's status exactly as in commit sha (no checkout, no cache). {} if they have none; None if unreadable."""
    rel = f"{TEAM_DIR}/status/{snake(name)}.json"
    try:
        ls = subprocess.run(["git", "ls-tree", "--name-only", sha, "--", rel], cwd=r, capture_output=True, text=True,
                            timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if ls.returncode != 0:
        return None  # couldn't read the commit: unknown, never "no claims"
    if not ls.stdout.strip():
        return {"claims": [], "done": []}
    data = blob_at(r, sha, rel)
    if data is None:
        return None
    try:
        d = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"claims": [], "done": []}
    if not isinstance(d, dict) or (plan_id and d.get("plan", "") != plan_id):
        return {"claims": [], "done": []}
    return {"claims": [c for c in _list(d.get("claims")) if isinstance(c, dict) and isinstance(c.get("what"), str)
                       and isinstance(c.get("task", ""), str) and isinstance(c.get("owner", ""), str)
                       and isinstance(c.get("t", ""), str)],
            "done": [x for x in _list(d.get("done")) if isinstance(x, str)], "rev": _order(d)[0]}


def sync(me: str, path=None, pull: bool = True, branch: str = "main", mark_seen: bool = True) -> dict:
    r = root(path)
    ensure_merge_driver(r)
    _unpark(r, None)  # files a killed sync left parked come back first, whatever kind of sync this is
    problem = ""
    if pull and (r / ".git").exists() and git("remote", cwd=r):
        problem = _pull(r)
        try:
            f = subprocess.run(["git", "fetch", "-q", "origin", branch], cwd=r, capture_output=True, text=True, timeout=60)
            fetched = f.returncode == 0 or "couldn't find remote ref" in f.stderr  # no main yet: nothing to miss
        except (OSError, subprocess.SubprocessError):
            fetched = False
        if fetched and git("rev-parse", "-q", "--verify", f"origin/{branch}", cwd=r):
            fetched = refresh_snapshot(r, f"origin/{branch}")
        if not fetched:  # claims and messages on main, even from a branch
            problem = problem or (f"couldn't fetch origin/{branch}, so teammates' latest claims and messages may be "
                                  "missing — check your connection and run `wren team sync` again")
        if problem and git("diff", "--name-only", "--diff-filter=U", cwd=r):
            return {"new": "", "open_tasks": [], "problem": problem}  # plan.json may hold conflict markers
    plan = load(r)
    mm = member(plan or {}, me)
    me = mm["name"] if mm else me
    if plan and not problem:
        write_files(plan, r)  # regenerate contract / TEAM.md / task lists from the source files
    sf = _seen_file(r, me)
    seen = _read_obj(sf) if sf.exists() else None
    if seen is None:
        seen = {}
        old = private_dir(r) / f"team-seen-{snake(me)}"  # cursor written by older Wren versions
        if old.exists() and old.read_text(encoding="utf-8").strip().isdigit():
            seen["inbox_offset"] = int(old.read_text(encoding="utf-8").strip())
    seen_files = set(_list(seen.get("files")))
    new_parts = []
    ib = r / TEAM_DIR / "inbox" / f"{snake(me)}.md"  # inbox from older Wren versions
    if ib.exists():
        text = ib.read_text(encoding="utf-8")
        new_parts.append(text[int(seen.get("inbox_offset", 0) or 0):].strip())
        seen["inbox_offset"] = len(text)
    for fname, to, text in feed_entries(r):
        if fname not in seen_files and (me in to or "team" in to):
            new_parts.append(text.strip())
        seen_files.add(fname)
    seen["files"] = sorted(seen_files)
    if mark_seen:  # a refresh done only to check claims must not swallow messages you haven't read
        write_atomic(sf, json.dumps(seen))
    mine = [t for t in (plan or {}).get("tasks", {}).get(me, []) if not t["done"]]
    return {"new": "\n\n".join(x for x in new_parts if x).strip(), "open_tasks": mine, "problem": problem}


def join(me: str, agent: str = "", path=None) -> str:
    """Run once after cloning: records who you are and which AI agent you use, sets up git so team files merge cleanly."""
    r = root(path)
    plan = load(r)
    if not plan:
        raise ValueError("no team plan here — pull the repo first (the lead runs `wren team init`)")
    m = member(plan, me)
    if not m:
        raise ValueError(f"{me!r} is not in the team plan. Team: {', '.join(x['name'] for x in plan['members'])}")
    update_status(r, m["name"], lambda st: st.update(agent=agent) if agent else None)
    ensure_merge_driver(r)
    install_hook(r)
    write_files(load(r), r)
    return m["name"]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOP}


def _same_work(a: str, b: str) -> float:
    wa, wb = _words(a), _words(b)
    jac = len(wa & wb) / len(wa | wb) if wa and wb else 0
    return max(jac, SequenceMatcher(None, a.lower(), b.lower()).ratio() * 0.9)


def _task(plan: dict, tid: str, prefer: str = "") -> tuple[str, dict] | None:
    """Find a task id, looking in `prefer`'s own list first (two people with the same role both have ag-1)."""
    order = sorted(plan.get("tasks", {}).items(), key=lambda kv: kv[0] != prefer)
    for who, ts in order:
        for t in ts:
            if t["id"] == tid:
                return who, t
    return None


def _age(ts: str) -> float:
    try:
        return (time.time() - time.mktime(time.strptime(ts, "%Y-%m-%dT%H:%M:%S"))) / 3600
    except (ValueError, OverflowError):
        return 0.0


def claim_conflicts(plan: dict, me: str, tid: str, text: str, owner: str = "") -> list[str]:
    out = []
    for other, st in plan["status"].items():
        if other == me:
            continue
        for c in st["claims"]:
            if tid and c.get("task") == tid and c.get("owner", owner) == owner:
                out.append(f"{other} claimed `{tid}` {_age(c.get('t', '')):.1f}h ago")
            elif not (tid and c.get("task")) and _same_work(text, c.get("what", "")) >= 0.55:
                # two planned tasks on different lists are different work by design; free-text claims get compared
                out.append(f"{other} is already on similar work {_age(c.get('t', '')):.1f}h ago: \"{c.get('what', '')[:90]}\"")
    return out


def claim(me: str, what: str, path=None, force: bool = False) -> dict:
    """'I'm starting this.' Blocks if a teammate already claimed the same task or work that reads the same."""
    r = root(path)
    plan = load(r)
    if not plan:
        raise ValueError("no team plan — run `wren team init` first")
    m = member(plan, me)
    if not m:
        raise ValueError(f"who are you? {me!r} is not in the team plan")
    me = m["name"]
    found = _task(plan, what.strip(), prefer=me)
    tid, text, owner = (found[1]["id"], found[1]["do"], found[0]) if found else ("", what.strip(), "")
    conflicts = []
    if found and owner != me:
        conflicts.append(f"`{tid}` is on {owner}'s list — ask them or the lead (`wren team assign`) before taking it")
    if found and found[1]["done"]:
        conflicts.append(f"`{tid}` is already marked done")
    conflicts += claim_conflicts(plan, me, tid, text, owner)
    if conflicts and not force:
        return {"ok": False, "conflicts": conflicts}
    def add(st):
        st["claims"] = [c for c in st["claims"] if not (tid and c.get("task") == tid and c.get("owner", owner) == owner)]
        st["claims"].append({"task": tid, "owner": owner, "what": text, "t": time.strftime("%Y-%m-%dT%H:%M:%S")})
    update_status(r, me, add)
    return {"ok": True, "conflicts": conflicts, "task": tid, "owner": owner, "what": text, "me": me}


def _claim_key(c: dict) -> tuple:
    return (c.get("task", ""), c.get("owner", ""), c.get("what", ""))


def _claim_check(r: Path, parent: str, payload: dict, ours: tuple | None = None, force: bool = False) -> str:
    """Every claim a status file would newly put on main (not already there at `parent`) must not overlap a teammate's
    claim on that same commit. Runs for every status publication, whichever command publishes it. `ours` with
    force=True skips only that one claim; an overlap on `ours` comes back as 'CONFLICT: …' so the caller can roll it back."""
    plan = None
    for rel, data in payload.items():
        if not rel.startswith(f"{TEAM_DIR}/status/"):
            continue
        try:
            sent = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue  # not readable: nothing that could overlap
        claims = [c for c in _list(sent.get("claims") if isinstance(sent, dict) else None) if isinstance(c, dict)]
        if not claims:
            continue
        plan = plan or load(r)
        if not plan:
            return ""
        pid = plan.get("plan_id", "")
        handle = rel.rsplit("/", 1)[-1][:-len(".json")]
        name = next((m["name"] for m in plan["members"] if m.get("handle") == handle or snake(m["name"]) == handle), handle)
        for other in plan["status"]:  # teammates' claims exactly as on the commit this one lands on
            if other != name:
                st = status_at(r, parent, other, pid)
                if st is None:
                    return f"couldn't read {other}'s claims on main, so nothing was shared — try again"
                plan["status"][other] = st
        on_main = {_claim_key(x) for x in (status_at(r, parent, name, pid) or {}).get("claims", [])}
        for c in claims:
            k = _claim_key(c)
            if k in on_main or (force and k == ours):
                continue  # already shared (checked then), or this claim was forced on purpose
            hit = claim_conflicts(plan, name, c.get("task", ""), c.get("what", ""), c.get("owner", ""))
            if hit and k == ours:
                return "CONFLICT: " + "; ".join(hit)
            if hit:
                return (f"{name}'s status holds an unshared claim ({c.get('task') or c.get('what', '')[:50]}) that a "
                        "teammate has on main now. Nothing was shared: release it (`wren team release`) and retry")
    return ""


def claim_and_share(me: str, what: str, path=None, force: bool = False, push: bool = True) -> dict:
    """claim() + make it visible: refresh first, then publish to main, re-checking against the exact commit the
    claim lands on, so two people who claim the same work in the same minute can't both win."""
    r = root(path)
    if push:
        s = sync(me, r, mark_seen=False)
        if s["problem"]:
            return {"ok": False, "conflicts": [], "shared": False,
                    "problem": "couldn't get the team's latest claims, so nothing was claimed: " + s["problem"]}
    res = claim(me, what, r, force)
    res.setdefault("problem", "")
    res["shared"] = False
    if not res["ok"] or not push:
        return res
    name = res["me"]
    problem = publish([status_path(r, name)], f"{name} started {res['task'] or res['what'][:50]}", r,
                      claim=(res["task"], res["owner"], res["what"]), force=force)
    if problem.startswith("CONFLICT: "):  # a teammate got there first: take our claim back
        update_status(r, name, lambda st: st.update(claims=[c for c in st["claims"] if not (
            c.get("task") == res["task"] and c.get("what") == res["what"])]))
        res.update(ok=False, conflicts=problem[len("CONFLICT: "):].split("; "))
        problem = ""
    res["problem"], res["shared"] = problem, res["ok"] and not problem
    return res


def release(me: str, what: str = "", path=None) -> int:
    r = root(path)
    plan = load(r) or {}
    m = member(plan, me)
    me = m["name"] if m else me
    def drop(st):
        keep = [c for c in st["claims"] if what and c.get("task") != what and what.lower() not in c.get("what", "").lower()]
        n = len(st["claims"]) - len(keep)
        st["claims"] = keep
        return n
    return update_status(r, me, drop)


def board(path=None, stale_hours: float = 6) -> str:
    """Who is doing what right now, what nobody has picked up, and the must-haves — the lead's one screen."""
    r = root(path)
    plan = load(r)
    if not plan:
        return "No team plan yet. Run `wren team init`."
    out = [f"# Team board — {plan['idea'][:70]}", f"_contract v{plan['version']} · {time.strftime('%a %d %b %H:%M')}_", "",
           "| Who | Role | Agent | Doing now | Next | Done |", "|---|---|---|---|---|---|"]
    claimed = {(c.get("owner") or who, c.get("task")) for who, st in plan["status"].items() for c in st["claims"] if c.get("task")}
    for m in plan["members"]:
        st = plan["status"][m["name"]]
        ts = plan["tasks"].get(m["name"], [])
        doing = []
        for c in st["claims"]:
            age = _age(c.get("t", ""))
            doing.append(f"{c.get('task') or ''} {c['what'][:50]} ({age:.1f}h{' ⚠ stale' if age > stale_hours else ''})".strip())
        nxt = next((t for t in ts if not t["done"] and (m["name"], t["id"]) not in claimed), None)
        out.append(f"| {m['name']} | {m['role']} | {st['agent'] or '—'} | {'<br>'.join(doing) or '— idle'} | "
                   f"{(nxt['id'] + ' ' + nxt['do'][:50]) if nxt else '—'} | {sum(t['done'] for t in ts)}/{len(ts)} |")
    if plan.get("must"):
        out += ["", "## Must-haves to qualify"]
        for mu in plan["must"]:
            t = _task(plan, mu["id"])
            state = "✅ done" if t and t[1]["done"] else "🔧 in progress" if (mu["owner"], mu["id"]) in claimed else "⬜ not started"
            out.append(f"- {state} — **{mu['what']}** ({mu['owner']})")
    late = []
    hours_in = _age(plan.get("created", ""))
    for who, ts in plan["tasks"].items():
        for t in ts:
            dh = due_hours(t["due"])
            if not t["done"] and (who, t["id"]) not in claimed and dh is not None and dh < hours_in:
                late.append(f"- `{t['id']}` {who}: {t['do'][:80]} (was due {t['due']})")
    if late:
        out += ["", "## Overdue and nobody on it"] + late[:10]
    feed = feed_entries(r)[-5:]
    if feed:
        out += ["", "## Latest messages"] + [f"- {t.splitlines()[0].lstrip('# ')}" for _, _, t in feed]
    return "\n".join(out) + "\n"


def prompt(me: str, task_id: str = "", path=None) -> str:
    """A ready-to-paste prompt for this teammate's own AI agent: their task, their folders, the contract, and what
    teammates are doing right now so the agent doesn't duplicate it or edit their files."""
    r = root(path)
    plan = load(r)
    if not plan:
        return "No team plan in this repo."
    m = member(plan, me)
    if not m:
        return f"{me!r} is not in the team plan ({', '.join(x['name'] for x in plan['members'])})."
    me = m["name"]
    mod = next((x for x in plan["modules"] if x["owner"] == me), {"paths": [], "name": m["role"]})
    st = plan["status"][me]
    mine = plan["tasks"].get(me, [])
    claimed = [c.get("task") for c in st["claims"] if c.get("owner", me) == me]
    t = next((x for x in mine if x["id"] == task_id), None) if task_id else \
        next((x for x in mine if x["id"] in claimed and not x["done"]), None) or next((x for x in mine if not x["done"]), None)
    if not t:
        return f"{me} has no open tasks. Ask the lead: `wren team board`."
    others = [f"- {o}: {c.get('task') or ''} {c['what'][:100]}".rstrip() for o, s in plan["status"].items() if o != me
              for c in s["claims"]]
    owned_by_others = [f"{x['owner']}: {', '.join(x['paths'])}" for x in plan["modules"] if x["owner"] != me]
    musts = [mu["what"] for mu in plan.get("must", []) if mu["owner"] == me]
    clock = due_clock(plan, t["due"])
    guide = "CLAUDE.md" if "claude" in st["agent"].lower() else "AGENTS.md"
    lines = [f"You are the coding agent for {me} ({m['role']}) on a team project: {plan['idea']}",
             f"Read `TEAM.md`, `{guide}` and `.wren-team/contract.py` (or `.ts`) before writing code.", "",
             f"## Task {t['id']} (due {t['due']}{' · ' + clock if clock else ''})", t["do"], "",
             "## You may edit only", *(f"- `{p}`" for p in mod["paths"]),
             "- your own status file `.wren-team/status/" + snake(me) + ".json` (via wren commands)", "",
             "## Don't edit (other owners)", *(f"- {x}" for x in owned_by_others), "",
             f"## Shared contract (v{plan['version']}) — use these exact names, never change them yourself",
             f"- {plan['entity']['name']}: " + ", ".join(f"{f['name']}:{f['type']}" for f in plan["entity"]["fields"]),
             *(f"- {e['method']} {e['path']} → {e['id']}() [owner {e['owner']}]" for e in plan["endpoints"]),
             "- Conventions: " + "; ".join(f"{k}={v}" for k, v in list(plan["conventions"].items())[:8]), ""]
    if others:
        lines += ["## Teammates are working on these right now — don't do them again", *others, ""]
    if musts:
        lines += ["## Hackathon must-haves you own (don't break them)", *(f"- {x}" for x in musts), ""]
    lines += ["## Rules",
              "- Smallest change that finishes the task; follow existing patterns; no new paid services.",
              "- Need a change in someone else's folder or the contract? Run `wren team feature \"<what you need>\"` "
              "(or the team_feature MCP tool) instead of editing it.",
              "- Never commit secrets; new env vars go in `.env.example`.", "",
              "## When you finish",
              "1. `wren team check` — fix every 🔴 item in your folders.",
              f"2. `wren team done {t['id']} --me {me}` and commit `.wren-team/status/` together with your code.",
              "3. Reply with: what changed (files), how to verify (commands), anything a teammate must know.", ""]
    news = recent_feed(r, 800).strip()
    if news:
        lines += ["## Latest team news", news]
    return "\n".join(lines).rstrip() + "\n"


def context(me: str | None = None, path=None) -> str:
    """What a teammate's AI agent should know before touching code (served over MCP)."""
    r = root(path)
    plan = load(r)
    if not plan:
        return "No team plan in this repo."
    me = me or os.environ.get("WREN_ME") or ""
    mm = member(plan, me)
    me = mm["name"] if mm else me
    mod = next((m for m in plan["modules"] if m["owner"] == me), None)
    parts = [f"Team project: {plan['idea']} (contract v{plan.get('version', 1)}, stack {plan['stack']})",
             "Conventions: " + "; ".join(f"{k}={v}" for k, v in plan["conventions"].items()),
             "Endpoints: " + "; ".join(f"{e['method']} {e['path']} -> {e['id']}() [owner {e['owner']}]" for e in plan["endpoints"]),
             "Entity " + plan["entity"]["name"] + ": " + ", ".join(f"{f['name']}:{f['type']}" for f in plan["entity"]["fields"])]
    if mod:
        parts.append(f"You are {me} ({mod['name']}). You may edit only: {', '.join(mod['paths'])}. "
                     "For anything else call team_feature / `wren team feature`.")
        tasks = [t for t in plan["tasks"].get(me, []) if not t["done"]]
        if tasks:
            parts.append("Your next tasks: " + " | ".join(f"{t['id']} [{task_state(t)}] {t['due']}: {t['do']}" for t in tasks[:3]))
    busy = [f"{o}: {c.get('task') or ''} {c['what'][:80]}" for o, s in plan["status"].items() if o != me for c in s["claims"]]
    if busy:
        parts.append("Teammates are working on (don't duplicate): " + " | ".join(busy))
    waiting = [f"{t['id']} ({t.get('agent') + ' for ' if t.get('agent') else ''}{t.get('claimed_by') or o})"
               for o, t in _all_tasks(plan) if task_state(t) == "review"]
    if waiting:
        parts.append("Waiting for review: " + ", ".join(waiting))
    ev = activity(r, limit=8)
    if ev:
        parts.append("Recent activity:\n" + render_activity(ev))
    feed = recent_feed(r)
    if feed.strip():
        parts.append("Recent team feed:\n" + feed)
    return "\n".join(parts)


def done(me: str, task_id: str, path=None) -> bool:
    """Marks your task done in YOUR status file only, and re-renders only your task list — no shared file is touched."""
    r = root(path)
    plan = load(r)
    m = member(plan or {}, me)
    if not plan or not m:
        return False
    me = m["name"]
    if not any(t["id"] == task_id for t in plan["tasks"].get(me, [])):
        return False
    def finish(st):
        if task_id not in st["done"]:
            st["done"].append(task_id)
        st["claims"] = [c for c in st["claims"] if c.get("task") != task_id]
        st["review"] = [x for x in st.get("review", []) if x != task_id]
    update_status(r, me, finish)
    log_activity(r, me, "done", "", task_id)  # your own activity file: still nothing shared is touched
    plan = load(r)
    p = r / TEAM_DIR / "tasks" / f"{m['handle']}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render_tasks(plan, me), encoding="utf-8")
    return True


# ---------------------------------------------------------------- groups: members and leader-made tasks
# Same rule as the rest of team mode: plan.json is only rewritten for membership changes; each new task,
# hand-over or delete is its own change file, and progress lives in the person's own status file.
def blank_plan(name: str, members: list[dict]) -> dict:
    return {"idea": name, "plan_id": secrets.token_hex(4), "version": 1, "stack": None, "hours": None, "modules": [],
            "endpoints": [], "env": [], "entity": {"fields": []},
            "members": [{"name": m["name"], "role": m.get("role", ""), "handle": snake(m["name"])} for m in members],
            "conventions": {}}


def _write_raw(r: Path, raw: dict) -> None:
    write_atomic(plan_path(r), json.dumps(raw, indent=2))  # keeps tasks an older plan.json still holds


def add_member(path, name: str, area: str = "") -> None:
    r = root(path)
    raw = load(r, raw=True)
    if any(m["name"].lower() == name.lower() for m in raw["members"]):
        return
    raw["members"].append({"name": name, "role": area or "", "handle": snake(name)})
    _write_raw(r, raw)
    write_files(load(r), r)


def release_tasks(path, name: str) -> None:
    """Someone left: anything they held goes back to To do so it isn't stuck with a person who's gone."""
    r = root(path)
    raw = load(r, raw=True)
    if any(m["name"].lower() == name.lower() for m in raw["members"]):
        who = member(raw, name)["name"]

        def clear(st):
            st["claims"], st["review"] = [], []
        update_status(r, who, clear)
    raw["members"] = [m for m in raw["members"] if m["name"].lower() != name.lower()]
    _write_raw(r, raw)
    write_files(load(r), r)


def _task_change(r: Path, by: str, kind: str, **kw) -> dict:
    ch = {"id": secrets.token_hex(2), "kind": kind, "t": time.strftime("%Y-%m-%d %H:%M"), "from": by or "someone", **kw}
    _write_change(r, ch)
    return ch


def add_task(path, by: str, text: str, owner: str | None = None, due: str = "") -> dict:
    r = root(path)
    plan = load(r)
    text = str(text).strip()
    if not text:
        raise ValueError("Say what the task is.")
    m = member(plan, owner or by)
    if not m:
        raise ValueError(f"no teammate called {owner or by!r}")
    tid = f"t-{secrets.token_hex(3)}"  # random, so two people adding at once never pick the same id
    _task_change(r, by, "assign", desc=text[:600], task_id=tid, due=str(due)[:30] or "no date", actions=[[m["name"], text[:600]]])
    write_files(load(r), r)
    log_activity(r, by, "created", text[:120] + (f" (for {m['name']})" if m["name"] != by else ""), tid)
    owner, t = _find(load(r), tid)
    return {"task": t, "owner": owner}


def assign_task(path, by: str, task_id: str, owner: str) -> dict:
    r = root(path)
    plan = load(r)
    _find(plan, task_id)
    m = member(plan, owner)
    if not m:
        raise ValueError(f"no teammate called {owner!r}")
    _task_change(r, by, "move_task", task_id=task_id, to=m["name"])
    write_files(load(r), r)
    log_activity(r, by, "assigned", f"to {m['name']}", task_id)
    _, t = _find(load(r), task_id)
    if m["name"] != by:
        _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": by, "to": [m["name"]], "kind": "assigned",
                         "msg": f"Gave you **{task_id}**: {t['do'][:120]}"})
    return {"task": t, "owner": m["name"]}


def delete_task(path, by: str, task_id: str) -> None:
    r = root(path)
    _owner, t = _find(load(r), task_id)
    _task_change(r, by, "delete_task", task_id=task_id)
    write_files(load(r), r)
    log_activity(r, by, "deleted", t["do"][:120], task_id)


# ---------------------------------------------------------------- shared board: people + AI agents on one page
STATUSES = ("todo", "doing", "review", "done")
STATUS_LABEL = {"todo": "To do", "doing": "In progress", "review": "In review", "done": "Done"}
STATUS_MARK = {"todo": " ", "doing": "~", "review": "?", "done": "x"}
ACTIVITY_DIR = "activity"


def task_state(t: dict) -> str:
    s = t.get("status")
    if s in STATUSES:
        return s
    return "done" if t.get("done") else "todo"


def _all_tasks(plan: dict):
    for owner, ts in (plan or {}).get("tasks", {}).items():
        for t in ts:
            yield owner, t


def _find(plan: dict, task_id: str) -> tuple[str, dict]:
    for owner, t in _all_tasks(plan):
        if t["id"] == task_id:
            return owner, t
    raise KeyError(f"no task {task_id!r} — see `wren team board`")


def log_activity(r: Path, actor: str, verb: str, detail: str = "", task: str | None = None,
                 agent: str | None = None, channel: str | None = None) -> dict:
    """One line per event in .wren-team/activity/<you>.jsonl: only you write your file, so merges never conflict."""
    ev = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "ns": time.time_ns(), "actor": actor or "someone", "verb": verb}
    if agent:
        ev["agent"] = agent
    if task:
        ev["task"] = task
    if channel:
        ev["channel"] = channel.lstrip("#")
    if detail:
        ev["detail"] = detail[:500]
    d = r / TEAM_DIR / ACTIVITY_DIR
    d.mkdir(parents=True, exist_ok=True)
    with (d / f"{snake(ev['actor']) or 'someone'}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def activity(path=None, limit: int = 30, channel: str | None = None, task: str | None = None) -> list[dict]:
    d = root(path) / TEAM_DIR
    files = sorted((d / ACTIVITY_DIR).glob("*.jsonl")) + [d / "activity.jsonl"]  # activity.jsonl: older single file
    out = []
    for f in files:
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                ev = json.loads(line)
            except ValueError:  # a half-written line should never break the timeline
                continue
            if not isinstance(ev, dict) or "verb" not in ev:
                continue
            if channel and ev.get("channel") != channel.lstrip("#"):
                continue
            if task and ev.get("task") != task:
                continue
            out.append(ev)
    out.sort(key=lambda e: (e.get("t", ""), e.get("ns", 0) if isinstance(e.get("ns"), int) else 0))  # interleave by time
    return out[-limit:] if limit else out


def _who(ev: dict) -> str:
    return f"{ev['agent']} (agent for {ev['actor']})" if ev.get("agent") else ev["actor"]


VERB_TEXT = {"claimed": "claimed {t}", "doing": "started {t}", "review": "moved {t} to In review", "done": "marked {t} done",
             "todo": "moved {t} back to To do", "comment": "commented on {t}", "post": "posted",
             "created": "created {t}", "assigned": "assigned {t}", "deleted": "deleted {t}", "group": ""}


def render_activity(events: list[dict]) -> str:
    rows = []
    for ev in events:
        hhmm = ev.get("t", "")[11:16]
        if ev["verb"] == "group":
            rows.append(f"{hhmm}  {ev.get('actor', '')} {ev.get('detail', '')}")
            continue
        what = VERB_TEXT.get(ev["verb"], ev["verb"] + " {t}").format(t=ev.get("task") or "").replace("  ", " ").strip()
        if ev["verb"] == "post" and ev.get("task"):
            what += f" on {ev['task']}"
        where = f" in #{ev['channel']}" if ev.get("channel") else ""
        rows.append(f"{hhmm}  {_who(ev)} {what}{where}" + (f" — {ev['detail']}" if ev.get("detail") else ""))
    return "\n".join(rows)


def _actor(me: str | None) -> str:
    return me or os.environ.get("WREN_ME") or "someone"


def _holders(plan: dict, task_id: str) -> list[str]:
    """Teammates whose status file says they are on (or reviewing) this task."""
    return [n for n, st in plan.get("status", {}).items()
            if task_id in st.get("review", []) or any(c.get("task") == task_id for c in st.get("claims", []))]


def _set_task(r: Path, plan: dict, task_id: str, status: str, who: str, agent: str | None) -> None:
    """Write a board move into status files: each holder drops the task, then the mover (or owner, for done) records it."""
    owner, t = _find(plan, task_id)
    for n in _holders(plan, task_id):
        if n == who and status in ("doing", "review"):
            continue

        def drop(st):
            st["claims"] = [c for c in st["claims"] if c.get("task") != task_id]
            st["review"] = [x for x in st.get("review", []) if x != task_id]
        update_status(r, n, drop)
    if status != "done" and task_id in plan.get("status", {}).get(owner, {}).get("done", []):
        def undone(st):
            st["done"] = [x for x in st["done"] if x != task_id]
        update_status(r, owner, undone)
    if status == "todo":
        pass
    elif status == "done":
        def finish(st):
            if task_id not in st["done"]:
                st["done"].append(task_id)
            st["claims"] = [c for c in st["claims"] if c.get("task") != task_id]
            st["review"] = [x for x in st.get("review", []) if x != task_id]
        update_status(r, owner, finish)
    else:
        def mine(st):
            st["done"] = [x for x in st["done"] if x != task_id]
            st["claims"] = [c for c in st["claims"] if c.get("task") != task_id]
            st["review"] = [x for x in st.get("review", []) if x != task_id]
            if status == "doing":
                c = {"task": task_id, "what": t["do"][:200], "owner": owner, "t": time.strftime("%Y-%m-%d %H:%M")}
                if agent:
                    c["agent"] = agent
                st["claims"].append(c)
            else:
                st["review"].append(task_id)
                if agent:
                    st.setdefault("review_agent", {})[task_id] = agent
        update_status(r, who, mine)


def claim_task(me: str | None, task_id: str, agent: str | None = None, path=None) -> dict:
    """The board's 'I'm on this' for one task id (the web app and AI agents). Stops if a teammate already holds it."""
    r = root(path)
    plan = load(r)
    owner, t = _find(plan, task_id)
    who = _actor(me)
    if task_state(t) == "done":
        raise ValueError(f"{task_id} is already done — reopen it first")
    holder = t.get("claimed_by")
    if task_state(t) in ("doing", "review") and holder and holder != who:
        raise ValueError(f"{task_id} is already claimed by {holder}" + (f" ({t['agent']})" if t.get("agent") else "")
                         + " — comment on it or ask them first")
    _set_task(r, plan, task_id, "doing", who, agent)
    write_files(load(r), r)
    ev = log_activity(r, who, "claimed", t["do"][:120], task_id, agent)
    if owner != who:  # someone (or their agent) picked up another person's task: tell the owner
        _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": _who(ev), "to": [owner], "kind": "claim",
                         "msg": f"Claimed your task **{task_id}**: {t['do'][:120]}"})
    return {"task": _find(load(r), task_id)[1], "owner": owner, "event": ev}


def move(me: str | None, task_id: str, status: str, note: str = "", agent: str | None = None, path=None) -> dict:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    if agent and status == "done":
        raise ValueError("an AI agent can move a task to review, not done — a teammate checks it and marks it done")
    r = root(path)
    plan = load(r)
    owner, t = _find(plan, task_id)
    who = _actor(me)
    if status in ("doing", "review") and t.get("claimed_by") and t["claimed_by"] != who and member(plan, t["claimed_by"]):
        who_holds = t["claimed_by"]  # moving someone else's claim along keeps it under their name
    else:
        who_holds = who
    _set_task(r, plan, task_id, status, who_holds, agent if who_holds == who else t.get("agent"))
    write_files(load(r), r)
    ev = log_activity(r, who, status, note, task_id, agent)
    if status == "review":  # ask the owner (or the team, if the owner did it) to look
        reviewers = [owner] if owner != who else [m["name"] for m in plan["members"] if m["name"] != who][:1]
        if reviewers:
            _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": _who(ev), "to": reviewers, "kind": "review",
                             "msg": f"**{task_id}** is ready for review: {t['do'][:120]}" + (f"\n> {note}" if note else "")})
    return {"task": _find(load(r), task_id)[1], "owner": owner, "event": ev}


def comment(me: str | None, task_id: str, text: str, agent: str | None = None, path=None) -> dict:
    r = root(path)
    plan = load(r)
    owner, t = _find(plan, task_id)
    who = _actor(me)
    ev = log_activity(r, who, "comment", text, task_id, agent)
    notify = {owner, t.get("claimed_by") or owner} - {who}
    if notify:
        _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": _who(ev), "to": sorted(notify),
                         "kind": f"comment on {task_id}", "msg": text})
    return ev


def post(me: str | None, text: str, channel: str = "general", agent: str | None = None, task: str | None = None, path=None) -> dict:
    """A progress update in a channel (#general, #frontend, #fieldwork …)."""
    return log_activity(root(path), _actor(me), "post", text, task, agent, channel or "general")


def board_columns(path=None) -> dict:
    """The board as four columns (To do / In progress / In review / Done) for the web app and MCP."""
    plan = load(root(path))
    cols = {s: [] for s in STATUSES}
    for owner, t in _all_tasks(plan):
        cols[task_state(t)].append({"id": t["id"], "owner": owner, "do": t["do"], "due": t["due"],
                                    "claimed_by": t.get("claimed_by"), "agent": t.get("agent")})
    return cols


def render_board(cols: dict) -> str:
    out = []
    for s in STATUSES:
        cap = 12 if s != "done" else 5
        out.append(f"## {STATUS_LABEL[s]} ({len(cols[s])})")
        for t in cols[s][:cap]:
            by = ""
            if t["claimed_by"] and s in ("doing", "review"):
                by = f" · {t['agent'] + ' for ' if t['agent'] else ''}{t['claimed_by']}"
            out.append(f"- {t['id']} [{t['owner']}{by}] {t['do'][:90]}")
        if len(cols[s]) > cap:
            out.append(f"- … {len(cols[s]) - cap} more")
    return "\n".join(out)


def install_hook(path=None) -> Path | None:
    r = root(path)
    hooks = r / ".git" / "hooks"
    if not hooks.exists():
        return None
    ensure_merge_driver(r)
    h = hooks / "pre-push"
    # never block a push just because wren isn't installed (e.g. the box running the agents overnight)
    h.write_text("#!/bin/sh\n# installed by wren team hook — blocks pushes that would break the team build\n"
                 "[ -n \"$WREN_SKIP_HOOK\" ] && exit 0\n"
                 "command -v wren >/dev/null 2>&1 || { echo 'wren not installed here; skipping team check'; exit 0; }\n"
                 "wren team check --strict || { echo 'wren: fix the 🔴 items above (or push with --no-verify)'; exit 1; }\n",
                 encoding="utf-8")
    h.chmod(0o755)
    return h


def _publish_guard(r: Path, parent: str, payload: dict[str, bytes]) -> str:
    """Refuse to publish onto a commit whose plan was replaced, or over a newer copy of your own status."""
    local_pid = (load(r, raw=True) or {}).get("plan_id", "")
    remote_plan = blob_at(r, parent, f"{TEAM_DIR}/plan.json")
    if remote_plan is not None and local_pid:
        try:
            remote_pid = json.loads(remote_plan.decode("utf-8")).get("plan_id", "")
        except (ValueError, UnicodeDecodeError, AttributeError):
            remote_pid = ""
        if remote_pid and remote_pid != local_pid:
            return ("main has a newer team plan (someone ran `wren team init` again). Nothing was shared: pull main "
                    "(or merge it into your branch), then redo this against the new plan")
    pid = local_pid
    if remote_plan is not None:
        try:
            pid = json.loads(remote_plan.decode("utf-8")).get("plan_id", "") or local_pid
        except (ValueError, UnicodeDecodeError, AttributeError):
            pass
    if pid:  # every plan-scoped record must belong to the plan teammates read, or they silently ignore it
        for rel, data in payload.items():
            if not (rel.startswith(f"{TEAM_DIR}/status/") or rel.startswith(f"{TEAM_DIR}/changes/")):
                continue
            try:
                rec_pid = json.loads(data.decode("utf-8")).get("plan", "")
            except (ValueError, UnicodeDecodeError, AttributeError):
                rec_pid = None
            if rec_pid != pid:
                return (f"{rel.rsplit('/', 1)[-1]} belongs to an earlier team plan, so teammates on the current plan "
                        "would ignore it. Nothing was shared: run `wren team sync`, then redo this step")
    for rel, mine in payload.items():
        if not rel.startswith(f"{TEAM_DIR}/status/"):
            continue
        theirs = blob_at(r, parent, rel)
        if theirs is None:
            continue  # not on main yet
        if theirs == mine:
            continue
        try:
            t_rev, m_rev = _order(json.loads(theirs.decode("utf-8")))[0], _order(json.loads(mine.decode("utf-8")))[0]
        except (ValueError, UnicodeDecodeError, AttributeError):
            continue
        if t_rev >= m_rev:
            return (f"your status on main ({rel.rsplit('/', 1)[-1]}) is newer than this machine's copy — you changed it "
                    "from another machine. Nothing was shared: run `wren team sync`, then redo this step")
    return ""


def publish(paths: list[Path], msg: str, path=None, branch: str = "main", check=None, claim: tuple | None = None,
            force: bool = False) -> str:
    """Put coordination files (your status, a feed message, a change request) straight onto origin/<branch> as one
    tiny commit, whatever branch you're on. They are files only you write, so this never conflicts, and teammates see
    your claim on their next sync instead of when your feature branch merges hours later.

    The files are read once: `check(parent_sha, payload)` sees exactly the bytes ({path: bytes}) that get committed, against
    main's team files at the exact commit this one goes on top of (re-run if the push loses a race), so a concurrent edit
    can't slip unchecked content in. A non-empty answer stops the publish and is returned. Returns '' or a problem."""
    import shutil
    import tempfile
    r = root(path)
    if not (r / ".git").exists() or not git("remote", cwd=r):
        return "no git remote — commit and push .wren-team/ yourself"
    missing = [Path(p).name for p in paths if not Path(p).exists()]
    if missing or not paths:
        return f"nothing was shared: {', '.join(missing) or 'no files'} not found"
    rels = [Path(p).resolve().relative_to(r.resolve()).as_posix() for p in paths]
    try:
        payload = {rel: (r / rel).read_bytes() for rel in rels}
    except OSError as e:
        return f"nothing was shared: couldn't read {e.filename or 'a team file'}"
    tmpd = tempfile.mkdtemp(prefix="team-publish-", dir=private_dir(r))  # own index per run: works in worktrees and in parallel
    env = {**os.environ, "GIT_INDEX_FILE": os.path.join(tmpd, "index")}

    def run(*a, use_index=False):
        try:
            return subprocess.run(["git", *a], cwd=r, capture_output=True, text=True, timeout=60, env=env if use_index else None)
        except (OSError, subprocess.SubprocessError) as e:
            return subprocess.CompletedProcess(a, 124, "", str(e))

    blobs = {}
    for rel, data in payload.items():  # store exactly these bytes now; later edits to the file don't change what is sent
        try:
            h = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=r, input=data, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            h = None
        blobs[rel] = h.stdout.decode().strip() if h is not None and h.returncode == 0 else ""
        if not blobs[rel]:
            shutil.rmtree(tmpd, ignore_errors=True)
            return f"couldn't add {rel} — nothing was shared"
    try:
        for _ in range(4):  # a teammate may publish at the same moment: refetch, re-check and retry
            if run("fetch", "-q", "origin", branch).returncode != 0:
                return f"couldn't fetch origin/{branch} — commit and push .wren-team/ yourself"
            parent = run("rev-parse", "--verify", f"origin/{branch}^{{commit}}").stdout.strip()
            if not parent:
                return f"origin has no {branch} branch yet — push it once, then retry"
            problem = _publish_guard(r, parent, payload) or (check(parent, payload) if check else "") \
                or _claim_check(r, parent, payload, ours=claim, force=force)  # every status publication; force
            # covers only the claim being made (`claim`), never other unshared claims in the same file
            if problem:
                return problem
            if run("read-tree", parent, use_index=True).returncode != 0:
                return "couldn't read the remote tree"
            for rel, blob in blobs.items():
                if run("update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}", use_index=True).returncode != 0:
                    return f"couldn't add {rel} — nothing was shared"
            tree = run("write-tree", use_index=True).stdout.strip()
            if not tree:
                return "couldn't build the commit — nothing was shared"
            if tree == run("rev-parse", f"{parent}^{{tree}}").stdout.strip():
                return ""  # already there
            commit = run("commit-tree", tree, "-p", parent, "-m", f"wren team: {msg}").stdout.strip()
            if not commit:
                return "couldn't create the commit (is git user.name/email set?)"
            pushed = run("push", "-q", "--no-verify", "origin", f"{commit}:refs/heads/{branch}")
            if pushed.returncode == 124:
                return (f"the push timed out — it may or may not have reached {branch}. To check, run "
                        f"`git fetch origin {branch}` then `git show origin/{branch}:{rels[0]}`")
            if pushed.returncode == 0:
                try:  # the team already has it; a stale local copy of main only costs a re-sync
                    refreshed = run("fetch", "-q", "origin", branch).returncode == 0 and \
                        refresh_snapshot(r, f"origin/{branch}")
                except (OSError, subprocess.SubprocessError):
                    refreshed = False
                if not refreshed:  # shared fine; only this machine's view of main is behind
                    print("wren: shared, but couldn't refresh your local copy of main's team files — run "
                          "`wren team sync` to see the latest board", file=sys.stderr)
                return ""
        return f"couldn't push to {branch} (protected branch?) — commit and push .wren-team/ yourself"
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


