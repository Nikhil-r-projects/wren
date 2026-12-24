"""Groups: who is in a Wren team, who leads it, and what each person may do — the way WhatsApp groups work.

One group per project folder. The person who creates it is the **leader**. The leader can make **admins**, hand
leadership to someone else, and set the group's rules. Admins can add and remove members and approve join
requests. Everyone else is a **member**.

- `.wren-team/group.json` (committed): name, description, kind, deadline, members and ranks, rules. No secrets.
- `~/.wren/groups/<group id>.json` (this laptop only, 0600): each member's personal key (hashed), the invite code,
  join requests. The leader's laptop runs the engine, so it is the one place these can live.

Kinds: `hackathon` (the clock is the hackathon timer) and `project` (an ongoing project with an optional deadline,
counted in days). Both use the same board, chat and docs.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

from wren import config, team

FILE = "group.json"
RANKS = ("leader", "admin", "member")
RULES = {  # WhatsApp-style group settings; values are who may do it
    "edit_info": ("admins", "all"),        # change name, description, deadline
    "add_members": ("admins", "all"),      # share the invite link
    "send_general": ("all", "admins"),     # post in #general (admins = announcement group)
    "create_tasks": ("all", "admins"),     # add tasks to the board
    "approve_joins": ("off", "on"),        # new people wait for an admin to let them in
    "ask_wren": ("all", "admins", "off"),  # use Ask Wren (runs on the leader's laptop and AI account)
}
DEFAULT_RULES = {"edit_info": "admins", "add_members": "admins", "send_general": "all", "create_tasks": "all",
                 "approve_joins": "off", "ask_wren": "all"}


class GroupError(ValueError):
    """A request the rules don't allow, with a sentence the app can show as is."""


# ---------------------------------------------------------------- storage
def _path(root) -> Path:
    return team.root(root) / team.TEAM_DIR / FILE


def load(root) -> dict | None:
    p = _path(root)
    if not p.exists():
        return None
    g = json.loads(p.read_text(encoding="utf-8"))
    g.setdefault("rules", {})
    for k, v in DEFAULT_RULES.items():
        g["rules"].setdefault(k, v)
    return g


def save(root, g: dict) -> None:
    p = _path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(g, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _vault_path(g: dict) -> Path:
    return config.home() / "groups" / f"{g['id']}.json"


def _vault(g: dict) -> dict:
    p = _vault_path(g)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"keys": {}, "invite": None, "requests": []}


def _save_vault(g: dict, v: dict) -> None:
    p = _vault_path(g)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, indent=2), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _event(root, actor: str, text: str) -> None:
    """Group changes show in #general and the timeline, like WhatsApp's grey system lines."""
    team.log_activity(team.root(root), actor, "group", text, channel="general")


# ---------------------------------------------------------------- members and ranks
def member(g: dict, name: str | None) -> dict | None:
    if not name:
        return None
    return next((m for m in g["members"] if m["name"].lower() == str(name).lower()), None)


def rank(g: dict, name: str | None) -> str | None:
    m = member(g, name)
    return m["rank"] if m else None


def is_admin(g: dict, name: str | None) -> bool:
    return rank(g, name) in ("leader", "admin")


def leader(g: dict) -> str:
    return next(m["name"] for m in g["members"] if m["rank"] == "leader")


def can(g: dict, name: str | None, action: str) -> bool:
    if not member(g, name):
        return False
    rule = g["rules"].get(action, DEFAULT_RULES.get(action))
    if action == "approve_joins":
        return is_admin(g, name)
    if rule == "off":
        return False
    return rule == "all" or is_admin(g, name)


def _need(ok: bool, msg: str):
    if not ok:
        raise GroupError(msg)


def _clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    _need(1 <= len(name) <= 40, "Names are 1 to 40 characters.")
    _need(not re.search(r"[<>\n\r`]", name), "Names can't contain < > or backticks.")
    return name


