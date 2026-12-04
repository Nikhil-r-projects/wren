"""wren — command line. Every feature of the VS Code extension and mascot is here too."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from wren import __version__, config, hack, library, report
from wren.agents import Ctx
from wren.brain import Brain
from wren.llm import Offline, get_provider, LLMError

TTY = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def c(text, code):
    return f"\033[{code}m{text}\033[0m" if TTY else text


ACC = lambda t: c(t, "38;5;215")  # noqa: E731
DIM = lambda t: c(t, "2")  # noqa: E731
OK, BAD = c("✔", "32"), c("✘", "31")


def _ctx(cfg, offline=False, progress=None) -> Ctx:
    if offline:
        return Ctx(Offline(), cfg, progress=progress)
    try:
        return Ctx(get_provider(cfg), cfg, progress=progress)
    except LLMError as e:
        print(DIM(f"(brain unavailable: {e}; using offline mode)"))
        return Ctx(Offline(), cfg, progress=progress)


def _need(cfg, perm):
    if not config.allowed(cfg, perm):
        print(f"{BAD} permission '{perm}' is off. {config.PERMISSIONS[perm]}.\n   Turn on: wren permissions grant {perm}")
        raise SystemExit(3)


def _yes(prompt: str, default=True) -> bool:
    d = "Y/n" if default else "y/N"
    a = input(f"{prompt} [{d}] ").strip().lower()
    return default if not a else a.startswith("y")


# ---------------- commands ----------------
def cmd_init(a):
    cfg = config.load()
    print(ACC("\n  Wren setup") + " — I'll ask once; change anything later with `wren permissions`.\n")
    from wren.llm import ClaudeCode, Ollama
    found = []
    if ClaudeCode.available():
        found.append("claude-code")
    if Ollama().available():
        found.append("ollama")
    print(f"  AI brains found: {', '.join(found) or 'none (offline mode still works)'}")
    choice = "auto" if a.yes else (input("  Brain [auto/claude-code/ollama/openai/anthropic/offline] (auto): ").strip() or "auto")
    cfg["provider"] = choice
    if choice in ("openai", "anthropic") and not a.yes:
        if choice == "openai":
            cfg["base_url"] = input("  Base URL (blank = OpenAI; e.g. https://api.groq.com/openai/v1): ").strip()
        cfg["model"] = input("  Model name: ").strip()
        env = input("  Env var holding your key (WREN_API_KEY): ").strip() or "WREN_API_KEY"
        cfg["api_key_env"] = env
        print(DIM(f"  Keys are never stored by Wren. Set {env} in your shell profile."))
    print("\n  Permissions:")
    for perm, desc in config.PERMISSIONS.items():
        default = perm != "microphone"
        cfg["permissions"][perm] = True if (a.yes and default) else (False if a.yes else _yes(f"   • {desc}?", default))
    cfg["initialized"] = True
    config.save(cfg)
    print(f"\n{OK} Saved to {config.config_path()}")
    if config.allowed(cfg, "read_project"):
        st = Brain(a.project).build()
        print(f"{OK} Second brain: {st['files']} files, {st['symbols']} symbols indexed")
    print("\nNext: " + ACC("wren research \"<problem statement>\"") + "  ·  " + ACC("wren mascot") + "  ·  " + ACC("wren doctor"))


def cmd_doctor(a):
    from wren.doctor import checks
    cfg = config.load()
    for name, ok, note in checks(cfg):
        print(f" {OK if ok else BAD} {name:44} {DIM(note)}")


def cmd_permissions(a):
    cfg = config.load()
    if a.action in ("grant", "revoke"):
        if a.name not in config.PERMISSIONS and a.name != "all":
            raise SystemExit(f"unknown permission: {a.name}. Options: {', '.join(config.PERMISSIONS)}")
        for p in (config.PERMISSIONS if a.name == "all" else [a.name]):
            cfg["permissions"][p] = a.action == "grant"
        config.save(cfg)
    for p, desc in config.PERMISSIONS.items():
        print(f" {OK if config.allowed(cfg, p) else BAD} {p:17} {DIM(desc)}")


def cmd_config(a):
    cfg = config.load()
    if a.action == "set":
        config.save(config.set_value(cfg, a.key, a.value))
    elif a.action == "import":
        data = json.loads(Path(a.key).read_text(encoding="utf-8"))
        config.save(config.import_site_config(cfg, data))
        print(f"{OK} imported {a.key}")
    show = config.load()
    print(json.dumps({k: v for k, v in show.items() if k != "permissions"}, indent=2))


def cmd_research(a):
    cfg = config.load()
    t0 = time.time()

    def progress(stage, msg=""):
        print(f" {ACC('◆')} {stage:10} {DIM(msg)}  {DIM(f'{time.time() - t0:.0f}s')}")

    ctx = _ctx(cfg, a.offline, progress)
    if not ctx.provider.offline:
        _need(cfg, "send_to_ai")
    from wren.orchestrator import run_research
    print(ACC(f"\n Researching: {a.topic}\n") + DIM(f" brain: {ctx.provider.name}\n"))
    st = run_research(a.topic, ctx, a.hours, a.team)
    path = report.save(st, a.project)
    if config.allowed(cfg, "read_project"):
        Brain(a.project).build()
    print(f"\n{OK} Report: {path}")
    if st.get("scores"):
        print(f"   Judge score {st['score_avg']}/10 · {len(st.get('sources', []))} sources · {st['seconds']}s · engine {st['engine']}")
    if a.print:
        print("\n" + report.render(st))


def cmd_ask(a):
    from wren.server import Engine
    cfg = config.load()
    _need(cfg, "read_project")
    eng = Engine(a.project)
    if a.offline:
        eng.cfg = {**eng.cfg, "provider": "offline"}
    r = eng.ask(" ".join(a.question), a.project)
    print("\n" + r["answer"])
    if r["refs"]:
        print("\n" + DIM("Show me: ") + "  ".join(ACC(f"{x['file']}:{x['line']}") for x in r["refs"]))


def cmd_prompt(a):
    from wren.promptpro import enhance
    cfg = config.load()
    _need(cfg, "read_project")
    r = enhance(" ".join(a.description), Brain(a.project), _ctx(cfg, a.offline))
    print(r["prompt"])
    if a.copy:
        _copy(r["prompt"])


def _copy(text: str):
    for cmd in (["clip"], ["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"]):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, input=text, text=True)
            print(DIM("(copied to clipboard)"))
            return


def cmd_review(a):
    from wren import review
    cfg = config.load()
    root = config.project_dir(a.project)
    res = review.review(root, config.allowed(cfg, "run_coderabbit"))
    print(review.render(res))
    crit = res["summary"].get("critical", 0)
    raise SystemExit(1 if (a.strict and crit) else 0)


def cmd_index(a):
    _need(config.load(), "read_project")
    st = Brain(a.project).build(force=a.force)
    print(f"{OK} {st['files']} files ({st['reused']} unchanged), {st['chunks']} chunks, {st['symbols']} symbols")


def cmd_find(a):
    _need(config.load(), "read_project")
    hits = Brain(a.project).find_symbol(a.name)
    for h in hits:
        print(f" {ACC(h['file'] + ':' + str(h['line']))}  {h['name']}")
    if not hits:
        print("no match")


def cmd_remember(a):
    _need(config.load(), "read_project")
    p = Brain(a.project).remember(" ".join(a.note), a.title or "")
    print(f"{OK} saved to {p}")


def cmd_hack(a):
    if a.action == "start":
        d = hack.start(a.hours or 24, a.track or "", a.project)
        print(f"{OK} Hackathon started: {d['hours']}h. `wren hack` shows the clock; the mascot shows it too.")
    elif a.action == "stop":
        print(OK if hack.stop(a.project) else "no hackathon running")
    s = hack.status(a.project)
    if s:
        print(f" ⏱ {ACC(s['left'])} left · now: {s['milestone']} (due in {s['milestone_due_in']})")
        for w, t in s["plan"]:
            print(f"   {DIM(w):>12} {t}")


def cmd_specialists(a):
    q = " ".join(a.query)
    items = library.route(q, k=12) if q else library.playbooks()
    for p in items:
        print(f" {ACC(p['id']):38} {DIM(p['category'])}  {p['lines'][0].lstrip('- ')[:90]}")
    print(DIM(f"\n {len(library.playbooks())} specialists total"))


def cmd_reality(a):
    for r in library.relevant_realities(" ".join(a.query) or "app users", k=40 if not a.query else 10):
        print(f" {ACC(r['id'])}\n   {r['reality']}\n   → {r['design']}")


def cmd_serve(a):
    srv = __import__("wren.server", fromlist=["serve"]).serve(a.project, a.port)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def cmd_mcp(a):
    from wren.mcp import serve_stdio
    serve_stdio(a.project)


def cmd_mascot(a):
    cfg = config.load()
    if getattr(a, "vector", False) or cfg["mascot"].get("style") == "vector":
        from wren import mascot
        mascot.run(a.project)
    else:
        from wren import desktop_pet
        desktop_pet.run(a.project)


def _engine_client():
    from wren.mascot import Client
    cfg = config.load()
    cl = Client(int(cfg.get("port", 7373)), config.token())
    return cl if cl.alive() else None


def push_mood(state: str, seconds: float = 4.0) -> bool:
    cl = _engine_client()
    if not cl:
        return False
    try:
        cl.call("POST", "/mood", {"state": state, "seconds": seconds}, timeout=3)
        return True
    except Exception:  # noqa: BLE001
        return False


def cmd_mood(a):
    ok = push_mood(a.state, a.seconds)
    print(OK if ok else BAD, f"mood {a.state}" + ("" if ok else " (engine not running: start `wren mascot` or `wren serve`)"))


def cmd_pitch(a):
    from wren import pitch
    cues = pitch.cues_from_report(config.project_dir(a.project))
    print(ACC(f"\n Pitch rehearsal · {a.minutes:g} min") + DIM("  (Ctrl+C to stop)"))
    try:
        pitch.rehearse(a.minutes, cues, on_mood=lambda st, secs: push_mood(st, secs))
    except KeyboardInterrupt:
        print("\nstopped")


def cmd_scout(a):
    from wren import scout
    if a.weekly:
        print(scout.WEEKLY_HELP)
        return
    cfg = config.load()
    skills = [s.lower() for s in (a.skills.split(",") if a.skills else cfg.get("skills", []))]
    if not skills:
        try:
            skills = [l.lstrip(".") for l in Brain(a.project).summary()["languages"]]
        except Exception:  # noqa: BLE001
            skills = []
        skills += ["ai", "web", "open"]
    try:
        found = scout.rank(scout.fetch(a.query or ""), skills, a.n)
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"Couldn't reach Devpost: {e}")
    lines = []
    for r in found:
        lines.append(f"- [{r['title']}]({r['url']}) — score {r['score']} · {r['dates'] or ''} · {r['where'] or ''}\n  {'; '.join(r['why'])}")
        print(f" {ACC(str(r['score']).rjust(4))}  {r['title']}\n       {DIM(r['url'])}\n       {'; '.join(r['why'])}")
    if not found:
        print("No open hackathons found for that search.")
    if a.save and lines:
        p = config.home() / "brain" / "hackathons.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# Hackathons to consider ({time.strftime('%Y-%m-%d')})\n" + "\n".join(lines) + "\n", encoding="utf-8")
        print(DIM(f"saved to {p}"))
    print(DIM(f"\nskills used: {', '.join(skills)} (set yours: wren config set skills '[\"python\",\"iot\"]')"))


def cmd_test(a):
    """Run your test command; Byte celebrates a pass and sulks at a failure."""
    cmd = a.command[1:] if a.command and a.command[0] == "--" else a.command
    if not cmd:
        root = config.project_dir(a.project)
        if (root / "package.json").exists():
            cmd = ["npm", "test"]
        elif any((root / f).exists() for f in ("pytest.ini", "pyproject.toml", "setup.cfg", "tests")):
            cmd = [sys.executable, "-m", "pytest"] if shutil.which("pytest") else [sys.executable, "-m", "unittest", "discover"]
        else:
            raise SystemExit("Tell me how to run your tests: wren test -- <command>")
    push_mood("working", 600)
    t0 = time.time()
    try:
        code = subprocess.call(cmd, cwd=config.project_dir(a.project), shell=(os.name == "nt" and len(cmd) == 1))
    except FileNotFoundError:
        code = 127
    took = time.time() - t0
    push_mood("happy" if code == 0 else "sad", 5)
    print(("\n" + OK + " tests passed") if code == 0 else ("\n" + BAD + f" tests failed (exit {code})"), DIM(f"{took:.1f}s"))
    raise SystemExit(code)


def cmd_install_vscode(a):
    vsix = Path(__file__).resolve().parent.parent / "vscode-extension" / "wren.vsix"
    if not vsix.exists():
        raise SystemExit(f"Extension package not found at {vsix}. Build it: python tools/build_vsix.py")
    code = shutil.which("code") or shutil.which("code-insiders")
    if not code:
        raise SystemExit(f"VS Code CLI not found. In VS Code: Extensions → … → Install from VSIX → {vsix}")
    subprocess.run([code, "--install-extension", str(vsix), "--force"], check=False)


def _safe_streams():
    """Windows consoles/pipes often use cp1252: never crash on ✔ ✘ ⏱ — fall back to replacements."""
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None) -> int:
    _safe_streams()
    p = argparse.ArgumentParser(prog="wren", description="Wren — hackathon co-pilot")
    p.add_argument("--version", action="version", version=f"wren {__version__}")
    p.add_argument("-C", "--project", default=None, help="project folder (default: current)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="first-time setup + permissions")
    s.add_argument("-y", "--yes", action="store_true", help="accept defaults")
    s.set_defaults(fn=cmd_init)
    sub.add_parser("doctor", help="what works, what doesn't").set_defaults(fn=cmd_doctor)
    s = sub.add_parser("permissions", help="list/grant/revoke permissions")
    s.add_argument("action", nargs="?", default="list", choices=["list", "grant", "revoke"])
    s.add_argument("name", nargs="?", default="")
    s.set_defaults(fn=cmd_permissions)
    s = sub.add_parser("config", help="show/set/import config (e.g. mascot.size 120)")
    s.add_argument("action", nargs="?", default="show", choices=["show", "set", "import"])
    s.add_argument("key", nargs="?")
    s.add_argument("value", nargs="?")
    s.set_defaults(fn=cmd_config)
    s = sub.add_parser("research", help="deep research → real-world critique → plan → pitch")
    s.add_argument("topic")
    s.add_argument("--hours", type=int, default=24)
    s.add_argument("--team", type=int, default=4)
    s.add_argument("--offline", action="store_true", help="no AI, rule-based")
    s.add_argument("--print", action="store_true", help="print the report")
    s.set_defaults(fn=cmd_research)
    s = sub.add_parser("ask", help="ask about your project (uses the second brain)")
    s.add_argument("question", nargs="+")
    s.add_argument("--offline", action="store_true")
    s.set_defaults(fn=cmd_ask)
    s = sub.add_parser("prompt", help="Prompt Pro: rough idea → professional prompt")
    s.add_argument("description", nargs="+")
    s.add_argument("--copy", action="store_true")
    s.add_argument("--offline", action="store_true")
    s.set_defaults(fn=cmd_prompt)
    s = sub.add_parser("review", help="CodeRabbit + built-in vulnerability scan")
    s.add_argument("--strict", action="store_true", help="exit 1 on critical findings (for CI)")
    s.set_defaults(fn=cmd_review)
    s = sub.add_parser("index", help="rebuild the second brain index")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_index)
    s = sub.add_parser("find", help="where is this function/class?")
    s.add_argument("name")
    s.set_defaults(fn=cmd_find)
    s = sub.add_parser("remember", help="save a note to the project's second brain")
    s.add_argument("note", nargs="+")
    s.add_argument("--title")
    s.set_defaults(fn=cmd_remember)
    s = sub.add_parser("hack", help="hackathon clock: start/status/stop")
    s.add_argument("action", nargs="?", default="status", choices=["start", "status", "stop"])
    s.add_argument("hours", nargs="?", type=float)
    s.add_argument("--track")
    s.set_defaults(fn=cmd_hack)
    s = sub.add_parser("specialists", help="list or search the 200+ specialist playbooks")
    s.add_argument("query", nargs="*")
    s.set_defaults(fn=cmd_specialists)
    s = sub.add_parser("reality", help="real-world constraints for a topic")
    s.add_argument("query", nargs="*")
    s.set_defaults(fn=cmd_reality)
    s = sub.add_parser("serve", help="run the local engine (VS Code + mascot use it)")
    s.add_argument("--port", type=int)
    s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("mascot", help="Byte the desktop cat (or --vector for the vector mascot)")
    s.add_argument("--vector", action="store_true")
    s.set_defaults(fn=cmd_mascot)
    sub.add_parser("pet", help="alias for `wren mascot`").set_defaults(fn=cmd_mascot)
    s = sub.add_parser("mood", help="make the mascot react: happy | sad | alert | working | sleep | idle")
    s.add_argument("state", choices=["happy", "sad", "alert", "working", "sleep", "idle"])
    s.add_argument("--seconds", type=float, default=4.0)
    s.set_defaults(fn=cmd_mood)
    s = sub.add_parser("pitch", help="rehearse your pitch against the clock")
    s.add_argument("--minutes", type=float, default=3)
    s.set_defaults(fn=cmd_pitch)
    s = sub.add_parser("scout", help="find open hackathons that fit your skills (Devpost)")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--skills", help="comma-separated, e.g. python,iot,healthcare")
    s.add_argument("-n", type=int, default=8)
    s.add_argument("--save", action="store_true", help="save to the second brain")
    s.add_argument("--weekly", action="store_true", help="how to run it every week")
    s.set_defaults(fn=cmd_scout)
    s = sub.add_parser("test", help="run your tests; Byte celebrates or sulks (wren test -- npm test)")
    s.add_argument("command", nargs=argparse.REMAINDER)
    s.set_defaults(fn=cmd_test)
    sub.add_parser("mcp", help="MCP server for Claude Code / Cursor: claude mcp add wren -- wren mcp").set_defaults(fn=cmd_mcp)
    sub.add_parser("install-vscode", help="install the VS Code extension").set_defaults(fn=cmd_install_vscode)

    a = p.parse_args(argv)
    try:
        a.fn(a)
    except config.PermissionDenied as e:
        print(f"{BAD} {e}")
        return 3
    except KeyboardInterrupt:
        return 130
    return 0
