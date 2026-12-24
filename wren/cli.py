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


def cmd_setup(a):
    from wren import setup
    setup.run(a.project, yes=a.yes, autostart=not a.no_autostart, launch=not a.no_launch)


def cmd_uninstall(a):
    from wren import setup
    setup.uninstall()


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

    if getattr(a, "quick", False):
        cfg.setdefault("research", {})["depth"] = "quick"
    if getattr(a, "rubric", None):
        cfg.setdefault("research", {})["rubric"] = a.rubric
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
    if st.get("deep"):
        c = st["deep"]["coverage"]
        print(f"   Read {c['papers']} papers + {c['other']} other sources · {c['claims']} evidence claims · "
              f"pick: {st.get('decision_pick', '?')[:60]} ({st.get('decision_confidence', '?')} confidence)")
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


def _lan_ip() -> str | None:
    import socket
    try:  # no packet is sent; this only asks the OS which interface would reach the internet
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect(("10.255.255.255", 1))
            ip = so.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def _start_tunnel(port: int) -> tuple[str | None, object]:
    """Free Cloudflare quick tunnel (no account): an https link your phone can open from anywhere."""
    import re as _re
    import shutil
    import subprocess as sp
    exe = shutil.which("cloudflared")
    if not exe:
        return None, None
    proc = sp.Popen([exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}", "--http-host-header", "127.0.0.1"],
                    stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
    t0 = time.time()
    while time.time() - t0 < 25 and proc.stdout:
        line = proc.stdout.readline()
        m = _re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line or "")
        if m:
            return m.group(0), proc
    return None, proc


def cmd_app(a):
    """The Wren app: board, chat, docs, map and Ask — in a browser tab, installable on laptop and phone."""
    import webbrowser
    from wren import server
    cfg = config.load()
    port = a.port or int(cfg.get("port", 7373))
    ip = _lan_ip() if a.lan else None
    srv = server.serve(a.project, port, quiet=True, bind="0.0.0.0" if a.lan else "127.0.0.1", allowed_hosts=[ip] if ip else [])
    tok = config.token()
    local = f"http://127.0.0.1:{port}/app/#t={tok}"
    urls = {}
    print(f"{OK} Wren app running for {srv.engine.default_project}")
    print(f"   Laptop: {ACC(local)}")
    from wren import group
    g = group.load(srv.engine.default_project)
    code = group.invite(srv.engine.default_project, group.leader(g), "get") if g else None
    if a.lan:
        if ip:
            urls["wifi"] = f"http://{ip}:{port}/app/"
            print(f"   Phone (same Wi-Fi): {ACC(urls['wifi'] + '#join=' + code) if code else DIM('create the group first (in the app or `wren group create`)')}")
        else:
            print(DIM("   No Wi-Fi address found — connect the laptop to a network, or use --tunnel."))
    proc = None
    if a.tunnel:
        link, proc = _start_tunnel(port)
        if link:
            urls["anywhere"] = f"{link}/app/"
            print(f"   Phone (anywhere, https): {ACC(urls['anywhere'] + '#join=' + code) if code else DIM('create the group first')}")
        else:
            print(DIM("   --tunnel needs cloudflared (free): https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"))
    srv.engine.share_urls = urls
    if urls:
        print(DIM("   That's the group's invite link: each teammate who opens it joins with their own key, and the "
                  "leader's rules apply. Reset it in Group info if it leaks."))
    if not a.no_open:
        webbrowser.open(local)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if proc:
            proc.terminate()


