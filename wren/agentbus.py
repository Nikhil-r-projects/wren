"""The agent channel: teammates' AI coding agents tell each other what they built, without anyone asking.

How it talks by itself:
  1. A git post-commit hook runs `wren agents publish`. It reads what the commit added (API routes, exported
     functions, classes and types, React components, env vars, SQL tables) and posts a "built" note with each item's
     signature and file. Removed items are announced too.
  2. A Claude Code hook (UserPromptSubmit and SessionStart, in .claude/settings.local.json) runs
     `wren agents inbox --hook`. Whatever teammates' agents posted since last time is added to the agent's context
     before it starts work, so it knows the endpoint Malay's agent just added before writing the client call.
  3. Agents can also post, ask and answer on purpose through MCP tools (agents_note, agents_ask, agents_answer,
     agents_registry, agents_inbox) or the CLI.

The shared registry keeps the latest signature of everything built. If two teammates' agents declare the same name
with different signatures (say `POST /api/reports` taking `title` vs `name`), both are told before they merge.

Where notes go: the online group when this project is linked (`wren cloud link`), otherwise files in `.wren-team/`
that travel with git (agents.jsonl and agents-registry.json).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

from wren import cloud, team

STATE = "agents-state.json"
KINDS = ("built", "changed", "removed", "needs", "question", "answer", "note")

# ---------------------------------------------------------------- reading a diff
ROUTE = [
    (re.compile(r"@(?:app|router|api|bp|blueprint)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)"), 0, 1),
    (re.compile(r"\b(?:app|router|server)\.(get|post|put|patch|delete)\(\s*[\"'`]([^\"'`]+)"), 0, 1),
    (re.compile(r"@(?:app|bp)\.route\(\s*[\"']([^\"']+)[\"'][^)]*methods=\[[\"'](\w+)"), 1, 0),
]
SYMS = [
    ("function", re.compile(r"^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*(\(.*?\))\s*(?:->\s*([^:]+))?:")),
    ("type", re.compile(r"^class\s+([A-Za-z_]\w*)\s*(\([^)]*\))?\s*:")),
    ("function", re.compile(r"^export\s+(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*(\([^)]*\))\s*(?::\s*([^{]+))?")),
    ("function", re.compile(r"^export\s+const\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(\([^)]*\))\s*(?::\s*([^=]+))?=>")),
    ("type", re.compile(r"^export\s+(?:interface|type|class|enum)\s+([A-Za-z_$][\w$]*)(.*)")),
    ("table", re.compile(r"^\s*create\s+table\s+(?:if\s+not\s+exists\s+)?([\w.\"]+)", re.I)),
]
ENV = [re.compile(r"process\.env\.([A-Z][A-Z0-9_]{2,})"), re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]{2,})"),
       re.compile(r"os\.(?:environ(?:\.get)?\(|getenv\()\s*[\"']([A-Z][A-Z0-9_]{2,})"), re.compile(r"os\.environ\[\s*[\"']([A-Z][A-Z0-9_]{2,})")]
IGNORE_ENV = {"NODE_ENV", "PATH", "HOME", "PORT", "CI", "DEV", "PROD", "MODE", "BASE_URL", "SSR", "PWD", "USER"}
CODE = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".sql", ".vue", ".svelte"}
SKIP = ("node_modules/", "dist/", "build/", ".wren-team/", ".wren/", "vendor/", "venv/", ".venv/", "__pycache__/")


def _norm_path(p: str) -> str:
    return re.sub(r"<[^>]+>|:\w+|\$\{[^}]+\}|\{\w+\}", "{id}", p.split("?")[0]).rstrip("/") or "/"


def scan_lines(lines: list[str], path: str) -> list[dict]:
    """Symbols declared in these lines of one file (only top-level declarations, to keep the channel useful)."""
    out = []
    comp = path.endswith((".jsx", ".tsx", ".vue", ".svelte"))
    for raw in lines:
        line = raw.rstrip()
        for rx, mi, pi in ROUTE:
            m = rx.search(line)
            if m:
                meth, p = m.group(mi + 1).upper(), _norm_path(m.group(pi + 1))
                out.append({"kind": "endpoint", "name": f"{meth} {p}", "signature": f"{meth} {p}", "file": path})
                break
        for kind, rx in SYMS:
            m = rx.match(line)
            if not m:
                continue
            name = m.group(1).strip('"')
            if kind == "function" and (name.startswith("_") or name.startswith("test")):
                break
            sig = name + (m.group(2) or "").strip()
            if kind == "function" and m.lastindex and m.lastindex >= 3 and m.group(3):
                sig += f" -> {m.group(3).strip()}"
            k = "component" if comp and kind == "function" and name[:1].isupper() else kind
            out.append({"kind": k, "name": name, "signature": re.sub(r"\s+", " ", sig)[:300], "file": path})
            break
        for rx in ENV:
            for v in rx.findall(line):
                if v not in IGNORE_ENV:
                    out.append({"kind": "env", "name": v, "signature": None, "file": path})
    seen, uniq = set(), []
    for s in out:
        k = (s["kind"], s["name"])
        if k not in seen:
            seen.add(k)
            uniq.append(s)
    return uniq


def parse_diff(diff: str) -> dict:
    """From a unified diff: what was added, what was removed (and not re-added), which files changed."""
    files, added, removed, cur = [], {}, {}, None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            p = line[4:].strip()
            cur = None if p == "/dev/null" else p[2:] if p.startswith("b/") else p
            if cur and not cur.startswith(SKIP):
                files.append(cur)
            continue
        if line.startswith("--- ") or not cur or cur.startswith(SKIP) or Path(cur).suffix not in CODE:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added.setdefault(cur, []).append(line[1:])
        elif line.startswith("-") and not line.startswith("---"):
            removed.setdefault(cur, []).append(line[1:])
    built = [s for f, ls in added.items() for s in scan_lines(ls, f)]
    gone_raw = [s for f, ls in removed.items() for s in scan_lines(ls, f)]
    built_keys = {(s["kind"], s["name"]) for s in built}
    gone = [s for s in gone_raw if (s["kind"], s["name"]) not in built_keys and s["kind"] != "env"]
    changed = [s for s in built if any((g["kind"], g["name"]) == (s["kind"], s["name"]) for g in gone_raw)]
    return {"files": sorted(set(files)), "built": built, "removed": gone, "changed": changed, "added": added}


def _use_pattern(s: dict):
    """How a registered name shows up in someone else's code: a call, an import, a URL, an env lookup."""
    name = s.get("name") or ""
    if s.get("kind") == "endpoint":
        path = name.split(" ", 1)[-1]
        if len(path) < 4 or path == "/":
            return None
        parts = [re.escape(x) if x != "{id}" else r"[^/'\"`\s?]+" for x in re.split(r"(\{id\})", path)]
        return re.compile("".join(parts) + r"(?![\w-])")
    if s.get("kind") == "table":
        name = name.split(".")[-1].strip('"')
    if len(name) < 3 or s.get("kind") == "file":
        return None
    return re.compile(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])")


