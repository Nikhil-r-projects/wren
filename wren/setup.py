"""`wren setup` — one command, one question (the terms), then everything is ready.

Each step is independent and reports ✔ / – / ✘; a step that can't run (no VS Code, no Claude Code…) never
stops the others. Nothing paid is installed or signed up for. Undo with `wren uninstall`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from wren import __version__, config

TERMS_VERSION = "2026-12"
TERMS = f"""
  Wren terms ({TERMS_VERSION}) — plain words, 30 seconds:

  1. Wren is free and open source (MIT). No account, no payment, no telemetry.
  2. It reads files in the projects you open to build a local "second brain" (stored in .wren/ there).
  3. When you ask it something, small relevant chunks go to the AI brain YOU chose
     (Claude Code on your own Pro plan, Ollama on your machine, or a key you set). Nothing else leaves.
  4. Research queries go to free public sources (OpenAlex, Crossref, arXiv, Europe PMC, Semantic Scholar,
     GitHub, Hacker News, Stack Exchange, Wikipedia, GDELT, Devpost) under their own terms and rate limits.
  5. It never edits your code by itself: suggested edits go to .wren/proposals for you to apply.
  6. Team mode writes plain files (.wren-team/, TEAM.md, CODEOWNERS, .env.example) and a git pre-push check.
  7. Setup will: grant the permissions below, connect Wren to Claude Code / Cursor (MCP), install the
     VS Code extension, index this folder, and start Mishti the desktop cat at login.
  8. Research summaries can be wrong — every claim links its source so you can check. No warranty.
  9. Undo everything any time:  wren uninstall      Change permissions:  wren permissions
