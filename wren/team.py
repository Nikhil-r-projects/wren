"""Team mode: 4–5 people, one repo, and it still runs as a whole when everyone pushes.

Why (docs/RESEARCH-WINNING.md, team section): about 1 in 5 merges conflict and conflicted code is ~2x as
bug-prone; the worst breaks are *semantic* — a renamed endpoint, `userId` vs `user_id`, a date format — which
git merges cleanly. Interviews at 11 companies found the hard part is knowing who a change affects and telling
them. So Wren:

  1. `wren team init`   writes the hour-1 contract: module owners (CODEOWNERS), one API contract (casing, dates,
                         error shape, ids, pagination), shared types, mocks, `.env.example`, and a step-by-step
                         procedure per teammate with exact file and function names.
  2. `wren team check`  scans the repo for drift against the contract (routes, fields, env vars, ports,
                         lockfiles, duplicate names, files edited outside your module, stale branches) and says
                         which teammate must change what. Runs as a pre-push hook and in CI.
  3. `wren team feature` / `announce` / `sync`  — when one person adds a feature, Wren works out the contract
                         change, tells the owners who must act, and every teammate (and their AI agent, via MCP and
                         AGENTS.md) sees it on their next sync. The feed lives in git, so no server is needed.
  4. `wren team claim` / `review` / `comment` / `post` / `board` / `activity`  — one task board shared by people AND
                         their AI coding agents (idea from ProBu, "your team and AI on the same page"). Tasks move
                         todo → doing → review → done; an agent can claim a task and post updates, but only a person
                         marks it done. Every step lands in `.wren-team/activity.jsonl`, a timeline everyone reads.

Everything is plain files in `.wren-team/` committed to the repo.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from difflib import SequenceMatcher
from pathlib import Path

TEAM_DIR = ".wren-team"

ROLES = {
    "frontend": {"paths": ["frontend/"], "does": "UI screens, API client, state, demo flow"},
    "backend": {"paths": ["backend/"], "does": "API routes, data models, database, auth"},
    "ml": {"paths": ["ml/"], "does": "model / AI pipeline behind one predict() function"},
    "mobile": {"paths": ["mobile/"], "does": "mobile app screens using the same API client contract"},
    "devops": {"paths": ["deploy/", ".github/", "docker-compose.yml"], "does": "deploy, CI, env, demo infra"},
    "pitch": {"paths": ["docs/", "pitch/", "README.md"], "does": "research, slides, demo script, video, README"},
}

STACKS = {
    "react-fastapi": {
        "frontend": {"dir": "frontend/src", "lang": "ts", "api": "frontend/src/api/client.ts", "types": "frontend/src/api/types.ts",
                     "run": "cd frontend && npm install && npm run dev", "port": 5173},
        "backend": {"dir": "backend/app", "lang": "py", "api": "backend/app/main.py", "types": "backend/app/schemas.py",
                    "run": "cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000", "port": 8000},
        "ml": {"dir": "ml", "lang": "py", "api": "ml/predict.py", "run": "cd ml && python predict.py --selftest"},
    },
    "react-express": {
        "frontend": {"dir": "frontend/src", "lang": "ts", "api": "frontend/src/api/client.ts", "types": "frontend/src/api/types.ts",
                     "run": "cd frontend && npm install && npm run dev", "port": 5173},
        "backend": {"dir": "backend/src", "lang": "js", "api": "backend/src/routes.js", "types": "backend/src/schemas.js",
                    "run": "cd backend && npm install && npm run dev", "port": 8000},
        "ml": {"dir": "ml", "lang": "py", "api": "ml/predict.py", "run": "cd ml && python predict.py --selftest"},
    },
    "nextjs": {
        "frontend": {"dir": "app", "lang": "ts", "api": "lib/api.ts", "types": "lib/types.ts", "run": "npm install && npm run dev", "port": 3000},
        "backend": {"dir": "app/api", "lang": "ts", "api": "app/api", "types": "lib/types.ts", "run": "npm run dev", "port": 3000},
        "ml": {"dir": "ml", "lang": "py", "api": "ml/predict.py", "run": "cd ml && python predict.py --selftest"},
    },
}

CONVENTIONS = {
    "json_casing": "snake_case",            # Zalando API guideline; pick ONE and enforce it
    "dates": "ISO 8601 / RFC 3339 strings in UTC, e.g. 2026-12-04T09:30:00Z",
    "ids": "string UUIDs (never auto-increment ints in JSON)",
    "errors": '{"error": {"code": "not_found", "message": "human readable"}} with the right HTTP status',
    "pagination": "?limit=20&cursor=<opaque>  → {\"items\": [...], \"next_cursor\": null}",
    "base_url": "/api",
    "money": "integer minor units (paise/cents) + currency code",
    "booleans": "is_/has_ prefix (is_verified)",
    "function_names": "python: snake_case verbs (create_report); ts: camelCase verbs (createReport); "
                      "React components PascalCase; one exported API function per endpoint, named after it",
}

STOP = set("a an the for of to and with in on by app application platform system tool smart ai using that "
           "which users user people help helps based real time realtime".split())


# ---------------------------------------------------------------- helpers
def root(path=None) -> Path:
    p = Path(path or os.getcwd()).resolve()
    for q in (p, *p.parents):
        if (q / ".git").exists() or (q / TEAM_DIR).exists():
            return q
    return p


def plan_path(path=None) -> Path:
    return root(path) / TEAM_DIR / "plan.json"


def load(path=None) -> dict | None:
    pp = plan_path(path)
    return json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else None


def save(plan: dict, path=None) -> Path:
    pp = plan_path(path)
    pp.parent.mkdir(parents=True, exist_ok=True)
    pp.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return pp


def snake(s: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def camel(s: str) -> str:
    p = snake(s).split("_")
    return p[0] + "".join(w.title() for w in p[1:])


def pascal(s: str) -> str:
    return "".join(w.title() for w in snake(s).split("_"))


def git(*args, cwd=None) -> str:
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def parse_members(spec: str) -> list[dict]:
    """'Asha:frontend, Ravi:backend, Meera:ml, Kiran:pitch' (role optional; defaults by order)."""
    default_roles = ["frontend", "backend", "ml", "pitch", "devops"]
    out = []
    for i, part in enumerate(x.strip() for x in (spec or "").split(",") if x.strip()):
        name, _, role = part.partition(":")
        role = (role or default_roles[min(i, len(default_roles) - 1)]).strip().lower()
        if role not in ROLES:
            role = "frontend" if "front" in role or "ui" in role else "backend" if "back" in role or "api" in role else \
                "ml" if role in ("ai", "data", "model") else "pitch"
        out.append({"name": name.strip(), "role": role, "handle": snake(name)})
    return out or [{"name": "You", "role": "backend", "handle": "you"}]


def entity_from(idea: str) -> str:
    """Main noun the product revolves around (reports, orders, posts…). Heuristic; edit plan.json to override."""
    nouns = ["report", "order", "booking", "ticket", "post", "listing", "request", "complaint", "event", "task",
             "appointment", "patient", "farm", "crop", "shipment", "issue", "alert", "donation", "ride", "course",
             "quiz", "claim", "case", "job", "review", "trip", "item", "product", "note", "document", "reading"]
    words = re.findall(r"[a-z]+", idea.lower())
    for w in words:
        if w.rstrip("s") in nouns:
            return w.rstrip("s")
    for w in words:
        if w not in STOP and len(w) > 3:
            return w.rstrip("s")
    return "item"


# ---------------------------------------------------------------- 1. init: the hour-1 plan
def make_plan(idea: str, members: list[dict], stack: str = "react-fastapi", hours: int = 24) -> dict:
    st = STACKS.get(stack, STACKS["react-fastapi"])
    ent = entity_from(idea)
    E, plural = pascal(ent), snake(ent) + "s"
    roles = {m["role"] for m in members}
    fields = [
        {"name": "id", "type": "string", "note": "uuid"},
        {"name": "title", "type": "string"},
        {"name": "description", "type": "string"},
        {"name": "status", "type": "string", "note": "open | in_progress | done"},
        {"name": "created_at", "type": "datetime"},
        {"name": "created_by", "type": "string", "note": "user id"},
    ]
    if re.search(r"\b(map|location|gps|road|pothole|near|city|route)\b", idea, re.I):
        fields += [{"name": "lat", "type": "number"}, {"name": "lng", "type": "number"}]
    if "ml" in roles:
        fields += [{"name": "score", "type": "number", "note": "0..1 from ml.predict"}, {"name": "label", "type": "string"}]
    endpoints = [
        {"id": "health", "method": "GET", "path": "/api/health", "response": {"ok": "boolean"}},
        {"id": f"list_{plural}", "method": "GET", "path": f"/api/{plural}", "query": ["limit", "cursor"],
         "response": {"items": f"{E}[]", "next_cursor": "string|null"}},
        {"id": f"create_{ent}", "method": "POST", "path": f"/api/{plural}",
         "request": {f["name"]: f["type"] for f in fields if f["name"] in ("title", "description", "lat", "lng")},
         "response": E},
        {"id": f"get_{ent}", "method": "GET", "path": f"/api/{plural}/{{id}}", "response": E},
        {"id": f"update_{ent}_status", "method": "PATCH", "path": f"/api/{plural}/{{id}}",
         "request": {"status": "string"}, "response": E},
    ]
    if "ml" in roles:
        endpoints.append({"id": "predict", "method": "POST", "path": "/api/predict",
                          "request": {"text": "string", "image_url": "string|null"},
                          "response": {"score": "number", "label": "string", "explanation": "string"}})
    for e in endpoints:
        e["owner"] = "backend"
        e["consumers"] = ["frontend"] + (["mobile"] if "mobile" in roles else [])
    modules = []
    for m in members:
        r = m["role"]
        info = st.get(r, {})
        paths = [info["dir"] + "/"] if info.get("dir") else ROLES[r]["paths"]
        modules.append({"name": r, "owner": m["name"], "paths": paths, "does": ROLES[r]["does"]})
    plan = {
        "version": 1, "idea": idea, "stack": stack, "hours": hours, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "members": members, "modules": modules, "entity": {"name": E, "fields": fields},
        "endpoints": endpoints, "conventions": CONVENTIONS,
        "env": [{"name": {"nextjs": "NEXT_PUBLIC_API_BASE_URL"}.get(stack, "VITE_API_BASE_URL"), "used_by": ["frontend"], "example": f"http://localhost:{st['backend']['port']}"},
                {"name": "DATABASE_URL", "used_by": ["backend"], "example": "sqlite:///./dev.db"},
                {"name": "ALLOWED_ORIGINS", "used_by": ["backend"], "example": f"http://localhost:{st['frontend']['port']}"}],
        "ports": {"frontend": st["frontend"]["port"], "backend": st["backend"]["port"]},
        "git": {"branches": "short-lived: <handle>/<task-id> (e.g. asha/fe-2)", "merge_every_hours": 2,
                "max_branch_age_hours": 4, "freeze_at": round(hours * 0.8, 1)},
    }
    if "ml" in roles:
        plan["env"].append({"name": "MODEL_PATH", "used_by": ["ml", "backend"], "example": "ml/model.onnx"})
    plan["tasks"] = make_tasks(plan, st)
    return plan


def make_tasks(plan: dict, st: dict) -> dict:
    E = plan["entity"]["name"]
    ent = snake(E)
    eps = plan["endpoints"]
    h = plan["hours"]
    t = lambda frac: f"by {round(h * frac, 1)}h"  # noqa: E731
    out = {}
    for m in plan["members"]:
        r, steps = m["role"], []
        fe, be, ml = st.get("frontend", {}), st.get("backend", {}), st.get("ml", {})
        if r == "frontend":
            steps = [
                ("fe-1", t(0.06), f"Create `{fe.get('types')}` from `.wren-team/contract.ts` (copy, don't retype). Types: `{E}`, `Page<T>`, `ApiError`."),
                ("fe-2", t(0.1), f"Write `{fe.get('api')}` with ONE function per endpoint: " +
                 ", ".join(f"`{camel(e['id'])}()`" for e in eps) + f". Read `{plan['env'][0]['name']}` from env. Until the backend is up, "
                 "return data from `.wren-team/mocks/` (flag `USE_MOCKS=true`)."),
                ("fe-3", t(0.35), f"Screens: `{E}List`, `{E}Form`, `{E}Detail` — call only the client functions, never `fetch` directly."),
                ("fe-4", t(0.45), "Switch `USE_MOCKS=false`, run against the real backend, fix only your side; anything the API "
                 "lacks → `wren team feature \"…\"` (don't invent fields)."),
                ("fe-5", t(0.65), "Empty, loading and error states (show `error.message`). Feature freeze after this."),
                ("fe-6", t(0.8), "Polish the demo path; record a backup screen video."),
            ]
        elif r == "backend":
            steps = [
                ("be-1", t(0.06), f"Create `{be.get('types')}` from `.wren-team/contract.py` (`{E}`, `{E}Create`, `ApiError`)."),
                ("be-2", t(0.1), f"Stub EVERY route in `{be.get('api')}` returning the mock JSON from `.wren-team/mocks/` so the "
                 f"frontend can integrate in hour 1: " + ", ".join(f"`{e['method']} {e['path']}` → `{e['id']}()`" for e in eps) + "."),
                ("be-3", t(0.15), "CORS from `ALLOWED_ORIGINS`, error handler that returns the contract error shape, `/api/health`."),
                ("be-4", t(0.4), f"Real storage for `{ent}` (sqlite is fine). Keep response keys exactly as the contract (snake_case)."),
                ("be-5", t(0.45), "Call `ml.predict()` behind `/api/predict` (if there is an ML teammate) — import, don't copy."),
                ("be-6", t(0.65), "Seed realistic demo data; feature freeze."),
            ]
        elif r == "ml":
            steps = [
                ("ml-1", t(0.06), f"Create `{ml.get('api')}` with `predict(text: str, image_url: str | None = None) -> dict` returning "
                 "`{\"score\": float, \"label\": str, \"explanation\": str}` — a hard-coded stub first, so backend can wire it."),
                ("ml-2", t(0.3), "Get the real dataset loaded; write the hit rate on 20 messy real samples into `ml/RESULTS.md`."),
                ("ml-3", t(0.5), "Replace the stub with the real model behind the SAME signature. No signature change without "
                 "`wren team announce`."),
                ("ml-4", t(0.65), "Fallback: if the model fails or is slow (>2s), return the stub answer with `label: \"unknown\"`."),
            ]
        elif r == "mobile":
            steps = [("mo-1", t(0.1), "Generate the API client from `.wren-team/openapi.yaml`; same function names as the web client."),
                     ("mo-2", t(0.5), "Build the one core flow on a real phone."), ("mo-3", t(0.65), "Feature freeze; record demo.")]
        elif r == "devops":
            steps = [("op-1", t(0.08), "Deploy skeletons of frontend + backend (free tiers) and paste URLs in README."),
                     ("op-2", t(0.1), "CI: run `wren team check --strict` + tests on every push."),
                     ("op-3", t(0.7), "Make the demo environment boring: seeded data, no cold starts, backup video.")]
        else:  # pitch
            steps = [("pi-1", t(0.1), "One-sentence what-it-is + who it's for, agreed by the team (judges remember this line)."),
                     ("pi-2", t(0.3), "Run `wren decide` / `wren research` and put 3 sourced numbers in the deck."),
                     ("pi-3", t(0.6), "Demo script that follows the exact API flow; keep it under 3 minutes."),
                     ("pi-4", t(0.85), "Rehearse 3×; record the fallback video; README with run steps.")]
        out[m["name"]] = [{"id": i, "due": d, "do": x, "done": False} for i, d, x in steps]
    return out


def openapi_yaml(plan: dict) -> str:
    E = plan["entity"]["name"]
    tmap = {"string": "string", "number": "number", "boolean": "boolean", "datetime": "string"}
    lines = ["openapi: 3.0.3", f"info: {{title: \"{plan['idea'][:60]}\", version: \"1\"}}", "paths:"]
    by_path: dict[str, list] = {}
    for e in plan["endpoints"]:
        by_path.setdefault(e["path"], []).append(e)
    for path, eps in by_path.items():
        lines.append(f"  {path}:")
        for e in eps:
            lines += [f"    {e['method'].lower()}:", f"      operationId: {e['id']}", "      responses:",
                      "        '200': {description: ok}", "        default: {$ref: '#/components/responses/Error'}"]
    lines += ["components:", "  schemas:", f"    {E}:", "      type: object", "      properties:"]
    for f in plan["entity"]["fields"]:
        fmt = ", format: date-time" if f["type"] == "datetime" else ""
        lines.append(f"        {f['name']}: {{type: {tmap.get(f['type'], 'string')}{fmt}}}")
    lines += ["    ApiError:", "      type: object", "      properties:", "        error:", "          type: object",
              "          properties: {code: {type: string}, message: {type: string}}",
              "  responses:", "    Error: {description: error, content: {application/json: {schema: {$ref: '#/components/schemas/ApiError'}}}}"]
    return "\n".join(lines) + "\n"


def contract_ts(plan: dict) -> str:
    E = plan["entity"]["name"]
    tm = {"string": "string", "number": "number", "boolean": "boolean", "datetime": "string /* ISO 8601 UTC */"}
    body = "\n".join(f"  {f['name']}: {tm.get(f['type'], 'string')};" for f in plan["entity"]["fields"])
    fns = "\n".join(f"//   {camel(e['id'])}()  →  {e['method']} {e['path']}" for e in plan["endpoints"])
    return (f"// GENERATED by `wren team init` — the single source of truth. Change via `wren team feature`.\n"
            f"// JSON keys are snake_case on the wire. Do NOT convert to camelCase in the client.\n"
            f"export interface {E} {{\n{body}\n}}\n"
            f"export interface Page<T> {{ items: T[]; next_cursor: string | null }}\n"
            f"export interface ApiError {{ error: {{ code: string; message: string }} }}\n"
            f"// Client functions (one per endpoint, these exact names):\n{fns}\n")


def contract_py(plan: dict) -> str:
    E = plan["entity"]["name"]
    tm = {"string": "str", "number": "float", "boolean": "bool", "datetime": "str  # ISO 8601 UTC"}
    body = "\n".join(f"    {f['name']}: {tm.get(f['type'], 'str')}" for f in plan["entity"]["fields"])
    fns = "\n".join(f"#   {e['id']}()  ←  {e['method']} {e['path']}" for e in plan["endpoints"])
    return (f"# GENERATED by `wren team init` — the single source of truth. Change via `wren team feature`.\n"
            f"from typing import TypedDict, Optional, List\n\n\nclass {E}(TypedDict):\n{body}\n\n\n"
            f"class ApiErrorBody(TypedDict):\n    code: str\n    message: str\n\n\nclass ApiError(TypedDict):\n    error: ApiErrorBody\n\n"
            f"# Route handler functions (one per endpoint, these exact names):\n{fns}\n")


def mock_for(plan: dict) -> dict:
    sample = {"string": "example", "number": 0.5, "boolean": True, "datetime": "2026-12-04T09:30:00Z"}
    item = {f["name"]: sample.get(f["type"], "x") for f in plan["entity"]["fields"]}
    item["id"] = "7b0e6c1e-0000-4000-8000-000000000001"
    item["status"] = "open"
    return {f"{e['id']}.json": ({"items": [item], "next_cursor": None} if e["id"].startswith("list_") else
                                {"ok": True} if e["id"] == "health" else
                                {"score": 0.82, "label": "high", "explanation": "stub"} if e["id"] == "predict" else item)
            for e in plan["endpoints"]}


def render_tasks(plan: dict, name: str) -> str:
    m = next(x for x in plan["members"] if x["name"] == name)
    mod = next((x for x in plan.get("modules", []) if x["owner"] == name), None)
    st = STACKS.get(plan.get("stack"), {}).get(m["role"], {}) if plan.get("stack") else {}
    lines = [f"# {name} — {m['role'] or 'member'}", ""]
    if mod:
        lines += [f"**You own:** {', '.join('`' + p + '`' for p in mod['paths'])} — {mod['does']}.",
                  "Edit files outside these only after `wren team announce` (Wren warns you at push).", ""]
    if st.get("run"):
        lines += [f"**Run:** `{st['run']}`", ""]
    lines += ["## Procedure", ""]
    for t in plan["tasks"].get(name, []):
        st_ = status_of(t)
        who = ""
        if st_ in ("doing", "review"):
            who = f" · {STATUS_LABEL[st_]}"
            if t.get("claimed_by"):
                who += f" by {t['agent'] + ' for ' if t.get('agent') else ''}{t['claimed_by']}"
        lines.append(f"- [{STATUS_MARK[st_]}] **{t['id']}** ({t['due']}) — {t['do']}{who}")
    if not plan.get("endpoints"):
        return "\n".join(lines) + "\n"
    lines += ["", "## Rules that keep the merge green",
              f"- Branch `{m['handle']}/<task-id>`, merge to main at least every {plan['git']['merge_every_hours']}h; never older than {plan['git']['max_branch_age_hours']}h.",
              "- Before every push: `wren team sync` then `wren team check` (the git hook does this for you).",
              "- Need something from another module? `wren team feature \"what you need\"` — never patch their files.",
              f"- Feature freeze at {plan['git']['freeze_at']}h."]
    return "\n".join(lines) + "\n"


def write_files(plan: dict, path=None) -> list[Path]:
    r = root(path)
    d = r / TEAM_DIR
    (d / "mocks").mkdir(parents=True, exist_ok=True)
    (d / "inbox").mkdir(exist_ok=True)
    written = [save(plan, path)]

    def w(p: Path, text: str, overwrite=True):
        if overwrite or not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            written.append(p)

    if not plan.get("endpoints"):  # an ongoing project without a hackathon API contract
        for m in plan["members"]:
            w(d / "tasks" / f"{m['handle']}.md", render_tasks(plan, m["name"]))
        w(d / "feed.md", "# Team feed\n", overwrite=False)
        return written

    w(d / "openapi.yaml", openapi_yaml(plan))
    w(d / "contract.ts", contract_ts(plan))
    w(d / "contract.py", contract_py(plan))
    for name, body in mock_for(plan).items():
        w(d / "mocks" / name, json.dumps(body, indent=2))
    conv = "\n".join(f"- **{k.replace('_', ' ')}:** {v}" for k, v in plan["conventions"].items())
    eps = "\n".join(f"| `{e['method']} {e['path']}` | `{e['id']}` | {e['owner']} | {', '.join(e['consumers'])} |" for e in plan["endpoints"])
    mods = "\n".join(f"| {m['name']} | {m['owner']} | {', '.join(m['paths'])} | {m['does']} |" for m in plan["modules"])
    w(r / "TEAM.md", f"# Team plan — {plan['idea']}\n\n_Generated by `wren team init` · stack `{plan['stack']}` · "
      f"{plan['hours']}h. Source of truth: `.wren-team/plan.json`._\n\n## Who owns what\n| Module | Owner | Paths | Does |\n|---|---|---|---|\n{mods}\n\n"
      f"## API contract\n| Endpoint | Function name | Owner | Consumers |\n|---|---|---|---|\n{eps}\n\nTypes: `.wren-team/contract.ts`, "
      f"`.wren-team/contract.py` · OpenAPI: `.wren-team/openapi.yaml` · mocks: `.wren-team/mocks/`\n\n## Conventions (non-negotiable)\n{conv}\n\n"
      f"## Integration rhythm\n- Merge to main every {plan['git']['merge_every_hours']}h · branch age ≤ {plan['git']['max_branch_age_hours']}h · "
      f"freeze at {plan['git']['freeze_at']}h\n- Checkpoints: core flow end-to-end by {round(plan['hours'] * 0.4, 1)}h; "
      f"full demo by {round(plan['hours'] * 0.65, 1)}h\n\n## Per-person procedures\n" +
      "\n".join(f"- [{m['name']} ({m['role']})](.wren-team/tasks/{m['handle']}.md)" for m in plan["members"]) + "\n")
    for m in plan["members"]:
        w(d / "tasks" / f"{m['handle']}.md", render_tasks(plan, m["name"]))
    owners = "\n".join(f"/{p}  @{m['owner']}" for m in plan["modules"] for p in m["paths"])
    w(r / ".github" / "CODEOWNERS", "# GENERATED by wren team init — replace names with GitHub handles\n/.wren-team/  @"
      + " @".join(sorted({x['name'] for x in plan['members']})) + "\n" + owners + "\n")
    env = "\n".join(f"# used by: {', '.join(e['used_by'])}\n{e['name']}={e['example']}" for e in plan["env"])
    w(r / ".env.example", env + "\n", overwrite=False)
    agents_note = ("\n## Team contract (Wren)\nThis repo is built by a team. Before writing code that calls or serves an API, read "
                   "`.wren-team/contract.ts` / `.wren-team/contract.py` and `TEAM.md`. Use the exact function names and snake_case "
                   "JSON keys listed there. Only edit files in your module. If a change needs another module, run "
                   "`wren team feature \"<what>\"` (or the `team_feature` MCP tool) instead of editing their files. "
                   "Run `wren team check` before you finish.\n")
    for fname in ("AGENTS.md", "CLAUDE.md"):
        p = r / fname
        old = p.read_text(encoding="utf-8") if p.exists() else ""
        if "Team contract (Wren)" not in old:
            w(p, old + agents_note)
    board_note = ("\n## Task board (Wren)\nYou share the task board with the humans. Before starting a task run "
                  "`wren team claim <task-id> --agent \"<your name>\"` (or the `team_claim` MCP tool), post short progress "
                  "notes with `team_post`, and when you finish move it to review with `team_review` — never to done. "
                  "A teammate reviews and marks it done.\n")
    for fname in ("AGENTS.md", "CLAUDE.md"):
        p = r / fname
        old = p.read_text(encoding="utf-8") if p.exists() else ""
        if "Task board (Wren)" not in old:
            w(p, old + board_note)
    w(d / "feed.md", "# Team feed\n_Append-only. `wren team announce` / `feature` write here; `wren team sync` reads it._\n", overwrite=False)
    return written


def init(idea: str, members: str, stack: str = "react-fastapi", hours: int = 24, path=None) -> tuple[dict, list[Path]]:
    plan = make_plan(idea, parse_members(members), stack, hours)
    return plan, write_files(plan, path)


# ---------------------------------------------------------------- 2. check: drift and conflict detection
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".dart", ".kt", ".java", ".go"}
SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "dist", "build", ".next", "__pycache__", TEAM_DIR, ".wren"}

ROUTE_PATTERNS = [
    re.compile(r"@(?:app|router|api|bp|blueprint)\.(get|post|put|patch|delete)\(\s*[\"']([^\"']+)"),           # FastAPI/Flask
    re.compile(r"@(?:app|bp)\.route\(\s*[\"']([^\"']+)[\"'][^)]*methods=\[[\"'](\w+)"),                         # Flask methods=
    re.compile(r"\b(?:app|router|server)\.(get|post|put|patch|delete)\(\s*[\"'`]([^\"'`]+)"),                   # Express/Hono
]
CALL_PATTERNS = [
    re.compile(r"\bfetch\(\s*[`\"']([^`\"']*?/api/[^`\"'?]*)"),
    re.compile(r"\baxios\.(?:get|post|put|patch|delete)\(\s*[`\"']([^`\"']*?/api/[^`\"'?]*)"),
    re.compile(r"\b(?:api|client|http)\.(?:get|post|put|patch|delete)\(\s*[`\"']([^`\"']*?/[a-z][^`\"'?]*)"),
]
ENV_PATTERNS = [
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)"), re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.environ(?:\.get)?\(\s*[\"']([A-Z][A-Z0-9_]+)"), re.compile(r"os\.environ\[\s*[\"']([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.getenv\(\s*[\"']([A-Z][A-Z0-9_]+)"),
]
DEF_PATTERNS = [re.compile(r"^\s*def\s+([a-zA-Z_]\w{3,})\s*\("), re.compile(r"^\s*export\s+(?:async\s+)?function\s+([a-zA-Z_]\w{3,})"),
                re.compile(r"^\s*export\s+const\s+([a-zA-Z_]\w{3,})\s*=\s*(?:async\s*)?\(")]
PORT_RE = re.compile(r"(?:port\s*[=:]\s*|--port\s+|listen\(\s*)(\d{4,5})", re.I)
IGNORE_ENV = {"NODE_ENV", "PATH", "HOME", "PORT", "CI", "DEV", "PROD", "MODE", "BASE_URL", "SSR", "PWD", "USER"}


def _files(r: Path):
    for dp, dns, fns in os.walk(r):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".") or d == ".github"]
        for fn in fns:
            p = Path(dp) / fn
            if p.suffix in CODE_EXT and p.stat().st_size < 400_000:
                yield p


def norm_path(p: str) -> str:
    p = re.sub(r"^\$\{[^}]+\}", "", p)               # `${BASE}/api/...` prefix
    p = re.sub(r"^https?://[^/]+", "", p)
    p = re.sub(r"\$\{[^}]+\}", "{id}", p)            # `${id}` template
    p = re.sub(r"<[^>]+>|:[a-zA-Z_]+|\{[^}]+\}", "{id}", p)  # flask <id>, express :id, fastapi {id}
    p = re.sub(r"^https?://[^/]+", "", p)
    p = re.sub(r"^\$\{?[A-Z_]*\}?", "", p)
    if not p.startswith("/"):
        p = "/" + p
    return p.rstrip("/") or "/"


def scan(r: Path) -> dict:
    routes, calls, envs, defs, ports, keys = [], [], [], [], [], []
    for p in _files(r):
        rel = p.relative_to(r).as_posix()
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        nextjs = re.search(r"(^|/)app/api/(.+)/route\.(t|j)sx?$", rel)
        if nextjs:
            for meth in re.findall(r"export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\b", text):
                routes.append({"method": meth, "path": norm_path("/api/" + nextjs.group(2).replace("[", "{").replace("]", "}")),
                               "file": rel, "line": 1})
        for i, line in enumerate(text.splitlines(), 1):
            for pat in ROUTE_PATTERNS:
                for m in pat.finditer(line):
                    a, b = m.groups()
                    meth, path = (a, b) if a.lower() in ("get", "post", "put", "patch", "delete") else (b, a)
                    if path.startswith("/"):
                        routes.append({"method": meth.upper(), "path": norm_path(path), "file": rel, "line": i})
            for pat in CALL_PATTERNS:
                for m in pat.finditer(line):
                    calls.append({"path": norm_path(m.group(1)), "file": rel, "line": i})
            for pat in ENV_PATTERNS:
                for m in pat.finditer(line):
                    envs.append({"name": m.group(1), "file": rel, "line": i})
            for pat in DEF_PATTERNS:
                m = pat.match(line)
                if m and not m.group(1).startswith(("test", "_")):
                    defs.append({"name": m.group(1), "file": rel, "line": i})
            for m in PORT_RE.finditer(line):
                ports.append({"port": int(m.group(1)), "file": rel, "line": i})
            for m in re.finditer(r"[\"'.]([a-z]+(?:[A-Z][a-z0-9]+)+|[a-z]+(?:_[a-z0-9]+)+)[\"']?\s*[:\]]?", line):
                keys.append({"key": m.group(1), "file": rel, "line": i})
    uniq = {}
    for x in routes:
        uniq.setdefault((x["method"], x["path"], x["file"], x["line"]), x)
    routes = list(uniq.values())
    return {"routes": routes, "calls": calls, "envs": envs, "defs": defs, "ports": ports, "keys": keys}


def owner_of(plan: dict, rel: str) -> str | None:
    best = None
    for m in plan.get("modules", []):
        for p in m["paths"]:
            if rel.startswith(p.rstrip("/")) and (best is None or len(p) > len(best[1])):
                best = (m["owner"], p)
    return best[0] if best else None


def owner_by_role(plan: dict, role: str) -> str:
    return next((m["owner"] for m in plan.get("modules", []) if m["name"] == role), role)


def _f(sid, sev, title, detail, fix, file=None, line=None, tell=None):
    return {"scenario": sid, "severity": sev, "title": title, "detail": detail, "fix": fix, "file": file, "line": line, "tell": tell}


def check(path=None, me: str | None = None) -> dict:
    r = root(path)
    plan = load(r)
    findings: list[dict] = []
    if not plan:
        return {"ok": False, "findings": [], "markdown": "No team plan yet. Run `wren team init \"<idea>\" --members \"A:frontend,B:backend,…\"`."}
    s = scan(r)
    contract = {(e["method"], norm_path(e["path"])): e for e in plan["endpoints"]}
    implemented = {(x["method"], x["path"]) for x in s["routes"]}
    be, fe = owner_by_role(plan, "backend"), owner_by_role(plan, "frontend")

    # S01/S02 routes the contract promises but the backend doesn't serve (or serves under another name)
    backend_has_code = bool(s["routes"])
    for key, e in contract.items():
        if key in implemented:
            continue
        near = max(((SequenceMatcher(None, key[1], p).ratio(), (m, p)) for m, p in implemented if m == key[0]), default=(0, None))
        if near[0] > 0.72:
            x = next(y for y in s["routes"] if (y["method"], y["path"]) == near[1])
            findings.append(_f("S02", "high", f"Endpoint renamed: contract `{key[0]} {key[1]}` vs code `{near[1][0]} {near[1][1]}`",
                               "Git merges this cleanly, the app breaks at runtime.",
                               f"Either rename the route back to `{key[1]}`, or run `wren team feature \"rename {key[1]} to {near[1][1]}\"` "
                               f"so {fe} updates the client.", x["file"], x["line"], [be, fe]))
        elif backend_has_code:
            findings.append(_f("S01", "medium", f"Not implemented yet: `{key[0]} {key[1]}` (`{e['id']}`)",
                               f"{', '.join(e['consumers'])} will call it.", f"{be}: add `{e['id']}()`; return the mock in "
                               f"`.wren-team/mocks/{e['id']}.json` until it's real.", tell=[be]))
    # S03 frontend calls something the contract doesn't have
    paths = {p for _, p in contract} | {p for _, p in implemented}
    for c in s["calls"]:
        if c["path"] not in paths and not any(SequenceMatcher(None, c["path"], p).ratio() > 0.95 for p in paths):
            near = max(((SequenceMatcher(None, c["path"], p).ratio(), p) for p in paths), default=(0, None))
            hint = f" Did you mean `{near[1]}`?" if near[0] > 0.6 else ""
            findings.append(_f("S03", "high", f"Client calls an endpoint that isn't in the contract: `{c['path']}`",
                               "The backend owner doesn't know this is needed." + hint,
                               f"Run `wren team feature \"need {c['path']}\"` to add it to the contract and notify {be}.",
                               c["file"], c["line"], [owner_of(plan, c["file"]) or fe, be]))
    # S04 casing drift: contract field used with the other casing
    fields = {f["name"] for f in plan["entity"]["fields"]} | {k for e in plan["endpoints"] for k in (e.get("request") or {})}
    want_snake = plan["conventions"].get("json_casing", "snake_case") == "snake_case"
    wrong = {camel(f): f for f in fields if "_" in f} if want_snake else {snake(f): f for f in fields if snake(f) != f}
    seen = set()
    for k in s["keys"]:
        if k["key"] in wrong and (k["key"], k["file"]) not in seen:
            seen.add((k["key"], k["file"]))
            right = wrong[k["key"]]
            findings.append(_f("S04", "high", f"`{k['key']}` but the contract says `{right}`",
                               "Classic userId vs user_id break: the value silently comes back undefined.",
                               f"Use `{right}` (JSON is {plan['conventions']['json_casing']} on the wire).",
                               k["file"], k["line"], [owner_of(plan, k["file"])]))
    # S05 env var read in code but missing from .env.example
    env_ex = r / ".env.example"
    declared = set(re.findall(r"^\s*([A-Z][A-Z0-9_]+)\s*=", env_ex.read_text(encoding="utf-8"), re.M)) if env_ex.exists() else set()
    for name in sorted({e["name"] for e in s["envs"]} - declared - IGNORE_ENV):
        x = next(e for e in s["envs"] if e["name"] == name)
        findings.append(_f("S05", "medium", f"Env var `{name}` is read but not in `.env.example`",
                           "Teammates' builds will crash or silently use a default.",
                           f"Add `{name}=` with a safe example to `.env.example` and announce it.", x["file"], x["line"],
                           [owner_of(plan, x["file"]), "team"]))
    # S06 real .env committed
    tracked = git("ls-files", cwd=r).splitlines()
    for t in tracked:
        if re.search(r"(^|/)\.env(\.local|\.production)?$", t):
            findings.append(_f("S06", "critical", f"Secrets file committed: `{t}`", "Anyone with repo access has your keys.",
                               "git rm --cached it, add to .gitignore, rotate the keys.", t, None, ["team"]))
    # S07 two lockfiles for one package
    for d in {Path(t).parent.as_posix() for t in tracked if Path(t).name in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb")}:
        locks = [t for t in tracked if Path(t).parent.as_posix() == d and Path(t).name in ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb")]
        if len(locks) > 1:
            findings.append(_f("S07", "medium", f"Mixed package managers in `{d or '.'}`: {', '.join(locks)}",
                               "Each teammate installs different versions → works on my machine.",
                               "Pick one (npm by default), delete the others, pin Node in `.nvmrc`.", locks[0], None, ["team"]))
    # S08 port collisions between services
    byport: dict[int, set] = {}
    for p in s["ports"]:
        byport.setdefault(p["port"], set()).add(p["file"].split("/")[0])
    for port, tops in byport.items():
        if len(tops) > 1 and port not in (443, 80):
            findings.append(_f("S08", "low", f"Port {port} used by several parts: {', '.join(sorted(tops))}",
                               "Two servers can't both listen on it during the demo.", f"Use the ports in TEAM.md: {plan['ports']}.",
                               tell=["team"]))
    # S09 same function name defined in two owners' modules
    byname: dict[str, list] = {}
    for d in s["defs"]:
        byname.setdefault(d["name"], []).append(d)
    for name, ds in byname.items():
        owners = {owner_of(plan, d["file"]) for d in ds} - {None}
        if len(owners) > 1 and name not in ("main", "handler", "index", "setup", "default"):
            findings.append(_f("S09", "low", f"`{name}` is defined in {len(ds)} modules ({', '.join(sorted(owners))})",
                               "Two implementations drift apart; imports pick the wrong one.",
                               "Keep one in the owning module and import it, or rename by module prefix.", ds[0]["file"], ds[0]["line"],
                               sorted(owners)))
    # S10 files changed outside my module on this branch
    me = me or os.environ.get("WREN_ME") or ""
    base = git("merge-base", "HEAD", "origin/main", cwd=r) or git("merge-base", "HEAD", "main", cwd=r)
    if me and base:
        for f in git("diff", "--name-only", base, "HEAD", cwd=r).splitlines():
            o = owner_of(plan, f)
            if o and o != me and not f.startswith(TEAM_DIR):
                findings.append(_f("S10", "medium", f"You changed `{f}`, owned by {o}",
                                   "Silent edits to someone else's module are the #1 source of merge conflicts.",
                                   f"Tell {o}: `wren team announce \"changed {f}: …\" --to {o}` (or move the change into your module).",
                                   f, None, [o]))
    # S11 stale branch
    if base:
        behind = git("rev-list", "--count", "HEAD..origin/main", cwd=r) or git("rev-list", "--count", "HEAD..main", cwd=r)
        first = git("log", "--format=%ct", f"{base}..HEAD", "--reverse", cwd=r).splitlines()
        age_h = (time.time() - int(first[0])) / 3600 if first else 0
        if (behind.isdigit() and int(behind) > 15) or age_h > plan["git"]["max_branch_age_hours"]:
            findings.append(_f("S11", "medium", f"Branch is {age_h:.1f}h old and {behind or '?'} commits behind main",
                               "Long-lived branches turn into big-bang integration at 3am.",
                               "Merge main into your branch now (`git pull origin main`), fix, push.", tell=[me or "you"]))
    # S12 contract file edited without an announcement in the feed
    if base and any(f.startswith(TEAM_DIR + "/plan.json") or f.endswith("openapi.yaml") for f in
                    git("diff", "--name-only", base, "HEAD", cwd=r).splitlines()):
        feed = (r / TEAM_DIR / "feed.md")
        if not feed.exists() or "contract" not in feed.read_text(encoding="utf-8")[-4000:]:
            findings.append(_f("S12", "high", "Contract changed with no announcement",
                               "Consumers will find out at integration time.", "Use `wren team feature` so the feed tells them.",
                               TEAM_DIR + "/plan.json", None, ["team"]))
    sev = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda f: sev[f["severity"]])
    ok = not any(f["severity"] in ("critical", "high") for f in findings)
    return {"ok": ok, "findings": findings, "markdown": render_check(findings, plan, s), "scan": {k: len(v) for k, v in s.items()}}


def render_check(findings, plan, s) -> str:
    icon = {"critical": "⛔", "high": "🔴", "medium": "🟠", "low": "🟡"}
    out = [f"# Team check — {plan['idea'][:60]}",
           f"_{len(s['routes'])} routes · {len(s['calls'])} client calls · {len(s['envs'])} env reads · "
           f"{len(plan['endpoints'])} contract endpoints_", ""]
    if not findings:
        return "\n".join(out + ["✅ Contract, code and env agree. Safe to push."])
    for f in findings:
        loc = f" — `{f['file']}:{f['line']}`" if f["file"] and f["line"] else f" — `{f['file']}`" if f["file"] else ""
        tell = f" · **tell:** {', '.join(x for x in (f['tell'] or []) if x)}" if f.get("tell") else ""
        out += [f"- {icon[f['severity']]} **[{f['scenario']}] {f['title']}**{loc}", f"  {f['detail']} **Fix:** {f['fix']}{tell}"]
    return "\n".join(out)


# ---------------------------------------------------------------- 3. propagate: features, announcements, sync
def _feed_append(r: Path, entry: dict):
    d = r / TEAM_DIR
    d.mkdir(exist_ok=True)
    feed = d / "feed.md"
    if not feed.exists():
        feed.write_text("# Team feed\n", encoding="utf-8")
    to = ", ".join(entry["to"])
    block = (f"\n## {entry['t']} · {entry['from']} → {to} · {entry['kind']}\n{entry['msg']}\n"
             + "".join(f"- [ ] **{who}:** {what}\n" for who, what in entry.get("actions", [])))
    with feed.open("a", encoding="utf-8") as f:
        f.write(block)
    for who in set(entry["to"]):
        ib = d / "inbox" / f"{snake(who)}.md"
        ib.parent.mkdir(exist_ok=True)
        with ib.open("a", encoding="utf-8") as f:
            f.write(block)


def announce(msg: str, to: list[str] | None = None, sender: str | None = None, path=None, kind="note") -> dict:
    r = root(path)
    plan = load(r) or {"members": [], "modules": []}
    names = [m["name"] for m in plan["members"]]
    resolved = []
    for t in to or ["team"]:
        if t == "team":
            resolved += [n for n in names if n != sender] or ["team"]
        else:
            resolved.append(owner_by_role(plan, t) if t in ROLES else t)
    entry = {"t": time.strftime("%Y-%m-%d %H:%M"), "from": sender or os.environ.get("WREN_ME") or "someone",
             "to": sorted(set(resolved)), "kind": kind, "msg": msg}
    _feed_append(r, entry)
    return entry


FEATURE_VERBS = re.compile(r"\b(add|need|show|let|allow|support|enable|rename|change)\b", re.I)


def feature(desc: str, sender: str | None = None, path=None) -> dict:
    """A teammate wants something new. Work out the additive contract change and who must act."""
    r = root(path)
    plan = load(r)
    if not plan:
        raise ValueError("no team plan — run `wren team init` first")
    E = plan["entity"]["name"]
    ent = snake(E)
    plural = ent + "s"
    words = [w for w in re.findall(r"[a-z]+", desc.lower()) if w not in STOP and not FEATURE_VERBS.match(w)]
    actions, change = [], []
    rename = re.search(r"rename\s+(\S+)\s+to\s+(\S+)", desc)
    newpath = re.search(r"(/api/[^\s]+)", desc)
    if rename:
        old, new = rename.groups()
        for e in plan["endpoints"]:
            if norm_path(e["path"]) == norm_path(old):
                e["path"] = new
                change.append(f"renamed `{old}` → `{new}` (breaking: keep the old path as an alias for 2h)")
    elif newpath:
        p = newpath.group(1).rstrip(".,")
        eid = snake(p.replace("/api/", "").replace("{id}", "").replace("/", "_")) or "new_endpoint"
        meth = "POST" if re.search(r"\b(create|submit|send|upload|post|add)\b", desc, re.I) else "GET"
        plan["endpoints"].append({"id": eid, "method": meth, "path": p, "owner": "backend", "consumers": ["frontend"],
                                  "response": {"ok": "boolean"}})
        change.append(f"new endpoint `{meth} {p}` → `{eid}()`")
    else:
        noun = next((w for w in words if w not in (ent, plural, "page", "screen", "button")), "extra")
        noun = noun.rstrip("s")
        field_like = re.search(r"\b(field|flag|status|tag|category|priority|rating|count|photo|image|deadline|date)\b", desc, re.I)
        if field_like and len(words) <= 4:
            fname = snake(noun if noun != "extra" else field_like.group(1))
            plan["entity"]["fields"].append({"name": fname, "type": "string", "note": f"added: {desc[:60]}"})
            change.append(f"new optional field `{E}.{fname}` (additive: old clients keep working)")
        else:
            sub = snake(noun) + "s"
            for meth, suffix, eid in (("GET", "", f"list_{ent}_{sub}"), ("POST", "", f"create_{ent}_{noun}")):
                plan["endpoints"].append({"id": eid, "method": meth, "path": f"/api/{plural}/{{id}}/{sub}", "owner": "backend",
                                          "consumers": ["frontend"], "response": {"items": "object[]"} if meth == "GET" else {"id": "string"}})
            change.append(f"new sub-resource `/api/{plural}/{{id}}/{sub}` (list + create) — additive")
    be, fe = owner_by_role(plan, "backend"), owner_by_role(plan, "frontend")
    ml = owner_by_role(plan, "ml") if any(m["role"] == "ml" for m in plan["members"]) else None
    actions.append((be, "implement the new contract piece (stub with a mock first, real later): " + "; ".join(change)))
    actions.append((fe, "regenerate types from `.wren-team/contract.ts`, add the client function(s), build the UI"))
    if ml and re.search(r"\b(predict|score|classif|detect|recommend|ai|model)\w*", desc, re.I):
        actions.append((ml, "extend `predict()` output if needed — keep the signature, add fields only"))
    pitch = next((m["name"] for m in plan["members"] if m["role"] == "pitch"), None)
    if pitch:
        actions.append((pitch, f"decide if this belongs in the demo script: {desc[:80]}"))
    plan["version"] = plan.get("version", 1) + 1
    keep = ("done", "status", "claimed_by", "agent", "done_by")  # board state survives the contract bump
    prev = {t["id"]: {k: t[k] for k in keep if k in t} for ts in plan.get("tasks", {}).values() for t in ts}
    old_feat = {o: [t for t in ts if t["id"].startswith("feat-")] for o, ts in plan.get("tasks", {}).items()}
    plan["tasks"] = make_tasks(plan, STACKS.get(plan["stack"], STACKS["react-fastapi"]))
    for o, ts in plan["tasks"].items():
        ts.extend(old_feat.get(o, []))
        for t in ts:
            t.update(prev.get(t["id"], {}))
    for who, what in actions:  # the feature becomes a concrete task for each person who must act
        if who in plan["tasks"]:
            n = sum(1 for t in plan["tasks"][who] if t["id"].startswith("feat-")) + 1
            plan["tasks"][who].append({"id": f"feat-{plan['version']}-{n}", "due": "next merge", "do": what, "done": False})
    write_files(plan, r)
    entry = {"t": time.strftime("%Y-%m-%d %H:%M"), "from": sender or os.environ.get("WREN_ME") or "someone",
             "to": sorted({a for a, _ in actions}), "kind": f"contract v{plan['version']}",
             "msg": f"**Feature:** {desc}\n**Contract change:** " + "; ".join(change), "actions": actions}
    _feed_append(r, entry)
    return {"change": change, "actions": actions, "version": plan["version"]}


def sync(me: str, path=None, pull: bool = True) -> dict:
    r = root(path)
    if pull:
        git("pull", "--rebase", "--autostash", cwd=r)
    ib = r / TEAM_DIR / "inbox" / f"{snake(me)}.md"
    seen_f = r / ".wren" / f"team-seen-{snake(me)}"
    text = ib.read_text(encoding="utf-8") if ib.exists() else ""
    seen = int(seen_f.read_text()) if seen_f.exists() else 0
    new = text[seen:]
    seen_f.parent.mkdir(parents=True, exist_ok=True)
    seen_f.write_text(str(len(text)))
    plan = load(r)
    mine = [t for t in (plan or {}).get("tasks", {}).get(me, []) if not t["done"]]
    return {"new": new.strip(), "open_tasks": mine}


def context(me: str | None = None, path=None) -> str:
    """What a teammate's AI agent should know before touching code (served over MCP)."""
    r = root(path)
    plan = load(r)
    if not plan:
        return "No team plan in this repo."
    me = me or os.environ.get("WREN_ME") or ""
    mod = next((m for m in plan["modules"] if m["owner"] == me), None)
    parts = [f"Team project: {plan['idea']} (contract v{plan.get('version', 1)}, stack {plan['stack']})",
             "Conventions: " + "; ".join(f"{k}={v}" for k, v in plan["conventions"].items()),
             "Endpoints: " + "; ".join(f"{e['method']} {e['path']} -> {e['id']}() [owner {e['owner']}]" for e in plan["endpoints"]),
             "Entity " + plan["entity"]["name"] + ": " + ", ".join(f"{f['name']}:{f['type']}" for f in plan["entity"]["fields"])]
    if mod:
        parts.append(f"You are {me} ({mod['name']}). You may edit only: {', '.join(mod['paths'])}. "
                     "For anything else call team_feature / `wren team feature`.")
        tasks = [t for t in plan["tasks"].get(me, []) if not t["done"]]
        if tasks:
            parts.append("Your next tasks: " + " | ".join(f"{t['id']} [{status_of(t)}] {t['due']}: {t['do']}" for t in tasks[:3]))
    waiting = [f"{t['id']} ({t.get('agent') + ' for ' if t.get('agent') else ''}{t.get('claimed_by') or o})"
               for o, t in _all_tasks(plan) if status_of(t) == "review"]
    if waiting:
        parts.append("Waiting for review: " + ", ".join(waiting))
    ev = activity(r, limit=8)
    if ev:
        parts.append("Recent activity:\n" + render_activity(ev))
    feed = r / TEAM_DIR / "feed.md"
    if feed.exists():
        parts.append("Recent team feed:\n" + feed.read_text(encoding="utf-8")[-1500:])
    return "\n".join(parts)


