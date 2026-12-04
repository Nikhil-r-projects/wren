"""LLM brains. Bring your own: Claude Code (Pro plan), Ollama, any OpenAI-compatible key,
Anthropic key, or offline (no AI — agents fall back to rule-based output)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request

from wren.net import UA


class LLMError(Exception):
    pass


class Provider:
    name = "base"
    offline = False

    def complete(self, prompt: str, system: str = "") -> str:  # pragma: no cover
        raise NotImplementedError


class Offline(Provider):
    name = "offline"
    offline = True

    def complete(self, prompt: str, system: str = "") -> str:
        return ""


class ClaudeCode(Provider):
    """Uses the user's own Claude Code login (works on a Pro subscription, no API key)."""
    name = "claude-code"

    def __init__(self, model: str = ""):
        self.model = model or "sonnet"

    @staticmethod
    def available() -> bool:
        return shutil.which("claude") is not None

    def complete(self, prompt: str, system: str = "") -> str:
        full = (f"{system}\n\n" if system else "") + prompt
        cmd = ["claude", "-p", "--output-format", "text", "--model", self.model]
        try:
            r = subprocess.run(cmd, input=full, capture_output=True, text=True,
                               timeout=600, encoding="utf-8")
        except (OSError, subprocess.TimeoutExpired) as e:
            raise LLMError(f"claude-code: {e}") from e
        if r.returncode != 0:
            raise LLMError(f"claude-code exited {r.returncode}: {r.stderr.strip()[:300]}")
        return r.stdout.strip()


def _post_json(url: str, body: dict, headers: dict, timeout: float = 300) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception as e:  # noqa: BLE001 — surface any transport error uniformly
        raise LLMError(f"{url}: {e}") from e


class Ollama(Provider):
    name = "ollama"

    def __init__(self, model: str = "", base_url: str = ""):
        self.model = model or "qwen2.5:3b"
        self.base = (base_url or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(self.base + "/api/tags", timeout=1.5):
                return True
        except Exception:  # noqa: BLE001
            return False

    def complete(self, prompt: str, system: str = "") -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        d = _post_json(self.base + "/api/chat", {"model": self.model, "messages": msgs, "stream": False}, {})
        return d.get("message", {}).get("content", "").strip()


class OpenAICompat(Provider):
    """OpenAI, Groq, OpenRouter, Gemini (OpenAI endpoint), LM Studio, vLLM... any /chat/completions."""
    name = "openai"

    def __init__(self, model: str, base_url: str, key: str):
        self.model = model or "gpt-4o-mini"
        self.base = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.key = key

    def complete(self, prompt: str, system: str = "") -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        d = _post_json(self.base + "/chat/completions", {"model": self.model, "messages": msgs},
                       {"Authorization": f"Bearer {self.key}"})
        try:
            return d["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError) as e:
            raise LLMError(f"unexpected response: {str(d)[:200]}") from e


class Anthropic(Provider):
    name = "anthropic"

    def __init__(self, model: str, key: str):
        self.model = model or "claude-sonnet-4-5"
        self.key = key

    def complete(self, prompt: str, system: str = "") -> str:
        body = {"model": self.model, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]}
        if system:
            body["system"] = system
        d = _post_json("https://api.anthropic.com/v1/messages", body,
                       {"x-api-key": self.key, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in d.get("content", [])).strip()


def get_provider(cfg: dict) -> Provider:
    kind = cfg.get("provider", "auto")
    model = cfg.get("model", "")
    key = os.environ.get(cfg.get("api_key_env") or "WREN_API_KEY", "")
    if kind == "offline":
        return Offline()
    if kind == "claude-code" or (kind == "auto" and ClaudeCode.available()):
        return ClaudeCode(model)
    if kind == "ollama":
        return Ollama(model, cfg.get("base_url", ""))
    if kind == "openai":
        if not key:
            raise LLMError(f"Set your key in the env var {cfg.get('api_key_env')}")
        return OpenAICompat(model, cfg.get("base_url", ""), key)
    if kind == "anthropic":
        if not key:
            raise LLMError(f"Set your key in the env var {cfg.get('api_key_env')}")
        return Anthropic(model, key)
    # auto, no claude on PATH
    o = Ollama(model, cfg.get("base_url", ""))
    if o.available():
        return o
    if key and cfg.get("base_url"):
        return OpenAICompat(model, cfg["base_url"], key)
    return Offline()


def safe_complete(p: Provider, prompt: str, system: str = "") -> tuple[str, str | None]:
    """Never crash a pipeline because the model is down: return (text, error)."""
    if p.offline:
        return "", None
    try:
        return p.complete(prompt, system), None
    except LLMError as e:
        return "", str(e)
