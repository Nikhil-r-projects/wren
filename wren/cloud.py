"""Link this project (and the AI agent working in it) to a Wren group hosted online.

`wren cloud link https://<your-wren>.vercel.app --code ABCD-EFGH --label "Claude Code"` turns a one-time code from
the web app (Settings > Connect an AI agent) into a key for this laptop. The key lives in `.wren/cloud.json`, which is
git-ignored, so it never reaches the repo. Everything else (board, chat, agent channel) then goes to the hosted group.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from wren import team

FILE = "cloud.json"


class CloudError(RuntimeError):
    def __init__(self, msg: str, status: int = 0):
        super().__init__(msg)
        self.status = status


def _path(root) -> Path:
    return team.root(root) / ".wren" / FILE


def load(root) -> dict | None:
    p = _path(root)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save(root, cfg: dict) -> Path:
    r = team.root(root)
    p = _path(r)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    gi = r / ".gitignore"  # the key must never be committed
    lines = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    if not any(x.strip() in (".wren/", ".wren", "/.wren/", "/.wren") for x in lines):
        gi.write_text("\n".join(lines + ["# Wren: local state and this laptop's key", ".wren/"]) + "\n", encoding="utf-8")
    return p


class Client:
    def __init__(self, base: str, key: str | None = None, timeout: float = 20):
        self.base, self.key, self.timeout = base.rstrip("/"), key, timeout

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "User-Agent": "wren-cli",
                                              **({"X-Wren-Token": self.key} if self.key else {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read() or b"{}").get("error") or f"HTTP {e.code}"
            except ValueError:
                msg = f"HTTP {e.code}"
            raise CloudError(msg, e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise CloudError(f"Can't reach Wren online ({getattr(e, 'reason', e)}). Check the internet connection.") from None


def resolve_base(url: str) -> str:
    """Accept the web app's address or the API address. The app publishes its API address in /config.json."""
    url = url.strip().rstrip("/")
    if "/functions/v1/" in url:
        return url
    url = re.sub(r"/(#.*)?$", "", url)
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "/config.json", headers={"User-Agent": "wren-cli"}), timeout=15) as r:
            api = json.loads(r.read()).get("api")
    except Exception as e:  # noqa: BLE001
        raise CloudError(f"{url} doesn't look like a Wren web app ({e}). Paste the address from your browser.") from None
    if not api:
        raise CloudError(f"{url}/config.json has no API address.")
    return api.rstrip("/")


def link(root, url: str, code: str, label: str | None = None) -> dict:
    base = resolve_base(url)
    out = Client(base).call("POST", "/device/redeem", {"code": code, "label": label})
    cfg = {"api": base, "app": url.rstrip("/") if "/functions/v1/" not in url else None, "key": out["key"], "name": out["name"],
           "group": out["group"], "group_name": out.get("group_name"), "kind": out["kind"], "label": out.get("label")}
    save(root, cfg)
    return cfg


def client(root) -> Client | None:
    cfg = load(root)
    return Client(cfg["api"], cfg["key"]) if cfg else None


def unlink(root) -> bool:
    p = _path(root)
    if p.exists():
        p.unlink()
        return True
    return False


def push(root) -> dict:
    """Send the repo's team contract, docs, hackathon clock and generated tasks to the online group."""
    from wren import hack
    from wren.server import team_docs
    c = client(root)
    if not c:
        raise CloudError("Not linked. Run: wren cloud link <web app address> --code <code from Settings>")
    r = team.root(root)
    plan = team.load(r) or {}
    docs = [{**d, "text": (r / d["path"]).read_text(encoding="utf-8", errors="replace")} for d in team_docs(r)]
    body: dict = {"docs": docs}
    if plan.get("endpoints"):
        body["plan"] = {"modules": plan.get("modules", []), "endpoints": plan.get("endpoints", [])}
        body["tasks"] = [{"id": t["id"], "owner": o, "due": t["due"], "do": t["do"]} for o, t in team._all_tasks(plan)]
    hk = hack.status(r)
    if hk:
        body["hack"] = {"start": hk["start"], "end": hk["end"], "hours": hk["hours"], "plan": hk["plan"]}
    try:
        return c.call("POST", "/cloud/push", body)
    except CloudError as e:
        if e.status == 403 and "plan" in body:  # members can still share docs; the contract is the admins' call
            body.pop("plan"), body.pop("tasks", None), body.pop("hack", None)
            return {**c.call("POST", "/cloud/push", body), "note": str(e)}
        raise