def done(me: str, task_id: str, path=None) -> bool:
    try:
        move(me, task_id, "done", path=path)
        return True
    except KeyError:
        return False


# ---------------------------------------------------------------- groups: members and leader-made tasks
def blank_plan(name: str, members: list[dict]) -> dict:
    return {"idea": name, "version": 1, "stack": None, "hours": None, "modules": [], "endpoints": [], "env": [],
            "members": [{"name": m["name"], "role": m.get("role", ""), "handle": snake(m["name"])} for m in members],
            "tasks": {m["name"]: [] for m in members}, "conventions": {}}


def add_member(path, name: str, area: str = "") -> None:
    r = root(path)
    plan = load(r)
    if any(m["name"].lower() == name.lower() for m in plan["members"]):
        return
    plan["members"].append({"name": name, "role": area or "", "handle": snake(name)})
    plan.setdefault("tasks", {}).setdefault(name, [])
    write_files(plan, r)


def release_tasks(path, name: str) -> None:
    """Someone left: anything they held goes back to To do so it isn't stuck with a person who's gone."""
    r = root(path)
    plan = load(r)
    changed = False
    for _o, t in _all_tasks(plan):
        if t.get("claimed_by", "").lower() == name.lower() and status_of(t) in ("doing", "review"):
            t.update(status="todo", done=False)
            t.pop("claimed_by", None)
            t.pop("agent", None)
            changed = True
    plan["members"] = [m for m in plan["members"] if m["name"].lower() != name.lower()]
    write_files(plan, r)


