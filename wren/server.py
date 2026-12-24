"""Local API on 127.0.0.1 (never exposed). Every request needs the token in ~/.wren/token.
Clients: VS Code extension, floating mascot, CLI, and the /hud web panel (chat + mic)."""
from __future__ import annotations

import hmac
import json
import os
import queue
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from wren import config, hack, promptpro, report, review
from wren.agents import Ctx, coach
from wren.brain import Brain
from wren.llm import get_provider, LLMError
from wren.orchestrator import run_research

REF_RX = re.compile(r"(?<![\w/])((?:[\w.-]+/)*[\w.-]+\.[A-Za-z0-9]{1,6}):(\d+)")


def extract_refs(text: str, root: Path) -> list[dict]:
    out, seen = [], set()
    for m in REF_RX.finditer(text or ""):
        f, ln = m.group(1), int(m.group(2))
        if (f, ln) in seen or not (root / f).exists():
            continue
        seen.add((f, ln))
        out.append({"file": f, "line": ln, "label": f"{Path(f).name}:{ln}"})
    return out


class Engine:
    """Shared state behind the HTTP layer (also used directly by tests)."""

    def __init__(self, project=None):
        self.cfg = config.load()
        self.brains: dict[str, Brain] = {}
        self.default_project = str(config.project_dir(project))
        self.jobs: dict[str, dict] = {}
        self.reveals: "queue.Queue[dict]" = queue.Queue()
        self.events: list[dict] = []
        self.lock = threading.Lock()

    def brain(self, project=None) -> Brain:
        key = str(config.project_dir(project or self.default_project))
        if key not in self.brains:
            config.require(self.cfg, "read_project")
            self.brains[key] = Brain(key, self.cfg.get("extra_brain_paths"))
        return self.brains[key]

    def ctx(self, progress=None) -> Ctx:
        try:
            p = get_provider(self.cfg)
        except LLMError as e:
            from wren.llm import Offline
            p = Offline()
            self.log("brain", str(e))
        return Ctx(provider=p, cfg=self.cfg, progress=progress)

    def log(self, kind: str, msg: str):
        with self.lock:
            self.events.append({"t": time.time(), "kind": kind, "msg": msg})
            self.events = self.events[-200:]

    # ---- actions ----
    def ask(self, question: str, project=None) -> dict:
        b = self.brain(project)
        budget = int(self.cfg.get("context_budget_tokens", 1800))
        context, refs = b.context(question, budget)
        ctx = self.ctx()
        if not ctx.provider.offline:
            config.require(self.cfg, "send_to_ai")
        answer = coach(question, context, b.summary(), hack.status(b.root), ctx)
        refs = extract_refs(answer, b.root) or refs[:6]
        self.log("ask", question[:80])
        return {"answer": answer, "refs": refs, "brain": ctx.provider.name, "errors": ctx.errors}

    def start_research(self, topic: str, hours: int = 24, team: int = 4, project=None) -> str:
        jid = uuid.uuid4().hex[:10]
        job = {"id": jid, "topic": topic, "status": "running", "stage": "starting", "log": [], "started": time.time()}
        self.jobs[jid] = job

        def progress(stage, msg=""):
            job["stage"] = stage
            job["log"].append(f"{stage}: {msg}")
            self.log("research", f"{stage}: {msg}")

        def work():
            try:
                ctx = self.ctx(progress)
                if not ctx.provider.offline:
                    config.require(self.cfg, "send_to_ai")
                st = run_research(topic, ctx, hours, team)
                path = report.save(st, project or self.default_project)
                job.update(status="done", report=str(path), markdown=report.render(st),
                           score=st.get("score_avg"), stage="done")
                self.log("done", f"research finished: {topic[:60]}")
            except Exception as e:  # noqa: BLE001 — job errors are reported to the client
                job.update(status="error", error=str(e), stage="error")

        threading.Thread(target=work, daemon=True).start()
        return jid

    def decide(self, ideas: str, topic: str, project=None) -> dict:
        config.require(self.cfg, "web_research")
        from wren import decide
        ctx = self.ctx()
        self.log("research", "decide: reading the evidence")
        b = decide.brief(topic, ideas, mode=self.cfg.get("research", {}).get("rubric", "hackathon"),
                         provider=None if ctx.provider.offline or not config.allowed(self.cfg, "send_to_ai") else ctx.provider)
        self.log("done", f"decided: {b['ranked'][0]['idea'][:60]}")
        return {"markdown": b["markdown"], "pick": b["ranked"][0]["idea"], "confidence": b["confidence"]}

    def prompt(self, description: str, project=None) -> dict:
        ctx = self.ctx()
        return promptpro.enhance(description, self.brain(project), ctx)

    def review(self, project=None) -> dict:
        b = self.brain(project)
        res = review.review(b.root, config.allowed(self.cfg, "run_coderabbit"))
        res["markdown"] = review.render(res)
        return res

    def propose(self, file: str, new_text: str, reason: str, project=None) -> dict:
        """Suggested edit → .wren/proposals. VS Code shows a diff; the user decides."""
        config.require(self.cfg, "write_proposals")
        b = self.brain(project)
        target = (b.root / file).resolve()
        if b.root.resolve() not in target.parents:
            raise ValueError("file outside project")
        pid = uuid.uuid4().hex[:8]
        d = b.state / "proposals"
        d.mkdir(parents=True, exist_ok=True)
        meta = {"id": pid, "file": file, "reason": reason, "created": time.time()}
        (d / f"{pid}.json").write_text(json.dumps(meta))
        (d / f"{pid}.new").write_text(new_text, encoding="utf-8")
        self.reveal(file, 1, f"Proposed change: {reason}", proposal=pid)
        return meta

    def reveal(self, file: str, line: int, note: str = "", proposal: str | None = None):
        self.reveals.put({"file": file, "line": int(line), "note": note, "proposal": proposal,
                          "project": self.default_project})