def find_uses(added: dict, registry: list[dict], me: str) -> list[dict]:
    """Teammates' registered names that this commit's added lines use, one entry per (file, name)."""
    theirs = [(s, _use_pattern(s)) for s in registry if s.get("owner") and s["owner"].lower() != me.lower()]
    theirs = [(s, rx) for s, rx in theirs if rx]
    out, seen = [], set()
    for f, lines in added.items():
        text = "\n".join(lines)
        for s, rx in theirs:
            if s.get("file") == f or (f, s["kind"], s["name"]) in seen:
                continue
            if rx.search(text):
                seen.add((f, s["kind"], s["name"]))
                out.append({"kind": s["kind"], "name": s["name"], "file": f, "owner": s["owner"]})
    return out[:300]


def _git(r: Path, *args) -> str:
    try:
        return subprocess.run(["git", *args], cwd=r, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


# ---------------------------------------------------------------- state and backends
def _state_path(r: Path) -> Path:
    return r / ".wren" / STATE


def _state(r: Path) -> dict:
    p = _state_path(r)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_state(r: Path, st: dict) -> None:
    p = _state_path(r)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st), encoding="utf-8")


def _me(r: Path) -> tuple[str, str | None]:
    cfg = cloud.load(r)
    if cfg:
        return cfg["name"], cfg.get("label") if cfg.get("kind") == "agent" else None
    from wren import config
    me = os.environ.get("WREN_ME") or config.load().get("team", {}).get("me") or "someone"
    return me, os.environ.get("WREN_AGENT")