def add_task(path, by: str, text: str, owner: str | None = None, due: str = "") -> dict:
    r = root(path)
    plan = load(r)
    text = str(text).strip()
    if not text:
        raise ValueError("Say what the task is.")
    owner = owner or by
    if owner not in plan.setdefault("tasks", {}):
        plan["tasks"][owner] = []
    n = 1 + max([int(t["id"][2:]) for _o, t in _all_tasks(plan) if re.fullmatch(r"t-\d+", t["id"])] or [0])
    t = {"id": f"t-{n}", "due": str(due)[:30] or "no date", "do": text[:600], "done": False, "status": "todo", "created_by": by}
    plan["tasks"][owner].append(t)
    write_files(plan, r)
    log_activity(r, by, "created", text[:120] + (f" (for {owner})" if owner != by else ""), t["id"])
    return {"task": t, "owner": owner}


def assign_task(path, by: str, task_id: str, owner: str) -> dict:
    r = root(path)
    plan = load(r)
    old, t = _find(plan, task_id)
    plan["tasks"][old] = [x for x in plan["tasks"][old] if x["id"] != task_id]
    plan["tasks"].setdefault(owner, []).append(t)
    write_files(plan, r)
    log_activity(r, by, "assigned", f"to {owner}", task_id)
    if owner != by:
        _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": by, "to": [owner], "kind": "assigned",
                         "msg": f"Gave you **{task_id}**: {t['do'][:120]}"})
    return {"task": t, "owner": owner}