# ---------------------------------------------------------------- create and edit
def create(root, name: str, me: str, description: str = "", kind: str = "hackathon", deadline: str | None = None,
           area: str = "") -> dict:
    r = team.root(root)
    _need(load(r) is None, "This project already has a group. Open Group info to change it.")
    _need(kind in ("hackathon", "project"), "A group is a hackathon or a project.")
    me = _clean_name(me)
    plan = team.load(r)
    if plan is None:  # an ongoing project with no hackathon contract: an empty board the leader fills
        plan = team.blank_plan(name, [{"name": me, "role": area or "lead"}])
        team.save(plan, r)
        team.write_files(team.load(r), r)
    now = _now()
    members = [{"name": m["name"], "rank": "member", "area": m.get("role", ""), "joined": now, "added_by": me}
               for m in plan["members"]]
    if not any(m["name"].lower() == me.lower() for m in members):
        members.insert(0, {"name": me, "rank": "member", "area": area, "joined": now, "added_by": me})
        team.add_member(r, me, area)
    for m in members:
        if m["name"].lower() == me.lower():
            m["rank"], m["joined"] = "leader", now
    g = {"id": secrets.token_hex(6), "name": _clean_name(name)[:60], "description": str(description)[:500], "kind": kind,
         "deadline": _deadline(deadline), "created": now, "created_by": me, "members": members, "rules": dict(DEFAULT_RULES)}
    save(r, g)
    v = _vault(g)
    v["invite"] = secrets.token_urlsafe(9)  # like WhatsApp, a new group has a working invite link
    _save_vault(g, v)
    _event(r, me, f"created the group \u201c{g['name']}\u201d")
    return g


def _deadline(d: str | None) -> str | None:
    if not d:
        return None
    try:
        return datetime.fromisoformat(str(d).replace("Z", "")).strftime("%Y-%m-%d")
    except ValueError:
        raise GroupError("Use a date like 2027-03-15 for the deadline.") from None


def update_info(root, by: str, name: str | None = None, description: str | None = None, deadline: str | None = "",
                kind: str | None = None) -> dict:
    g = load(root)
    _need(can(g, by, "edit_info"), "Only admins can change the group's info.")
    changed = []
    if name is not None and name.strip() != g["name"]:
        g["name"] = _clean_name(name)[:60]
        changed.append(f"changed the group name to \u201c{g['name']}\u201d")
    if description is not None and description != g["description"]:
        g["description"] = str(description)[:500]
        changed.append("changed the group description")
    if deadline != "" and _deadline(deadline) != g.get("deadline"):
        g["deadline"] = _deadline(deadline)
        changed.append(f"set the deadline to {g['deadline']}" if g["deadline"] else "removed the deadline")
    if kind and kind != g["kind"]:
        _need(kind in ("hackathon", "project"), "A group is a hackathon or a project.")
        g["kind"] = kind
        changed.append(f"made this a {kind} group")
    save(root, g)
    for c in changed:
        _event(root, by, c)
    return g


def set_rules(root, by: str, **rules) -> dict:
    g = load(root)
    _need(is_admin(g, by), "Only admins can change group settings.")
    for k, v in rules.items():
        _need(k in RULES and v in RULES[k], f"Unknown setting {k}={v}.")
        if g["rules"][k] != v:
            g["rules"][k] = v
            _event(root, by, RULE_TEXT[k][v])
    save(root, g)
    return g


RULE_TEXT = {
    "edit_info": {"admins": "allowed only admins to edit group info", "all": "allowed everyone to edit group info"},
    "add_members": {"admins": "allowed only admins to add members", "all": "allowed everyone to add members"},
    "send_general": {"admins": "allowed only admins to send messages in #general", "all": "allowed everyone to send messages in #general"},
    "create_tasks": {"admins": "allowed only admins to create tasks", "all": "allowed everyone to create tasks"},
    "approve_joins": {"on": "turned on admin approval for new members", "off": "turned off admin approval for new members"},
    "ask_wren": {"all": "let everyone use Ask Wren", "admins": "allowed only admins to use Ask Wren", "off": "turned off Ask Wren for the group"},
}


