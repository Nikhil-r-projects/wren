"""Config, permissions and paths. Plain JSON in ~/.wren so users can read and edit it."""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

PERMISSIONS = {
    "read_project": "Read files in the project you open (to build the second brain)",
    "send_to_ai": "Send small, relevant chunks of your project to the AI brain you chose",
    "web_research": "Search free public sources (arXiv, OpenAlex, GitHub, Hacker News, Devpost)",
    "run_coderabbit": "Run the CodeRabbit CLI on your project when you ask for a review",
    "write_proposals": "Write suggested edits to .wren/proposals (never to your files directly)",
    "microphone": "Use your microphone in the Wren web panel (browser asks again)",
}

DEFAULTS = {
    "provider": "auto",            # auto | claude-code | ollama | openai | anthropic | offline
    "model": "",                   # provider-specific; empty = sensible default
    "base_url": "",                # for openai-compatible providers
    "api_key_env": "WREN_API_KEY", # name of env var holding a BYO key (never store keys here)
    "port": 7373,
    "context_budget_tokens": 1800,
    "mascot": {"style": "pixel", "character": "wren", "size": 96, "pixel_scale": 3, "accent": "#F2A541", "corner": "bottom-right"},
    "research": {"depth": "deep", "paper_target": 100, "other_target": 50, "rubric": "hackathon",
                 "openalex_key": ""},  # free key from openalex.org (email only) raises the daily budget 10x
    "team": {"name": "", "me": ""},
    "debt": {"hourly_rate": 50, "currency": "USD", "check_vulns": True},
    "permissions": {k: False for k in PERMISSIONS},
    "initialized": False,
    "terms_accepted": "",
}

MASCOT_SIZE_RANGE = (48, 160)


def home() -> Path:
    return Path(os.environ.get("WREN_HOME", Path.home() / ".wren"))


def config_path() -> Path:
    return home() / "config.json"


def _merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    p = config_path()
    data = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
    cfg = _merge(DEFAULTS, data)
    cfg["mascot"]["size"] = clamp_size(cfg["mascot"].get("size", 96))
    return cfg


def save(cfg: dict) -> None:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    clean = dict(cfg)
    clean.pop("api_key", None)  # keys live in env vars, never on disk
    p.write_text(json.dumps(clean, indent=2), encoding="utf-8")


def clamp_size(size) -> int:
    lo, hi = MASCOT_SIZE_RANGE
    try:
        size = int(size)
    except (TypeError, ValueError):
        size = 96
    return max(lo, min(hi, size))


def set_value(cfg: dict, dotted: str, value: str) -> dict:
    """Set e.g. 'mascot.size' = '120'. Values parsed as JSON when possible."""
    try:
        parsed = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        parsed = value
    keys = dotted.split(".")
    node = cfg
    for k in keys[:-1]:
        node = node.setdefault(k, {})
    node[keys[-1]] = parsed
    if dotted == "mascot.size":
        node[keys[-1]] = clamp_size(parsed)
    return cfg


def import_site_config(cfg: dict, data: dict) -> dict:
    """Apply a wren.config.json exported from the website customizer (whitelisted keys only)."""
    m = data.get("mascot", {})
    if m.get("character") in ("wren", "owl", "cat"):
        cfg["mascot"]["character"] = m["character"]
    if "size" in m:
        cfg["mascot"]["size"] = clamp_size(m["size"])
    if isinstance(m.get("accent"), str) and m["accent"].startswith("#") and len(m["accent"]) in (4, 7):
        cfg["mascot"]["accent"] = m["accent"]
    if m.get("style") in ("pixel", "vector"):
        cfg["mascot"]["style"] = m["style"]
    if "pixel_scale" in m:
        try:
            cfg["mascot"]["pixel_scale"] = max(2, min(6, int(m["pixel_scale"])))
        except (TypeError, ValueError):
            pass
    if m.get("corner") in ("bottom-right", "bottom-left", "top-right", "top-left"):
        cfg["mascot"]["corner"] = m["corner"]
    if data.get("provider") in ("auto", "claude-code", "ollama", "openai", "anthropic", "offline"):
        cfg["provider"] = data["provider"]
    if isinstance(data.get("specialists"), list):
        cfg["pinned_specialists"] = [str(s) for s in data["specialists"]][:20]
    return cfg


def allowed(cfg: dict, perm: str) -> bool:
    return bool(cfg.get("permissions", {}).get(perm))


class PermissionDenied(Exception):
    def __init__(self, perm: str):
        super().__init__(
            f"Permission '{perm}' is off. Turn it on with: wren permissions grant {perm}"
        )
        self.perm = perm


def require(cfg: dict, perm: str) -> None:
    if not allowed(cfg, perm):
        raise PermissionDenied(perm)


def token() -> str:
    """Shared secret for the local API so other apps/pages can't drive Wren."""
    p = home() / "token"
    if p.exists():
        return p.read_text().strip()
    p.parent.mkdir(parents=True, exist_ok=True)
    t = secrets.token_urlsafe(24)
    p.write_text(t)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return t


def project_dir(path: str | os.PathLike | None = None) -> Path:
    """Project root: nearest parent with .git or .wren, else the given/current dir."""
    start = Path(path or os.getcwd()).resolve()
    for d in [start, *start.parents]:
        if (d / ".git").exists() or (d / ".wren").exists():
            return d
    return start


def project_state(path=None) -> Path:
    d = project_dir(path) / ".wren"
    d.mkdir(parents=True, exist_ok=True)
    gi = d / ".gitignore"
    if not gi.exists():
        gi.write_text("index.json\ncache/\n")
    return d