APP_DIR = Path(__file__).parent / "data" / "app"
MEMBER_GET = {"/boards", "/board", "/agents/feed", "/agents/registry", "/team/plan", "/team/board", "/team/activity", "/team/docs", "/team/doc", "/group"}   # what a group member's personal key can reach
MEMBER_POST = {"/board/save", "/board/delete", "/agents/note", "/team/move", "/team/comment", "/team/post", "/team/task", "/team/task/assign", "/team/task/delete", "/ask", "/group/update", "/group/rules", "/group/invite", "/group/request", "/group/add", "/group/admin", "/group/leader", "/group/remove", "/group/leave"}
APP_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
             ".woff2": "font/woff2", ".png": "image/png", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}
APP_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
           "connect-src 'self'; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def team_docs(root: Path) -> list[dict]:
    """Markdown the team reads together: the plan, per-person procedures, the feed, the repo's docs. Nothing else is served."""
    root = Path(root)
    picks = [root / n for n in ("TEAM.md", "README.md", "AGENTS.md")] + [root / ".wren-team" / "feed.md"]
    picks += sorted((root / ".wren-team" / "tasks").glob("*.md")) + sorted((root / "docs").rglob("*.md"))[:40]
    out = []
    for f in picks:
        if f.is_file() and f.stat().st_size < 400_000:
            rel = f.relative_to(root).as_posix()
            kind = "plan" if rel in ("TEAM.md", "AGENTS.md") else "task list" if rel.startswith(".wren-team/tasks/") else \
                "feed" if rel.endswith("feed.md") else "doc"
            out.append({"path": rel, "title": f.stem.replace("-", " ").replace("_", " "), "kind": kind,
                        "updated": int(f.stat().st_mtime)})
    return out