"""


def _which(*names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _run(cmd, timeout=60) -> tuple[bool, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout + r.stderr).strip()[-300:]
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)


def wren_cmd() -> list[str]:
    exe = _which("wren")
    return [exe] if exe else [sys.executable, "-m", "wren"]


# ---------------------------------------------------------------- steps
def step_brain(cfg) -> tuple[str, str]:
    from wren.llm import ClaudeCode, Ollama
    if ClaudeCode.available():
        cfg["provider"] = "claude-code"
        return "ok", "Claude Code found — uses your Pro plan, no API key"
    if Ollama().available():
        cfg["provider"] = "ollama"
        return "ok", "Ollama found — fully local"
    cfg["provider"] = "auto"
    return "skip", "no AI brain found; offline mode works. Free options: Claude Code (Pro) or ollama.com"


def step_mcp_claude() -> tuple[str, str]:
    claude = _which("claude")
    if not claude:
        return "skip", "Claude Code not installed"
    _run([claude, "mcp", "remove", "-s", "user", "wren"], 30)
    ok, out = _run([claude, "mcp", "add", "-s", "user", "wren", "--", *wren_cmd(), "mcp"], 60)
    return ("ok", "Claude Code can now call wren_* and team_* tools") if ok else ("fail", out)


def _merge_json(path: Path, key_path: list[str], value: dict) -> None:
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8") or "{}")
        except json.JSONDecodeError:
            path.with_suffix(".bak").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    cur = data
    for k in key_path[:-1]:
        cur = cur.setdefault(k, {})
    cur[key_path[-1]] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def step_mcp_cursor() -> tuple[str, str]:
    d = Path.home() / ".cursor"
    if not d.exists():
        return "skip", "Cursor not installed"
    cmd = wren_cmd()
    _merge_json(d / "mcp.json", ["mcpServers", "wren"], {"command": cmd[0], "args": cmd[1:] + ["mcp"]})
    return "ok", "added to ~/.cursor/mcp.json"


def step_vscode() -> tuple[str, str]:
    vsix = Path(__file__).resolve().parent.parent / "vscode-extension" / "wren.vsix"
    if not vsix.exists():
        vsix = Path(__file__).resolve().parent / "data" / "wren.vsix"
    code = _which("code", "code-insiders", "cursor", "windsurf")
    if not code:
        return "skip", "VS Code CLI not on PATH (Command Palette → 'Shell Command: Install code')"
    if not vsix.exists():
        return "skip", "extension package not bundled in this install"
    ok, out = _run([code, "--install-extension", str(vsix), "--force"], 120)
    return ("ok", f"installed into {Path(code).stem}") if ok else ("fail", out)


def step_coderabbit() -> tuple[str, str]:
    if _which("coderabbit", "cr"):
        return "ok", "CodeRabbit CLI found — `wren review` will use it"
    return "skip", "optional: free CodeRabbit CLI → https://www.coderabbit.ai/cli (reviews also work without it)"


def step_index(project) -> tuple[str, str]:
    from wren.brain import Brain
    st = Brain(project).build()
    return "ok", f"{st['files']} files, {st['symbols']} symbols in the second brain"


def step_tk() -> tuple[str, str]:
    try:
        import tkinter  # noqa: F401
        return "ok", "desktop window support present"
    except ImportError:
        return "fail", "Tk missing — Linux: sudo apt install python3-tk (Windows/macOS python.org builds include it)"


def autostart_path() -> Path:
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA", Path.home())) / "Microsoft/Windows/Start Menu/Programs/Startup/wren-mishti.cmd"
    if sys.platform == "darwin":
        return Path.home() / "Library/LaunchAgents/dev.wren.mishti.plist"
    return Path.home() / ".config/autostart/wren-mishti.desktop"


def step_autostart() -> tuple[str, str]:
    p = autostart_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    cmd = wren_cmd()
    if sys.platform.startswith("win"):
        pyw = Path(sys.executable).with_name("pythonw.exe")
        line = f'start "" "{pyw if pyw.exists() else sys.executable}" -m wren pet\r\n'
        p.write_text("@echo off\r\n" + line, encoding="utf-8")
    elif sys.platform == "darwin":
        args = "".join(f"<string>{a}</string>" for a in cmd + ["pet"])
        p.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                     '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict><key>Label</key>'
                     f'<string>dev.wren.mishti</string><key>ProgramArguments</key><array>{args}</array>'
                     '<key>RunAtLoad</key><true/></dict></plist>\n', encoding="utf-8")
    else:
        p.write_text(f"[Desktop Entry]\nType=Application\nName=Mishti (Wren)\nExec={' '.join(cmd)} pet\n"
                     "X-GNOME-Autostart-enabled=true\n", encoding="utf-8")
    return "ok", f"Mishti starts at login ({p.name})"


def step_team_hook(project) -> tuple[str, str]:
    from wren import team
    r = team.root(project)
    if not (r / team.TEAM_DIR).exists():
        return "skip", "no team plan here (later: wren team init)"
    h = team.install_hook(project)
    return ("ok", "pre-push team check installed") if h else ("skip", "not a git repo")


def step_launch() -> tuple[str, str]:
    try:
        kw = {"creationflags": 0x00000008 | 0x00000200} if sys.platform.startswith("win") else {"start_new_session": True}
        subprocess.Popen(wren_cmd() + ["pet"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return "ok", "Mishti is on your desktop — click her for the menu"
    except OSError as e:
        return "fail", str(e)


# ---------------------------------------------------------------- run
def run(project=None, yes: bool = False, autostart: bool = True, launch: bool = True, ask=input, out=print) -> dict:
    cfg = config.load()
    out(TERMS)
    out("  Permissions it will turn on:")
    for k, v in config.PERMISSIONS.items():
        out(f"   • {v}")
    if not yes:
        ans = ask("\n  Do you agree to these terms and want Wren to set everything up? [y/N] ").strip().lower()
        if ans not in ("y", "yes"):
            out("\n  No changes made. Run `wren setup` whenever you're ready.")
            return {"agreed": False, "steps": []}
    cfg["terms_accepted"] = f"{TERMS_VERSION} {time.strftime('%Y-%m-%d %H:%M')}"
    for k in config.PERMISSIONS:
        cfg["permissions"][k] = True
    steps = [("AI brain", lambda: step_brain(cfg))]
    config.save(cfg)
    steps += [("Desktop windows (Tk)", step_tk), ("Claude Code MCP", step_mcp_claude), ("Cursor MCP", step_mcp_cursor),
              ("VS Code extension", step_vscode), ("CodeRabbit", step_coderabbit),
              ("Second brain", lambda: step_index(project)), ("Team pre-push check", lambda: step_team_hook(project))]
    if autostart:
        steps.append(("Start at login", step_autostart))
    if launch:
        steps.append(("Launch Mishti", step_launch))
    results = []
    icon = {"ok": "✔", "skip": "–", "fail": "✘"}
    out("")
    for name, fn in steps:
        try:
            status, note = fn()
        except Exception as e:  # noqa: BLE001 — one failing step must not stop setup
            status, note = "fail", str(e)[:200]
        results.append({"step": name, "status": status, "note": note})
        out(f"  {icon[status]} {name:22} {note}")
        if name == "AI brain":
            config.save(cfg)
    cfg["initialized"] = True
    config.save(cfg)
    out("\n  Ready. Try:  wren research \"<problem statement>\"   ·   wren decide \"<topic>\" \"idea A; idea B\"   ·   "
        "wren team init \"<idea>\" --members \"A:frontend,B:backend\"")
    return {"agreed": True, "steps": results}


def uninstall(out=print) -> None:
    p = autostart_path()
    if p.exists():
        p.unlink()
        out(f"  ✔ removed {p}")
    claude = _which("claude")
    if claude:
        _run([claude, "mcp", "remove", "-s", "user", "wren"], 30)
        out("  ✔ removed from Claude Code MCP")
    cur = Path.home() / ".cursor" / "mcp.json"
    if cur.exists():
        try:
            d = json.loads(cur.read_text(encoding="utf-8"))
            if d.get("mcpServers", {}).pop("wren", None) is not None:
                cur.write_text(json.dumps(d, indent=2), encoding="utf-8")
                out("  ✔ removed from Cursor MCP")
        except json.JSONDecodeError:
            pass
    cfg = config.load()
    cfg["permissions"] = {k: False for k in config.PERMISSIONS}
    cfg["terms_accepted"] = ""
    config.save(cfg)
    out("  ✔ permissions revoked. Remove the package with: pip uninstall wren-copilot  (your project files are untouched)")