def cmd_group(a):
    """The team's group: create it, invite, and manage leader and admins from the terminal."""
    from wren import group
    cfg = config.load()
    me = a.me or os.environ.get("WREN_ME") or cfg.get("team", {}).get("me") or ""
    root = a.project
    try:
        if a.action == "create":
            if not a.text or not me:
                raise SystemExit('usage: wren group create "Group name" --me <your name> [--kind project --deadline 2027-03-15]')
            g = group.create(root, " ".join(a.text), me, a.description or "", a.kind, a.deadline)
            cfg.setdefault("team", {})["me"] = me
            config.save(cfg)
            print(f"{OK} {g['name']} created. You're the leader. Invite people with: wren group invite")
            return
        g = group.load(root)
        if not g:
            raise SystemExit('No group here yet: wren group create "Name" --me <you>')
        if a.action == "info":
            print(f"{ACC(g['name'])} ({g['kind']}{', due ' + g['deadline'] if g.get('deadline') else ''})")
            if g["description"]:
                print(f"   {g['description']}")
            taken = group.linked(g)
            for m in g["members"]:
                tag = {"leader": "leader", "admin": "admin"}.get(m["rank"], "")
                dev = "" if m["name"].lower() in taken or m["name"] == group.leader(g) else DIM(" (hasn't joined from a device)")
                print(f"   {m['name']:14} {ACC(tag) if tag else ''}{dev}")
            print(DIM("   Rules: " + ", ".join(f"{k}={v}" for k, v in g["rules"].items())))
        elif a.action == "invite":
            code = group.invite(root, me, "reset" if a.reset else "get")
            print(f"{OK} Invite code: {code}  (phones: open the app link from `wren app --lan` with #join={code})")
        elif a.action in ("admin", "unadmin", "leader", "remove", "add"):
            if not a.text:
                raise SystemExit(f"usage: wren group {a.action} <name>")
            name = " ".join(a.text)
            {"admin": lambda: group.make_admin(root, me, name, True), "unadmin": lambda: group.make_admin(root, me, name, False),
             "leader": lambda: group.transfer(root, me, name), "remove": lambda: group.remove(root, me, name),
             "add": lambda: group.add(root, me, name)}[a.action]()
            print(f"{OK} Done. Commit .wren-team/group.json so the repo shows the change.")
        elif a.action == "leave":
            group.leave(root, me, " ".join(a.text) or None)
            print(f"{OK} You left {g['name']}.")
        elif a.action == "rules":
            kv = dict(x.split("=", 1) for x in a.text)
            group.set_rules(root, me, **kv)
            print(f"{OK} Rules updated.")
    except group.GroupError as e:
        raise SystemExit(f"wren: {e}")


def cmd_cloud(a):
    """Link this project to a Wren group hosted online."""
    from wren import cloud
    try:
        if a.action == "link":
            if not a.text or not a.code:
                raise SystemExit("usage: wren cloud link https://<your-wren>.vercel.app --code ABCD-EFGH [--label \"Claude Code\"]\n"
                                 "       (get the code in the web app: Settings > Connect an AI agent, or Use on another device)")
            c = cloud.link(a.project, a.text[0], a.code, a.label)
            who = f"{c['label']} for {c['name']}" if c["kind"] == "agent" else c["name"]
            print(f"{OK} Linked to {ACC(c.get('group_name') or c['group'])} as {who}. Key saved in .wren/cloud.json (git-ignored).")
            print(DIM("   Next: wren agents hooks   (so commits are announced and your agent hears from the others)"))
        elif a.action == "status":
            c = cloud.load(a.project)
            if not c:
                print("Not linked. wren cloud link <web app address> --code <code>")
                return
            g = cloud.client(a.project).call("GET", "/group")["group"]
            print(f"{OK} {g['name']}: you are {c['name']} ({g['my_rank']}){', as ' + c['label'] if c.get('label') else ''}. {len(g['members'])} members.")
        elif a.action == "push":
            r = cloud.push(a.project)
            print(f"{OK} Sent {r.get('docs', 0)} docs" + (" and the team contract" if not r.get("note") else "") + " to the online group.")
            if r.get("note"):
                print(DIM(f"   Contract not sent: {r['note']}"))
        elif a.action == "unlink":
            print(OK if cloud.unlink(a.project) else "Not linked.")
    except cloud.CloudError as e:
        raise SystemExit(f"wren: {e}")