def delete_task(path, by: str, task_id: str) -> None:
    r = root(path)
    plan = load(r)
    owner, t = _find(plan, task_id)
    plan["tasks"][owner] = [x for x in plan["tasks"][owner] if x["id"] != task_id]
    write_files(plan, r)
    log_activity(r, by, "deleted", t["do"][:120], task_id)


# ---------------------------------------------------------------- 4. shared board: people + AI agents on one page
STATUSES = ("todo", "doing", "review", "done")
STATUS_LABEL = {"todo": "To do", "doing": "In progress", "review": "In review", "done": "Done"}
STATUS_MARK = {"todo": " ", "doing": "~", "review": "?", "done": "x"}
ACTIVITY = "activity.jsonl"


def status_of(t: dict) -> str:
    s = t.get("status")
    if s in STATUSES:
        return s
    return "done" if t.get("done") else "todo"


def _all_tasks(plan: dict):
    for owner, ts in (plan or {}).get("tasks", {}).items():
        for t in ts:
            yield owner, t


def _find(plan: dict, task_id: str) -> tuple[str, dict]:
    for owner, t in _all_tasks(plan):
        if t["id"] == task_id:
            return owner, t
    raise KeyError(f"no task {task_id!r} — see `wren team board`")


def log_activity(r: Path, actor: str, verb: str, detail: str = "", task: str | None = None,
                 agent: str | None = None, channel: str | None = None) -> dict:
    """One line per event in .wren-team/activity.jsonl. Append-only, so git merges two people's lines cleanly."""
    ev = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "actor": actor or "someone", "verb": verb}
    if agent:
        ev["agent"] = agent
    if task:
        ev["task"] = task
    if channel:
        ev["channel"] = channel.lstrip("#")
    if detail:
        ev["detail"] = detail[:500]
    d = r / TEAM_DIR
    d.mkdir(exist_ok=True)
    with (d / ACTIVITY).open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def activity(path=None, limit: int = 30, channel: str | None = None, task: str | None = None) -> list[dict]:
    f = root(path) / TEAM_DIR / ACTIVITY
    if not f.exists():
        return []
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:  # a half-merged line should never break the timeline
            continue
        if channel and ev.get("channel") != channel.lstrip("#"):
            continue
        if task and ev.get("task") != task:
            continue
        out.append(ev)
    out.sort(key=lambda e: e.get("t", ""))  # after a merge, lines from two people interleave by time
    return out[-limit:] if limit else out


