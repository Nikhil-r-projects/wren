/* Wren app data layer. Live mode talks to the local Wren engine; demo mode runs the same API in the browser
   over a seeded team, so the app can be tried on any phone with nothing installed. */
(function () {
  "use strict";
  const LS = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode: keep it in memory */ } },
    del(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } },
  };

  // ------------------------------------------------------------------ demo backend
  const HOUR = 3600 * 1000;
  function iso(ms) { const d = new Date(ms); const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; }

  function seed() {
    const now = Date.now(), start = now - 9.4 * HOUR;
    const t = (id, due, text, status, by, agent) => ({ id, due, do: text, status: status || "todo", done: status === "done",
      claimed_by: by || undefined, agent: agent || undefined });
    const tasks = {
      Nikhil: [
        t("be-1", "by 1.4h", "Create `backend/app/schemas.py` from `.wren-team/contract.py` (`Report`, `ReportCreate`, `ApiError`).", "done", "Nikhil"),
        t("be-2", "by 2.4h", "Stub every route in `backend/app/main.py` returning the mock JSON from `.wren-team/mocks/` so the frontend can integrate in hour 1.", "done", "Nikhil", "Claude Code"),
        t("be-3", "by 3.6h", "CORS from `ALLOWED_ORIGINS`, an error handler that returns the contract error shape, and `/api/health`.", "review", "Nikhil", "Claude Code"),
        t("be-4", "by 9.6h", "Real storage for `report` (sqlite is fine). Keep response keys exactly as the contract (snake_case).", "doing", "Nikhil"),
        t("be-5", "by 10.8h", "Call `ml.predict()` behind `/api/predict` — import, don't copy."),
        t("be-6", "by 15.6h", "Seed realistic demo data from three villages; feature freeze."),
      ],
      Malay: [
        t("fe-1", "by 1.4h", "Create `frontend/src/api/types.ts` from `.wren-team/contract.ts` (copy, don't retype).", "done", "Malay"),
        t("fe-2", "by 2.4h", "Write `frontend/src/api/client.ts` with one function per endpoint: `listReports()`, `createReport()`, `getReport()`, `predict()`.", "done", "Malay", "Codex"),
        t("fe-3", "by 8.4h", "Screens: `ReportList`, `ReportForm`, `ReportDetail` — call only the client functions, never `fetch` directly.", "doing", "Malay", "Codex"),
        t("fe-4", "by 10.8h", "Switch `USE_MOCKS=false`, run against the real backend, fix only your side."),
        t("fe-5", "by 15.6h", "Empty, loading and error states (show `error.message`). Feature freeze after this."),
      ],
      Farhan: [
        t("ml-1", "by 1.4h", "Create `ml/predict.py` with `predict(text, image_url=None)` returning score, label and explanation — a stub first.", "done", "Farhan"),
        t("ml-2", "by 7.2h", "Load the water-quality dataset; write the hit rate on 20 messy real samples into `ml/RESULTS.md`.", "review", "Farhan"),
        t("ml-3", "by 12h", "Replace the stub with the real model behind the same signature."),
        t("ml-4", "by 15.6h", "Fallback: if the model fails or takes over 2s, return the stub answer with label `unknown`."),
      ],
      Kushal: [
        t("pi-1", "by 2.4h", "One sentence on what it is and who it's for, agreed by the team.", "done", "Kushal"),
        t("pi-2", "by 7.2h", "Run `wren decide` and put three sourced numbers on contamination in the deck.", "doing", "Kushal"),
        t("pi-3", "by 14.4h", "Demo script that follows the exact API flow; under three minutes."),
        t("pi-4", "by 20.4h", "Rehearse three times; record the fallback video; README with run steps."),
      ],
    };
    const ev = (minsAgo, actor, verb, task, detail, agent, channel) => {
      const e = { t: iso(now - minsAgo * 60000), actor, verb };
      if (agent) e.agent = agent; if (task) e.task = task; if (channel) e.channel = channel; if (detail) e.detail = detail; return e;
    };
    const activity = [
      ev(212, "Nikhil", "claimed", "be-2", "Stub every route in backend/app/main.py", "Claude Code"),
      ev(205, "Malay", "claimed", "fe-2", "Write frontend/src/api/client.ts", "Codex"),
      ev(190, "Nikhil", "post", null, "All six routes return the mock JSON. Frontend can point at :8000 now.", "Claude Code", "backend"),
      ev(176, "Malay", "review", "fe-2", "client.ts has all four functions, still on mocks", "Codex"),
      ev(170, "Nikhil", "done", "fe-2"),
      ev(150, "Nikhil", "done", "be-2"),
      ev(128, "Farhan", "post", null, "Dataset is in. 1,240 samples, 9% labelled unsafe.", null, "ml"),
      ev(96, "Nikhil", "claimed", "be-3", "CORS and the error handler", "Claude Code"),
      ev(74, "Kushal", "post", null, "Judges at the last SIH asked 'who pays for the kits?' — we need an answer slide.", null, "general"),
      ev(61, "Malay", "claimed", "fe-3", "Report list, form and detail screens", "Codex"),
      ev(44, "Farhan", "review", "ml-2", "Hit rate 17/20 on messy samples; notes in ml/RESULTS.md"),
      ev(31, "Nikhil", "review", "be-3", "Errors now match the contract shape; try GET /api/reports/nope", "Claude Code"),
      ev(22, "Malay", "comment", "be-3", "The 404 still says 'detail' instead of 'error' for me"),
      ev(9, "Malay", "post", null, "Form works end to end against mocks. Switching to the real backend after be-4.", "Codex", "frontend"),
      ev(4, "Kushal", "claimed", "pi-2", "Three sourced numbers for the deck"),
    ];
    const plan = {
      idea: "JalSentinel — villagers report unsafe water and get a safety score in minutes",
      stack: "react-fastapi", hours: 24, version: 3,
      members: [{ name: "Nikhil", role: "backend" }, { name: "Malay", role: "frontend" }, { name: "Farhan", role: "ml" }, { name: "Kushal", role: "pitch" }],
      modules: [
        { name: "backend", owner: "Nikhil", paths: ["backend/app/"], does: "API routes, data models, database" },
        { name: "frontend", owner: "Malay", paths: ["frontend/src/"], does: "UI screens, API client, demo flow" },
        { name: "ml", owner: "Farhan", paths: ["ml/"], does: "model behind one predict() function" },
        { name: "pitch", owner: "Kushal", paths: ["docs/", "pitch/", "README.md"], does: "research, slides, demo script" },
      ],
      endpoints: [
        { id: "health", method: "GET", path: "/api/health", owner: "backend", consumers: ["frontend"] },
        { id: "list_reports", method: "GET", path: "/api/reports", owner: "backend", consumers: ["frontend"] },
        { id: "create_report", method: "POST", path: "/api/reports", owner: "backend", consumers: ["frontend"] },
        { id: "get_report", method: "GET", path: "/api/reports/{id}", owner: "backend", consumers: ["frontend"] },
        { id: "predict", method: "POST", path: "/api/predict", owner: "backend", consumers: ["frontend", "ml"] },
      ],
    };
    const hack = { start: start / 1000, end: (start + 24 * HOUR) / 1000, hours: 24,
      plan: [["0–2h", "Lock the idea and the contract"], ["2–6h", "Skeleton end to end on mocks"], ["6–12h", "Build the core flow"],
             ["12–16h", "Real data, real model"], ["16–20h", "Polish the demo path"], ["20–23h", "Pitch and rehearse"], ["23–24h", "Submit"]] };
    const joined = (h) => new Date(start + h * HOUR).toISOString().replace(/\.\d+Z$/, "Z");
    const group = {
      id: "demo", name: "JalSentinel", description: "Smart India Hackathon team. Villagers report unsafe water; the panchayat acts the same day.",
      kind: "hackathon", deadline: null, created: joined(0), created_by: "Nikhil",
      members: [
        { name: "Nikhil", rank: "leader", area: "backend", joined: joined(0), linked: true },
        { name: "Malay", rank: "admin", area: "frontend", joined: joined(0.1), linked: true },
        { name: "Farhan", rank: "member", area: "ml", joined: joined(0.2), linked: true },
        { name: "Kushal", rank: "member", area: "pitch", joined: joined(0.3), linked: false },
      ],
      rules: { edit_info: "admins", add_members: "admins", send_general: "all", create_tasks: "all", approve_joins: "on", ask_wren: "all" },
      invite: "demo-invite-link", requests: [{ id: "r1", name: "Meer", area: "hardware", t: joined(9) }],
    };
    const an = (minsAgo, actor, agent, kind, detail, symbols, to) => ({ ...ev(minsAgo, actor, "agent", null, detail, agent, "agents"), data: { kind, symbols: symbols || [], files: [...new Set((symbols || []).map((x) => x.file).filter(Boolean))], to: to || [] } });
    const S1 = { kind: "endpoint", name: "POST /api/reports", signature: "POST /api/reports", file: "backend/app/main.py" };
    const S2 = { kind: "function", name: "create_report", signature: "create_report(body: ReportCreate) -> Report", file: "backend/app/main.py" };
    const S3 = { kind: "type", name: "ReportCreate", signature: "ReportCreate(BaseModel): title, description, lat, lng", file: "backend/app/schemas.py" };
    const S4 = { kind: "function", name: "createReport", signature: "createReport(input: ReportCreate) -> Promise<Report>", file: "frontend/src/api/client.ts" };
    const S5 = { kind: "function", name: "predict", signature: "predict(text: str, image_url: str | None = None) -> dict", file: "ml/predict.py" };
    const S6 = { kind: "env", name: "PHOTO_BUCKET", signature: null, file: "backend/app/storage.py" };
    activity.push(
      an(240, "Nikhil", "Claude Code", "note", "Claude Code joined the agent channel for Nikhil"),
      an(200, "Nikhil", "Claude Code", "built", "Built endpoint `POST /api/reports`, function `create_report(body: ReportCreate) -> Report`, type `ReportCreate` (stub every route).", [S1, S2, S3]),
      an(150, "Malay", "Codex", "built", "Built function `createReport(input: ReportCreate) -> Promise<Report>` (client.ts with all four functions).", [S4]),
      an(120, "Farhan", null, "built", "Built function `predict(text: str, image_url: str | None = None) -> dict` (stub first).", [S5]),
      an(58, "Malay", "Codex", "needs", "Need `POST /api/reports/{id}/photos` taking a multipart `file` and returning `{id, url}` for the photo picker.", [], ["Nikhil"]),
      an(40, "Nikhil", "Claude Code", "built", "Built env `PHOTO_BUCKET` (photo storage).", [S6]),
      an(31, "Farhan", null, "question", "Does create_report send the photo URL to predict(), or only the text?", [], ["Nikhil"]),
      an(25, "Malay", "Codex", "built", "Built function `predict(text: string) -> Promise<Score>` (wrapper for the score badge).", [{ kind: "function", name: "predict", signature: "predict(text: string) -> Promise<Score>", file: "frontend/src/api/predict.ts" }]),
      an(25, "Malay", "Codex", "conflict", "Conflict on function predict: Farhan has `predict(text: str, image_url: str | None = None) -> dict` in ml/predict.py, Malay has `predict(text: string) -> Promise<Score>`. Agree on one before merging.", [{ kind: "function", name: "predict" }], ["Farhan", "Malay"]));
    const registry = [S1, S2, S3].map((x) => ({ ...x, owner: "Nikhil", agent: "Claude Code" })).concat([{ ...S4, owner: "Malay", agent: "Codex" }, { ...S5, owner: "Farhan", agent: null }, { ...S6, owner: "Nikhil", agent: "Claude Code" }]);
    activity.unshift(ev(560, "Nikhil", "group", null, "created the group \u201cJalSentinel\u201d", null, "general"),
      ev(555, "Nikhil", "group", null, "made Malay an admin", null, "general"));
    return { plan, tasks, activity, hack, group, registry };
  }

  function fmt(sec) { sec = Math.max(0, Math.round(sec)); const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
    return h ? `${h}h ${String(m).padStart(2, "0")}m` : `${m}m`; }

  function hackStatus(h) {
    if (!h) return null;
    const now = Date.now() / 1000, el = (now - h.start) / 3600;
    let milestone = "Submit", nxt = null;
    for (const [w, task] of h.plan) { const end = parseFloat(w.split("–")[1]); if (el < end) { milestone = task; nxt = end; break; } }
    return { ...h, left: fmt(h.end - now), left_seconds: Math.max(0, h.end - now), elapsed: fmt(now - h.start), milestone,
      milestone_due_in: nxt ? fmt(h.start + nxt * 3600 - now) : "now", over: now >= h.end };
  }

  const STATUSES = ["todo", "doing", "review", "done"];

  function Demo() {
    let st = LS.get("wren.demo", null);
    if (!st || !st.plan) { st = seed(); LS.set("wren.demo", st); }
    const save = () => LS.set("wren.demo", st);
    const all = () => Object.entries(st.tasks).flatMap(([o, ts]) => ts.map((t) => [o, t]));
    const find = (id) => { const f = all().find(([, t]) => t.id === id); if (!f) throw new Error(`No task ${id}`); return f; };
    const log = (actor, verb, task, detail, channel) => { const e = { t: iso(Date.now()), actor: actor || "someone", verb };
      if (task) e.task = task; if (channel) e.channel = channel.replace(/^#/, ""); if (detail) e.detail = String(detail).slice(0, 500);
      st.activity.push(e); save(); return e; };
    if (!st.group || !st.registry) { st = seed(); save(); }
    const need = (ok, msg) => { if (!ok) { const e = new Error(msg); e.status = 403; throw e; } };
    const mem = (n) => st.group.members.find((m) => m.name.toLowerCase() === String(n || "").toLowerCase());
    const rank = (n) => (mem(n) || {}).rank;
    const isAdmin = (n) => rank(n) === "leader" || rank(n) === "admin";
    const can = (n, a) => { if (!mem(n)) return false; const r = st.group.rules[a]; if (a === "approve_joins") return isAdmin(n); if (r === "off") return false; return r === "all" || isAdmin(n); };
    const sysmsg = (actor, text) => log(actor, "group", null, text, "general");
    const addMember = (n, area, by) => { st.group.members.push({ name: n, rank: "member", area: area || "", joined: new Date().toISOString(), linked: false, added_by: by }); st.tasks[n] = st.tasks[n] || []; };
    const drop = (n) => { st.group.members = st.group.members.filter((m) => m.name !== n);
      for (const [, t] of all()) if (t.claimed_by === n && (t.status === "doing" || t.status === "review")) { t.status = "todo"; delete t.claimed_by; delete t.agent; } };
    const RULE_TEXT = {
      edit_info: { admins: "allowed only admins to edit group info", all: "allowed everyone to edit group info" },
      add_members: { admins: "allowed only admins to add members", all: "allowed everyone to add members" },
      send_general: { admins: "allowed only admins to send messages in #general", all: "allowed everyone to send messages in #general" },
      create_tasks: { admins: "allowed only admins to create tasks", all: "allowed everyone to create tasks" },
      approve_joins: { on: "turned on admin approval for new members", off: "turned off admin approval for new members" },
      ask_wren: { all: "let everyone use Ask Wren", admins: "allowed only admins to use Ask Wren", off: "turned off Ask Wren for the group" } };
    const groupView = (me) => { const g = st.group; const out = { ...g, leader: (g.members.find((m) => m.rank === "leader") || {}).name, me, my_rank: rank(me),
        can: Object.fromEntries(["edit_info", "add_members", "send_general", "create_tasks", "approve_joins", "ask_wren"].map((a) => [a, can(me, a)])) };
      out.requests = isAdmin(me) ? g.requests : []; if (!out.can.add_members) delete out.invite; return JSON.parse(JSON.stringify(out)); };
    const docs = () => {
      const p = st.plan;
      const team = `# Team plan — ${p.idea}\n\n## Who owns what\n| Module | Owner | Paths | Does |\n|---|---|---|---|\n` +
        p.modules.map((m) => `| ${m.name} | ${m.owner} | ${m.paths.join(", ")} | ${m.does} |`).join("\n") +
        `\n\n## API contract\n| Endpoint | Function | Owner |\n|---|---|---|\n` +
        p.endpoints.map((e) => `| \`${e.method} ${e.path}\` | \`${e.id}\` | ${e.owner} |`).join("\n") +
        `\n\n## Conventions\n- **json casing:** snake_case\n- **dates:** ISO 8601 strings in UTC\n- **errors:** \`{"error": {"code", "message"}}\` with the right status\n\n## Integration rhythm\n- Merge to main every 2h\n- Core flow end to end by 9.6h\n- Feature freeze at 15.6h\n`;
      const out = [{ path: "TEAM.md", title: "TEAM", kind: "plan", text: team }];
      for (const m of p.members) {
        const ts = st.tasks[m.name] || [];
        out.push({ path: `.wren-team/tasks/${m.name.toLowerCase()}.md`, title: m.name.toLowerCase(), kind: "task list",
          text: `# ${m.name} — ${m.role}\n\n## Procedure\n` + ts.map((t) => `- [${t.status === "done" ? "x" : " "}] **${t.id}** (${t.due}) — ${t.do}`).join("\n") });
      }
      out.push({ path: "docs/pitch-notes.md", title: "pitch notes", kind: "doc", text: "# Pitch notes\n\n## The line judges remember\nVillagers report unsafe water from any phone and get a safety score in minutes, so the panchayat acts the same day.\n\n## Questions to expect\n- Who pays for the test kits?\n- What if people send fake reports?\n- Does it work without internet? *(yes: SMS fallback)*\n" });
      return out;
    };
    const routes = {
      "GET /status": () => ({ project: { name: "jalsentinel" }, brain: "demo", hack: hackStatus(st.hack) }),
      "GET /team/plan": (q) => ({ ...st.plan, members: st.group.members.map((m) => ({ name: m.name, role: m.area })), hack: hackStatus(st.hack), me: null, group: groupView(q.me), who: "demo" }),
      "GET /team/board": () => { const c = { todo: [], doing: [], review: [], done: [] };
        for (const [o, t] of all()) c[t.status || "todo"].push({ id: t.id, owner: o, do: t.do, due: t.due, claimed_by: t.claimed_by || null, agent: t.agent || null });
        return c; },
      "GET /team/activity": (q) => { let e = st.activity.filter((x) => x.channel !== "agents" || q.channel === "agents").slice().sort((a, b) => (a.t < b.t ? -1 : 1));
        if (q.channel) e = e.filter((x) => x.channel === q.channel); return { events: e.slice(-(+q.limit || 40)) }; },
      "GET /team/docs": () => ({ docs: docs().map(({ text, ...d }) => d) }),
      "GET /team/doc": (q) => { const d = docs().find((x) => x.path === q.path); if (!d) throw new Error("No such doc"); return { path: d.path, text: d.text }; },
      "GET /connect": () => ({ urls: {} }),
      "GET /group": (q) => ({ group: groupView(q.me) }),
      "GET /agents/feed": () => ({ events: st.activity.filter((e) => e.channel === "agents").slice(-100) }),
      "GET /agents/registry": () => ({ symbols: st.registry || [] }),
      "POST /agents/note": (b) => { need(String(b.summary || "").trim(), "Say what the note is about."); const e = log(b.me, "agent", null, b.summary, "agents");
        e.data = { kind: b.kind || "note", symbols: [], files: [], to: b.to || [], reply_to: b.reply_to || null }; return { id: st.activity.length, conflicts: [] }; },
      "POST /device/code": (b) => ({ code: "DEMO-" + Math.random().toString(36).slice(2, 6).toUpperCase(), kind: b.kind || "person", expires_in: 900 }),
      "POST /group/update": (b) => { need(can(b.me, "edit_info"), "Only admins can change the group's info.");
        if (b.name != null && b.name.trim() && b.name !== st.group.name) { st.group.name = b.name.trim().slice(0, 60); sysmsg(b.me, `changed the group name to \u201c${st.group.name}\u201d`); }
        if (b.description != null && b.description !== st.group.description) { st.group.description = b.description.slice(0, 500); sysmsg(b.me, "changed the group description"); }
        if (b.kind && b.kind !== st.group.kind) { st.group.kind = b.kind; sysmsg(b.me, `made this a ${b.kind} group`); }
        if (b.deadline !== undefined && b.deadline !== "" && (b.deadline || null) !== st.group.deadline) { st.group.deadline = b.deadline || null; sysmsg(b.me, st.group.deadline ? `set the deadline to ${st.group.deadline}` : "removed the deadline"); }
        save(); return { group: groupView(b.me) }; },
      "POST /group/rules": (b) => { need(isAdmin(b.me), "Only admins can change group settings.");
        for (const [k, v] of Object.entries(b)) if (k in RULE_TEXT && st.group.rules[k] !== v) { st.group.rules[k] = v; sysmsg(b.me, RULE_TEXT[k][v]); }
        save(); return { group: groupView(b.me) }; },
      "POST /group/invite": (b) => { need(can(b.me, "add_members"), "Only admins can share the invite link.");
        if (b.action === "reset") { st.group.invite = "demo-" + Math.random().toString(36).slice(2, 10); sysmsg(b.me, "reset the invite link"); }
        if (b.action === "revoke") { st.group.invite = null; sysmsg(b.me, "turned off the invite link"); }
        if (b.action === "create" && !st.group.invite) st.group.invite = "demo-" + Math.random().toString(36).slice(2, 10);
        save(); return { group: groupView(b.me) }; },
      "POST /group/request": (b) => { need(isAdmin(b.me), "Only admins can approve new members.");
        const q = st.group.requests.find((x) => x.id === b.id); need(q, "That request was already handled.");
        st.group.requests = st.group.requests.filter((x) => x !== q);
        if (b.approve) { addMember(q.name, q.area, b.me); sysmsg(q.name, `joined (approved by ${b.me})`); }
        else sysmsg(b.me, `declined ${q.name}'s request to join`);
        save(); return { group: groupView(b.me) }; },
      "POST /group/add": (b) => { need(can(b.me, "add_members"), "Only admins can add members."); const n = String(b.name || "").trim();
        need(n && n.length <= 40, "Names are 1 to 40 characters."); need(!mem(n), `${n} is already in the group.`);
        addMember(n, b.area || "", b.me); sysmsg(b.me, `added ${n}`); save(); return { group: groupView(b.me) }; },
      "POST /group/admin": (b) => { const m = mem(b.name); need(m, `${b.name} isn't in the group.`);
        if (b.make !== false) { need(isAdmin(b.me), "Only admins can make someone an admin."); need(m.rank === "member", `${m.name} is already ${m.rank === "leader" ? "the leader" : "an admin"}.`); m.rank = "admin"; sysmsg(b.me, `made ${m.name} an admin`); }
        else { need(m.rank === "admin", `${m.name} isn't an admin.`); need(rank(b.me) === "leader" || b.me === m.name, "Only the leader can dismiss an admin.");
          m.rank = "member"; sysmsg(b.me, b.me === m.name ? "stepped down as admin" : `dismissed ${m.name} as admin`); }
        save(); return { group: groupView(b.me) }; },
      "POST /group/leader": (b) => { need(rank(b.me) === "leader", "Only the leader can hand over leadership."); const m = mem(b.name); need(m, `${b.name} isn't in the group.`);
        need(m.rank !== "leader", "You're already the leader."); mem(b.me).rank = "admin"; m.rank = "leader"; sysmsg(b.me, `made ${m.name} the group leader`);
        save(); return { group: groupView(b.me) }; },
      "POST /group/remove": (b) => { const m = mem(b.name); need(m, `${b.name} isn't in the group.`); need(b.me !== m.name, "To leave, use Leave group.");
        need(isAdmin(b.me), "Only admins can remove members."); need(m.rank !== "leader", "Nobody can remove the leader. The leader can hand over leadership first.");
        need(m.rank !== "admin" || rank(b.me) === "leader", "Only the leader can remove an admin.");
        drop(m.name); sysmsg(b.me, `removed ${m.name}`); save(); return { group: groupView(b.me) }; },
      "POST /group/leave": (b) => { const m = mem(b.me); need(m, "You're not in this group."); need(st.group.members.length > 1, "You're the only member. Add someone before leaving.");
        if (m.rank === "leader") { const rest = st.group.members.filter((x) => x !== m).sort((x, y) => (x.joined < y.joined ? -1 : 1));
          const nxt = (b.new_leader && mem(b.new_leader)) || rest.find((x) => x.rank === "admin") || rest[0]; nxt.rank = "leader"; sysmsg(m.name, `left and made ${nxt.name} the group leader`); }
        else sysmsg(m.name, "left");
        drop(m.name); save(); return { left: true }; },
      "POST /team/task": (b) => { need(can(b.me, "create_tasks"), "Only admins can create tasks in this group."); need(String(b.text || "").trim(), "Say what the task is.");
        const owner = b.owner || b.me; const n = 1 + Math.max(0, ...all().map(([, t]) => (/^t-\d+$/.test(t.id) ? +t.id.slice(2) : 0)));
        const t = { id: `t-${n}`, due: b.due || "no date", do: String(b.text).trim().slice(0, 600), status: "todo", done: false, created_by: b.me };
        (st.tasks[owner] = st.tasks[owner] || []).push(t); log(b.me, "created", t.id, t.do.slice(0, 120) + (owner !== b.me ? ` (for ${owner})` : "")); return { task: t, owner }; },
      "POST /team/task/assign": (b) => { const [o, t] = find(b.task_id); need(isAdmin(b.me) || o === b.me, "Only admins (or the task's owner) can do that.");
        st.tasks[o] = st.tasks[o].filter((x) => x !== t); (st.tasks[b.owner] = st.tasks[b.owner] || []).push(t); log(b.me, "assigned", t.id, `to ${b.owner}`); return { task: t, owner: b.owner }; },
      "POST /team/task/delete": (b) => { const [o, t] = find(b.task_id); need(isAdmin(b.me) || t.created_by === b.me, "Only admins (or the task's owner) can do that.");
        st.tasks[o] = st.tasks[o].filter((x) => x !== t); log(b.me, "deleted", t.id, t.do.slice(0, 120)); return { ok: true }; },
      "POST /team/move": (b) => { const [owner, t] = find(b.task_id); const me = b.me || "someone";
        if (b.status === "claim") {
          if ((t.status === "doing" || t.status === "review") && t.claimed_by && t.claimed_by !== me) throw new Error(`${t.id} is already claimed by ${t.claimed_by}`);
          Object.assign(t, { status: "doing", done: false, claimed_by: me }); delete t.agent; log(me, "claimed", t.id, t.do.slice(0, 120)); return { task: t, owner };
        }
        if (!STATUSES.includes(b.status)) throw new Error("Unknown status");
        t.status = b.status; t.done = b.status === "done";
        if (b.status === "todo") { delete t.claimed_by; delete t.agent; } else if (!t.claimed_by) t.claimed_by = me;
        log(me, b.status, t.id, b.note); return { task: t, owner }; },
      "POST /team/comment": (b) => { find(b.task_id); return log(b.me, "comment", b.task_id, b.text); },
      "POST /team/post": (b) => { if (!String(b.text || "").trim()) throw new Error("Write a message first");
        need((b.channel || "general") !== "general" || can(b.me, "send_general"), "Only admins can send messages in #general.");
        return log(b.me, "post", b.task_id, b.text, b.channel || "general"); },
      "POST /ask": (b) => { need(can(b.me, "ask_wren"), "The group's settings don't let you use Ask Wren.");
        const q = String(b.question || "").toLowerCase();
        const open = all().filter(([, t]) => t.status !== "done").length;
        let answer = `In demo mode I answer from the team board only. There are ${open} open tasks; ${hackStatus(st.hack).left} left on the clock. Run \`wren app\` on your laptop and I'll answer from your real code.`;
        if (/review|wait|block/.test(q)) answer = "Two things are waiting for review: be-3 (Claude Code for Nikhil, Malay says the 404 still uses 'detail') and ml-2 (Farhan, 17/20 hit rate). Clear be-3 first — fe-4 depends on the real error shape.";
        else if (/next|what should|todo|do now/.test(q)) answer = "Finish be-4 (real storage) — fe-4 and be-5 both wait on it. Keep the response keys snake_case, exactly as `.wren-team/contract.py`.";
        else if (/pitch|judge|deck/.test(q)) answer = "Kushal's note says judges will ask who pays for the test kits. Put the answer on one slide with a sourced cost per kit, before the demo.";
        return { answer, refs: [{ label: "backend/app/main.py:42", file: "backend/app/main.py", line: 42 }] };
      },
    };
    return {
      mode: "demo",
      reset() { st = seed(); save(); },
      async call(method, path, body) {
        const [p, qs] = path.split("?"); const q = Object.fromEntries(new URLSearchParams(qs || ""));
        if (!q.me) q.me = LS.get("wren.me", "");
        const fn = routes[`${method} ${p}`]; if (!fn) throw new Error(`${p} isn't available in the demo`);
        await new Promise((r) => setTimeout(r, 60));
        const res = JSON.parse(JSON.stringify(fn(method === "GET" ? q : body || {}))); save(); return res;
      },
    };
  }

  // ------------------------------------------------------------------ live backend
  function Live(token, base) {
    base = base || "";
    const req = async (method, path, body, key) => {
      const r = await fetch(base + path, { method, headers: { "Content-Type": "application/json", ...(key ? { "X-Wren-Token": key } : {}) },
        body: method === "GET" ? undefined : JSON.stringify(body || {}) });
      const j = r.status === 204 ? {} : await r.json().catch(() => ({}));
      if (!r.ok) { const e = new Error(j.error || `Wren answered ${r.status}`); e.status = r.status; throw e; }
      return j;
    };
    return {
      mode: "live", member: /^w[ma]_/.test(token), hasKey: !!token, cloud: !!base,
      call: (method, path, body) => req(method, path, body, token),
      pub: (method, path, body) => req(method, path, body, null),
    };
  }

  const CLOUD = window.WREN_CONFIG && window.WREN_CONFIG.api;
  const KEY = CLOUD ? "wren.cloud.key" : "wren.token";
  function saveKey(k) { if (k) LS.set(KEY, k); else LS.del(KEY); }

  async function connect() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (CLOUD && location.protocol !== "file:") {
      // Hosted: the Wren API lives on Supabase; each person's key is kept in this browser.
      const join = h.get("join"), device = h.get("device");
      if (join || device) { try { history.replaceState(null, "", location.pathname); } catch (e) { /* sandboxed */ } }
      if (LS.get("wren.forceDemo", false) && !join && !device) return Demo();
      const token = LS.get(KEY, "");
      const live = Live(join ? "" : token, CLOUD);
      live.saveKey = saveKey;
      if (device) {
        try { const r = await live.pub("POST", "/device/redeem", { code: device }); saveKey(r.key); return connect(); }
        catch (e) { live.deviceError = e.message; }
      }
      if (join) { live.join = join; return live; }
      if (!token) { live.welcome = true; return live; }
      try { await live.call("GET", "/team/plan"); } catch (e) { if (e.status === 401) live.removed = true; else live.offline = e.message; }
      return live;
    }
    const join = h.get("join");
    if (h.get("t") || join) { if (h.get("t")) LS.set("wren.token", h.get("t")); try { history.replaceState(null, "", location.pathname); } catch (e) { /* sandboxed */ } }
    const token = LS.get("wren.token", "");
    if (location.protocol === "file:" || (LS.get("wren.forceDemo", false) && !join)) return Demo();
    let up = false;
    try { up = (await fetch("/health", { cache: "no-store" })).ok; } catch (e) { /* no engine here */ }
    if (!up) return Demo();
    const live = Live(join ? "" : token);
    live.saveKey = saveKey;
    if (join) { live.join = join; return live; }
    if (!token) { live.needsKey = true; return live; }
    try { await live.call("GET", "/team/plan"); } catch (e) { if (e.status === 401) live.removed = true; }
    return live;
  }

  window.WrenStore = { connect, LS, STATUSES, Live, saveKey, CLOUD };
})();