def cmd_agents(a):
    """The agent channel: what teammates' AI agents built, needed and asked."""
    from wren import agentbus, cloud
    r = a.project
    try:
        if a.action == "publish":
            out = agentbus.publish(r)
            if not a.quiet:
                if not out:
                    print("Nothing new to publish.")
                elif not out["sent"]:
                    print(DIM(f"No new endpoints, functions or types in {len(out['files'])} changed file(s); nothing sent."))
                for res in (out or {}).get("sent", []):
                    print(f"{OK} Told the team's agents" + (f" — {len(res.get('conflicts', []))} conflict(s)!" if res.get("conflicts") else "."))
                    for c in res.get("conflicts", []):
                        print(f"   {ACC('conflict')} {c['kind']} {c['name']}: {c['theirs_owner']} has `{c['theirs']}`, you have `{c['ours']}`")
        elif a.action == "inbox":
            res = agentbus.inbox(r, mark=not a.peek, everything=a.all)
            text = agentbus.render(res.get("events", []), hook=a.hook)
            if text:
                print(text)
            elif not a.hook:
                print("Nothing new from your teammates' agents.")
        elif a.action == "note":
            syms = []
            for spec in a.symbol or []:  # kind:name[:signature]
                k, _, rest = spec.partition(":")
                n, _, sig = rest.partition(":")
                syms.append({"kind": k, "name": n, "signature": sig or None})
            res = agentbus.note(r, " ".join(a.text), a.kind or ("built" if syms else "note"), syms, a.file, a.to.split(",") if a.to else None)
            print(f"{OK} Posted #{res.get('id')}" + (f" — {len(res['conflicts'])} conflict(s)" if res.get("conflicts") else ""))
        elif a.action == "ask":
            if len(a.text) < 2:
                raise SystemExit('usage: wren agents ask <teammate> "question"')
            res = agentbus.ask(r, a.text[0], " ".join(a.text[1:]))
            print(f"{OK} Asked {a.text[0]}'s agent (#{res.get('id')}). Their answer shows up in your inbox.")
        elif a.action == "answer":
            if len(a.text) < 2:
                raise SystemExit('usage: wren agents answer <note id> "answer"')
            agentbus.answer(r, int(a.text[0]), " ".join(a.text[1:]))
            print(f"{OK} Answered #{a.text[0]}.")
        elif a.action == "registry":
            print(agentbus.render_registry(agentbus.registry(r, a.text[0] if a.text else None)))
        elif a.action == "hooks":
            for f in agentbus.install_hooks(r):
                print(f"{OK} {f}")
            print(DIM("   Commits now announce what they built; Claude Code hears teammates' agents before each prompt."))
    except cloud.CloudError as e:
        if a.action in ("publish", "inbox") and (a.quiet or a.hook):
            return  # never break a commit or a prompt because the network is down
        raise SystemExit(f"wren: {e}")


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


def cmd_decide(a):
    cfg = config.load()
    _need(cfg, "web_research")
    from wren import decide, deep
    deep.OPENALEX_KEY = cfg.get("research", {}).get("openalex_key", "")
    ctx = _ctx(cfg, a.offline, lambda *_: None)
    if not ctx.provider.offline and not config.allowed(cfg, "send_to_ai"):
        ctx.provider = None
    print(ACC(f"\n Reading the evidence for: {a.topic}\n"))
    b = decide.brief(a.topic, a.ideas, hours=a.hours, team=a.team,
                     mode=a.rubric or cfg.get("research", {}).get("rubric", "hackathon"),
                     provider=None if (ctx.provider is None or ctx.provider.offline) else ctx.provider,
                     say=lambda m: print(f" {ACC('◆')} {DIM(m)}"))
    d = config.project_state(a.project) / "research"
    d.mkdir(parents=True, exist_ok=True)
    from wren.orchestrator import slug
    path = d / f"{time.strftime('%Y%m%d-%H%M')}-decide-{slug(a.topic)}.md"
    path.write_text(b["markdown"], encoding="utf-8")
    top = b["ranked"][0]
    print(f"\n{OK} Build: {top['idea']}  ({top['total']}/10, {b['confidence']} confidence — {b['confidence_why']})")
    risky = top["assumptions"][0]
    print(f"   Riskiest assumption: {risky['assumption']} → {decide.TESTS[risky['assumption']]}")
    print(f"   Full brief: {path}")