# ---------------------------------------------------------------- keys
def issue_key(root, name: str) -> str:
    g = load(root)
    v = _vault(g)
    v["keys"] = {h: n for h, n in v["keys"].items() if n.lower() != name.lower()}  # one live key per person
    key = "wm_" + secrets.token_urlsafe(24)
    v["keys"][_h(key)] = member(g, name)["name"]
    _save_vault(g, v)
    return key


def who(root, key: str) -> str | None:
    """The member a personal key belongs to, or None. Keys of removed members stop working at once."""
    g = load(root)
    if not g or not key or not key.startswith("wm_"):
        return None
    name = _vault(g)["keys"].get(_h(key))
    return name if name and member(g, name) else None


def _revoke(g: dict, name: str) -> None:
    v = _vault(g)
    v["keys"] = {h: n for h, n in v["keys"].items() if n.lower() != name.lower()}
    _save_vault(g, v)


def linked(g: dict) -> set[str]:
    return {n.lower() for n in _vault(g)["keys"].values()}


# ---------------------------------------------------------------- invites and joining
def invite(root, by: str, action: str = "get") -> str | None:
    g = load(root)
    _need(can(g, by, "add_members"), "Only admins can share the invite link.")
    v = _vault(g)
    if action == "reset" or (action in ("get", "create") and not v.get("invite")):
        v["invite"] = secrets.token_urlsafe(9)
        if action == "reset":
            _event(root, by, "reset the invite link")
    elif action == "revoke":
        v["invite"] = None
        _event(root, by, "turned off the invite link")
    _save_vault(g, v)
    return v["invite"]


def _check_code(g: dict, code: str) -> None:
    inv = _vault(g).get("invite")
    _need(bool(inv) and hmac.compare_digest(str(code or ""), inv), "This invite link was reset or turned off. Ask an admin for a new one.")


def preview(root, code: str, local: str | None = None) -> dict:
    """What someone holding an invite sees before joining. Nothing without a valid code."""
    g = load(root)
    _need(g is not None, "There's no group here yet.")
    _check_code(g, code)
    taken = linked(g) | ({local.lower()} if local else set())
    return {"name": g["name"], "description": g["description"], "kind": g["kind"], "members": len(g["members"]),
            "unclaimed": [m["name"] for m in g["members"] if m["name"].lower() not in taken],
            "needs_approval": g["rules"]["approve_joins"] == "on"}


def join(root, code: str, name: str, area: str = "", local: str | None = None) -> dict:
    g = load(root)
    _need(g is not None, "There's no group here yet.")
    _check_code(g, code)
    name = _clean_name(name)
    taken = linked(g) | ({local.lower()} if local else set())  # the laptop owner can't be claimed from a phone
    _need(name.lower() not in taken, f"{name} has already joined from another device. Pick your own name.")
    if g["rules"]["approve_joins"] == "on":
        v = _vault(g)
        _need(len([q for q in v["requests"] if q["status"] == "pending"]) < 50, "Too many people are waiting. Ask an admin.")
        rid, secret = secrets.token_hex(4), secrets.token_urlsafe(16)
        v["requests"].append({"id": rid, "name": name, "area": str(area)[:30], "t": _now(), "secret": _h(secret), "status": "pending"})
        _save_vault(g, v)
        _event(root, name, "asked to join")
        return {"pending": True, "request": rid, "secret": secret}
    return {"pending": False, "name": _admit(root, g, name, area, by=None), "key": issue_key(root, name)}