def make_handler(engine: Engine, token: str, allowed_hosts=()):
    hud = (Path(__file__).parent / "data" / "hud.html").read_text(encoding="utf-8")
    allowed = {"127.0.0.1", "localhost", "::1", *[h.lower() for h in allowed_hosts]}

    class H(BaseHTTPRequestHandler):
        server_version = "wren"

        def log_message(self, *a):  # keep the terminal quiet
            pass

        def _send(self, code: int, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else (
                body.encode() if isinstance(body, str) else json.dumps(body).encode())
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _local_host(self) -> bool:
            # Blocks DNS-rebinding: a malicious site resolving its own domain to 127.0.0.1.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            return host in allowed

        def _authed(self, qs) -> bool:
            t = self.headers.get("X-Wren-Token") or (qs.get("token") or [""])[0]
            return hmac.compare_digest(t.encode(), token.encode())  # constant time: the app can be reachable on Wi-Fi

        def _who(self, qs):
            """('master', None) for this laptop's key, ('member', name) for a group member's personal key, else None."""
            if self._authed(qs):
                return ("master", None)
            from wren import group
            name = group.who(engine.default_project, self.headers.get("X-Wren-Token") or "")
            return ("member", name) if name else None

        def _me(self, ident, b=None):
            return ident[1] if ident[0] == "member" else ((b or {}).get("me") or engine.cfg.get("team", {}).get("me"))

        def _static(self, rel: str):
            rel = rel or "index.html"
            f = (APP_DIR / rel).resolve()
            if APP_DIR.resolve() not in f.parents or not f.is_file() or f.suffix not in APP_TYPES:
                return self._send(404, {"error": "not found"})
            data = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", APP_TYPES[f.suffix])
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Security-Policy", APP_CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def _json(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 2_000_000:
                raise ValueError("body too large")
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if not self._local_host():
                return self._send(403, {"error": "bad host"})
            if u.path == "/health":
                return self._send(200, {"ok": True, "project": engine.default_project})
            if u.path == "/app":
                self.send_response(301)
                self.send_header("Location", "/app/")
                self.end_headers()
                return
            if u.path.startswith("/app/"):  # the app's own files are public code; every API call below needs the token
                return self._static(u.path[len("/app/"):])
            if u.path in ("/group/preview", "/group/join-status"):  # guarded by the invite code / request secret instead
                from wren import group
                try:
                    if u.path == "/group/preview":
                        return self._send(200, group.preview(engine.default_project, (qs.get("code") or [""])[0], engine.cfg.get("team", {}).get("me")))
                    return self._send(200, group.join_status(engine.default_project, (qs.get("id") or [""])[0], (qs.get("secret") or [""])[0]))
                except ValueError as e:
                    return self._send(403, {"error": str(e)})
            ident = self._who(qs)
            if not ident:
                return self._send(401, {"error": "This key no longer works. You may have been removed from the group."})
            if ident[0] == "member" and u.path not in MEMBER_GET:
                return self._send(403, {"error": "Only the laptop running Wren can open that."})
            try:
                if u.path == "/hud":
                    return self._send(200, hud.replace("__TOKEN__", token), "text/html; charset=utf-8")
                if u.path.startswith("/jobs/"):
                    j = engine.jobs.get(u.path.split("/")[-1])
                    return self._send(200 if j else 404, j or {"error": "no such job"})
                if u.path == "/reveal/next":
                    try:
                        item = engine.reveals.get(timeout=float((qs.get("wait") or ["25"])[0]))
                        return self._send(200, item)
                    except queue.Empty:
                        return self._send(204, b"")
                if u.path in ("/boards", "/board"):
                    from wren import boards
                    try:
                        if u.path == "/boards":
                            return self._send(200, {"boards": boards.list_boards(engine.default_project)})
                        return self._send(200, {"board": boards.get(engine.default_project, (qs.get("id") or [""])[0])})
                    except boards.BoardError as e:
                        return self._send(e.status, {"error": str(e)})
                if u.path in ("/agents/feed", "/agents/registry"):
                    from wren import agentbus
                    bk = agentbus.backend(engine.default_project)
                    return self._send(200, bk.feed() if u.path.endswith("feed") else bk.registry())
                if u.path == "/group":
                    from wren import group
                    return self._send(200, {"group": group.view(engine.default_project, self._me(ident), engine.cfg.get("team", {}).get("me"))})
                if u.path == "/connect":  # phones get the group's invite link, never this laptop's key
                    from wren import group
                    g = group.load(engine.default_project)
                    if not g:
                        return self._send(200, {"urls": {}, "need_group": True})
                    code = group.invite(engine.default_project, self._me(ident) or group.leader(g), "get")
                    return self._send(200, {"urls": {k: f"{v}#join={code}" for k, v in getattr(engine, "share_urls", {}).items()}})
                if u.path == "/team/plan":
                    from wren import team
                    proj = (qs.get("project") or [None])[0] or engine.default_project
                    from wren import group
                    plan = team.load(team.root(proj)) or {}
                    g = group.load(proj)
                    me = self._me(ident)
                    keep = ("idea", "members", "modules", "endpoints", "entity", "stack", "hours", "version")
                    clock = (g and g["kind"] == "project" and group.clock(g)) or hack.status(proj) or group.clock(g)
                    return self._send(200, {**{k: plan.get(k) for k in keep}, "hack": clock, "me": me,
                                            "group": group.view(proj, me, engine.cfg.get("team", {}).get("me")), "who": ident[0]})
                if u.path in ("/team/docs", "/team/doc"):
                    from wren import team
                    root = team.root((qs.get("project") or [None])[0] or engine.default_project)
                    docs = team_docs(root)
                    if u.path == "/team/docs":
                        return self._send(200, {"docs": docs})
                    want = (qs.get("path") or [""])[0]
                    if want not in {d["path"] for d in docs}:  # only listed files, never arbitrary paths
                        return self._send(404, {"error": "no such doc"})
                    return self._send(200, {"path": want, "text": (root / want).read_text(encoding="utf-8", errors="replace")})
                if u.path in ("/team/activity", "/team/board"):
                    from wren import team
                    proj = (qs.get("project") or [None])[0] or engine.default_project
                    if u.path == "/team/board":
                        return self._send(200, team.board_columns(proj))
                    return self._send(200, {"events": team.activity(proj, int((qs.get("limit") or ["40"])[0]),
                                                                    (qs.get("channel") or [None])[0])})
                if u.path == "/status":
                    b = engine.brain()
                    return self._send(200, {"project": b.summary(), "hack": hack.status(b.root),
                                            "brain": engine.ctx().provider.name,
                                            "mascot": engine.cfg["mascot"],
                                            "events": engine.events[-15:]})
                return self._send(404, {"error": "not found"})
            except config.PermissionDenied as e:
                return self._send(403, {"error": str(e), "permission": e.perm})
            except Exception as e:  # noqa: BLE001
                return self._send(500, {"error": str(e)})

        def do_POST(self):
            u = urlparse(self.path)
            if not self._local_host():
                return self._send(403, {"error": "bad host"})
            if u.path == "/group/join":  # guarded by the invite code
                from wren import group
                try:
                    b = self._json()
                    return self._send(200, group.join(engine.default_project, b.get("code", ""), b.get("name", ""), b.get("area", ""),
                                                      engine.cfg.get("team", {}).get("me")))
                except (ValueError, json.JSONDecodeError) as e:
                    return self._send(403, {"error": str(e)})
            ident = self._who(parse_qs(u.query))
            if not ident:
                return self._send(401, {"error": "This key no longer works. You may have been removed from the group."})
            if ident[0] == "member" and u.path not in MEMBER_POST:
                return self._send(403, {"error": "Only the laptop running Wren can do that."})
            try:
                b = self._json()
                if ident[0] == "member":
                    b.pop("project", None)  # members act on the leader's project only
                p = b.get("project")
                me = self._me(ident, b)
                if u.path.startswith(("/team/", "/group/")) or u.path == "/ask":
                    from wren import group
                    g = group.load(p or engine.default_project)
                    if g and u.path != "/group/create":
                        if not group.member(g, me):
                            raise group.GroupError("Choose who you are in Settings first." if ident[0] == "master"
                                                   else "You're not in this group any more.")
                        if u.path == "/ask" and not group.can(g, me, "ask_wren"):
                            raise group.GroupError("The group's settings don't let you use Ask Wren.")
                        if u.path == "/team/post" and (b.get("channel") or "general") == "general" and not group.can(g, me, "send_general"):
                            raise group.GroupError("Only admins can send messages in #general.")
                        if u.path == "/team/task" and not group.can(g, me, "create_tasks"):
                            raise group.GroupError("Only admins can create tasks in this group.")
                        if u.path in ("/team/task/assign", "/team/task/delete"):
                            from wren import team as _t
                            owner, t = _t._find(_t.load(_t.root(p or engine.default_project)), b["task_id"])
                            ok = group.is_admin(g, me) or (u.path.endswith("assign") and owner == me) or \
                                (u.path.endswith("delete") and t.get("created_by") == me)
                            if not ok:
                                raise group.GroupError("Only admins (or the task's owner) can do that.")
                if u.path == "/ask":
                    return self._send(200, engine.ask(b["question"], p))
                if u.path == "/research":
                    return self._send(202, {"job": engine.start_research(b["topic"], int(b.get("hours", 24)), int(b.get("team", 4)), p)})
                if u.path == "/decide":
                    return self._send(200, engine.decide(b["ideas"], b.get("topic") or b["ideas"], p))
                if u.path == "/debt":
                    from wren import debtsight
                    config.require(engine.cfg, "read_project")
                    root = p or engine.default_project
                    dc = engine.cfg.get("debt", {})
                    r = debtsight.scan(root, check_vulns=dc.get("check_vulns", True) and config.allowed(engine.cfg, "web_research"),
                                       hourly_rate=float(dc.get("hourly_rate", 50)), currency=dc.get("currency", "USD"))
                    paths = debtsight.write_outputs(root, r)
                    engine.log("done", f"debt grade {r['summary']['grade']}")
                    return self._send(200, {"markdown": debtsight.markdown(r), "summary": r["summary"],
                                            "issues": r["issues"][:200], "html": paths["html"]})
                if u.path == "/team/check":
                    from wren import scaffold_link as sl
                    from wren import team
                    res = team.check(p or engine.default_project)
                    root = team.root(p or engine.default_project)
                    if sl.read_binding(root):  # add the live team picture from the Scaffold engine
                        try:
                            res["scaffold"] = sl.pull(sl.Client.from_root(root))["markdown"]
                            res["markdown"] = res["scaffold"] + "\n\n" + res["markdown"]
                        except sl.ScaffoldError as e:
                            res["markdown"] += f"\n\n_Scaffold engine not reachable: {e}_"
                    return self._send(200, res)
                if u.path in ("/board/save", "/board/delete"):
                    from wren import boards, group
                    root = p or engine.default_project
                    g = group.load(root)
                    if g and not group.member(g, me):
                        raise group.GroupError("You're not in this group any more.")
                    try:
                        if u.path == "/board/save":
                            return self._send(200, {"board": boards.save(root, me or "someone", b)})
                        return self._send(200, boards.delete(root, me or "someone", b.get("id"), bool(not g or group.is_admin(g, me))))
                    except boards.BoardError as e:
                        return self._send(e.status, e.body or {"error": str(e)})
                if u.path == "/agents/note":
                    from wren import agentbus
                    os.environ["WREN_ME"] = me or ""  # the local channel signs notes with the caller's name
                    return self._send(200, agentbus.note(p or engine.default_project, b.get("summary", ""), b.get("kind", "note"),
                                                         b.get("symbols") or [], b.get("files") or [], b.get("to") or None, b.get("reply_to")))
                if u.path.startswith("/group/"):
                    from wren import group
                    root = p or engine.default_project
                    a = u.path[len("/group/"):]
                    if a == "create":
                        if ident[0] != "master":
                            raise group.GroupError("Groups are created on the laptop that runs Wren.")
                        group.create(root, b["name"], b.get("me") or me or "", b.get("description", ""), b.get("kind", "hackathon"),
                                     b.get("deadline"), b.get("area", ""))
                        if not engine.cfg.get("team", {}).get("me"):  # this laptop now knows who its owner is
                            engine.cfg.setdefault("team", {})["me"] = b.get("me") or me
                            config.save(engine.cfg)
                    elif a == "update":
                        group.update_info(root, me, b.get("name"), b.get("description"), b.get("deadline", ""), b.get("kind"))
                    elif a == "rules":
                        group.set_rules(root, me, **{k: v for k, v in b.items() if k in group.RULES})
                    elif a == "invite":
                        group.invite(root, me, b.get("action", "get"))
                    elif a == "request":
                        group.decide(root, me, b["id"], bool(b.get("approve")))
                    elif a == "add":
                        group.add(root, me, b["name"], b.get("area", ""))
                    elif a == "admin":
                        group.make_admin(root, me, b["name"], bool(b.get("make", True)))
                    elif a == "leader":
                        group.transfer(root, me, b["name"])
                    elif a == "remove":
                        group.remove(root, me, b["name"])
                    elif a == "leave":
                        group.leave(root, me, b.get("new_leader"))
                        return self._send(200, {"left": True})
                    else:
                        return self._send(404, {"error": "not found"})
                    return self._send(200, {"group": group.view(root, me, engine.cfg.get("team", {}).get("me"))})
                if u.path in ("/team/task", "/team/task/assign", "/team/task/delete"):
                    from wren import team
                    proj = p or engine.default_project
                    if u.path == "/team/task":
                        return self._send(200, team.add_task(proj, me, b["text"], b.get("owner") or me, b.get("due", "")))
                    if u.path.endswith("assign"):
                        return self._send(200, team.assign_task(proj, me, b["task_id"], b["owner"]))
                    team.delete_task(proj, me, b["task_id"])
                    return self._send(200, {"ok": True})
                if u.path == "/team/move":
                    from wren import team
                    proj = p or engine.default_project
                    if b.get("status") == "claim":
                        return self._send(200, team.claim_task(me, b["task_id"], None, proj))
                    return self._send(200, team.move(me, b["task_id"], b["status"], b.get("note", ""), None, proj))
                if u.path == "/team/post":
                    from wren import team
                    text = str(b["text"]).strip()
                    if not text:
                        raise ValueError("empty message")
                    return self._send(200, team.post(me, text[:2000], b.get("channel") or "general", None, b.get("task_id"),
                                                     p or engine.default_project))
                if u.path == "/team/comment":
                    from wren import team
                    return self._send(200, team.comment(me, b["task_id"], b["text"], None, p or engine.default_project))
                if u.path == "/prompt":
                    return self._send(200, engine.prompt(b["description"], p))
                if u.path == "/review":
                    return self._send(200, engine.review(p))
                if u.path == "/reveal":
                    engine.reveal(b["file"], b.get("line", 1), b.get("note", ""))
                    return self._send(200, {"ok": True})
                if u.path == "/mood":
                    st = b.get("state", "happy")
                    if st not in ("happy", "sad", "alert", "working", "sleep", "idle"):
                        raise ValueError("unknown mood")
                    engine.log("mood", f"{st}:{float(b.get('seconds', 4))}")
                    return self._send(200, {"ok": True})
                if u.path == "/remember":
                    path = engine.brain(p).remember(b["note"], b.get("title", ""))
                    return self._send(200, {"saved": str(path)})
                if u.path == "/propose":
                    return self._send(200, engine.propose(b["file"], b["new_text"], b.get("reason", ""), p))
                if u.path == "/index":
                    return self._send(200, engine.brain(p).build(force=bool(b.get("force"))))
                return self._send(404, {"error": "not found"})
            except config.PermissionDenied as e:
                return self._send(403, {"error": str(e), "permission": e.perm})
            except ValueError as e:
                from wren.group import GroupError
                if isinstance(e, GroupError):
                    return self._send(403, {"error": str(e)})
                return self._send(400, {"error": str(e)})
            except (KeyError, json.JSONDecodeError) as e:
                return self._send(400, {"error": f"bad request: missing {e}"})
            except Exception as e:  # noqa: BLE001
                return self._send(500, {"error": str(e)})

    return H


def serve(project=None, port: int | None = None, quiet: bool = False, bind: str = "127.0.0.1",
          allowed_hosts=()) -> ThreadingHTTPServer:
    engine = Engine(project)
    engine.share_urls = {}
    port = int(engine.cfg.get("port", 7373)) if port is None else port  # 0 = any free port (tests)
    srv = ThreadingHTTPServer((bind, port), make_handler(engine, config.token(), allowed_hosts))
    srv.engine = engine  # type: ignore[attr-defined]
    if not quiet:
        print(f"Wren engine on http://127.0.0.1:{port}  ·  project: {engine.default_project}")
        print(f"Web panel (chat + mic): http://127.0.0.1:{port}/hud?token={config.token()}")
    return srv
