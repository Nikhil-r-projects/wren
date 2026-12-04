"""`wren doctor`: say exactly what works and what doesn't — tools die when they fail silently."""
from __future__ import annotations

import importlib.util
import platform
import shutil
import sys

from wren import config
from wren.llm import ClaudeCode, Ollama, get_provider, LLMError


def checks(cfg: dict) -> list[tuple[str, bool, str]]:
    out = []
    out.append(("Python ≥ 3.10", sys.version_info >= (3, 10), platform.python_version()))
    out.append(("Initialized (wren init)", bool(cfg.get("initialized")), str(config.config_path())))
    try:
        p = get_provider(cfg)
        out.append(("AI brain", not p.offline, p.name + ("" if not p.offline else " — answers will be rule-based")))
    except LLMError as e:
        out.append(("AI brain", False, str(e)))
    out.append(("Claude Code CLI (uses your Pro plan)", ClaudeCode.available(), "claude -p" if ClaudeCode.available() else "install: https://claude.com/claude-code"))
    out.append(("Ollama (free local models)", Ollama().available(), "optional"))
    out.append(("git", shutil.which("git") is not None, "needed for reviews"))
    out.append(("CodeRabbit CLI", shutil.which("coderabbit") is not None, "optional: curl -fsSL https://cli.coderabbit.ai/install.sh | sh"))
    out.append(("graphify (token saver for big repos)", shutil.which("graphify") is not None, "optional: uv tool install graphifyy && graphify ."))
    out.append(("LangGraph (else built-in orchestrator)", importlib.util.find_spec("langgraph") is not None, "optional: pip install langgraph"))
    out.append(("Tk (floating mascot)", importlib.util.find_spec("tkinter") is not None, "bundled with python.org installers"))
    out.append(("VS Code CLI", shutil.which("code") is not None, "for `wren install-vscode`"))
    for perm in config.PERMISSIONS:
        out.append((f"permission: {perm}", config.allowed(cfg, perm), "wren permissions grant " + perm))
    return out