def _admit(root, g: dict, name: str, area: str, by: str | None) -> str:
    m = member(g, name)
    if not m:
        g["members"].append({"name": name, "rank": "member", "area": area, "joined": _now(), "added_by": by or "invite link"})
        save(root, g)
        team.add_member(root, name, area)
        _event(root, name, f"joined{' (approved by ' + by + ')' if by else ' using the invite link'}")
    else:
        _event(root, m["name"], "joined from their device")
    return (member(g, name) or {"name": name})["name"]


def join_status(root, rid: str, secret: str) -> dict:
    g = load(root)
    v = _vault(g)
    q = next((q for q in v["requests"] if q["id"] == rid), None)
    _need(q is not None and hmac.compare_digest(q["secret"], _h(str(secret or ""))), "Unknown join request.")
    if q["status"] == "approved" and q.get("key"):
        key = q.pop("key")
        q["status"] = "done"
        _save_vault(g, v)
        return {"status": "approved", "name": q["name"], "key": key}
    return {"status": q["status"]}


def requests(root, by: str) -> list[dict]:
    g = load(root)
    if not is_admin(g, by):
        return []
    return [{k: q[k] for k in ("id", "name", "area", "t")} for q in _vault(g)["requests"] if q["status"] == "pending"]


def decide(root, by: str, rid: str, approve: bool) -> dict:
    g = load(root)
    _need(is_admin(g, by), "Only admins can approve new members.")
    v = _vault(g)
    q = next((q for q in v["requests"] if q["id"] == rid and q["status"] == "pending"), None)
    _need(q is not None, "That request was already handled.")
    if approve:
        _need(q["name"].lower() not in linked(g), f"{q['name']} has already joined from another device.")
        name = _admit(root, g, q["name"], q.get("area", ""), by)
        key = issue_key(root, name)
        v = _vault(g)  # issue_key rewrote the vault
        q = next(x for x in v["requests"] if x["id"] == rid)
        q.update(status="approved", key=key, name=name)
        _save_vault(g, v)
    else:
        q["status"] = "declined"
        _save_vault(g, v)
        _event(root, by, f"declined {q['name']}'s request to join")
    return {"name": q["name"], "approved": approve}


def add(root, by: str, name: str, area: str = "") -> dict:
    """Add someone by name (they open the invite link later and pick that name)."""
    g = load(root)
    _need(can(g, by, "add_members"), "Only admins can add members.")
    name = _clean_name(name)
    _need(not member(g, name), f"{name} is already in the group.")
    g["members"].append({"name": name, "rank": "member", "area": str(area)[:30], "joined": _now(), "added_by": by})
    save(root, g)
    team.add_member(root, name, area)
    _event(root, by, f"added {name}")
    return member(g, name)


# ---------------------------------------------------------------- leadership
def make_admin(root, by: str, name: str, make: bool = True) -> dict:
    g = load(root)
    m = member(g, name)
    _need(m is not None, f"{name} isn't in the group.")
    if make:
        _need(is_admin(g, by), "Only admins can make someone an admin.")
        _need(m["rank"] == "member", f"{m['name']} is already {('the leader' if m['rank'] == 'leader' else 'an admin')}.")
        m["rank"] = "admin"
        _event(root, by, f"made {m['name']} an admin")
    else:
        _need(m["rank"] == "admin", f"{m['name']} isn't an admin.")
        _need(rank(g, by) == "leader" or by.lower() == m["name"].lower(), "Only the leader can dismiss an admin.")
        m["rank"] = "member"
        _event(root, by, "stepped down as admin" if by.lower() == m["name"].lower() else f"dismissed {m['name']} as admin")
    save(root, g)
    return g


def transfer(root, by: str, name: str) -> dict:
    g = load(root)
    _need(rank(g, by) == "leader", "Only the leader can hand over leadership.")
    m = member(g, name)
    _need(m is not None, f"{name} isn't in the group.")
    _need(m["rank"] != "leader", "You're already the leader.")
    member(g, by)["rank"] = "admin"
    m["rank"] = "leader"
    save(root, g)
    _event(root, by, f"made {m['name']} the group leader")
    return g