def cmd_debt(a):
    from wren import debtsight
    cfg = config.load()
    _need(cfg, "read_project")
    dc = cfg.get("debt", {})
    vulns = dc.get("check_vulns", True) and not a.no_vulns and config.allowed(cfg, "web_research")
    root = a.project or os.getcwd()
    print(ACC(f"\n DebtSight is scanning {root} …"))
    r = debtsight.scan(root, check_vulns=vulns, hourly_rate=float(a.rate or dc.get("hourly_rate", 50)),
                       currency=(a.currency or dc.get("currency", "USD")).upper())
    paths = debtsight.write_outputs(root, r)
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        print(debtsight.markdown(r, top=a.top))
    print(DIM(f"\n   HTML: {paths['html']}  ·  SARIF: {paths['sarif']}  ·  JSON: {paths['json']}"))
    if a.explain:
        ctx = _ctx(cfg, False, lambda *_: None)
        if not ctx.provider.offline and config.allowed(cfg, "send_to_ai"):
            from wren.llm import safe_complete
            items = "\n".join(f"{i['id']} {i['file']}:{i['line']} [{i['severity']}] {i['details']}" for i in r["issues"][:12])
            txt, err = safe_complete(ctx.provider, f"Technical-debt findings (ids are real):\n{items}\n\nIn plain words, for a "
                                     "hackathon team: what to fix in the next 2 hours, what to leave, and why. Cite ids like D3. "
                                     "Under 160 words.", "You are a pragmatic senior engineer.")
            print("\n" + (txt if txt and not err else DIM("(no AI brain available for --explain)")))
    if not debtsight.gate(r, a.fail_on):
        raise SystemExit(f"wren: DebtSight gate failed (--fail-on {a.fail_on})")


def _share_state(problem: str) -> str:
    return "UNKNOWN whether it was shared" if "timed out" in problem else "NOT shared"


def cmd_team(a):
    try:
        _cmd_team(a)
    except ValueError as e:  # no plan, unknown teammate, … → one plain line, not a traceback
        raise SystemExit(f"wren: {e}")