class Local:
    """No online group: the channel is two files in .wren-team/, shared through git like the rest of team mode."""

    def __init__(self, r: Path):
        self.r = r
        self.log = r / team.TEAM_DIR / "agents.jsonl"
        self.reg = r / team.TEAM_DIR / "agents-registry.json"
        self.links = r / team.TEAM_DIR / "agents-links.json"

    def _events(self) -> list[dict]:
        if not self.log.exists():
            return []
        out = []
        for i, line in enumerate(self.log.read_text(encoding="utf-8").splitlines(), 1):
            try:
                out.append({"id": i, **json.loads(line)})
            except ValueError:
                continue
        return out

    def _append(self, ev: dict) -> int:
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return len(self.log.read_text(encoding="utf-8").splitlines())

    def note(self, body: dict) -> dict:
        me, agent = _me(self.r)
        reg = json.loads(self.reg.read_text(encoding="utf-8")) if self.reg.exists() else []
        conflicts = []
        if body.get("kind") in ("built", "changed"):
            for s in body.get("symbols", []):
                old = next((x for x in reg if x["kind"] == s["kind"] and x["name"] == s["name"]), None)
                if old and old["owner"] != me and old.get("signature") and s.get("signature") and old["signature"] != s["signature"]:
                    conflicts.append({"kind": s["kind"], "name": s["name"], "theirs": old["signature"], "theirs_owner": old["owner"],
                                      "theirs_file": old.get("file"), "ours": s["signature"]})
                    continue
                reg = [x for x in reg if not (x["kind"] == s["kind"] and x["name"] == s["name"])]
                reg.append({**s, "owner": me, "agent": agent, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        if body.get("kind") == "removed":
            gone = {(s["kind"], s["name"]) for s in body.get("symbols", [])}
            reg = [x for x in reg if not ((x["kind"], x["name"]) in gone and x["owner"] == me)]
        self.reg.parent.mkdir(parents=True, exist_ok=True)
        self.reg.write_text(json.dumps(reg, indent=1), encoding="utf-8")
        t = time.strftime("%Y-%m-%dT%H:%M:%S")
        data = {k: body.get(k) for k in ("kind", "symbols", "files", "to", "reply_to")}
        uses = [u for u in body.get("uses") or [] if u.get("name")]
        if uses:
            links = json.loads(self.links.read_text(encoding="utf-8")) if self.links.exists() else []
            n = 0
            for u in uses:
                k = next((x for x in reg if x["name"] == u["name"] and x["kind"] == u.get("kind")), None) or next((x for x in reg if x["name"] == u["name"]), None)
                if not k or k["owner"] == me:
                    continue
                row = {"owner": me, "file": u.get("file") or "(unknown file)", "to_kind": k["kind"], "to_name": k["name"], "to_owner": k["owner"], "updated_at": t}
                links = [x for x in links if (x["owner"], x["file"], x["to_kind"], x["to_name"]) != (row["owner"], row["file"], row["to_kind"], row["to_name"])] + [row]
                n += 1
            self.links.write_text(json.dumps(links, indent=1), encoding="utf-8")
            if n:
                data["uses"] = n
        nid = self._append({"t": t, "actor": me, "agent": agent, "verb": "agent", "channel": "agents", "task": body.get("task_id"),
                            "detail": body["summary"], "data": data})
        for c in conflicts:
            self._append({"t": t, "actor": me, "agent": agent, "verb": "agent", "channel": "agents",
                          "detail": f"Conflict on {c['kind']} {c['name']}: {c['theirs_owner']} has `{c['theirs']}`, {me} has `{c['ours']}`. "
                                    "Agree on one before merging.",
                          "data": {"kind": "conflict", "to": [c["theirs_owner"], me], "symbols": [{"kind": c["kind"], "name": c["name"]}]}})
        return {"id": nid, "conflicts": conflicts}

    def inbox(self, since: int) -> dict:
        me, _ = _me(self.r)
        evs = [e for e in self._events() if e["id"] > since]
        mine = [e for e in evs if (e["actor"] != me and (not (e.get("data") or {}).get("to") or me in e["data"]["to"]))
                or ((e.get("data") or {}).get("kind") == "conflict" and me in e["data"].get("to", []))]
        return {"events": mine, "last": evs[-1]["id"] if evs else since, "me": me}

    def feed(self) -> dict:
        return {"events": self._events()[-100:]}

    def registry(self) -> dict:
        return {"symbols": json.loads(self.reg.read_text(encoding="utf-8")) if self.reg.exists() else [],
                "links": json.loads(self.links.read_text(encoding="utf-8")) if self.links.exists() else []}


class Online:
    def __init__(self, c: cloud.Client):
        self.c = c

    def note(self, body: dict) -> dict:
        return self.c.call("POST", "/agents/note", body)

    def inbox(self, since: int) -> dict:
        return self.c.call("GET", f"/agents/inbox?since={int(since)}&limit=200")

    def feed(self) -> dict:
        return self.c.call("GET", "/agents/feed?limit=100")

    def registry(self) -> dict:
        return self.c.call("GET", "/agents/registry")


def backend(root=None):
    r = team.root(root)
    c = cloud.client(r)
    return Online(c) if c else Local(r)


# ---------------------------------------------------------------- what agents and hooks call
def note(root, summary: str, kind: str = "note", symbols=None, files=None, to=None, reply_to=None, task_id=None, uses=None) -> dict:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    body = {"kind": kind, "summary": str(summary)[:1500], "symbols": symbols or [], "files": files or [],
            "to": ([to] if isinstance(to, str) else to) or [], "reply_to": reply_to, "task_id": task_id}
    if uses:
        body["uses"] = uses
    return backend(root).note(body)


def describe(items: list[dict], limit: int = 8) -> str:
    def one(s):
        sig = s.get("signature") or s["name"]
        return f"{s['kind']} `{sig}`"
    head = ", ".join(one(s) for s in items[:limit])
    return head + (f" and {len(items) - limit} more" if len(items) > limit else "")


def describe_uses(uses: list[dict], limit: int = 5) -> str:
    seen, items = set(), []
    for u in uses:
        if (u["owner"], u["name"]) not in seen:
            seen.add((u["owner"], u["name"]))
            items.append(f"{u['owner']}'s `{u['name']}`")
    return ", ".join(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def publish(root=None, since: str | None = None) -> dict | None:
    """Tell the team's agents what the latest commit(s) added or removed. Called by the post-commit hook."""
    r = team.root(root)
    head = _git(r, "rev-parse", "HEAD").strip()
    if not head:
        return None
    st = _state(r)
    base = since or st.get("published")
    if base and not _git(r, "cat-file", "-t", base).strip():
        base = None
    if base == head:
        return None
    rng = f"{base}..{head}" if base else None
    diff = _git(r, "diff", "--unified=0", "--no-color", base, head) if base else _git(r, "show", "--unified=0", "--no-color", "--format=", head)
    msgs = _git(r, "log", "--format=%s", rng).strip().splitlines() if rng else [_git(r, "log", "-1", "--format=%s").strip()]
    d = parse_diff(diff)
    st["published"] = head
    _save_state(r, st)
    uses = []
    if d["added"]:
        try:
            uses = find_uses(d["added"], backend(r).registry().get("symbols", []), _me(r)[0])
        except Exception:  # the hook must never break a commit; links are a nice-to-have
            uses = []
    out = {"files": d["files"], "built": d["built"], "removed": d["removed"], "uses": uses, "sent": []}
    what = "; ".join(m for m in msgs[:3] if m) or "latest work"
    if uses and not d["built"]:
        owners = sorted({u["owner"] for u in uses})
        out["sent"].append(note(r, f"Now uses {describe_uses(uses)} ({what}).", "note", [], d["files"], to=owners, uses=uses))
    if not (d["built"] or d["removed"]):
        return out  # docs or style changes: nothing another agent needs to wire up
    if d["built"]:
        new = [s for s in d["built"] if s not in d["changed"]]
        parts = []
        if new:
            parts.append(f"built {describe(new)}")
        if d["changed"]:
            parts.append(f"changed {describe(d['changed'])}")
        text = " and ".join(parts)
        if uses:
            text += f"; uses {describe_uses(uses)}"
        res = note(r, f"{text[:1].upper()}{text[1:]} ({what}).", "built", d["built"], d["files"], uses=uses)
        out["sent"].append(res)
    if d["removed"]:
        out["sent"].append(note(r, f"Removed {describe(d['removed'])} ({what}). Don't call these any more.", "removed", d["removed"], d["files"]))
    return out


def inbox(root=None, mark: bool = True, everything: bool = False) -> dict:
    r = team.root(root)
    st = _state(r)
    since = 0 if everything else int(st.get("seen", 0))
    res = backend(r).inbox(since)
    if mark and res.get("last", since) != since:
        st["seen"] = res["last"]
        _save_state(r, st)
    return res


def _local_hhmm(t: str) -> str:
    """Online times are UTC (…Z or +00:00); show them in this laptop's time like the local ones."""
    if t.endswith("Z") or re.search(r"[+-]\d\d:\d\d$", t):
        from datetime import datetime
        try:
            return datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone().strftime("%H:%M")
        except ValueError:
            pass
    return t[11:16]


def render(events: list[dict], hook: bool = False) -> str:
    if not events:
        return ""
    lines = ["[Wren agent channel] New from your teammates' AI agents since you last checked. Use it: call the endpoints "
             "and functions exactly as declared, don't rebuild what exists, and resolve conflicts before merging."] if hook else []
    for e in events[-25:]:
        data = e.get("data") or {}
        kind = data.get("kind", "note")
        who = f"{e['actor']}'s agent ({e['agent']})" if e.get("agent") else e["actor"]
        when = _local_hhmm(str(e.get("t", "")))
        tag = {"conflict": "CONFLICT", "question": "QUESTION", "needs": "NEEDS", "removed": "REMOVED", "answer": "ANSWER"}.get(kind, "")
        detail = str(e.get("detail", ""))
        if tag and detail.lower().startswith(tag.lower()):
            tag = ""
        line = f"- {when} #{e.get('id', '')} {who}: {tag + ' ' if tag else ''}{detail}"
        syms = [s for s in data.get("symbols") or [] if s.get("file")][:6]
        if syms and kind in ("built", "changed"):
            line += " Files: " + ", ".join(sorted({s["file"] for s in syms}))
        if kind == "question":
            line += f"  (answer: wren agents answer {e.get('id')} \"...\" or the agents_answer tool)"
        lines.append(line)
    if hook:
        lines.append("Full list of what exists: `wren agents registry` (or the agents_registry tool).")
    return "\n".join(lines)


def ask(root, to: str, question: str) -> dict:
    return note(root, question, "question", to=[to])


def answer(root, reply_to: int, text: str, to: str | None = None) -> dict:
    return note(root, text, "answer", to=[to] if to else None, reply_to=int(reply_to))


def registry(root=None, owner: str | None = None) -> list[dict]:
    syms = backend(root).registry().get("symbols", [])
    return [s for s in syms if not owner or s["owner"].lower() == owner.lower()]


def render_registry(syms: list[dict]) -> str:
    if not syms:
        return "Nothing registered yet. Commit some code with `wren agents hooks` installed, or post with `wren agents note`."
    out, by = [], {}
    for s in syms:
        by.setdefault(s["owner"], []).append(s)
    for owner, items in sorted(by.items()):
        out.append(f"{owner}:")
        for s in sorted(items, key=lambda x: (x["kind"], x["name"])):
            out.append(f"  {s['kind']:9} {s.get('signature') or s['name']}" + (f"   ({s['file']})" if s.get("file") else ""))
    return "\n".join(out)


# ---------------------------------------------------------------- hooks: what makes it automatic
def _wren_cmd() -> str:
    return f"{shlex.quote(sys.executable)} -m wren"


def install_hooks(root=None) -> list[str]:
    r = team.root(root)
    done = []
    hooks = r / ".git" / "hooks"
    if hooks.exists():
        h = hooks / "post-commit"
        line = f"{_wren_cmd()} agents publish --quiet >/dev/null 2>&1 || true  # wren: tell teammates' agents what this commit built\n"
        old = h.read_text(encoding="utf-8") if h.exists() else "#!/bin/sh\n"
        if "agents publish" not in old:
            h.write_text(old.rstrip("\n") + "\n" + line, encoding="utf-8")
        h.chmod(0o755)
        done.append(str(h.relative_to(r)))
    # Claude Code: settings.local.json is per person and not committed, so each teammate's path to Python is fine.
    sp = r / ".claude" / "settings.local.json"
    try:
        s = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    except ValueError:
        s = {}
    cmd = f"{_wren_cmd()} agents inbox --hook"
    hk = s.setdefault("hooks", {})
    for event in ("SessionStart", "UserPromptSubmit"):
        entries = hk.setdefault(event, [])
        if not any(cmd.split(" -m ")[-1] in json.dumps(e) for e in entries):
            entries.append({"hooks": [{"type": "command", "command": cmd + (" --all" if event == "SessionStart" else ""), "timeout": 15}]})
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(s, indent=2) + "\n", encoding="utf-8")
    done.append(str(sp.relative_to(r)))
    note_md = ("\n## Agent channel (Wren)\nTeammates' AI agents share what they build. Before writing code that calls another "
               "module, check `agents_registry` (or `wren agents registry`) and use the exact signatures listed. After you build "
               "an endpoint, function, type or env var others will use, post it with `agents_note` (kind `built`, with symbols). "
               "If you need something from another module, post kind `needs` to its owner instead of building it yourself. "
               "Answer questions addressed to you with `agents_answer`. Commits are announced automatically.\n")
    for fname in ("AGENTS.md", "CLAUDE.md"):
        p = r / fname
        old = p.read_text(encoding="utf-8") if p.exists() else ""
        if "Agent channel (Wren)" not in old:
            p.write_text(old + note_md, encoding="utf-8")
            done.append(fname)
    return done