def _who(ev: dict) -> str:
    return f"{ev['agent']} (agent for {ev['actor']})" if ev.get("agent") else ev["actor"]


VERB_TEXT = {"claimed": "claimed {t}", "doing": "started {t}", "review": "moved {t} to In review", "done": "marked {t} done",
             "todo": "moved {t} back to To do", "comment": "commented on {t}", "post": "posted",
             "created": "created {t}", "assigned": "assigned {t}", "deleted": "deleted {t}", "group": ""}


def render_activity(events: list[dict]) -> str:
    rows = []
    for ev in events:
        hhmm = ev.get("t", "")[11:16]
        if ev["verb"] == "group":
            rows.append(f"{hhmm}  {ev['actor']} {ev.get('detail', '')}")
            continue
        what = VERB_TEXT.get(ev["verb"], ev["verb"] + " {t}").format(t=ev.get("task") or "").replace("  ", " ").strip()
        if ev["verb"] == "post" and ev.get("task"):
            what += f" on {ev['task']}"
        where = f" in #{ev['channel']}" if ev.get("channel") else ""
        rows.append(f"{hhmm}  {_who(ev)} {what}{where}" + (f" — {ev['detail']}" if ev.get("detail") else ""))
    return "\n".join(rows)


def _actor(me: str | None) -> str:
    return me or os.environ.get("WREN_ME") or "someone"