def _cmd_team(a):
    from wren import team, team_scenarios

    def share(paths, msg, later=False):  # coordination files go straight to main so teammates see them on their next sync
        if a.no_push:
            print(DIM("   Not pushed (--no-push): commit and push .wren-team/ yourself."))
            return ""
        problem = team.publish(paths, msg, a.project)
        if problem:  # saved here, but teammates can't see it: say so and fail, so scripts notice
            fail = f"   ⚠ Saved on this machine; {_share_state(problem)}: {problem}"
            if later:  # the caller has more to do first (e.g. update Scaffold), then exits with this
                return fail
            raise SystemExit(fail)
        print(DIM("   Shared with the team (pushed to main)."))
        return ""

    def status_file(name):
        return team.status_path(team.root(a.project), name)
    cfg = config.load()
    me = team.pick_me(a.me, os.environ.get("WREN_ME"), (cfg.get("team") or {}).get("me"))
    need_me = 'who are you? add --me <your name>   (or once: wren team join --me <name>)'
    if a.action == "init":
        if not a.text:
            raise SystemExit('usage: wren team init "<idea>" --members "Asha:frontend,Ravi:backend,Meera:ml,Kiran:pitch" '
                             '[--stack agents] [--must "quality gate, 6h unattended log@Ravi, 3-min video"]')
        must = [x for x in (a.must or "").split(",") if x.strip()]
        plan, files = team.init(" ".join(a.text), a.members or "", a.stack, a.hours, a.project, must)
        hook = team.install_hook(a.project)
        print(f"{OK} Team plan for {len(plan['members'])} people · {len(plan['endpoints'])} endpoints · stack {plan['stack']}")
        for m in plan["members"]:
            print(f"   {ACC(m['name']):12} {m['role']:9} → .wren-team/tasks/{m['handle']}.md")
        print(f"   Contract: .wren-team/contract.ts / contract.py / openapi.yaml · mocks in .wren-team/mocks/")
        print(f"   {'pre-push check installed' if hook else 'run `git init` then `wren team hook` for the pre-push check'}")
        for mu in plan.get("must", []):
            print(f"   must-have {mu['id']}: {mu['what']} → {mu['owner']}")
        print(DIM("   Commit .wren-team/, TEAM.md, .gitattributes, .github/CODEOWNERS and push — every teammate then runs:\n"
                  "   wren team join --me <name> --agent \"<their AI agent>\""))
    elif a.action == "check":
        r = team.check(a.project, me)
        print(r["markdown"])
        if a.strict and not r["ok"]:
            raise SystemExit(1)
    elif a.action == "feature":
        r = team.feature(" ".join(a.text), me or None, a.project)
        print(f"{OK} Contract v{r['version']}: " + "; ".join(r["change"]))
        for who, what in r["actions"]:
            print(f"   → {ACC(who)}: {what}")
        fail = share(r["files"], f"feature from {me or 'someone'}", later=True)
        from wren import scaffold_link as sl
        r = team.root(a.project)
        if sl.read_binding(r):  # connected to a Scaffold engine: their agents see it immediately too
            try:
                out = sl.push(r, team.load(r), sl.Client.from_root(r))
                print(f"   {OK} Scaffold updated live ({out['contracts_created']} contract(s), {out['tasks_created']} task(s))")
            except sl.ScaffoldError as e:
                print(f"   {DIM('Scaffold not updated: ' + str(e))}")
        if fail:  # git sharing failed: still exit nonzero, after Scaffold had its chance
            raise SystemExit(fail)
    elif a.action == "announce":
        e = team.announce(" ".join(a.text), a.to.split(",") if a.to else None, me or None, a.project)
        print(f"{OK} Told {', '.join(e['to'])}.")
        share([e["file"]], f"message from {me or 'someone'}")
    elif a.action == "sync":
        if not me:
            raise SystemExit(need_me)
        r = team.sync(me, a.project, pull=not a.no_pull)
        if r["problem"]:
            print(f"⚠ {r['problem']}")
        print(r["new"] or f"{OK} Nothing new for {me}.")
        if r["open_tasks"]:
            print(ACC("\n Your next tasks"))
            for t in r["open_tasks"][:4]:
                print(f"   {t['id']} {DIM(t['due'])}  {t['do']}")
    elif a.action == "done":
        if not me or not a.text:
            raise SystemExit("usage: wren team done <task-id> --me <name>")
        if not team.done(me, a.text[0], a.project):
            raise SystemExit(f"no task {a.text[0]!r} on {me}'s list (see `wren team board`)")
        print(f"{OK} {a.text[0]} done.")
        share([status_file(me)], f"{me} finished {a.text[0]}")
    elif a.action == "join":
        if not me:
            raise SystemExit(need_me)
        name = team.join(me, a.agent or "", a.project)
        team_cfg = cfg.get("team") if isinstance(cfg.get("team"), dict) else {}
        cfg["team"] = {**team_cfg, "me": str(name)}  # stored as text: a name like "123" must not become a number
        config.save(cfg)  # this machine is you from now on
        print(f"{OK} You are {name}{' using ' + a.agent if a.agent else ''}. Git is set up so team files merge cleanly.")
        share([status_file(name)], f"{name} joined")
        print(DIM(f"   Next: wren team board · wren team claim <task-id> --me {name} · wren team prompt --me {name}"))
    elif a.action == "claim":
        if not me or not a.text:
            raise SystemExit('usage: wren team claim <task-id or "what you are starting"> --me <name> [--force]')
        r = team.claim_and_share(me, " ".join(a.text), a.project, force=a.force, push=not a.no_push)
        for c in r["conflicts"]:
            print(f"⚠ {c}")
        if not r["ok"]:
            raise SystemExit(r["problem"] or "Not claimed — talk to them first, or add --force if it really is different work.")
        print(f"{OK} Claimed {r['task'] or r['what'][:60]}.")
        if r["problem"]:
            raise SystemExit(f"   ⚠ Saved on this machine; {_share_state(r['problem'])}: {r['problem']}")
        print(DIM("   Shared with the team (pushed to main)." if r["shared"] else
                  "   Not pushed (--no-push): commit and push .wren-team/ yourself."))
    elif a.action == "release":
        if not me:
            raise SystemExit(need_me)
        print(f"{OK} Released {team.release(me, ' '.join(a.text), a.project)} claim(s).")
        share([status_file(me)], f"{me} released work")
    elif a.action == "board":
        print(team.board(a.project))
    elif a.action == "prompt":
        if not me:
            raise SystemExit(need_me)
        print(team.prompt(me, a.text[0] if a.text else "", a.project))
    elif a.action == "assign":
        if len(a.text) < 2:
            raise SystemExit('usage: wren team assign <name or role> "<what to do>" --me <lead>')
        r = team.assign(a.text[0], " ".join(a.text[1:]), me or None, path=a.project)
        print(f"{OK} {r['task_id']} → {r['to']}.")
        share(r["files"], f"task for {r['to']}")
    elif a.action in ("review", "start", "reopen", "comment"):
        if not a.text:
            raise SystemExit(f"usage: wren team {a.action} <task-id>" + (' "text"' if a.action == "comment" else ""))
        tid, rest = a.text[0], " ".join(a.text[1:])
        try:
            if a.action == "comment":
                team.comment(me or None, tid, rest, a.agent, a.project)
                print(f"{OK} Commented on {tid}.")
            else:
                st = {"review": "review", "start": "doing", "reopen": "todo"}[a.action]
                team.move(me or None, tid, st, rest, a.agent, a.project)
                print(f"{OK} {tid} → {team.STATUS_LABEL[st]}")
        except (KeyError, ValueError) as e:
            raise SystemExit(f"wren: {e.args[0] if e.args else e}")
        print(DIM("   Commit + push .wren-team/ so the team sees it."))
    elif a.action == "post":
        team.post(me or None, " ".join(a.text), a.channel, a.agent, None, a.project)
        print(f"{OK} Posted in #{a.channel.lstrip('#')}.")
    elif a.action == "activity":
        ev = team.activity(a.project, a.limit, a.channel if a.channel != "general" or a.only_channel else None,
                           a.text[0] if a.text else None)
        print(team.render_activity(ev) or "No activity yet — try `wren team claim <task-id>`.")
    elif a.action == "context":
        print(team.context(me, a.project))
    elif a.action == "hook":
        h = team.install_hook(a.project)
        print(f"{OK} {h}" if h else "not a git repo")
    elif a.action == "scenarios":
        print(team_scenarios.markdown())
    elif a.action in ("connect", "push", "pull"):
        from wren import scaffold_link as sl
        r = team.root(a.project)
        try:
            if a.action == "connect":
                if not (a.engine and a.scaffold_project):
                    raise sl.ScaffoldError("usage: wren team connect --engine https://<engine> --project <scaffold project id>")
                p = sl.connect(r, a.engine, a.scaffold_project)
                print(f"{OK} Bound to Scaffold project {a.scaffold_project} at {a.engine} ({p.relative_to(r)} — commit it)")
                res = sl.resolve(r)
                print("   token: " + ("found" if res["token"] else "missing — set SCAFFOLD_TOKEN or run `scaffold init` once"))
                if res["token"]:
                    a.action = "push"
            if a.action == "push":
                plan = team.load(r)
                if not plan:
                    raise sl.ScaffoldError("no Wren team plan here — run `wren team init` first")
                out = sl.push(r, plan, sl.Client.from_root(r))
                print(f"{OK} Scaffold: {out['contracts_created']} contracts + {out['tasks_created']} tasks created "
                      f"({out['contracts_existing']} + {out['tasks_existing']} already there), "
                      f"{out['owners_matched']} teammates matched")
                for w in out["warnings"]:
                    print(f"   {DIM(w)}")
            elif a.action == "pull":
                print(sl.pull(sl.Client.from_root(r))["markdown"])
        except sl.ScaffoldError as e:
            raise SystemExit(f"wren: {e}")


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
    """Run your test command; Mishti celebrates a pass and sulks at a failure."""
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
    s = sub.add_parser("setup", help="ONE command: agree to the terms once, then everything is configured")
    s.add_argument("-y", "--yes", action="store_true", help="agree without the prompt (CI / scripted installs)")
    s.add_argument("--no-autostart", action="store_true")
    s.add_argument("--no-launch", action="store_true")
    s.set_defaults(fn=cmd_setup)
    sub.add_parser("uninstall", help="undo setup (autostart, MCP registrations, permissions)").set_defaults(fn=cmd_uninstall)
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
    s.add_argument("--quick", action="store_true", help="fast scan (~30 sources) instead of deep (100+ papers, 50+ other)")
    s.add_argument("--rubric", choices=["hackathon", "corporate", "sih"], help="judging rubric to score ideas against")
    s.set_defaults(fn=cmd_research)
    s = sub.add_parser("decide", help="pick the winning idea: rubric scores, certainties vs uncertainties, riskiest assumption")
    s.add_argument("topic", help="problem statement / track")
    s.add_argument("ideas", help="candidate ideas separated by ';'")
    s.add_argument("--rubric", choices=["hackathon", "corporate", "sih"], default=None)
    s.add_argument("--hours", type=int, default=24)
    s.add_argument("--team", type=int, default=4)
    s.add_argument("--offline", action="store_true")
    s.set_defaults(fn=cmd_decide)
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
    s = sub.add_parser("cloud", help="link this project to your team's Wren web app (online)")
    s.add_argument("action", choices=["link", "status", "push", "unlink"])
    s.add_argument("text", nargs="*")
    s.add_argument("--code", help="one-time code from the web app (Settings)")
    s.add_argument("--label", help='name of the AI agent using this link, e.g. "Claude Code"')
    s.set_defaults(fn=cmd_cloud)
    s = sub.add_parser("agents", help="agent channel: what teammates' AI agents built, need and ask")
    s.add_argument("action", choices=["publish", "inbox", "note", "ask", "answer", "registry", "hooks"])
    s.add_argument("text", nargs="*")
    s.add_argument("--kind", choices=["built", "changed", "removed", "needs", "question", "answer", "note"])
    s.add_argument("--symbol", action="append", help="kind:name[:signature], e.g. endpoint:'POST /api/photos':'POST /api/photos'")
    s.add_argument("--file", action="append")
    s.add_argument("--to", help="comma list of teammates")
    s.add_argument("--hook", action="store_true", help="inbox: format for an AI agent's context; silent when empty")
    s.add_argument("--all", action="store_true", help="inbox: recent notes, not only new ones")
    s.add_argument("--peek", action="store_true", help="inbox: don't mark as read")
    s.add_argument("--quiet", action="store_true")
    s.set_defaults(fn=cmd_agents)
    s = sub.add_parser("group", help="your team's group: leader, admins, invites (like a WhatsApp group)")
    s.add_argument("action", choices=["create", "info", "invite", "add", "admin", "unadmin", "leader", "remove", "leave", "rules"])
    s.add_argument("text", nargs="*")
    s.add_argument("--me", help="your name in the group")
    s.add_argument("--kind", default="hackathon", choices=["hackathon", "project"])
    s.add_argument("--deadline", help="project deadline, e.g. 2027-03-15")
    s.add_argument("--description")
    s.add_argument("--reset", action="store_true", help="invite: make a new link (the old one stops working)")
    s.set_defaults(fn=cmd_group)
    s = sub.add_parser("app", help="open the Wren app (board, chat, docs, map, ask) — works on laptop and phone")
    s.add_argument("--port", type=int)
    s.add_argument("--lan", action="store_true", help="let phones on the same Wi-Fi open it")
    s.add_argument("--tunnel", action="store_true", help="https link for your phone from anywhere (needs free cloudflared)")
    s.add_argument("--no-open", action="store_true", help="don't open the browser")
    s.set_defaults(fn=cmd_app)
    s = sub.add_parser("serve", help="run the local engine (VS Code + mascot use it)")
    s.add_argument("--port", type=int)
    s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("mascot", help="Mishti the desktop cat (or --vector for the vector mascot)")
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
    s = sub.add_parser("debt", help="DebtSight: technical-debt scan of the whole repo (complexity, duplication, security, "
                                     "real dependency advisories, tests, hotspots) → markdown/HTML/SARIF")
    s.add_argument("--top", type=int, default=25)
    s.add_argument("--json", action="store_true")
    s.add_argument("--no-vulns", action="store_true", help="skip the OSV.dev advisory lookup (offline)")
    s.add_argument("--fail-on", choices=["high", "medium"], help="exit 1 if items of this severity exist (CI gate)")
    s.add_argument("--rate", type=float, help="hourly rate for the cost estimate")
    s.add_argument("--currency", help="USD, INR, EUR …")
    s.add_argument("--explain", action="store_true", help="ask your AI brain what to fix first")
    s.set_defaults(fn=cmd_debt)
    s = sub.add_parser("team", help="team mode: contract, owners, drift check, change propagation (4–5 people)")
    s.add_argument("action", choices=["init", "join", "board", "claim", "release", "done", "prompt", "assign", "check", "feature",
                                      "announce", "sync", "context", "hook", "scenarios", "connect", "push", "pull",
                                      "start", "review", "reopen", "comment", "post", "activity"])
    s.add_argument("--engine", help="Scaffold engine URL (team connect)")
    s.add_argument("--project", dest="scaffold_project", help="Scaffold project id (team connect)")
    s.add_argument("text", nargs="*")
    s.add_argument("--members", help='"Asha:frontend,Ravi:backend,Meera:ml,Kiran:pitch"')
    s.add_argument("--stack", default="react-fastapi", choices=["react-fastapi", "react-express", "nextjs", "agents"],
                   help="agents = an AI-agent team doing a chore unattended (job contract, run log, checkpoints)")
    s.add_argument("--must", help='hackathon must-haves, comma list; "what@Name" picks the owner')
    s.add_argument("--no-push", action="store_true", help="claim/done/feature/assign: don't push the team file to main")
    s.add_argument("--force", action="store_true", help="team claim: claim even if it looks like a teammate's work")
    s.add_argument("--hours", type=int, default=24)
    s.add_argument("--me", help="your name in the team plan (or WREN_ME / config team.me)")
    s.add_argument("--to", help="comma list of names or roles (frontend,backend,ml,…)")
    s.add_argument("--strict", action="store_true", help="exit 1 on high/critical (pre-push, CI)")
    s.add_argument("--no-pull", action="store_true")
    s.add_argument("--agent", help='the AI agent acting for you, e.g. "Claude Code" (join/review/comment/post)')
    s.add_argument("--channel", default="general", help="channel for `post` / filter for `activity` (e.g. fieldwork)")
    s.add_argument("--only-channel", action="store_true", help="activity: only #general (the default shows every channel)")
    s.add_argument("--limit", type=int, default=30, help="activity: how many events")
    s.set_defaults(fn=cmd_team)
    s = sub.add_parser("scout", help="find open hackathons that fit your skills (Devpost)")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--skills", help="comma-separated, e.g. python,iot,healthcare")
    s.add_argument("-n", type=int, default=8)
    s.add_argument("--save", action="store_true", help="save to the second brain")
    s.add_argument("--weekly", action="store_true", help="how to run it every week")
    s.set_defaults(fn=cmd_scout)
    s = sub.add_parser("test", help="run your tests; Mishti celebrates or sulks (wren test -- npm test)")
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