def _successor(g: dict, leaving: str) -> dict | None:
    """WhatsApp's rule when the last admin leaves: the longest-standing admin, else the longest-standing member."""
    rest = [m for m in g["members"] if m["name"].lower() != leaving.lower()]
    admins = sorted((m for m in rest if m["rank"] == "admin"), key=lambda m: m["joined"])
    others = sorted(rest, key=lambda m: m["joined"])
    return (admins or others or [None])[0]


def _drop(root, g: dict, name: str) -> None:
    g["members"] = [m for m in g["members"] if m["name"].lower() != name.lower()]
    save(root, g)
    _revoke(g, name)
    team.release_tasks(root, name)


def remove(root, by: str, name: str) -> dict:
    g = load(root)
    m = member(g, name)
    _need(m is not None, f"{name} isn't in the group.")
    _need(by.lower() != m["name"].lower(), "To leave, use Leave group.")
    _need(is_admin(g, by), "Only admins can remove members.")
    _need(m["rank"] != "leader", "Nobody can remove the leader. The leader can hand over leadership first.")
    _need(m["rank"] != "admin" or rank(g, by) == "leader", "Only the leader can remove an admin.")
    _drop(root, g, m["name"])
    _event(root, by, f"removed {m['name']}")
    return load(root)


def leave(root, name: str, new_leader: str | None = None) -> dict:
    g = load(root)
    m = member(g, name)
    _need(m is not None, f"{name} isn't in the group.")
    _need(len(g["members"]) > 1, "You're the only member. Add someone before leaving, or delete .wren-team/group.json.")
    if m["rank"] == "leader":
        nxt = member(g, new_leader) if new_leader else _successor(g, m["name"])
        _need(nxt is not None and nxt["name"].lower() != m["name"].lower(), "Pick who leads the group after you.")
        nxt["rank"] = "leader"
        save(root, g)
        _event(root, m["name"], f"left and made {nxt['name']} the group leader")
    else:
        _event(root, m["name"], "left")
    _drop(root, load(root), m["name"])
    return load(root)


# ---------------------------------------------------------------- what the app shows
def view(root, me: str | None, local: str | None = None) -> dict | None:
    """The group as one person sees it. `local` is the laptop owner, who uses Wren without a phone key."""
    g = load(root)
    if not g:
        return None
    taken = linked(g) | ({local.lower()} if local else set())
    out = {k: g[k] for k in ("id", "name", "description", "kind", "deadline", "created", "created_by", "rules")}
    out["members"] = [{**m, "linked": m["name"].lower() in taken} for m in g["members"]]
    out["leader"] = leader(g)
    out["me"] = me
    out["my_rank"] = rank(g, me)
    out["can"] = {a: can(g, me, a) for a in ("edit_info", "add_members", "send_general", "create_tasks", "approve_joins", "ask_wren")}
    if out["can"]["add_members"]:
        out["invite"] = _vault(g).get("invite")
    out["requests"] = requests(root, me) if me else []
    return out


def clock(g: dict) -> dict | None:
    """A project's countdown to its deadline, in the same shape as the hackathon clock."""
    if not g or not g.get("deadline"):
        return None
    start = datetime.fromisoformat(g["created"].replace("Z", "+00:00")).timestamp()
    end = datetime.fromisoformat(g["deadline"] + "T23:59:59+00:00").timestamp()
    now = time.time()
    left = max(0, end - now)
    d, h = int(left // 86400), int(left % 86400 // 3600)
    return {"start": start, "end": end, "hours": max(1, (end - start) / 3600), "unit": "days",
            "left": f"{d}d {h}h" if d else f"{h}h {int(left % 3600 // 60)}m", "left_seconds": left,
            "elapsed": f"{int((now - start) // 86400)}d", "milestone": f"Deadline {g['deadline']}",
            "milestone_due_in": "now", "over": now >= end, "plan": []}