def claim(me: str | None, task_id: str, agent: str | None = None, path=None) -> dict:
    r = root(path)
    plan = load(r)
    owner, t = _find(plan, task_id)
    holder = t.get("claimed_by")
    who = _actor(me)
    if status_of(t) in ("doing", "review") and holder and holder != who:
        raise ValueError(f"{task_id} is already claimed by {holder}" + (f" ({t['agent']})" if t.get("agent") else "")
                         + " — comment on it or ask them first")
    t.update(status="doing", done=False, claimed_by=who)
    if agent:
        t["agent"] = agent
    else:
        t.pop("agent", None)
    write_files(plan, r)
    ev = log_activity(r, who, "claimed", t["do"][:120], task_id, agent)
    if owner != who:  # someone (or their agent) picked up another person's task: tell the owner
        _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": _who(ev), "to": [owner], "kind": "claim",
                         "msg": f"Claimed your task **{task_id}**: {t['do'][:120]}"})
    return {"task": t, "owner": owner, "event": ev}


def move(me: str | None, task_id: str, status: str, note: str = "", agent: str | None = None, path=None) -> dict:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    if agent and status == "done":
        raise ValueError("an AI agent can move a task to review, not done — a teammate checks it and marks it done")
    r = root(path)
    plan = load(r)
    owner, t = _find(plan, task_id)
    who = _actor(me)
    t["status"] = status
    t["done"] = status == "done"
    if status == "todo":
        t.pop("claimed_by", None)
        t.pop("agent", None)
    elif not t.get("claimed_by"):
        t["claimed_by"] = who
    if status == "done":
        t["done_by"] = who
    write_files(plan, r)
    ev = log_activity(r, who, status, note, task_id, agent)
    if status == "review":  # ask the owner (or the team, if the owner did it) to look
        reviewers = [owner] if owner != who else [m["name"] for m in plan["members"] if m["name"] != who][:1]
        if reviewers:
            _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": _who(ev), "to": reviewers, "kind": "review",
                             "msg": f"**{task_id}** is ready for review: {t['do'][:120]}" + (f"\n> {note}" if note else "")})
    return {"task": t, "owner": owner, "event": ev}


