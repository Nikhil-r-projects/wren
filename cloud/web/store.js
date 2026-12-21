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
    registry.push({ kind: "endpoint", name: "GET /api/reports", signature: "GET /api/reports", file: "backend/app/main.py", owner: "Nikhil", agent: "Claude Code" },
      { kind: "function", name: "listReports", signature: "listReports(cursor?: string) -> Promise<Page<Report>>", file: "frontend/src/api/client.ts", owner: "Malay", agent: "Codex" },
      { kind: "component", name: "ReportForm", signature: "ReportForm(props: Props)", file: "frontend/src/screens/ReportForm.tsx", owner: "Malay", agent: "Codex" },
      { kind: "table", name: "reports", signature: "reports", file: "backend/db/001_init.sql", owner: "Nikhil", agent: "Claude Code" });
    const L = (owner, file, kind, name, to) => ({ owner, file, to_kind: kind, to_name: name, to_owner: to });
    const links = [L("Malay", "frontend/src/api/client.ts", "endpoint", "POST /api/reports", "Nikhil"), L("Malay", "frontend/src/api/client.ts", "endpoint", "GET /api/reports", "Nikhil"),
      L("Malay", "frontend/src/api/client.ts", "type", "ReportCreate", "Nikhil"), L("Nikhil", "backend/app/main.py", "function", "predict", "Farhan"),
      L("Farhan", "ml/train.py", "table", "reports", "Nikhil")];
    const F = (id, x, y, w, h, text, c) => ({ id, t: "frame", x, y, w, h, text, c });
    const R = (id, x, y, text, c, t) => ({ id, t: t || "rect", x, y, w: 180, h: t === "cyl" ? 60 : 48, text, c });
    const boards = [{ id: "arch", name: "High-level architecture", version: 3, created_by: "Nikhil", updated_by: "Malay", updated_at: iso(now - 50 * 60000), data: {
      nodes: [F("f1", 0, 0, 220, 170, "Clients", 3), F("f2", 300, 0, 220, 110, "Frontend \u00b7 Malay", 6), F("f3", 600, 0, 220, 240, "Backend \u00b7 Nikhil", 2),
        F("f4", 900, 0, 220, 110, "ML \u00b7 Farhan", 5), F("f5", 900, 160, 220, 190, "Data", 1), F("f6", 600, 290, 220, 110, "External", 0),
        R("n1", 20, 40, "Villager's phone", 3), R("n2", 20, 100, "Panchayat dashboard", 3), R("n3", 320, 40, "React app", 6),
        R("n4", 620, 40, "Reports API", 2), R("n5", 620, 100, "/api/predict", 2), R("n6", 620, 170, "Auth (phone OTP)", 4),
        R("n7", 920, 40, "predict(text, image_url)", 5), R("n8", 920, 200, "reports", 1, "cyl"), R("n9", 920, 280, "Photo bucket", 1), R("n10", 620, 330, "SMS gateway", 0),
        { id: "n11", t: "text", x: 300, y: 150, w: 220, h: 40, text: "Works offline: SMS fallback", c: 4 }],
      edges: [{ id: "e1", a: "n1", b: "n3", text: "HTTPS" }, { id: "e2", a: "n2", b: "n3", text: "" }, { id: "e3", a: "n3", b: "n4", text: "JSON" }, { id: "e4", a: "n3", b: "n5", text: "score" },
        { id: "e5", a: "n5", b: "n7", text: "import" }, { id: "e6", a: "n4", b: "n8", text: "SQL" }, { id: "e7", a: "n4", b: "n9", text: "photos" },
        { id: "e8", a: "n6", b: "n10", text: "OTP", dash: true }, { id: "e9", a: "n1", b: "n10", text: "SMS", dash: true }] } }];
    return { plan, tasks, activity, hack, group, registry, links, boards };
  }

  // Smaller demo workspaces, so switching between projects can be tried. You are Nikhil in each.
  function seedSmall(ws) {
    const now = Date.now(), day = 24 * HOUR, j = (d) => new Date(now - d * day).toISOString().replace(/\.\d+Z$/, "Z");
    const t = (id, text, status, by) => ({ id, due: "no date", do: text, status: status || "todo", done: status === "done", claimed_by: by || undefined });
    const ev = (minsAgo, actor, verb, task, detail, channel) => { const e = { t: iso(now - minsAgo * 60000), actor, verb }; if (task) e.task = task; if (detail) e.detail = detail; if (channel) e.channel = channel; return e; };
    const sym = (owner, kind, name, signature, file) => ({ owner, kind, name, signature, file, agent: owner === "Nikhil" ? "Claude Code" : null });
    const L = (owner, file, kind, name, to) => ({ owner, file, to_kind: kind, to_name: name, to_owner: to });
    if (ws === "ras") return {
      plan: { idea: "RAS club app", members: [], modules: [], endpoints: [] }, hack: null,
      group: { id: "demo-ras", name: "RAS club app", description: "Events, bookings and the lab inventory for the Robotics and Automation Society.", kind: "project",
        deadline: new Date(now + 41 * day).toISOString().slice(0, 10), created: j(30), created_by: "Aditi",
        members: [{ name: "Aditi", rank: "leader", area: "lead, backend", joined: j(30), linked: true }, { name: "Nikhil", rank: "admin", area: "frontend", joined: j(29), linked: true },
          { name: "Rohan", rank: "member", area: "inventory", joined: j(20), linked: true }],
        rules: { edit_info: "admins", add_members: "admins", send_general: "all", create_tasks: "all", approve_joins: "off", ask_wren: "all" }, invite: "demo-ras", requests: [] },
      tasks: { Aditi: [t("t-1", "Events API with sign-ups and a waitlist", "done", "Aditi"), t("t-4", "Booking rules: one slot per member per day", "review", "Aditi")],
        Nikhil: [t("t-2", "Event cards and the sign-up sheet on the home screen", "doing", "Nikhil"), t("t-5", "Dark mode for the lab screen")],
        Rohan: [t("t-3", "Inventory table and the borrow form", "doing", "Rohan"), t("t-6", "Import the current spreadsheet of parts")] },
      activity: [ev(4000, "Aditi", "group", null, "created the group \u201cRAS club app\u201d", "general"), ev(300, "Aditi", "done", "t-1"), ev(90, "Rohan", "post", null, "Borrow form posts to /api/loans now.", "general"),
        ev(50, "Aditi", "review", "t-4", "Try booking twice on the same day")],
      registry: [sym("Aditi", "endpoint", "GET /api/events", "GET /api/events", "server/routes/events.ts"), sym("Aditi", "endpoint", "POST /api/events/{id}/signup", "POST /api/events/{id}/signup", "server/routes/events.ts"),
        sym("Nikhil", "component", "EventCard", "EventCard(props: { event: Event })", "app/src/EventCard.tsx"), sym("Rohan", "table", "parts", "parts", "server/db/parts.sql"),
        sym("Rohan", "endpoint", "POST /api/loans", "POST /api/loans", "server/routes/loans.ts"), sym("Aditi", "type", "Event", "Event { id, title, starts, seats }", "server/types.ts")],
      links: [L("Nikhil", "app/src/EventCard.tsx", "endpoint", "GET /api/events", "Aditi"), L("Nikhil", "app/src/EventCard.tsx", "type", "Event", "Aditi"),
        L("Nikhil", "app/src/SignupSheet.tsx", "endpoint", "POST /api/events/{id}/signup", "Aditi"), L("Aditi", "server/routes/loans.ts", "table", "parts", "Rohan")],
    };
    return {
      plan: { idea: "NTT accelerator paper", members: [], modules: [], endpoints: [] }, hack: null,
      group: { id: "demo-ntt", name: "NTT accelerator paper", description: "Turning the Advanced Verilog NTT accelerator into a paper for the research approval.", kind: "project",
        deadline: new Date(now + 26 * day).toISOString().slice(0, 10), created: j(12), created_by: "Nikhil",
        members: [{ name: "Nikhil", rank: "leader", area: "architecture", joined: j(12), linked: true }, { name: "Malay", rank: "admin", area: "verification", joined: j(12), linked: true },
          { name: "Meer", rank: "member", area: "synthesis", joined: j(11), linked: true }, { name: "Ifham", rank: "member", area: "writing", joined: j(11), linked: false }],
        rules: { edit_info: "admins", add_members: "admins", send_general: "all", create_tasks: "admins", approve_joins: "off", ask_wren: "all" }, invite: "demo-ntt", requests: [] },
      tasks: { Nikhil: [t("t-1", "Block diagram of the butterfly pipeline for Section 3", "done", "Nikhil"), t("t-5", "Compare against two published NTT cores", "doing", "Nikhil")],
        Malay: [t("t-2", "Testbench against the Python reference for n = 256 and 1024", "review", "Malay")],
        Meer: [t("t-3", "Synthesis report on the Artix-7: LUTs, DSPs, Fmax", "doing", "Meer")], Ifham: [t("t-4", "Related work and the abstract")] },
      activity: [ev(17000, "Nikhil", "group", null, "created the group \u201cNTT accelerator paper\u201d", "general"), ev(800, "Nikhil", "done", "t-1"),
        ev(130, "Malay", "review", "t-2", "All 2,000 random vectors match the reference"), ev(40, "Meer", "post", null, "Fmax is 187 MHz after retiming.", "general")],
      registry: [sym("Malay", "function", "ntt_reference", "ntt_reference(a: list[int], q: int) -> list[int]", "model/ntt.py"), sym("Malay", "function", "random_vectors", "random_vectors(n: int, count: int)", "tb/vectors.py"),
        sym("Meer", "function", "parse_utilization", "parse_utilization(report: str) -> dict", "synth/report.py")],
      links: [L("Meer", "synth/compare.py", "function", "ntt_reference", "Malay"), L("Nikhil", "paper/figures.py", "function", "parse_utilization", "Meer")],
    };
  }
  const DEMO_WS = [["jal", "JalSentinel"], ["ras", "RAS club app"], ["ntt", "NTT accelerator paper"]];
  const demoKey = (ws) => (ws === "jal" ? "wren.demo" : `wren.demo.${ws}`);
  function demoState(ws) { let st = LS.get(demoKey(ws), null);
    if (st && !st.boards) { st.boards = ws === "jal" ? seed().boards : []; LS.set(demoKey(ws), st); }
    if (!st || !st.plan || !st.group || !st.registry || !st.links) { st = ws === "jal" ? seed() : seedSmall(ws); LS.set(demoKey(ws), st); } return st; }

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
    const ws = DEMO_WS.some(([w]) => w === LS.get("wren.demo.ws", "jal")) ? LS.get("wren.demo.ws", "jal") : "jal";
    let st = demoState(ws);
    const save = () => LS.set(demoKey(ws), st);
    const all = () => Object.entries(st.tasks).flatMap(([o, ts]) => ts.map((t) => [o, t]));
    const find = (id) => { const f = all().find(([, t]) => t.id === id); if (!f) throw new Error(`No task ${id}`); return f; };
    const log = (actor, verb, task, detail, channel) => { const e = { t: iso(Date.now()), actor: actor || "someone", verb };
      if (task) e.task = task; if (channel) e.channel = channel.replace(/^#/, ""); if (detail) e.detail = String(detail).slice(0, 500);
      st.activity.push(e); save(); return e; };
    const profile = () => LS.get("wren.demo.profile", null) || { name: "Nikhil", bio: "ECE at Ramaiah Institute of Technology. Verilog, Python, hackathons.", skills: ["verilog", "python", "react"],
      github: "Nikhil-r-projects", status: "Finishing the NTT paper", color: 2 };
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
      out.requests = isAdmin(me) ? g.requests : []; if (!out.can.add_members) delete out.invite;
      const DEMO_PROFILES = { Malay: { bio: "Frontend and verification. Codex for the boring parts.", skills: ["react", "typescript", "systemverilog"], github: "", status: "", color: 1 },
        Farhan: { bio: "ML and data. Likes messy real-world samples.", skills: ["python", "pytorch"], github: "", status: "Training on the SIH dataset", color: 3 },
        Aditi: { bio: "RAS lead. Backend and events.", skills: ["node", "postgres"], github: "", status: "", color: 4 } };
      const prof = profile();
      out.members = out.members.map((m) => ({ ...m, profile: m.name === prof.name ? { name: prof.name, bio: prof.bio, skills: prof.skills, github: prof.github, status: prof.status, color: prof.color } : DEMO_PROFILES[m.name] ? { name: m.name, ...DEMO_PROFILES[m.name] } : null }));
      return JSON.parse(JSON.stringify(out)); };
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
      "GET /agents/registry": () => ({ symbols: st.registry || [], links: st.links || [] }),
      "GET /boards": () => ({ boards: (st.boards || []).map(({ data, ...b }) => b).sort((a, b) => (a.updated_at < b.updated_at ? 1 : -1)) }),
      "GET /board": (q) => { const b = (st.boards || []).find((x) => x.id === q.id); need(b, "That diagram was deleted."); return { board: b }; },
      "POST /board/save": (b) => { st.boards = st.boards || []; const name = String(b.name || "").trim().slice(0, 60) || "Untitled diagram";
        if (!b.id) { need(st.boards.length < 20, "A group can keep 20 diagrams. Delete one first."); const nb = { id: Math.random().toString(36).slice(2, 8), name, data: b.data, version: 1, created_by: b.me, updated_by: b.me, updated_at: iso(Date.now()) };
          st.boards.push(nb); log(b.me, "group", null, `drew a new diagram \u201c${name}\u201d on the Canvas`, "general"); return { board: nb }; }
        const cur = st.boards.find((x) => x.id === b.id); need(cur, "That diagram was deleted.");
        if (b.version !== cur.version) { const e = new Error(`${cur.updated_by} changed this diagram while you were editing.`); e.status = 409; e.body = { error: e.message, board: cur }; throw e; }
        Object.assign(cur, { name, data: b.data, version: cur.version + 1, updated_by: b.me, updated_at: iso(Date.now()) }); save(); return { board: { id: cur.id, name, version: cur.version, updated_by: b.me } }; },
      "POST /board/delete": (b) => { const cur = (st.boards || []).find((x) => x.id === b.id); need(cur, "That diagram was already deleted.");
        need(isAdmin(b.me) || cur.created_by === b.me, "Only admins or the person who made it can delete a diagram.");
        st.boards = st.boards.filter((x) => x !== cur); log(b.me, "group", null, `deleted the diagram \u201c${cur.name}\u201d`, "general"); return { ok: true }; },
      "GET /me": () => { const p = profile();
        return { profile: { id: "demo", ...p }, workspaces: DEMO_WS.map(([w]) => { const x = w === ws ? st : demoState(w), g = x.group, m = g.members.find((y) => y.name === p.name) || g.members[0];
          const ts = Object.entries(x.tasks).flatMap(([o, l]) => l.map((tk) => [o, tk]));
          const evs = (x.activity || []).map((e) => e.t).sort();
          return { group: w, name: g.name, kind: g.kind, description: g.description, me: m.name, rank: m.rank, area: m.area, members: g.members.length,
            open: ts.filter(([o, tk]) => tk.status !== "done" && (tk.claimed_by === m.name || (o === m.name && tk.status === "todo"))).length,
            review: ts.filter(([o, tk]) => tk.status === "review" && o === m.name && (tk.claimed_by || o) !== o).length,
            requests: ["leader", "admin"].includes(m.rank) ? (g.requests || []).length : 0, deadline: g.deadline, left: x.hack ? hackStatus(x.hack).left : null, last: evs[evs.length - 1] || null, current: w === ws }; }) }; },
      "POST /me/update": (b) => { const p = { ...profile() };
        for (const k of ["name", "bio", "status", "github"]) if (b[k] !== undefined) p[k] = String(b[k]).trim().slice(0, k === "bio" ? 280 : 80);
        if (b.skills !== undefined) p.skills = (Array.isArray(b.skills) ? b.skills : String(b.skills).split(",")).map((x) => String(x).trim()).filter(Boolean).slice(0, 12);
        if (b.color !== undefined) p.color = b.color; need(p.name, "Names are 1 to 40 characters."); LS.set("wren.demo.profile", p); return { profile: { id: "demo", ...p } }; },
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
      mode: "demo", workspace: ws, hasProfile: true,
      reset() { DEMO_WS.forEach(([w]) => LS.del(demoKey(w))); LS.del("wren.demo.profile"); },
      me(method, path, body) { return this.call(method, path, body); },
      async switchTo(w) { LS.set("wren.demo.ws", w); LS.set("wren.me", profile().name); location.hash = ""; location.reload(); },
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
    const req = async (method, path, body, key, profile) => {
      const r = await fetch(base + path, { method, headers: { "Content-Type": "application/json", ...(key ? { "X-Wren-Token": key } : {}), ...(profile ? { "X-Wren-Profile": profile } : {}) },
        body: method === "GET" ? undefined : JSON.stringify(body || {}) });
      const j = r.status === 204 ? {} : await r.json().catch(() => ({}));
      if (!r.ok) { const e = new Error(j.error || `Wren answered ${r.status}`); e.status = r.status; e.body = j; throw e; }
      return j;
    };
    const live = {
      mode: "live", member: /^w[ma]_/.test(token), hasKey: !!token, cloud: !!base,
      call: (method, path, body) => req(method, path, body, token),
      pub: (method, path, body) => req(method, path, body, null),
      // Profiles (online only): one person, many groups. The profile key lives on each device; so does one key per group.
      get hasProfile() { return !!LS.get(PKEY, ""); },
      me: (method, path, body) => req(method, path, body, token || null, LS.get(PKEY, "")),
      async ensureProfile(name) {
        if (!base || LS.get(PKEY, "") || !token) return;
        try { const r = await req("POST", "/profile/create", { name, label: deviceLabel() }, token); LS.set(PKEY, r.key); } catch (e) { /* try again next time */ }
      },
      async switchTo(gid) {
        let k = (LS.get("wren.keys", {}) || {})[gid];
        if (!k) k = (await req("POST", "/me/open", { group: gid }, null, LS.get(PKEY, ""))).key;
        saveKey(k, gid); location.hash = ""; location.reload();
      },
    };
    return live;
  }
  function deviceLabel() { const u = navigator.userAgent; return /iphone|android|mobile/i.test(u) ? "phone" : /ipad|tablet/i.test(u) ? "tablet" : "laptop"; }

  const CLOUD = window.WREN_CONFIG && window.WREN_CONFIG.api;
  const KEY = CLOUD ? "wren.cloud.key" : "wren.token", PKEY = "wren.profile.key";
  // The active group's key, plus a key per group this device has opened, so switching back needs no network call.
  function saveKey(k, gid) {
    if (k) { LS.set(KEY, k); if (gid) LS.set("wren.keys", { ...(LS.get("wren.keys", {}) || {}), [gid]: k }); }
    else { const cur = LS.get(KEY, ""); LS.del(KEY); const ks = LS.get("wren.keys", {}) || {}; for (const g of Object.keys(ks)) if (ks[g] === cur) delete ks[g]; LS.set("wren.keys", ks); }
  }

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
        try { await redeem(live, device); return connect(); }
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

  // A device code is either one group's (a person or an agent) or a whole profile's (all their groups).
  async function redeem(live, code) {
    const r = await live.pub("POST", "/device/redeem", { code });
    if (r.kind === "profile") {
      LS.set(PKEY, r.profile_key);
      const first = (r.workspaces || [])[0];
      if (first) { const o = await fetch(CLOUD + "/me/open", { method: "POST", headers: { "Content-Type": "application/json", "X-Wren-Profile": r.profile_key }, body: JSON.stringify({ group: first.group }) }).then((x) => x.json());
        if (o.key) saveKey(o.key, first.group); }
      return r;
    }
    saveKey(r.key, r.group);
    if (LS.get(PKEY, "")) await fetch(CLOUD + "/me/attach", { method: "POST", headers: { "Content-Type": "application/json", "X-Wren-Profile": LS.get(PKEY, ""), "X-Wren-Token": r.key }, body: "{}" }).catch(() => {});
    return r;
  }

  window.WrenStore = { connect, LS, STATUSES, Live, saveKey, CLOUD, redeem };
})();
