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
    return { plan, tasks, activity, hack };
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
      "GET /team/plan": () => ({ ...st.plan, hack: hackStatus(st.hack), me: null }),
      "GET /team/board": () => { const c = { todo: [], doing: [], review: [], done: [] };
        for (const [o, t] of all()) c[t.status || "todo"].push({ id: t.id, owner: o, do: t.do, due: t.due, claimed_by: t.claimed_by || null, agent: t.agent || null });
        return c; },
      "GET /team/activity": (q) => { let e = st.activity.slice().sort((a, b) => (a.t < b.t ? -1 : 1));
        if (q.channel) e = e.filter((x) => x.channel === q.channel); return { events: e.slice(-(+q.limit || 40)) }; },
      "GET /team/docs": () => ({ docs: docs().map(({ text, ...d }) => d) }),
      "GET /team/doc": (q) => { const d = docs().find((x) => x.path === q.path); if (!d) throw new Error("No such doc"); return { path: d.path, text: d.text }; },
      "GET /connect": () => ({ urls: {} }),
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
      "POST /team/post": (b) => { if (!String(b.text || "").trim()) throw new Error("Write a message first"); return log(b.me, "post", b.task_id, b.text, b.channel || "general"); },
      "POST /ask": (b) => {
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
        const fn = routes[`${method} ${p}`]; if (!fn) throw new Error(`${p} isn't available in the demo`);
        await new Promise((r) => setTimeout(r, 60));
        return JSON.parse(JSON.stringify(fn(method === "GET" ? q : body || {})));
      },
    };
  }

  // ------------------------------------------------------------------ live backend
  function Live(token) {
    return {
      mode: "live",
      async call(method, path, body) {
        const r = await fetch(path, { method, headers: { "Content-Type": "application/json", "X-Wren-Token": token },
          body: method === "GET" ? undefined : JSON.stringify(body || {}) });
        const j = r.status === 204 ? {} : await r.json().catch(() => ({}));
        if (r.status === 401) throw new Error("This link has an old key. Open the link from `wren app` again.");
        if (!r.ok) throw new Error(j.error || `Wren answered ${r.status}`);
        return j;
      },
    };
  }

  async function connect() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get("t")) { LS.set("wren.token", h.get("t")); history.replaceState(null, "", location.pathname); }
    const token = LS.get("wren.token", "");
    if (LS.get("wren.forceDemo", false) || !token || location.protocol === "file:") return Demo();
    try {
      const r = await fetch("/health", { cache: "no-store" });
      if (r.ok) { const live = Live(token); await live.call("GET", "/team/plan"); return live; }
    } catch (e) { /* engine not running: fall through to the demo */ }
    return Demo();
  }

  window.WrenStore = { connect, LS, STATUSES };
})();