def comment(me: str | None, task_id: str, text: str, agent: str | None = None, path=None) -> dict:
    r = root(path)
    plan = load(r)
    owner, t = _find(plan, task_id)
    who = _actor(me)
    ev = log_activity(r, who, "comment", text, task_id, agent)
    notify = {owner, t.get("claimed_by") or owner} - {who}
    if notify:
        _feed_append(r, {"t": time.strftime("%Y-%m-%d %H:%M"), "from": _who(ev), "to": sorted(notify), "kind": f"comment on {task_id}",
                         "msg": text})
    return ev


def post(me: str | None, text: str, channel: str = "general", agent: str | None = None, task: str | None = None, path=None) -> dict:
    """A progress update in a channel (#general, #frontend, #fieldwork …) — what ProBu's agents do after each step."""
    return log_activity(root(path), _actor(me), "post", text, task, agent, channel or "general")


def board(path=None) -> dict:
    plan = load(root(path))
    cols = {s: [] for s in STATUSES}
    for owner, t in _all_tasks(plan):
        cols[status_of(t)].append({"id": t["id"], "owner": owner, "do": t["do"], "due": t["due"],
                                   "claimed_by": t.get("claimed_by"), "agent": t.get("agent")})
    return cols


def render_board(cols: dict) -> str:
    out = []
    for s in STATUSES:
        out.append(f"## {STATUS_LABEL[s]} ({len(cols[s])})")
        for t in cols[s][:12 if s != "done" else 5]:
            by = ""
            if t["claimed_by"] and s in ("doing", "review"):
                by = f" · {t['agent'] + ' for ' if t['agent'] else ''}{t['claimed_by']}"
            out.append(f"- {t['id']} [{t['owner']}{by}] {t['do'][:90]}")
        if len(cols[s]) > (12 if s != "done" else 5):
            out.append(f"- … {len(cols[s]) - (12 if s != 'done' else 5)} more")
    return "\n".join(out)


def install_hook(path=None) -> Path | None:
    r = root(path)
    hooks = r / ".git" / "hooks"
    if not hooks.exists():
        return None
    h = hooks / "pre-push"
    h.write_text("#!/bin/sh\n# installed by wren team hook — blocks pushes that would break the team build\n"
                 "wren team check --strict || { echo 'wren: fix the 🔴 items above (or push with --no-verify)'; exit 1; }\n",
                 encoding="utf-8")
    h.chmod(0o755)
    return h
