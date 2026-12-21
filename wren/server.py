"""Local API on 127.0.0.1 (never exposed). Every request needs the token in ~/.wren/token.
Clients: VS Code extension, floating mascot, CLI, and the /hud web panel (chat + mic)."""
from __future__ import annotations

import json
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


def make_handler(engine: Engine, token: str):
    hud = (Path(__file__).parent / "data" / "hud.html").read_text(encoding="utf-8")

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
            return host in ("127.0.0.1", "localhost", "::1")

        def _authed(self, qs) -> bool:
            t = self.headers.get("X-Wren-Token") or (qs.get("token") or [""])[0]
            return t == token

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
            if not self._authed(qs):
                return self._send(401, {"error": "bad token"})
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
                if u.path in ("/team/activity", "/team/board"):
                    from wren import team
                    proj = (qs.get("project") or [None])[0] or engine.default_project
                    if u.path == "/team/board":
                        return self._send(200, team.board(proj))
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
            if not self._authed(parse_qs(u.query)):
                return self._send(401, {"error": "bad token"})
            try:
                b = self._json()
                p = b.get("project")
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
                if u.path == "/team/move":
                    from wren import team
                    proj = p or engine.default_project
                    me = b.get("me") or engine.cfg.get("team", {}).get("me")
                    if b.get("status") == "claim":
                        return self._send(200, team.claim(me, b["task_id"], None, proj))
                    return self._send(200, team.move(me, b["task_id"], b["status"], b.get("note", ""), None, proj))
                if u.path == "/team/comment":
                    from wren import team
                    me = b.get("me") or engine.cfg.get("team", {}).get("me")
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
            except (KeyError, ValueError, json.JSONDecodeError) as e:
                return self._send(400, {"error": f"bad request: {e}"})
            except Exception as e:  # noqa: BLE001
                return self._send(500, {"error": str(e)})

    return H


def serve(project=None, port: int | None = None, quiet: bool = False) -> ThreadingHTTPServer:
    engine = Engine(project)
    port = port or int(engine.cfg.get("port", 7373))
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(engine, config.token()))
    srv.engine = engine  # type: ignore[attr-defined]
    if not quiet:
        print(f"Wren engine on http://127.0.0.1:{port}  ·  project: {engine.default_project}")
        print(f"Web panel (chat + mic): http://127.0.0.1:{port}/hud?token={config.token()}")
    return srv
