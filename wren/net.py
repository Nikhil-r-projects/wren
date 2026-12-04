"""Tiny HTTP helper (stdlib) with timeouts, a polite User-Agent and an on-disk cache."""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from wren import __version__
from wren.config import home

UA = f"wren-copilot/{__version__} (+https://github.com/Nikhil-r-projects/wren)"


class NetError(Exception):
    pass


def _cache_file(url: str) -> Path:
    h = hashlib.sha1(url.encode()).hexdigest()[:20]
    return home() / "cache" / f"{h}.txt"


def fetch(url: str, *, timeout: float = 15, cache_hours: float = 12,
          headers: dict | None = None, data: bytes | None = None) -> str:
    cf = _cache_file(url)
    if data is None and cache_hours > 0 and cf.exists():
        if time.time() - cf.stat().st_mtime < cache_hours * 3600:
            return cf.read_text(encoding="utf-8")
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if cf.exists():  # stale cache beats nothing when offline at a venue
            return cf.read_text(encoding="utf-8")
        raise NetError(f"{url.split('?')[0]}: {e}") from e
    if data is None and cache_hours > 0:
        cf.parent.mkdir(parents=True, exist_ok=True)
        cf.write_text(text, encoding="utf-8")
    return text


def fetch_json(url: str, **kw):
    return json.loads(fetch(url, **kw))
