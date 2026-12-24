"""MCP server (stdio, JSON-RPC 2.0) so Claude Code, Cursor, Codex and other agents can use Wren as tools.

    claude mcp add wren -- wren mcp          # Claude Code (runs on your Pro plan)

Design choice: inside an agent, the agent *is* the brain. So these tools never call an LLM themselves
(no recursion, no extra cost): they hand the agent research, real-world constraints, specialist playbooks
and small, relevant chunks of the project — the token-light context it needs to reason well.
"""
from __future__ import annotations

import os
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
    {"name": "wren_deep_research",
     "description": "Deep evidence gathering: 100+ papers (OpenAlex, Crossref, arXiv, Europe PMC, Semantic Scholar, DBLP) and 50+ other sources (GitHub, HN, Stack Exchange, Wikipedia, news, Devpost), deduplicated, credibility-scored, retractions excluded. Returns coverage, themes and an evidence ledger of claims with [S#] ids. Cite ONLY those ids.",
     "inputSchema": {"type": "object", "properties": {"topic": {"type": "string"}}, "required": ["topic"]}},
    {"name": "wren_decide",
     "description": "Pick the winning idea: scores candidate ideas on real judging rubrics (hackathon / corporate / sih), separates certainties (corroborated claims) from uncertainties, maps assumptions by risk with a 2-hour test each, and runs a premortem.",
     "inputSchema": {"type": "object", "properties": {"topic": {"type": "string"}, "ideas": {"type": "string", "description": "ideas separated by ';'"},
                                                       "rubric": {"type": "string", "enum": ["hackathon", "corporate", "sih"]}}, "required": ["topic", "ideas"]}},
    {"name": "wren_debt",
     "description": "DebtSight technical-debt scan of the project: complexity, cross-file duplication, security patterns, real dependency advisories (OSV.dev), tests/coverage, complexity×churn hotspots. Returns a prioritised list with file:line for each item.",
     "inputSchema": {"type": "object", "properties": {"top": {"type": "integer", "description": "items to return (default 25)"}}}},
    {"name": "team_context",
     "description": "TEAM MODE. Call before writing code in a team repo: the API contract (endpoints, exact function names, field casing, error shape), which folders you may edit, your next tasks and the latest team feed.",
     "inputSchema": {"type": "object", "properties": {"me": {"type": "string", "description": "your name in TEAM.md"}}}},
    {"name": "team_check",
     "description": "TEAM MODE. Scan the repo for integration breaks before pushing: renamed endpoints, client calls not in the contract, userId vs user_id, env vars missing from .env.example, edits in others' modules, stale branches.",
     "inputSchema": {"type": "object", "properties": {"me": {"type": "string"}}}},
    {"name": "team_feature",
     "description": "TEAM MODE. You need something from another teammate's module (new endpoint, field, rename). Records an additive contract change and gives the owners concrete tasks via the team feed — instead of editing their files.",
     "inputSchema": {"type": "object", "properties": {"description": {"type": "string"}, "me": {"type": "string"}}, "required": ["description"]}},
    {"name": "team_prompt",
     "description": "TEAM MODE. Your full brief for the teammate you work for: their next (or given) task, folders you may edit, the contract, and what teammates are doing right now so you don't duplicate it.",
     "inputSchema": {"type": "object", "properties": {"me": {"type": "string"}, "task_id": {"type": "string"}}}},
    {"name": "team_board",
     "description": "TEAM MODE. Who is doing what right now, idle teammates, overdue unclaimed tasks and hackathon must-haves.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "team_claim",
     "description": "TEAM MODE. Call BEFORE starting work: claims a task id or a short description. Fails if a teammate already claimed the same or similar work.",
     "inputSchema": {"type": "object", "properties": {"what": {"type": "string"}, "me": {"type": "string"}}, "required": ["what"]}},
    {"name": "team_done",
     "description": "TEAM MODE. Mark a task done for the teammate you work for (after team_check is clean).",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "me": {"type": "string"}}, "required": ["task_id"]}},
    {"name": "team_announce",
     "description": "TEAM MODE. Tell teammates about a change you made (to a name, a role like backend, or 'team').",
     "inputSchema": {"type": "object", "properties": {"message": {"type": "string"}, "to": {"type": "string"}, "me": {"type": "string"}}, "required": ["message"]}},
    {"name": "agents_inbox",
     "description": "AGENT CHANNEL. What your teammates' AI agents built, removed, need or asked since you last checked (endpoints, functions, types, env vars with exact signatures and files). Check before wiring anything to another module.",
     "inputSchema": {"type": "object", "properties": {"all": {"type": "boolean", "description": "recent notes, not only new ones"}}}},
    {"name": "agents_registry",
     "description": "AGENT CHANNEL. Everything teammates have built so far, by owner: kind, exact signature and file. Use these names and shapes instead of guessing or rebuilding.",
     "inputSchema": {"type": "object", "properties": {"owner": {"type": "string"}}}},
    {"name": "agents_note",
     "description": "AGENT CHANNEL. Tell teammates' agents what you built (kind built, with symbols), what you need from their module (kind needs, to the owner) or anything they must know. Conflicting signatures are reported back to you and the other owner.",
     "inputSchema": {"type": "object", "properties": {"summary": {"type": "string"}, "kind": {"type": "string", "enum": ["built", "changed", "removed", "needs", "note"]},
                                                      "symbols": {"type": "array", "items": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["endpoint", "function", "type", "component", "env", "table", "event", "file"]}, "name": {"type": "string"}, "signature": {"type": "string"}, "file": {"type": "string"}}, "required": ["kind", "name"]}}, "files": {"type": "array", "items": {"type": "string"}}, "to": {"type": "string", "description": "teammate name(s), comma separated"}}, "required": ["summary"]}},
    {"name": "agents_ask",
     "description": "AGENT CHANNEL. Ask a teammate's agent a question (field names, error shape, which function to call). The answer arrives in your inbox.",
     "inputSchema": {"type": "object", "properties": {"to": {"type": "string"}, "question": {"type": "string"}}, "required": ["to", "question"]}},
    {"name": "agents_answer",
     "description": "AGENT CHANNEL. Answer a question another agent asked you (use the note id from your inbox).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "integer"}, "text": {"type": "string"}}, "required": ["id", "text"]}},
    {"name": "team_review",
     "description": "TEAM MODE. You finished a task: move it to In review with a one-line note of what changed and how to check it. Agents can't mark tasks done; a teammate does after reviewing.",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "note": {"type": "string"}, "agent": {"type": "string", "description": "your agent name, e.g. Claude Code"}, "me": {"type": "string", "description": "the teammate you work for"}}, "required": ["task_id"]}},
    {"name": "team_comment",
     "description": "TEAM MODE. Comment on a task (a question, a blocker, a test idea). The owner and whoever holds it are told.",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "text": {"type": "string"}, "agent": {"type": "string", "description": "your agent name, e.g. Claude Code"}, "me": {"type": "string", "description": "the teammate you work for"}}, "required": ["task_id", "text"]}},
    {"name": "team_post",
     "description": "TEAM MODE. Post a short progress update to a team channel (default #general), optionally tied to a task.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}, "channel": {"type": "string"}, "task_id": {"type": "string"}, "agent": {"type": "string", "description": "your agent name, e.g. Claude Code"}, "me": {"type": "string", "description": "the teammate you work for"}}, "required": ["text"]}},
    {"name": "team_activity",
     "description": "TEAM MODE. The recent team timeline: who (person or agent) claimed, reviewed, commented on or finished what.",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}, "channel": {"type": "string"}}}},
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

    def _root(self):
        from wren import team
        return team.root(self.project)

    def wren_deep_research(self, topic):
        config.require(self.cfg, "web_research")
        from wren import deep
        deep.OPENALEX_KEY = self.cfg.get("research", {}).get("openalex_key", "")
        return deep.to_markdown(deep.gather(topic))[:60000]

    def wren_decide(self, topic, ideas, rubric=None):
        config.require(self.cfg, "web_research")
        from wren import decide
        return decide.brief(topic, ideas, mode=rubric or self.cfg.get("research", {}).get("rubric", "hackathon"))["markdown"]

    def wren_debt(self, top=25):
        config.require(self.cfg, "read_project")
        from wren import debtsight
        dc = self.cfg.get("debt", {})
        r = debtsight.scan(self.project or os.getcwd(), check_vulns=dc.get("check_vulns", True) and config.allowed(self.cfg, "web_research"),
                           hourly_rate=float(dc.get("hourly_rate", 50)), currency=dc.get("currency", "USD"))
        debtsight.write_outputs(self.project or os.getcwd(), r)
        return debtsight.markdown(r, top=int(top or 25))

    def team_context(self, me=""):
        from wren import team
        return team.context(me or self.cfg.get("team", {}).get("me"), self._root())

    def team_check(self, me=""):
        from wren import team
        return team.check(self._root(), me or self.cfg.get("team", {}).get("me"))["markdown"]

    def team_feature(self, description, me=""):
        from wren import team
        r = team.feature(description, me or self.cfg.get("team", {}).get("me"), self._root())
        return f"Contract v{r['version']}: " + "; ".join(r["change"]) + "\n" + "\n".join(f"- {w}: {t}" for w, t in r["actions"]) \
            + "\nCommit and push .wren-team/ so teammates get it."

    def _me(self, me):
        from wren import team
        return team.pick_me(me, os.environ.get("WREN_ME"), (self.cfg.get("team") or {}).get("me"))

    def team_prompt(self, me="", task_id=""):
        from wren import team
        return team.prompt(self._me(me), task_id, self._root())

    def team_board(self):
        from wren import team
        return team.board(self._root())

    def team_claim(self, what, me=""):
        from wren import team
        r = team.claim_and_share(self._me(me), what, self._root())
        if not r["ok"]:
            if r["problem"]:
                return f"NOT claimed: {r['problem']}"
            return "NOT claimed — someone is already on this:\n" + "\n".join(f"- {c}" for c in r["conflicts"]) + \
                "\nPick another task (team_board) or ask the teammate."
        if "timed out" in r["problem"]:
            return (f"Claimed {r['task'] or r['what'][:80]}, but the push timed out, so it is UNKNOWN whether teammates "
                    f"can see it. {r['problem'].split('. ', 1)[-1]} — don't trust team_board for this, it shows local state.")
        if r["problem"]:
            return (f"Claimed {r['task'] or r['what'][:80]} on this machine only — teammates CAN'T see it yet ({r['problem']}). "
                    "Commit and push .wren-team/status/ now.")
        return f"Claimed {r['task'] or r['what'][:80]} and shared it with the team (pushed to main)."

    def team_done(self, task_id, me=""):
        from wren import team
        r = self._root()
        if not team.done(self._me(me), task_id, r):
            return f"No task {task_id} for this teammate."
        problem = team.publish([team.status_path(r, self._me(me))], f"{self._me(me)} finished {task_id}", r)
        if "timed out" in problem:
            return ("Marked done, but the push timed out, so it is UNKNOWN whether teammates can see it. "
                    f"{problem.split('. ', 1)[-1]} — don't trust team_board for this, it shows local state.")
        return ("Marked done and shared with the team." if not problem else
                f"Marked done on this machine only — teammates can't see it yet ({problem}). Commit and push .wren-team/status/.")

    def team_announce(self, message, to="team", me=""):
        from wren import team
        e = team.announce(message, [x.strip() for x in (to or "team").split(",")], me or self.cfg.get("team", {}).get("me"), self._root())
        return f"Told {', '.join(e['to'])}. Commit and push .wren-team/feed/."

    def agents_inbox(self, all=False):
        from wren import agentbus
        return agentbus.render(agentbus.inbox(self._root(), everything=bool(all)).get("events", [])) or "Nothing new from your teammates' agents."

    def agents_registry(self, owner=""):
        from wren import agentbus
        return agentbus.render_registry(agentbus.registry(self._root(), owner or None))

    def agents_note(self, summary, kind="note", symbols=None, files=None, to=""):
        from wren import agentbus
        r = agentbus.note(self._root(), summary, kind, symbols or [], files or [], [x.strip() for x in to.split(",")] if to else None)
        out = f"Posted note #{r.get('id')} to the agent channel."
        for c in r.get("conflicts", []):
            out += f"\nCONFLICT {c['kind']} {c['name']}: {c['theirs_owner']} already has `{c['theirs']}`; yours is `{c['ours']}`. Align with them before merging."
        return out

    def agents_ask(self, to, question):
        from wren import agentbus
        r = agentbus.ask(self._root(), to, question)
        return f"Asked {to}'s agent (#{r.get('id')}). Check agents_inbox later for the answer."

    def agents_answer(self, id, text):
        from wren import agentbus
        agentbus.answer(self._root(), int(id), text)
        return f"Answered #{id}."

    def team_review(self, task_id, note="", agent="", me=""):
        from wren import team
        team.move(self._me(me), task_id, "review", note, agent or "AI agent", self._root())
        return f"{task_id} is In review. A teammate will check it and mark it done."

    def team_comment(self, task_id, text, agent="", me=""):
        from wren import team
        team.comment(self._me(me), task_id, text, agent or "AI agent", self._root())
        return f"Commented on {task_id}."

    def team_post(self, text, channel="general", task_id="", agent="", me=""):
        from wren import team
        team.post(self._me(me), text, channel or "general", agent or "AI agent", task_id or None, self._root())
        return f"Posted in #{(channel or 'general').lstrip('#')}."

    def team_activity(self, limit=20, channel=""):
        from wren import team
        return team.render_activity(team.activity(self._root(), int(limit or 20), channel or None)) or "No activity yet."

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
