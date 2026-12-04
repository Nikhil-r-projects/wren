"""MCP server (stdio, JSON-RPC 2.0) so Claude Code, Cursor, Codex and other agents can use Wren as tools.

    claude mcp add wren -- wren mcp          # Claude Code (runs on your Pro plan)

Design choice: inside an agent, the agent *is* the brain. So these tools never call an LLM themselves
(no recursion, no extra cost): they hand the agent research, real-world constraints, specialist playbooks
and small, relevant chunks of the project — the token-light context it needs to reason well.
"""
from __future__ import annotations

import json
import sys

from wren import __version__, config, hack, library, report
from wren.agents import Ctx
from wren.brain import Brain
from wren.llm import Offline

PROTOCOL = "2025-06-18"

TOOLS = [
    {"name": "wren_context",
     "description": "Get the few most relevant chunks of THIS project (code, notes, past research, graphify graph) for a question, each labelled path:line, under a token budget. Use before reading files.",
     "inputSchema": {"type": "object", "properties": {"question": {"type": "string"}, "budget_tokens": {"type": "integer", "default": 1500}}, "required": ["question"]}},
    {"name": "wren_find",
     "description": "Where is a function/class/route defined? Returns path:line matches instantly (no AI).",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "wren_research",
     "description": "Hackathon research run for a problem statement: live sources (papers, GitHub, HN, Devpost) with credibility scores, real-world failure modes, angle candidates, specialist playbooks, timed plan and pitch skeleton. Saves a report into .wren/research. Use its evidence to write your own synthesis.",
     "inputSchema": {"type": "object", "properties": {"topic": {"type": "string"}, "hours": {"type": "integer", "default": 24}, "team": {"type": "integer", "default": 4}}, "required": ["topic"]}},
    {"name": "wren_reality",
     "description": "Real-world constraints for an idea (partial adoption, rule-breaking, gamed rewards, connectivity, law, incumbents…) with what to design instead. Use to stress-test a plan.",
     "inputSchema": {"type": "object", "properties": {"topic": {"type": "string"}, "k": {"type": "integer", "default": 8}}, "required": ["topic"]}},
    {"name": "wren_specialists",
     "description": "Load the 3-6 most relevant specialist playbooks (domain experts, build recipes, pitch and judging craft) out of 200+.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "k": {"type": "integer", "default": 5}}, "required": ["query"]}},
    {"name": "wren_prompt",
     "description": "Turn a rough task description into a structured, professional prompt grounded in this project's real files and lines.",
     "inputSchema": {"type": "object", "properties": {"description": {"type": "string"}}, "required": ["description"]}},
    {"name": "wren_review",
     "description": "Vulnerability review of the project: CodeRabbit CLI (if installed and permitted) plus Wren's built-in scanner. Returns findings with path:line.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "wren_hack_status",
     "description": "Hackathon clock: time left, current milestone and the hour-by-hour plan (if a hackathon was started with `wren hack start`).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "wren_remember",
     "description": "Save a decision or lesson to the project's second brain (.wren/notes) so future sessions know it.",
     "inputSchema": {"type": "object", "properties": {"note": {"type": "string"}, "title": {"type": "string"}}, "required": ["note"]}},
]


class Server:
    def __init__(self, project=None):
        self.project = project
        self._brain = None

    @property
    def cfg(self):
        return config.load()

    def brain(self) -> Brain:
        config.require(self.cfg, "read_project")
        if self._brain is None:
            self._brain = Brain(self.project, self.cfg.get("extra_brain_paths"))
        return self._brain

    # ---- tools ----
    def wren_context(self, question, budget_tokens=1500):
        ctx, refs = self.brain().context(question, int(budget_tokens))
        return ctx or "Nothing relevant indexed yet. Try `wren index` or a more specific name."

    def wren_find(self, name):
        hits = self.brain().find_symbol(name)
        return "\n".join(f"{h['file']}:{h['line']}  {h['name']}" for h in hits) or f"No symbol matching '{name}'."

    def wren_research(self, topic, hours=24, team=4):
        from wren.orchestrator import run_research
        st = run_research(topic, Ctx(Offline(), self.cfg), int(hours), int(team))
        path = report.save(st, self.project)
        return f"Saved: {path}\n\n" + report.render(st)

    def wren_reality(self, topic, k=8):
        return library.render_realities(library.relevant_realities(topic, int(k)))

    def wren_specialists(self, query, k=5):
        items = library.route(query, k=int(k), pinned=self.cfg.get("pinned_specialists"))
        return library.render_playbooks(items) or "No specialist matched; try broader words."

    def wren_prompt(self, description):
        from wren.promptpro import enhance
        return enhance(description, self.brain(), Ctx(Offline(), self.cfg))["prompt"]

    def wren_review(self):
        from wren import review
        root = self.brain().root
        return review.render(review.review(root, config.allowed(self.cfg, "run_coderabbit")))

    def wren_hack_status(self):
        s = hack.status(self.project)
        if not s:
            return "No hackathon running. Start one with: wren hack start 24"
        plan = "\n".join(f"  {w}: {t}" for w, t in s["plan"])
        return f"{s['left']} left · now: {s['milestone']} (due in {s['milestone_due_in']})\n{plan}"

    def wren_remember(self, note, title=""):
        return f"Saved to {self.brain().remember(note, title)}"

    # ---- JSON-RPC ----
    def handle(self, msg: dict) -> dict | None:
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:  # notification (e.g. notifications/initialized)
            return None
        try:
            if method == "initialize":
                result = {"protocolVersion": params.get("protocolVersion", PROTOCOL),
                          "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": {"name": "wren", "title": "Wren hackathon co-pilot", "version": __version__},
                          "instructions": "Wren gives you project context, research evidence, real-world constraints and specialist playbooks. Prefer wren_context/wren_find before reading many files to save tokens."}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                name, args = params.get("name"), params.get("arguments") or {}
                if name not in {t["name"] for t in TOOLS}:
                    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"Unknown tool: {name}"}}
                try:
                    text = getattr(self, name)(**args)
                    result = {"content": [{"type": "text", "text": text}], "isError": False}
                except config.PermissionDenied as e:
                    result = {"content": [{"type": "text", "text": str(e)}], "isError": True}
                except TypeError as e:
                    result = {"content": [{"type": "text", "text": f"Bad arguments: {e}"}], "isError": True}
            else:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
            return {"jsonrpc": "2.0", "id": mid, "result": result}
        except Exception as e:  # noqa: BLE001 — never crash the agent's session
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"Wren error: {e}"}], "isError": True}}


def serve_stdio(project=None, stdin=None, stdout=None) -> None:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    srv = Server(project)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            out = srv.handle(msg)
        if out is not None:
            stdout.write(json.dumps(out) + "\n")
            stdout.flush()
