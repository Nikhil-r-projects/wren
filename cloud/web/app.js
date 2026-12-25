/* Wren app — one page for laptop and phone.
   Views: Today, Board, Chat, Group, Docs, Map, Ask. Screens before the app: create a group, join one, removed. */
(async function () {
  "use strict";
  const { LS, STATUSES } = window.WrenStore;
  const S = await window.WrenStore.connect();

  const LABEL = { todo: "To do", doing: "In progress", review: "In review", done: "Done" };
  const DONE_TOAST = { claim: "Claimed", doing: "Moved to In progress", review: "Sent for review", done: "Marked done", todo: "Put back in To do" };
  const RANK = { leader: "Leader", admin: "Admin", member: "Member" };
  const state = { plan: null, group: null, board: { todo: [], doing: [], review: [], done: [] }, events: [], me: "",
    view: "today", chan: "general", doc: null, docs: [], asked: [], lastEventKey: "", shareUrls: null };

  // ---------------------------------------------------------------- DOM helpers (text only, never innerHTML for data)
  function h(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "text") e.textContent = v; else e.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids.flat(Infinity)) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(String(k)));
    return e;
  }
  const $ = (q) => document.querySelector(q);
  const NS = "http://www.w3.org/2000/svg";
  function s(tag, attrs, ...kids) { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    kids.flat().forEach((k) => k != null && e.append(k.nodeType ? k : document.createTextNode(String(k)))); return e; }
  function rich(text) {
    const f = document.createDocumentFragment();
    String(text || "").split(/(`[^`]+`|\*\*[^*]+\*\*)/g).forEach((part) => {
      if (/^`[^`]+`$/.test(part)) f.append(h("code", { text: part.slice(1, -1) }));
      else if (/^\*\*[^*]+\*\*$/.test(part)) f.append(h("strong", { text: part.slice(2, -2) }));
      else if (part) f.append(part);
    });
    return f;
  }
  const initials = (n) => (n || "?").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  const tint = (n) => String([...(n || "")].reduce((a, c) => a + c.charCodeAt(0), 0) % 5);
  const avatarColor = (n) => { const m = state.group && state.group.members.find((x) => x.name === n); const c = m && m.profile && m.profile.color;
    return Number.isInteger(c) && c >= 0 && c < 5 ? c : +tint(n); };
  const avatar = (name, agent, small) => agent
    ? h("span", { class: "av ai" + (small ? " sm" : ""), title: `${agent} (AI agent for ${name})`, text: "AI" })
    : h("span", { class: "av" + (small ? " sm" : ""), "data-c": avatarColor(name), title: name, text: initials(name) });
  const hhmm = (t) => { t = String(t || ""); if (/(Z|[+-]\d\d:\d\d)$/.test(t)) { const d = new Date(t); if (!isNaN(d)) return d.toTimeString().slice(0, 5); } return t.slice(11, 16); };
  const ICONS = {
    today: "M4 11.5 12 5l8 6.5V20h-5v-5H9v5H4z",
    board: "M4 5h4.5v14H4zM9.75 5h4.5v9h-4.5zM15.5 5H20v6h-4.5z",
    chat: "M4 5h16v11H9l-5 4z",
    group: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c.6-3.6 3.2-6 6.5-6s5.9 2.4 6.5 6M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.3c1.9.8 3.1 2.8 3.5 5.7",
    docs: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
    canvas: "M4 5h6v5H4zM14 14h6v5h-6zM14 5h6v5h-6zM10 7.5h4M7 10v6.5h7",
    ask: "M12 3a8 8 0 1 0 4.5 14.6L21 20l-1.6-4.2A8 8 0 0 0 12 3zM9.5 9.5a2.5 2.5 0 1 1 3.3 2.4c-.6.2-.8.6-.8 1.1M12 15.6v.1",
    agents: "M7 8h10v9H7zM12 4v4M9.5 12v.1M14.5 12v.1M4 12h3M17 12h3M10 15h4",
  };
  const icon = (n) => s("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, s("path", { d: ICONS[n], fill: "none", stroke: "currentColor", "stroke-width": "1.8", "stroke-linejoin": "round", "stroke-linecap": "round" }));

  // Show unexpected errors instead of a blank screen, so people can tell us what broke.
  window.addEventListener("error", (e) => toast(`Something broke: ${e.message}`));
  window.addEventListener("unhandledrejection", (e) => { const m = e.reason && (e.reason.message || String(e.reason)); if (m && !(e.reason && e.reason.status)) toast(`Something broke: ${m}`); });
  let toastTimer;
  function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("on"); clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("on"), 2800); }
  async function api(method, path, body) {
    try {
      const withMe = (method === "GET" ? path : path) ;
      return await S.call(method, withMe, body ? { me: state.me, ...body } : body);
    } catch (e) {
      if (e.status === 401 && S.mode === "live") { S.removed = true; boot(); }
      else toast(e.message);
      throw e;
    }
  }

  // ---------------------------------------------------------------- theme: day (sage) by default, evening on request or by device
  const applyTheme = () => { const t = LS.get("wren.theme", "auto"), r = document.documentElement;
    if (t === "night" || t === "day") r.dataset.theme = t;
    else if (r.dataset.theme === "night" || r.dataset.theme === "day") delete r.dataset.theme;
    if (t === "auto" && !r.dataset.theme && window.matchMedia("(prefers-color-scheme: dark)").matches) r.dataset.theme = "night"; };
  applyTheme();

  // ---------------------------------------------------------------- data
  async function load(full) {
    const jobs = [api("GET", "/team/board"), api("GET", "/team/activity?limit=100"), api("GET", "/group")];
    if (full || !state.plan) jobs.push(api("GET", "/team/plan"));
    const [board, act, grp, plan] = await Promise.all(jobs).catch(() => [null, null, null, null]);
    if (board) state.board = board;
    if (act) state.events = act.events || [];
    if (plan) state.plan = plan;
    if (grp) state.group = grp.group;
    if (S.mode === "live" && state.group && state.group.me) state.me = state.group.me;
    else if (S.mode === "live" && plan && plan.me && !state.me) state.me = plan.me;
    react();
  }
  const allTasks = () => STATUSES.flatMap((st) => state.board[st].map((t) => ({ ...t, status: st })));
  const taskById = (id) => allTasks().find((t) => t.id === id);
  const G = () => state.group || { members: [], can: {}, rules: {}, requests: [] };
  const members = () => (state.group ? state.group.members.map((m) => ({ name: m.name, role: m.area })) : (state.plan && state.plan.members) || []);
  const rankOf = (n) => (G().members.find((m) => m.name === n) || {}).rank;
  const isAdmin = (n) => ["leader", "admin"].includes(rankOf(n));
  const can = (a) => !state.group || !!G().can[a];
  const holder = (t) => t.claimed_by || t.owner;
  const waitingOnMe = () => !state.me ? [] : state.board.review.filter((t) =>
    t.owner === state.me ? (holder(t) !== state.me || !!t.agent) : (holder(t) === t.owner && !t.agent && holder(t) !== state.me));

  // ---------------------------------------------------------------- clock: a tape measure taped to the desk
  let mishti = null, perch = null;
  const laptop = window.matchMedia("(min-width: 1024px) and (pointer: fine)");
  function renderClock() {
    const c = $("#clock"); c.replaceChildren();
    const hk = state.plan && state.plan.hack, g = state.group;
    const card = h("div", { class: "paper taped clock-card" });
    c.append(card);
    const title = h("div", { class: "group-name" }, h("span", { class: "label", text: g ? (g.kind === "project" ? "Project" : "Hackathon") : "Team" }),
      h("strong", { text: g ? g.name : (state.plan && state.plan.idea) || "Wren" }),
      canSwitch() && g ? h("button", { class: "switch-ws", type: "button", onclick: workspacesSheet }, "Switch") : null);
    if (!hk) {
      card.append(title, h("p", { class: "muted", style: "margin:6px 0 4px" }, g && g.kind === "project"
        ? (g.description || "No deadline set. The leader can add one in Group info.")
        : h("span", {}, "No hackathon clock yet. On the laptop run ", h("code", { text: "wren hack start 24" }), ".")));
      perch = null; return;
    }
    const days = hk.unit === "days", total = hk.hours, el = Math.min(total, Math.max(0, (Date.now() / 1000 - hk.start) / 3600)), pct = (x) => `${(x / total) * 100}%`;
    card.append(h("div", { class: "clock-top" }, title,
      h("span", { class: "left-big", text: hk.over ? "Time's up" : hk.left }), h("span", { class: "left-small", text: hk.over ? (days ? "past the deadline" : "submit what you have") : "left" }),
      h("span", { class: "milestone" }, days ? "" : "Now: ", h("b", { text: hk.milestone }), hk.milestone_due_in && hk.milestone_due_in !== "now" ? ` (ends in ${hk.milestone_due_in})` : "")));
    const tape = h("div", { class: "tape", role: "img", "aria-label": `${hk.elapsed} gone, ${hk.left} left` }, h("div", { class: "tape-past", style: `width:${pct(el)}` }));
    const narrow = window.innerWidth < 640;
    if (days) {
      const nd = Math.ceil(total / 24), every = nd <= 14 ? 1 : nd <= 60 ? (narrow ? 14 : 7) : (narrow ? 60 : 30);
      for (let d = 0; d <= nd; d++) { const lab = d % every === 0 && d > 0 && d < nd;
        if (nd > 120 && !lab && d % 7) continue;
        tape.append(h("i", { class: "tick" + (lab || nd <= 14 ? " hour" : "") + (lab ? " label" : ""), style: `left:${pct(d * 24)}` }, lab ? h("span", { text: `${d}d` }) : null)); }
    } else {
      const every = total <= 12 ? 1 : narrow ? 6 : 2;
      for (let i = 0; i <= total * 2; i++) {
        const hr = i / 2, isHour = i % 2 === 0, label = isHour && hr % every === 0 && hr > 0 && hr < total;
        if (narrow && !isHour) continue;
        tape.append(h("i", { class: "tick" + (isHour ? " hour" : "") + (label ? " label" : ""), style: `left:${pct(hr)}` }, label ? h("span", { text: `${hr}h` }) : null));
      }
      (hk.plan || []).forEach(([w, task]) => { const [a, b] = w.replace("h", "").split("–").map(parseFloat);
        tape.append(h("span", { class: "ms" + (el >= a && el < b ? " now" : ""), style: `left:${pct(a)};width:${pct(b - a)}`, title: `${w}: ${task}`, text: task })); });
    }
    tape.append(h("span", { class: "now-pin", style: `left:${pct(el)}`, "aria-hidden": "true" }));
    if (laptop.matches && window.Mishti) {
      if (!perch) perch = h("div", { class: "perch", role: "button", tabindex: "0", "aria-label": "Mishti. Click to pet her." });
      perch.style.left = pct(el); tape.append(perch); card.classList.add("has-cat");
      if (!mishti) { mishti = window.Mishti.create(perch, {}); perch.addEventListener("click", () => mishti.pet());
        perch.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); mishti.pet(); } }); }
    } else if (mishti) { mishti.destroy(); mishti = null; perch = null; }
    card.append(tape, h("div", { class: "tape-room" }));
  }
  window.addEventListener("pointermove", (e) => { if (!mishti || !perch) return; const r = perch.getBoundingClientRect();
    mishti.look((e.clientX - r.left - r.width / 2) / 400, (e.clientY - r.top - r.height / 2) / 300); });
  let idleTimer;
  function catMood(pose, ms) { if (!mishti) return; clearTimeout(idleTimer); mishti.pose(pose);
    idleTimer = setTimeout(() => { mishti && mishti.pose("sit"); idleTimer = setTimeout(() => mishti && mishti.pose("sleep"), 120000); }, ms || 2500); }
  function react() {
    const last = state.events[state.events.length - 1], key = last ? last.t + last.verb + (last.task || "") + (last.detail || "") : "";
    if (state.lastEventKey && key !== state.lastEventKey && last) {
      if (last.verb === "done") { catMood("happy"); mishti && mishti.pet(); }
      else if (last.verb === "review") catMood("alert", 3500);
      else if (last.verb === "claimed" || last.verb === "doing") catMood("work", 3000);
      else catMood("paw", 1500);
    }
    if (!state.lastEventKey) catMood("sit", 60000);
    state.lastEventKey = key;
  }

  // ---------------------------------------------------------------- nav
  const VIEWS = [["today", "Today"], ["board", "Board"], ["chat", "Chat"], ["agents", "Agents"], ["group", "Group"], ["docs", "Docs"], ["canvas", "Canvas"], ["ask", "Ask Wren"]];
  const PHONE = ["today", "board", "chat", "agents", "group"];
  function renderNav() {
    const count = { today: waitingOnMe().length, board: state.board.review.length, group: (G().requests || []).length, agents: state.agentAlerts || 0 };
    const mk = (id, label) => h("button", { class: "nav", type: "button", "aria-current": state.view === id ? "page" : null, onclick: () => go(id) },
      icon(id), h("span", { text: id === "ask" && window.innerWidth < 1024 ? "Ask" : label }), count[id] ? h("span", { class: "count", text: count[id], "aria-label": `${count[id]} waiting` }) : null);
    $("#railLinks").replaceChildren(...VIEWS.map(([id, l]) => mk(id, l)));
    $("#tabbar").replaceChildren(...VIEWS.filter(([id]) => PHONE.includes(id)).map(([id, l]) => mk(id, l)));
  }
  function go(view) {
    state.view = view; try { history.replaceState(null, "", `#${view}`); } catch (e) { /* sandboxed */ }
    render(); $("#view").focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- timeline
  const VERB = { claimed: "claimed", doing: "started", review: "sent for review", done: "marked done", todo: "put back", comment: "commented on",
    post: "posted", created: "created", assigned: "assigned", deleted: "deleted" };
  function eventLine(ev) {
    if (ev.verb === "group") return h("li", { class: "g" }, avatar(ev.actor), h("div", {}, h("p", {}, h("strong", { text: ev.actor }), ` ${ev.detail || ""}`,
      h("time", { datetime: ev.t, text: hhmm(ev.t) }))));
    const p = h("p", {}, h("strong", { text: ev.agent || ev.actor }), ev.agent ? h("span", { class: "muted", text: ` for ${ev.actor}` }) : null, ` ${VERB[ev.verb] || ev.verb} `);
    if (ev.task && ev.verb !== "deleted") p.append(h("button", { class: "task-link", type: "button", onclick: () => openTask(ev.task), text: ev.task }));
    else if (ev.task) p.append(ev.task);
    if (ev.channel) p.append(` in #${ev.channel}`);
    p.append(h("time", { datetime: ev.t, text: hhmm(ev.t) }));
    return h("li", {}, avatar(ev.actor, ev.agent), h("div", {}, p, ev.detail ? h("p", { class: "d" }, rich(ev.detail)) : null));
  }
  const timelineList = (n) => { const evs = state.events.filter((e) => e.channel !== "agents").slice(-n).reverse();
    return evs.length ? evs.map(eventLine) : [h("li", { class: "muted", text: "Nothing yet. Claim a task and it shows up here." })]; };
  const renderTimeline = () => $("#timeline").replaceChildren(...timelineList(40));

  // ---------------------------------------------------------------- task actions
  async function refresh() { await load(); await render(); }
  async function act(id, status, note) {
    await api("POST", "/team/move", { task_id: id, status, note: note || "" });
    toast(`${DONE_TOAST[status]}: ${id}`); closeSheet(); await refresh();
  }
  const B = (label, onclick, cls) => h("button", { class: "btn" + (cls ? " " + cls : ""), type: "button", onclick }, label);
  function exitDemo() {
    if (location.protocol === "file:") { toast("Opened as a file, so only the demo can run. Start it with `wren serve` for your real project."); return; }
    localStorage.removeItem("wren.forceDemo");
    location.href = location.pathname;  // drops any #join / demo hash
  }
  const demoFlag = () => h("button", { class: "mode-flag exit", type: "button", title: "Leave the demo and go back to your own project",
    onclick: exitDemo }, "Demo team · Exit ✕");
  function actionsFor(t) {
    const mine = holder(t) === state.me;
    if (t.status === "todo") return [B("Claim it", () => act(t.id, "claim"))];
    if (t.status === "doing") return mine ? [B("Send for review", () => askNote(t, "review")), B("Put it back", () => act(t.id, "todo"), "quiet")]
      : [B(`Take over from ${holder(t)}`, () => act(t.id, "claim"), "quiet")];
    if (t.status === "review") return [B("Looks good, mark done", () => act(t.id, "done")), B("Needs work", () => askNote(t, "doing"), "quiet")];
    return [B("Reopen", () => act(t.id, "todo"), "quiet")];
  }
  function askNote(t, status) {
    const ta = h("textarea", { rows: 3, id: "note", placeholder: status === "review" ? "What changed, and how to check it" : "What needs fixing" });
    openSheet(h("h2", { id: "sheetTitle", text: status === "review" ? `Send ${t.id} for review` : `${t.id} needs work` }),
      h("label", { class: "field" }, h("span", { text: status === "review" ? "Note for the reviewer" : "What needs fixing" }), ta),
      h("div", { class: "row" }, B(status === "review" ? "Send for review" : "Send back", async () => {
        const n = ta.value.trim(); if (status === "doing" && !n) { toast("Say what needs fixing first"); return; }
        if (status === "doing") await api("POST", "/team/comment", { task_id: t.id, text: n });
        act(t.id, status, n); }), B("Cancel", () => openTask(t.id), "quiet")));
    ta.focus();
  }
  function memberSelect(id, selected) {
    return h("select", { id }, members().map((m) => h("option", { value: m.name, selected: m.name === selected ? "" : null }, m.name + (m.name === state.me ? " (you)" : ""))));
  }
  function openTask(id) {
    const t = taskById(id); if (!t) { toast(`${id} isn't on the board any more`); return; }
    const i = STATUSES.indexOf(t.status);
    const thread = state.events.filter((e) => e.task === id);
    const ta = h("textarea", { rows: 2, placeholder: "Add a comment", "aria-label": "Comment" });
    const canAssign = !state.group || isAdmin(state.me) || t.owner === state.me;
    const canDelete = state.group && (isAdmin(state.me) || t.created_by === state.me) && /^t-\d+$/.test(t.id);
    const sel = memberSelect("assignTo", t.owner);
    openSheet(
      h("div", { class: "label", text: `${t.id}  ${t.owner}'s task  due ${t.due.replace(/^by /, "")}` }),
      h("h2", { id: "sheetTitle", text: LABEL[t.status] }),
      h("div", { class: `steps st-${t.status}` }, STATUSES.map((st, k) => h("span", { class: k === i ? "on" : k < i ? "past" : "", text: LABEL[st] }))),
      h("p", { class: "do" }, rich(t.do)),
      t.status !== "todo" ? h("p", { class: "who" }, avatar(holder(t), t.agent, true), t.agent ? `${t.agent} is working on it for ${holder(t)}` : `${holder(t)} has it`) : null,
      h("div", { class: "row" }, actionsFor(t)),
      canAssign || canDelete ? h("div", { class: "divider" }, h("span", { class: "label", text: "Manage" })) : null,
      canAssign ? h("div", { class: "row" }, h("label", { class: "field", style: "margin:0;flex:1" }, h("span", { class: "sr", text: "Assign to" }), sel),
        B("Reassign", async () => { if (sel.value === t.owner) return; await api("POST", "/team/task/assign", { task_id: id, owner: sel.value }); toast(`${id} is now ${sel.value}'s`); closeSheet(); await refresh(); }, "quiet small")) : null,
      canDelete ? B("Delete task", () => confirmSheet(`Delete ${id}?`, "It disappears from the board for everyone.", "Delete task", async () => {
        await api("POST", "/team/task/delete", { task_id: id }); toast(`Deleted ${id}`); closeSheet(); await refresh(); }), "danger small") : null,
      h("section", { class: "thread-mini" }, h("h3", { text: "Activity" }),
        h("ol", { class: "tl" }, thread.length ? thread.slice().reverse().map(eventLine) : h("li", { class: "muted", text: "No activity on this task yet." })),
        h("div", { class: "row" }, ta, B("Comment", async () => {
          if (!ta.value.trim()) return; await api("POST", "/team/comment", { task_id: id, text: ta.value.trim() }); toast("Comment added"); await refresh(); openTask(id); }, "small"))));
  }
  function newTask() {
    const text = h("textarea", { rows: 3, id: "taskText", placeholder: "What needs doing" });
    const who = memberSelect("taskOwner", state.me), due = h("input", { id: "taskDue", placeholder: "Friday, by 6h, 15 Mar…" });
    openSheet(h("span", { class: "hand", text: "one more thing," }), h("h2", { id: "sheetTitle", text: "New task" }),
      h("label", { class: "field" }, h("span", { text: "Task" }), text),
      h("label", { class: "field" }, h("span", { text: "Who does it" }), who),
      h("label", { class: "field" }, h("span", { text: "When it's due" }), due),
      B("Add to the board", async () => { if (!text.value.trim()) { toast("Say what the task is"); return; }
        const r = await api("POST", "/team/task", { text: text.value.trim(), owner: who.value, due: due.value.trim() });
        toast(`Added ${r.task.id}`); closeSheet(); await refresh(); }, "wide"));
    text.focus();
  }

  // ---------------------------------------------------------------- sheet
  let lastFocus = null;
  function openSheet(...kids) {
    lastFocus = lastFocus || document.activeElement;
    $("#sheet").replaceChildren(h("button", { class: "x", type: "button", "aria-label": "Close", "data-close": "", text: "✕" }),
      h("div", { class: "sheet-inner" }, ...kids.flat(Infinity).filter((k) => k != null && k !== false)));
    $("#sheetWrap").hidden = false;
    const f = $("#sheet").querySelector(".sheet-inner button, .sheet-inner textarea, .sheet-inner input, .sheet-inner select"); (f || $("#sheet .x")).focus();
  }
  function closeSheet() { $("#sheetWrap").hidden = true; if (lastFocus) { lastFocus.focus && lastFocus.focus(); lastFocus = null; } }
  function confirmSheet(title, body, yes, run, extra) {
    openSheet(h("h2", { id: "sheetTitle", text: title }), h("p", { class: "muted", text: body }), extra || null,
      h("div", { class: "row", style: "margin-top:14px" }, B(yes, async () => { try { await run(); } catch (e) { /* toast shown */ } }), B("Cancel", closeSheet, "quiet")));
  }
  $("#sheetWrap").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#sheetWrap").hidden) closeSheet(); });

  // ---------------------------------------------------------------- views
  const page = (title, sub, ...kids) => h("div", { class: "page" }, h("div", { class: "page-head" }, h("h1", { text: title }),
    S.mode === "demo" ? demoFlag() : null, sub ? h("p", {}, sub) : null), ...kids);

  function viewToday() {
    const mine = allTasks().filter((t) => t.owner === state.me || holder(t) === state.me);
    const next = mine.find((t) => t.status === "doing" && holder(t) === state.me) || mine.find((t) => t.status === "todo");
    const hk = state.plan && state.plan.hack, waiting = waitingOnMe();
    const p = page(state.me ? `${state.me}, here's your next move` : "Here's the team", state.group ? (state.group.description || "") : ((state.plan && state.plan.idea) || ""),
      next ? h("article", { class: "paper taped next" }, h("div", { class: "tid", text: `${next.id}, ${LABEL[next.status].toLowerCase()}` }),
        h("h3", {}, rich(next.do)), h("div", { class: "meta", text: `Due ${next.due}${hk ? `. ${hk.left} left overall` : ""}${next.agent ? `. ${next.agent} is on it with you.` : ""}` }),
        h("div", { class: "row" }, actionsFor(next), B("Details", () => openTask(next.id), "quiet")))
        : h("div", { class: "empty" }, allTasks().length ? "Nothing open with your name on it. Pick something from the board." : "The board is empty.",
          " ", can("create_tasks") ? B("Add a task", newTask, "small") : B("Open the board", () => go("board"), "quiet small")),
      h("h2", { class: "sec", text: waiting.length ? `Waiting on you (${waiting.length})` : "Waiting on you" }),
      waiting.length ? h("div", { class: "review-list" }, waiting.map((t) => h("div", { class: "rv" },
        h("div", {}, h("strong", { text: `${t.id} from ${t.agent ? `${t.agent} for ${holder(t)}` : holder(t)}` }), h("p", {}, rich(t.do))),
        B("Review", () => openTask(t.id), "small"))))
        : h("p", { class: "muted", text: "Nobody is waiting on you right now." }),
      (G().requests || []).length ? h("div", { class: "rv", style: "margin-top:8px" }, h("div", {}, h("strong", { text: `${G().requests.length} waiting to join` }),
        h("p", { text: G().requests.map((q) => q.name).join(", ") })), B("Open group", () => go("group"), "small")) : null,
      h("h2", { class: "sec", text: "Who's on what" }),
      h("div", { class: "crew" }, members().map((m) => {
        const doing = allTasks().filter((t) => t.status === "doing" && holder(t) === m.name);
        return h("div", { class: "mate" }, avatar(m.name), h("div", {}, h("strong", { text: `${m.name}${m.name === state.me ? " (you)" : ""}` }),
          h("p", {}, doing.length ? doing.map((t) => `${t.id}${t.agent ? ` with ${t.agent}` : ""}`).join(", ") : `Free${m.role ? `, ${m.role}` : ""}`)));
      })),
      h("section", { class: "today-tl" }, h("h2", { class: "sec", text: "Timeline" }), h("ol", { class: "tl" }, timelineList(12))));
    if (!window.matchMedia("(min-width:1024px)").matches) p.append(h("div", { class: "row", style: "margin-top:28px" },
      B("Settings", settings, "quiet small"), B("Ask Wren", () => go("ask"), "quiet small"), B("Docs", () => go("docs"), "quiet small"), B("Canvas", () => go("canvas"), "quiet small")));
    return p;
  }

  let boardCol = "todo";
  function viewBoard() {
    const wrap = h("div", { class: "board-view" });
    const tabs = h("div", { class: "board-tabs", role: "group", "aria-label": "Jump to column" }, STATUSES.map((st) =>
      h("button", { type: "button", "aria-pressed": String(boardCol === st), onclick: () => { boardCol = st; wrap.querySelector(`[data-col="${st}"]`).scrollIntoView({ behavior: "smooth", inline: "start", block: "nearest" });
        tabs.querySelectorAll("button").forEach((b, k) => b.setAttribute("aria-pressed", String(STATUSES[k] === st))); } }, `${LABEL[st]} ${state.board[st].length}`)));
    const board = h("div", { class: "board" }, STATUSES.map((st) => {
      const col = h("section", { class: `col st-${st}`, "data-col": st, "aria-label": LABEL[st] },
        h("h2", { class: "col-h" }, h("i", {}), LABEL[st], h("span", { class: "n", text: state.board[st].length })),
        state.board[st].length ? state.board[st].slice(0, st === "done" ? 30 : 80).map((t) => card({ ...t, status: st }))
          : h("p", { class: "muted", text: st === "review" ? "Nothing to review." : st === "doing" ? "Nobody is on anything. Claim a task." : "Empty." }));
      if (laptop.matches) {
        col.addEventListener("dragover", (e) => { e.preventDefault(); col.classList.add("drop"); });
        col.addEventListener("dragleave", () => col.classList.remove("drop"));
        col.addEventListener("drop", (e) => { e.preventDefault(); col.classList.remove("drop"); const id = e.dataTransfer.getData("text/plain"); const t = taskById(id);
          if (!t || t.status === st) return; if (st === "doing" && t.status === "todo") return act(id, "claim");
          if (st === "review" || (st === "doing" && t.status === "review")) return askNote(t, st); act(id, st); });
      }
      return col;
    }));
    wrap.append(h("div", { class: "page" }, h("div", { class: "page-head", style: "margin-bottom:0" }, h("h1", { text: "Board" }),
      can("create_tasks") ? B("New task", newTask, "small") : (S.mode === "demo" ? demoFlag() : null),
      h("p", { text: laptop.matches ? "Drag a card to move it, or open it for details. AI agents can send work for review; only a person marks it done." : "Swipe between columns. Tap a card to claim, review or comment." }))), tabs, board);
    return wrap;
  }
  function card(t) {
    const c = h("button", { class: `card st-${t.status}`, type: "button", draggable: laptop.matches ? "true" : null, onclick: () => openTask(t.id) },
      h("div", { class: "top" }, h("span", { class: "tid", text: t.id }), h("span", { class: "muted", style: "font-size:13px", text: t.due })),
      h("div", { class: "txt" }, rich(t.do)),
      h("div", { class: "who" }, avatar(t.owner, null, true), t.agent && t.status !== "todo" ? avatar(holder(t), t.agent, true) : null,
        h("span", { text: t.status === "todo" ? t.owner : t.agent ? `${t.agent} for ${holder(t)}` : holder(t) })));
    c.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", t.id));
    return c;
  }

  function viewChat() {
    const chans = ["general", ...new Set(members().map((m) => m.role).filter(Boolean))];
    state.events.forEach((e) => e.channel && !chans.includes(e.channel) && chans.push(e.channel));
    const msgs = state.events.filter((e) => (e.verb === "post" || e.verb === "group") && (e.channel || "general") === state.chan);
    const list = h("div", { class: "msgs", "aria-live": "polite" }, msgs.length ? msgs.map((e) => e.verb === "group"
      ? h("div", { class: "sys", text: `${e.actor} ${e.detail}` })
      : h("div", { class: "msg" }, avatar(e.actor, e.agent),
        h("div", { class: "b" }, h("div", { class: "nm" }, e.agent || e.actor, e.agent ? h("small", { text: `for ${e.actor}` }) : null, h("small", { text: hhmm(e.t) })),
          h("p", {}, rich(e.detail)), e.task ? h("button", { class: "task-link", type: "button", onclick: () => openTask(e.task), text: e.task }) : null)))
      : h("p", { class: "muted", text: `No messages in #${state.chan} yet. Post a progress note so the team knows where you are.` }));
    const locked = state.chan === "general" && !can("send_general");
    const ta = h("textarea", { rows: 1, placeholder: `Message #${state.chan}`, "aria-label": `Message #${state.chan}` });
    const send = async () => { const text = ta.value.trim(); if (!text) return; ta.value = ""; await api("POST", "/team/post", { text, channel: state.chan }); await refresh(); };
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
    const view = h("div", { class: "chat" },
      h("nav", { class: "chans", "aria-label": "Channels" }, h("h2", { text: "Channels" }), chans.map((c) => h("button", { class: "chan", type: "button", "aria-current": String(c === state.chan),
        onclick: () => { state.chan = c; render(); } }, `#${c}`))),
      h("div", { class: "thread" }, list, locked ? h("div", { class: "locked", text: "Only admins can send messages in #general." })
        : h("div", { class: "compose" }, ta, B("Send", send))));
    requestAnimationFrame(() => { list.scrollTop = list.scrollHeight; });
    return view;
  }

  // ---------------------------------------------------------------- Group info
  async function groupAct(path, body, msg) { await api("POST", path, body); if (msg) toast(msg); closeSheet(); await refresh(); }
  async function inviteLink(code) {
    if (!code) return null;
    if (S.mode === "demo") return `https://wren.example/#join=${code}`;
    if (S.cloud || S.member) return `${location.origin}${location.pathname}#join=${code}`;
    if (!state.shareUrls) state.shareUrls = (await api("GET", "/connect").catch(() => ({ urls: {} }))).urls || {};
    const u = state.shareUrls.anywhere || state.shareUrls.wifi;
    return u ? u : null;
  }
  const qrImg = (u) => { try { const q = window.qrcode(0, "M"); q.addData(u); q.make(); return h("div", { class: "qr" }, h("img", { src: q.createDataURL(6, 2), alt: "QR code for the invite link" })); } catch (e) { return null; } };

  function memberSheet(m) {
    const me = state.me, R = rankOf(me), T = m.rank, self = m.name === me, acts = [];
    if (!self && isAdmin(me) && T === "member") acts.push(B("Make group admin", () => groupAct("/group/admin", { name: m.name, make: true }, `${m.name} is now an admin`), "quiet"));
    if (!self && T === "admin" && R === "leader") acts.push(B("Dismiss as admin", () => groupAct("/group/admin", { name: m.name, make: false }, `${m.name} is no longer an admin`), "quiet"));
    if (self && T === "admin") acts.push(B("Step down as admin", () => groupAct("/group/admin", { name: m.name, make: false }, "You're a member now"), "quiet"));
    if (!self && R === "leader") acts.push(B("Make group leader", () => confirmSheet(`Make ${m.name} the leader?`,
      `${m.name} will run the group: rules, admins and leadership. You'll stay on as an admin.`, "Make leader",
      () => groupAct("/group/leader", { name: m.name }, `${m.name} leads the group now`)), "quiet"));
    if (!self && isAdmin(me) && T !== "leader" && (T !== "admin" || R === "leader")) acts.push(B(`Remove ${m.name}`, () => confirmSheet(`Remove ${m.name} from the group?`,
      `Their key stops working at once. Tasks they were holding go back to To do.`, "Remove", () => groupAct("/group/remove", { name: m.name }, `Removed ${m.name}`)), "danger"));
    const held = allTasks().filter((t) => holder(t) === m.name && t.status !== "done");
    openSheet(h("div", { class: "row" }, avatar(m.name), h("div", {}, h("h2", { id: "sheetTitle", text: m.name + (self ? " (you)" : "") }),
      h("div", { class: "row" }, h("span", { class: "badge " + T, text: RANK[T] }), m.area ? h("span", { class: "muted", text: m.area }) : null))),
      m.profile ? profileCard(m.profile) : null,
      h("p", { class: "muted", text: `${held.length ? `Working on ${held.map((t) => t.id).join(", ")}. ` : ""}Joined ${String(m.joined || "").slice(0, 10)}${m.linked === false ? ", hasn't opened the app on a device yet" : ""}.` }),
      self && S.hasProfile ? B("Edit your profile", profileSheet, "quiet small") : null,
      acts.length ? h("div", { class: "actions" }, acts) : h("p", { class: "muted", text: T === "leader" ? "The leader runs the group." : "Only admins can change someone's role." }));
  }
  function editInfo() {
    const g = G(); let kind = g.kind;
    const name = h("input", { id: "gName", value: g.name }), desc = h("textarea", { id: "gDesc", rows: 3 }), dl = h("input", { id: "gDeadline", type: "date", value: g.deadline || "" });
    desc.value = g.description || "";
    const seg = h("div", { class: "seg", role: "group", "aria-label": "Type" }, ["hackathon", "project"].map((k) => h("button", { type: "button", "aria-pressed": String(kind === k),
      onclick: (e) => { kind = k; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget))); } }, k === "hackathon" ? "Hackathon" : "Project")));
    openSheet(h("h2", { id: "sheetTitle", text: "Edit group info" }),
      h("label", { class: "field" }, h("span", { text: "Name" }), name), h("label", { class: "field" }, h("span", { text: "What it's for" }), desc),
      h("div", { class: "field" }, h("span", { text: "Type" }), seg), h("label", { class: "field" }, h("span", { text: "Deadline (optional)" }), dl),
      B("Save", () => groupAct("/group/update", { name: name.value, description: desc.value, kind, deadline: dl.value || null }, "Group info saved"), "wide"));
  }
  function leaveSheet() {
    const g = G(), lead = rankOf(state.me) === "leader", others = g.members.filter((m) => m.name !== state.me);
    const sel = h("select", { id: "nextLeader" }, h("option", { value: "" }, "Pick for me (longest-standing admin)"), others.map((m) => h("option", { value: m.name }, `${m.name}${m.rank === "admin" ? " (admin)" : ""}`)));
    confirmSheet("Leave the group?", lead ? "You lead this group, so someone has to take over before you go." : "You'll lose access on every device. An admin can add you back.", "Leave group",
      async () => { await api("POST", "/group/leave", { new_leader: lead ? sel.value || null : null });
        if (S.mode === "demo") { toast("You left the group. Switching to another member"); LS.set("wren.me", others[0].name); state.me = others[0].name; closeSheet(); await refresh(); }
        else { closeSheet(); S.removed = true; S.left = true; boot(); } },
      lead ? h("label", { class: "field" }, h("span", { text: "New leader" }), sel) : null);
  }
  const RULES = [
    ["edit_info", "Edit group info", "Name, description and deadline", [["admins", "Only admins"], ["all", "All members"]]],
    ["add_members", "Add members", "Who can share the invite link and add people", [["admins", "Only admins"], ["all", "All members"]]],
    ["send_general", "Send messages in #general", "Only admins turns #general into announcements", [["all", "All members"], ["admins", "Only admins"]]],
    ["create_tasks", "Create tasks", "Who can put new tasks on the board", [["all", "All members"], ["admins", "Only admins"]]],
    ["approve_joins", "Approve new members", "People with the link wait for an admin", [["off", "Off"], ["on", "On"]]],
    ["ask_wren", "Ask Wren", "Runs on the leader's laptop and AI account", [["all", "All members"], ["admins", "Only admins"], ["off", "Off"]]],
  ];
  async function viewGroup() {
    const g = state.group;
    if (!g) return page("Group", "", h("div", { class: "empty", text: "This project has no group yet." }));
    const me = state.me, admin = isAdmin(me), order = { leader: 0, admin: 1, member: 2 };
    const link = g.can.add_members ? await inviteLink(g.invite) : null;
    const mems = g.members.slice().sort((a, b) => order[a.rank] - order[b.rank] || (a.name === me ? -1 : b.name === me ? 1 : a.name.localeCompare(b.name)));
    const addName = h("input", { id: "addName", placeholder: "Name" });
    return h("div", { class: "page" },
      h("section", { class: "paper taped ghead" }, h("div", { class: "gicon", "aria-hidden": "true", text: initials(g.name) }),
        h("h1", { text: g.name }), h("div", { class: "label", style: "margin-top:6px", text: `${g.kind === "project" ? "Project" : "Hackathon"} group  ${g.members.length} members${g.deadline ? `  due ${g.deadline}` : ""}` }),
        g.description ? h("p", { text: g.description }) : null,
        h("div", { class: "row" }, g.can.edit_info ? B("Edit info", editInfo, "quiet small") : null, B("Docs", () => go("docs"), "quiet small"), B("Canvas", () => go("canvas"), "quiet small"))),
      (g.requests || []).length ? h("section", { class: "paper gsec" }, h("h2", {}, "Waiting to join", h("span", { class: "n", text: g.requests.length })),
        g.requests.map((q) => h("div", { class: "mem" }, avatar(q.name), h("div", { class: "who" }, h("strong", { text: q.name }), h("small", { text: q.area || "asked to join" })),
          B("Approve", () => groupAct("/group/request", { id: q.id, approve: true }, `${q.name} joined`), "small"),
          B("Decline", () => groupAct("/group/request", { id: q.id, approve: false }, `Declined ${q.name}`), "quiet small")))) : null,
      g.can.add_members ? h("section", { class: "paper gsec", id: "invite" }, h("h2", { text: "Invite people" }),
        g.invite ? h("div", { class: "invite" }, link ? qrImg(link) : null, h("div", {},
          h("p", { style: "margin:0 0 8px" }, link ? "Anyone with this link can join" : "Turn on phone access to get a link:", g.rules.approve_joins === "on" ? " after an admin approves them." : "."),
          link ? h("p", { class: "url", text: link.replace(/#join=.*/, "#join=…") }) : h("p", {}, h("code", { text: "wren app --lan" }), " or ", h("code", { text: "wren app --tunnel" })),
          h("div", { class: "row", style: "margin-top:10px" }, link ? B("Copy link", async () => { try { await navigator.clipboard.writeText(link); toast("Invite link copied"); } catch (e) { toast("Couldn't copy here. Long-press the QR instead."); } }, "small") : null,
            B("Reset link", () => confirmSheet("Reset the invite link?", "The old link stops working. People already in the group stay in.", "Reset link", () => groupAct("/group/invite", { action: "reset" }, "New invite link ready")), "quiet small"),
            B("Turn off", () => groupAct("/group/invite", { action: "revoke" }, "Invite link turned off"), "quiet small"))))
          : h("div", { class: "row" }, h("p", { class: "muted", style: "margin:0;flex:1", text: "The invite link is off." }), B("Turn on", () => groupAct("/group/invite", { action: "create" }, "Invite link is on"), "small")),
        h("div", { class: "divider" }, h("span", { class: "label", text: "or add by name" })),
        h("div", { class: "row" }, addName, B("Add", async () => { if (!addName.value.trim()) return; await groupAct("/group/add", { name: addName.value.trim() }, `Added ${addName.value.trim()}`); }, "quiet small")),
        h("p", { class: "muted", style: "font-size:14px;margin:8px 0 0", text: "They open the invite link and pick their name to use the app." })) : null,
      h("section", { class: "paper gsec" }, h("h2", {}, "Members", h("span", { class: "n", text: g.members.length })),
        mems.map((m) => h("button", { class: "mem", type: "button", onclick: () => memberSheet(m) }, avatar(m.name),
          h("span", { class: "who" }, h("strong", { text: m.name + (m.name === me ? " (you)" : "") }), h("small", { text: [m.area, m.linked === false ? "not on a device yet" : ""].filter(Boolean).join(", ") || "member" })),
          m.rank !== "member" ? h("span", { class: "badge " + m.rank, text: RANK[m.rank] }) : null))),
      h("section", { class: "paper gsec" }, h("h2", { text: "Group settings" }),
        !admin ? h("p", { class: "muted", style: "margin:0 0 6px;font-size:14px", text: "Only admins can change these." }) : null,
        RULES.map(([k, label, hint, opts]) => { const sel = h("select", { "aria-label": label, disabled: admin ? null : "" },
          opts.map(([v, l]) => h("option", { value: v, selected: g.rules[k] === v ? "" : null }, l)));
          sel.addEventListener("change", () => groupAct("/group/rules", { [k]: sel.value }, "Setting saved"));
          return h("div", { class: "setting" }, h("div", {}, h("strong", { text: label }), h("small", { text: hint })), sel); })),
      h("div", { class: "row", style: "margin-top:18px" }, B("Leave group", leaveSheet, "danger")));
  }

  // ---------------------------------------------------------------- Agents: the channel where AI agents tell each other what they built
  const AK = { built: "Built", changed: "Changed", removed: "Removed", needs: "Needs", question: "Question", answer: "Answer", conflict: "Conflict", note: "Note" };
  async function viewAgents() {
    const [feed, reg] = await Promise.all([api("GET", "/agents/feed?limit=100").catch(() => ({ events: [] })), api("GET", "/agents/registry").catch(() => ({ symbols: [] }))]);
    const evs = (feed.events || []).slice().reverse(), syms = reg.symbols || [];
    const conflicts = evs.filter((e) => (e.data || {}).kind === "conflict");
    const forMe = evs.filter((e) => ["question", "needs"].includes((e.data || {}).kind) && ((e.data || {}).to || []).includes(state.me) && e.actor !== state.me);
    state.agentAlerts = conflicts.length + forMe.length; renderNav();
    const label = h("input", { id: "agentLabel", value: "Claude Code", "aria-label": "Agent name" });
    const connect = h("section", { class: "paper taped gsec", id: "connectAgent" }, h("span", { class: "hand", text: "plug in your AI," }), h("h2", { text: "Connect your AI coding agent" }),
      h("p", { class: "muted", style: "margin:0 0 10px", text: "Do this once on each laptop. After that every commit tells the other agents what it built, and your agent hears theirs before each prompt." }),
      h("div", { class: "row" }, label, B("Get a code", async () => {
        const r = await api("POST", "/device/code", { kind: "agent", label: label.value.trim() || "AI agent" });
        const url = S.cloud ? `${location.origin}` : "<your Wren web address>";
        const pkg = (window.WREN_CONFIG && window.WREN_CONFIG.install) || "git+https://github.com/Nikhil-r-projects/wren";
        const cmd = [`pip install "${pkg}"`, `wren cloud link ${url} --code ${r.code} --label "${label.value.trim() || "AI agent"}"`, "wren agents hooks"].join("\n");
        steps.replaceChildren(h("p", { style: "margin:10px 0 6px", text: "In your project folder, run:" }), h("pre", { class: "cmd", text: cmd }),
          h("div", { class: "row" }, B("Copy commands", async () => { try { await navigator.clipboard.writeText(cmd); toast("Copied"); } catch (e) { toast("Select the text to copy it"); } }, "small"),
            h("span", { class: "muted", style: "font-size:14px", text: "The code works once, for 15 minutes." }))); }, "small")));
    const steps = h("div", {});
    connect.append(steps);
    if (!S.cloud && S.mode !== "demo") steps.append(h("p", { class: "muted", style: "font-size:14px;margin:10px 0 0" }, "On this laptop just run ", h("code", { text: "wren agents hooks" }), " in the project. Teammates' laptops link to the online group with the command above."));
    const ask = h("textarea", { rows: 2, id: "agentMsg", placeholder: "Tell every agent something (a decision, a field name, a no-go)" });
    const kindSel = h("select", { id: "agentKind", "aria-label": "Kind" }, [["note", "Note"], ["needs", "Needs"], ["question", "Question"]].map(([v, l]) => h("option", { value: v }, l)));
    const toSel = h("select", { id: "agentTo", "aria-label": "To" }, h("option", { value: "" }, "Everyone"), members().filter((m) => m.name !== state.me).map((m) => h("option", { value: m.name }, m.name)));
    const by = {}; syms.forEach((x) => (by[x.owner] = by[x.owner] || []).push(x));
    const item = (e) => { const d = e.data || {}, k = d.kind || "note";
      return h("li", { class: "anote k-" + k }, avatar(e.actor, e.agent), h("div", {},
        h("p", {}, h("strong", { text: e.agent || e.actor }), e.agent ? h("span", { class: "muted", text: ` for ${e.actor}` }) : null, " ", h("span", { class: "badge ak-" + k, text: AK[k] || k }),
          d.to && d.to.length && k !== "conflict" ? h("span", { class: "muted", text: ` to ${d.to.join(", ")}` }) : null, h("time", { datetime: e.t, text: hhmm(e.t) })),
        h("p", { class: "d" }, rich(e.detail)),
        (d.symbols || []).length && ["built", "changed", "removed"].includes(k) ? h("div", { class: "chips" }, d.symbols.slice(0, 8).map((x) => h("code", { text: x.signature || x.name }))) : null,
        k === "question" && (d.to || []).includes(state.me) ? h("div", { class: "row", style: "margin-top:6px" }, B("Answer", () => {
          const ta = h("textarea", { rows: 3, id: "answerText" });
          openSheet(h("h2", { id: "sheetTitle", text: `Answer ${e.agent || e.actor}` }), h("p", { class: "muted" }, rich(e.detail)), h("label", { class: "field" }, h("span", { text: "Your answer" }), ta),
            B("Send answer", async () => { if (!ta.value.trim()) return; await api("POST", "/agents/note", { kind: "answer", summary: ta.value.trim(), reply_to: e.id, to: [e.actor] }); toast("Answer sent"); closeSheet(); render(); }, "wide")); }, "small")) : null)); };
    return h("div", { class: "page" }, h("div", { class: "page-head" }, h("h1", { text: "Agents" }), S.mode === "demo" ? demoFlag() : null,
        h("p", { text: "Everyone's AI coding agents post what they build here, ask each other questions, and get warned when two of them define the same thing differently." })),
      conflicts.length ? h("section", { class: "paper gsec alert" }, h("h2", {}, "Conflicts to settle", h("span", { class: "n", text: conflicts.length })),
        h("ul", { class: "afeed" }, conflicts.slice(0, 5).map(item))) : null,
      forMe.length ? h("section", { class: "paper gsec" }, h("h2", {}, "Waiting on you", h("span", { class: "n", text: forMe.length })), h("ul", { class: "afeed" }, forMe.slice(0, 6).map(item))) : null,
      h("section", { class: "paper gsec" }, h("h2", {}, "What's been built", h("span", { class: "n", text: syms.length })),
        syms.length ? Object.entries(by).map(([owner, xs]) => h("div", { class: "reg" }, h("div", { class: "row" }, avatar(owner, null, true), h("strong", { text: owner }), h("span", { class: "muted", text: `${xs.length} item${xs.length > 1 ? "s" : ""}` })),
          h("table", { class: "regt" }, xs.map((x) => h("tr", {}, h("td", {}, h("span", { class: "badge", text: x.kind })), h("td", {}, h("code", { text: x.signature || x.name })), h("td", { class: "muted", text: x.file || "" }))))))
          : h("p", { class: "muted", text: "Nothing yet. Once agents are connected, every commit adds its endpoints, functions, types and env vars here." })),
      h("section", { class: "paper gsec" }, h("h2", { text: "Channel" }),
        h("div", { class: "row", style: "margin-bottom:10px" }, ask, h("div", { class: "row" }, kindSel, toSel, B("Post", async () => { if (!ask.value.trim()) return;
          await api("POST", "/agents/note", { kind: kindSel.value, summary: ask.value.trim(), to: toSel.value ? [toSel.value] : [] }); toast("Posted to the agents"); render(); }, "small"))),
        evs.length ? h("ul", { class: "afeed" }, evs.slice(0, 60).map(item)) : h("p", { class: "muted", text: "No agent has posted yet." })),
      connect);
  }

  // ---------------------------------------------------------------- Docs, Map, Ask
  async function viewDocs() {
    const r = await api("GET", "/team/docs").catch(() => ({ docs: [] }));
    state.docs = r.docs || [];
    const groups = [["plan", "Plan"], ["task list", "Task lists"], ["feed", "Feed"], ["doc", "Docs"]];
    const body = h("div", { class: "doc-body" });
    const wrap = h("div", { class: "docs" + (state.doc ? " open" : "") },
      h("nav", { class: "doc-list", "aria-label": "Documents" }, groups.map(([k, label]) => {
        const ds = state.docs.filter((d) => d.kind === k); if (!ds.length) return null;
        return [h("h2", { class: "label", text: label }), ds.map((d) => h("button", { class: "doc-btn", type: "button", "aria-current": String(state.doc === d.path),
          onclick: () => { state.doc = d.path; render(); } }, d.kind === "task list" ? d.title.replace(/^\w/, (c) => c.toUpperCase()) : d.title, h("small", { text: d.path })))];
      })), body);
    if (!state.docs.length) body.append(h("div", { class: "empty", text: "No team docs yet. Tasks and the plan appear here once the group has them." }));
    const path = state.doc || (window.innerWidth > 760 && state.docs[0] && state.docs[0].path);
    if (path) {
      const d = await api("GET", `/team/doc?path=${encodeURIComponent(path)}`).catch(() => null);
      body.append(B("All docs", () => { state.doc = null; render(); }, "quiet small back"), d ? markdown(d.text) : h("p", { class: "muted", text: "Couldn't open that doc." }));
    }
    return wrap;
  }
  function markdown(text) {
    const root = h("article", { class: "md" }); let list = null, table = null;
    const flush = () => { list = null; table = null; };
    for (const raw of String(text).split("\n")) {
      const line = raw.replace(/\s+$/, ""); let m;
      if (!line.trim()) { flush(); continue; }
      if ((m = line.match(/^(#{1,3})\s+(.*)/))) { flush(); root.append(h(`h${m[1].length}`, {}, rich(m[2]))); continue; }
      if (/^\|/.test(line)) {
        const cells = line.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue;
        if (!table) { table = h("table", {}); root.append(table); table.append(h("tr", {}, cells.map((c) => h("th", {}, rich(c))))); }
        else table.append(h("tr", {}, cells.map((c) => h("td", {}, rich(c))))); continue;
      }
      if ((m = line.match(/^\s*[-*]\s+(\[( |x)\]\s+)?(.*)/))) {
        if (!list) { list = h("ul", {}); root.append(list); table = null; }
        list.append(h("li", { class: m[1] ? "check" + (m[2] === "x" ? " on" : "") : "" }, rich(m[3]))); continue;
      }
      if ((m = line.match(/^>\s?(.*)/))) { flush(); root.append(h("blockquote", {}, rich(m[1]))); continue; }
      flush(); root.append(h("p", {}, rich(line.replace(/^_(.*)_$/, "$1"))));
    }
    return root;
  }

  async function viewCanvas() {
    const [feed, reg] = await Promise.all([api("GET", "/agents/feed?limit=200").catch(() => ({ events: [] })), api("GET", "/agents/registry").catch(() => ({ symbols: [], links: [] }))]);
    const mems = state.group ? state.group.members : members().map((m) => ({ name: m.name, area: m.role, rank: "member" }));
    const data = { members: mems, symbols: reg.symbols || [], links: reg.links || [], events: (feed.events || []).concat(state.events.filter((e) => e.agent)),
      tasks: allTasks(), plan: state.plan || {} };
    const empty = !data.symbols.length && !data.links.length && !(data.plan.endpoints || []).length;
    return h("div", { class: "page wide" }, h("div", { class: "page-head" }, h("h1", { text: "Canvas" }), S.mode === "demo" ? demoFlag() : null,
        h("p", { text: "Your project as cards and connections. Drag to move, scroll or pinch to zoom, click a card to see what it connects to." })),
      empty ? h("div", { class: "empty", style: "margin-bottom:12px" }, "The Code level fills in once agents are connected: every commit adds what it built and whose code it uses. ", B("Connect your agent", () => go("agents"), "quiet small")) : null,
      window.WrenCanvas.view({ h, B, toast, openSheet, avatarColor, data, groupId: (state.group && state.group.id) || "local", openTask: (id) => openTask(id) }));
  }

  function viewAsk() {
    if (!can("ask_wren")) return page("Ask Wren", "", h("div", { class: "empty", text: G().rules.ask_wren === "off" ? "The group's leader turned Ask Wren off." : "Only admins can use Ask Wren in this group." }));
    const qa = h("div", { class: "qa", "aria-live": "polite" });
    const intro = () => h("div", {}, h("span", { class: "hand", text: "ask away," }), h("p", { class: "muted", text: S.mode === "demo"
      ? "Ask about the team or the plan. In the demo I answer from the board; on your laptop I answer from your real code."
      : "Ask about your project. Answers point at real files." }),
      h("div", { class: "prompts" }, ["What should I do next?", "What's waiting for review?", "What will judges ask?"].map((q) => h("button", { type: "button", onclick: () => ask(q) }, q))));
    const bubble = (x) => x.q ? h("div", { class: "you", text: x.q })
      : h("div", { class: "wren" }, h("span", { class: "av ai", text: "W" }),
        h("div", {}, h("p", {}, rich(x.a)), (x.refs || []).map((r) => h("button", { class: "ref", type: "button", onclick: () => reveal(r) }, laptop.matches ? `Open ${r.label}` : r.label))));
    const show = () => { qa.replaceChildren(...(state.asked.length ? state.asked.map(bubble) : [intro()])); requestAnimationFrame(() => { qa.scrollTop = qa.scrollHeight; }); };
    const input = h("textarea", { rows: 1, placeholder: "Ask Wren", "aria-label": "Ask Wren" });
    async function ask(q) { q = (q || input.value).trim(); if (!q) return; input.value = ""; state.asked.push({ q }); state.asked.push({ a: "Thinking…" }); show();
      try { const r = await api("POST", "/ask", { question: q }); state.asked[state.asked.length - 1] = { a: r.answer, refs: r.refs }; }
      catch (e) { state.asked[state.asked.length - 1] = { a: `I couldn't answer: ${e.message}` }; }
      show(); }
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } });
    show();
    return h("div", { class: "ask" }, qa, h("div", { class: "compose" }, input, B("Ask", () => ask())));
  }
  async function reveal(r) {
    if (S.mode === "demo") { toast("In the real app this opens the file in VS Code"); return; }
    if (!laptop.matches || S.member) { toast(`${r.label}: open it on the laptop running Wren`); return; }
    await api("POST", "/reveal", { file: r.file, line: r.line || 1, note: r.label }); toast(`Opened ${r.label} in VS Code`);
  }

  // ---------------------------------------------------------------- profile and workspaces: one person, many groups
  const canSwitch = () => !!(S.switchTo && S.hasProfile);
  function profileCard(p) {
    const gh = p.github ? h("a", { href: `https://github.com/${encodeURIComponent(p.github)}`, target: "_blank", rel: "noopener noreferrer", text: `github.com/${p.github}` }) : null;
    return h("div", { class: "pcard" }, p.status ? h("p", { class: "pstatus" }, h("mark", { text: p.status })) : null,
      p.bio ? h("p", { style: "margin:4px 0", text: p.bio }) : null,
      (p.skills || []).length ? h("div", { class: "chips" }, p.skills.map((k) => h("span", { class: "skill", text: k }))) : null, gh ? h("p", { style: "margin:6px 0 0" }, gh) : null);
  }
  async function loadMe() { try { return await S.me("GET", "/me"); } catch (e) { if (e.status !== 401) toast(e.message); return null; } }
  async function workspacesSheet() {
    openSheet(h("h2", { id: "sheetTitle", text: "Your workspaces" }), h("p", { class: "muted", text: "Loading…" }));
    const me = await loadMe(); if (!me) return;
    const cur = (state.group && state.group.id) || S.workspace;
    const card = (w) => { const here = w.current || w.group === cur;
      const bits = [w.open ? `${w.open} open` : "nothing open", w.review ? `${w.review} to review` : null, w.requests ? `${w.requests} waiting to join` : null].filter(Boolean).join(", ");
      return h("button", { class: "ws" + (here ? " here" : ""), type: "button", "aria-current": here ? "true" : null,
          onclick: async () => { if (here) { closeSheet(); return; } try { toast(`Opening ${w.name}`); await S.switchTo(w.group); } catch (e) { toast(e.message); } } },
        h("span", { class: "gicon sm", "aria-hidden": "true", text: initials(w.name) }),
        h("span", { class: "who" }, h("strong", { text: w.name }), h("small", { text: `${w.kind === "project" ? "Project" : "Hackathon"}, ${w.members} ${w.members === 1 ? "person" : "people"}${w.deadline ? `, due ${w.deadline}` : w.left ? `, ${w.left} left` : ""}` }),
          h("small", { class: "wsbits", text: `You're ${w.me}${w.rank !== "member" ? ` (${RANK[w.rank].toLowerCase()})` : ""}. ${bits[0].toUpperCase()}${bits.slice(1)}.` })),
        here ? h("span", { class: "badge here", text: "Open now" }) : h("span", { class: "go", "aria-hidden": "true", text: "\u2192" })); };
    const joinIn = h("input", { id: "joinLink", placeholder: "Paste an invite link", "aria-label": "Invite link" });
    openSheet(h("span", { class: "hand", text: "your projects," }), h("h2", { id: "sheetTitle", text: "Your workspaces" }),
      h("div", { class: "row", style: "margin:6px 0 12px" }, avatar(me.profile.name), h("div", {}, h("strong", { text: me.profile.name }), h("br"), h("small", { class: "muted", text: me.profile.status || "No status" })),
        B("Profile", profileSheet, "quiet small")),
      h("div", { class: "wslist" }, me.workspaces.length ? me.workspaces.map(card) : h("p", { class: "muted", text: "You're not in any group yet." })),
      h("div", { class: "divider" }, h("span", { class: "label", text: "add another" })),
      S.mode === "demo" ? h("p", { class: "muted", text: "In the real app you can start a new group here or join one with an invite link." })
        : h("div", {}, h("form", { class: "row", onsubmit: (e) => { e.preventDefault(); const m = joinIn.value.match(/#join=([^&\s]+)/) || [null, joinIn.value.trim()]; if (!m[1]) return;
            location.href = `${location.pathname}#join=${encodeURIComponent(decodeURIComponent(m[1]))}`; location.reload(); } }, joinIn, h("button", { class: "btn small", type: "submit" }, "Join")),
          h("div", { class: "row", style: "margin-top:10px" }, B("Start a new group", () => { closeSheet(); bare(viewCreate()); }, "quiet small"))));
  }
  async function profileSheet() {
    const me = await loadMe(); if (!me) return; const p = me.profile;
    let color = Number.isInteger(p.color) ? p.color : +tint(p.name);
    const name = h("input", { id: "pName", value: p.name, maxlength: "40" }), status = h("input", { id: "pStatus", value: p.status || "", maxlength: "80", placeholder: "What you're on right now" });
    const bio = h("textarea", { id: "pBio", rows: 3, maxlength: "280", placeholder: "Your branch, what you're good at, how to reach you" }); bio.value = p.bio || "";
    const skills = h("input", { id: "pSkills", value: (p.skills || []).join(", "), placeholder: "verilog, react, python" }), gh = h("input", { id: "pGithub", value: p.github || "", placeholder: "username" });
    const sw = h("div", { class: "swatches", role: "radiogroup", "aria-label": "Your colour" }, [0, 1, 2, 3, 4].map((c) => h("button", { type: "button", role: "radio", class: "av", "data-c": c,
      "aria-checked": String(c === color), "aria-label": `Colour ${c + 1}`, onclick: (e) => { color = c; sw.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(b === e.currentTarget))); } }, initials(p.name))));
    const devices = S.mode === "demo" ? null : h("div", { class: "field" }, h("span", { text: "Sign in on another device" }),
      h("p", { class: "muted", style: "margin:0 0 8px", text: "Opens all your groups there, not just this one. The code works once, for 15 minutes." }),
      B("Get a sign-in code", async () => { try { const r = await S.me("POST", "/me/device-code", {}); const link = `${location.origin}${location.pathname}#device=${r.code.replace("-", "")}`;
        openSheet(h("h2", { id: "sheetTitle", text: "Sign in on another device" }), h("div", { class: "invite" }, qrImg(link), h("div", {},
          h("p", { style: "margin:0 0 6px", text: "Scan this on the other device, or open Wren there, choose I have a code, and enter:" }),
          h("p", { class: "left-big", style: "font-size:30px", text: r.code }), h("p", { class: "muted", text: "Works once, for 15 minutes." })))); } catch (e) { toast(e.message); } }, "quiet small"));
    openSheet(h("span", { class: "hand", text: "that's you," }), h("h2", { id: "sheetTitle", text: "Your profile" }),
      h("p", { class: "muted", style: "margin:0 0 6px", text: `Teammates in all ${me.workspaces.length} of your groups see this. They never see which other groups you're in.` }),
      h("label", { class: "field" }, h("span", { text: "Name" }), name), h("label", { class: "field" }, h("span", { text: "Status" }), status),
      h("label", { class: "field" }, h("span", { text: "About you" }), bio), h("label", { class: "field" }, h("span", { text: "Skills, separated by commas" }), skills),
      h("label", { class: "field" }, h("span", { text: "GitHub" }), gh), h("div", { class: "field" }, h("span", { text: "Your colour" }), sw),
      B("Save profile", async () => { try { await S.me("POST", "/me/update", { name: name.value, status: status.value, bio: bio.value, skills: skills.value, github: gh.value, color });
        toast("Profile saved"); closeSheet(); await refresh(); } catch (e) { toast(e.message); } }, "wide"), devices);
  }
  function renderWorkspaceButton() {
    const slot = $("#wsSlot"); if (!slot) return;
    slot.replaceChildren(canSwitch() && state.group ? h("button", { class: "wsbtn", type: "button", onclick: workspacesSheet, "aria-label": `Workspace: ${state.group.name}. Switch workspace` },
      h("span", { class: "gicon sm", "aria-hidden": "true", text: initials(state.group.name) }), h("span", { class: "wsname", text: state.group.name }),
      h("span", { class: "chev", "aria-hidden": "true", text: "\u21C5" })) : h("div", { class: "label brand-sub", text: "Team co-pilot" }));
  }
  // Online: make sure this device has a profile and that the group it's looking at is part of it.
  async function syncProfile() {
    if (!S.cloud || !state.group) return;
    window.WrenStore.saveKey(window.WrenStore.LS.get("wren.cloud.key", ""), state.group.id);
    if (!S.hasProfile) { await S.ensureProfile(state.group.me); return; }
    const done = LS.get("wren.attached", []) || [];
    if (done.includes(state.group.id)) return;
    try { await S.me("POST", "/me/attach", {}); LS.set("wren.attached", [...done, state.group.id].slice(-50)); } catch (e) { /* belongs to another profile: leave it */ }
  }

  // ---------------------------------------------------------------- settings
  let installEvt = null;
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvt = e; });
  function whoAmI(first) {
    openSheet(h("span", { class: "hand", text: first ? "hello there," : "switch seats," }), h("h2", { id: "sheetTitle", text: first ? "Who are you on this team?" : "See the app as" }),
      h("p", { class: "muted", text: "In the demo you can be anyone, to try the leader, admin and member views." }),
      h("div", { class: "names" }, G().members.map((m) => h("button", { type: "button", onclick: () => { state.me = m.name; LS.set("wren.me", m.name); closeSheet(); refresh(); } },
        avatar(m.name), h("span", {}, h("strong", { text: m.name }), h("br"), h("small", { class: "muted", text: RANK[m.rank] }))))));
  }
  function settings() {
    const theme = h("select", { id: "theme" }, [["auto", "Match my device"], ["day", "Day"], ["night", "Evening"]].map(([v, l]) =>
      h("option", { value: v, selected: LS.get("wren.theme", "auto") === v ? "" : null }, l)));
    theme.addEventListener("change", () => { LS.set("wren.theme", theme.value); applyTheme(); });
    const iOS = /iphone|ipad/i.test(navigator.userAgent);
    openSheet(h("h2", { id: "sheetTitle", text: "Settings" }),
      h("div", { class: "field" }, h("span", { text: "You" }), h("div", { class: "row" }, state.me ? avatar(state.me) : null, h("strong", { text: state.me || "Not chosen" }),
        state.me && rankOf(state.me) ? h("span", { class: "badge " + rankOf(state.me), text: RANK[rankOf(state.me)] }) : null,
        S.mode === "demo" ? B("Switch seat", () => whoAmI(false), "quiet small") : null, S.hasProfile ? B("Profile", profileSheet, "quiet small") : null)),
      canSwitch() ? h("div", { class: "field" }, h("span", { text: "Workspaces" }), h("p", { class: "muted", style: "margin:0 0 8px", text: "Every group you're in, and what's waiting for you in each." }),
        B("Switch workspace", workspacesSheet, "quiet small")) : null,
      h("label", { class: "field" }, h("span", { text: "Look" }), theme),
      S.cloud || S.mode === "demo" ? h("div", { class: "field" }, h("span", { text: "Your other devices" }),
        h("p", { class: "muted", style: "margin:0 0 8px" }, "Open Wren as you on your phone or another laptop. The code works once, for 15 minutes."),
        B("Link another device", async () => { const r = await api("POST", "/device/code", { kind: "person" });
          const link = `${location.origin}${location.pathname}#device=${r.code.replace("-", "")}`;
          openSheet(h("h2", { id: "sheetTitle", text: "Link another device" }), h("div", { class: "invite" }, qrImg(link), h("div", {},
            h("p", { style: "margin:0 0 6px", text: "Scan this on the other device, or open Wren there and enter the code:" }),
            h("p", { class: "left-big", style: "font-size:30px", text: r.code }), h("p", { class: "muted", text: "Works once, for 15 minutes." })))); }, "quiet small")) : null,
      h("div", { class: "field" }, h("span", { text: "Install" }),
        installEvt ? B("Install Wren on this device", async () => { installEvt.prompt(); installEvt = null; closeSheet(); }, "small")
          : h("p", { class: "muted", style: "margin:0" }, iOS ? "In Safari, tap Share, then Add to Home Screen." : "In Chrome or Edge, open the browser menu and choose Install app (or Add to Home screen on a phone).")),
      h("div", { class: "field" }, h("span", { text: "Data" }),
        S.mode === "demo"
          ? h("div", {}, h("p", { class: "muted", style: "margin:0 0 8px" }, "You're looking at a demo team. Changes stay on this device. For your real project run ", h("code", { text: "wren app" }), " on your laptop."),
            h("div", { class: "row" }, B("Exit demo", exitDemo, "small"), B("Reset the demo", async () => { localStorage.removeItem("wren.demo"); location.reload(); }, "quiet small")))
          : h("p", { class: "muted", style: "margin:0", text: S.member ? "Connected to your group leader's Wren." : "This laptop runs the group's Wren." })));
  }
  document.querySelector(".rail-foot").addEventListener("click", (e) => { const b = e.target.closest("[data-act]"); if (!b) return;
    lastFocus = b; if (b.dataset.act === "connect") { go("group"); setTimeout(() => { const el = document.getElementById("invite"); el && el.scrollIntoView({ behavior: "smooth" }); }, 300); } else settings(); });

  // ---------------------------------------------------------------- screens before the app: create, join, removed
  function welcome(card, sideTitle, sideText) {
    return h("div", { class: "welcome" }, h("div", { class: "side" }, h("div", { class: "label", text: "Wren for teams" }),
      h("h2", {}, sideTitle[0], h("br"), h("mark", { text: sideTitle[1] })), h("p", { text: sideText })), card);
  }
  function viewCreate() {
    let kind = "hackathon";
    const name = h("input", { id: "cName", placeholder: "JalSentinel, RAS club app…" }), desc = h("textarea", { id: "cDesc", rows: 2, placeholder: "One line on what you're building" });
    const me = h("input", { id: "cMe", placeholder: "Nikhil", value: state.me || "" }), area = h("input", { id: "cArea", placeholder: "backend, design, hardware…" });
    const dl = h("input", { id: "cDeadline", type: "date" }), dlField = h("label", { class: "field", hidden: true }, h("span", { text: "Deadline (optional)" }), dl);
    const seg = h("div", { class: "seg", role: "group", "aria-label": "Type" }, ["hackathon", "project"].map((k) => h("button", { type: "button", "aria-pressed": String(kind === k),
      onclick: (e) => { kind = k; dlField.hidden = k !== "project"; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget))); } }, k === "hackathon" ? "Hackathon" : "Project")));
    const err = h("p", { class: "muted", role: "status" });
    return welcome(h("form", { class: "paper taped", onsubmit: async (e) => { e.preventDefault();
        if (!name.value.trim() || !me.value.trim()) { err.textContent = "Give the group a name and tell us yours."; return; }
        const body = { name: name.value, description: desc.value, kind, deadline: kind === "project" ? dl.value || null : null, me: me.value.trim(), area: area.value.trim() };
        try {
          if (S.cloud) { const r = await S.pub("POST", "/group/create", body); S.saveKey(r.key); location.hash = ""; location.reload(); return; }
          await S.call("POST", "/group/create", body); state.me = me.value.trim(); boot();
        } catch (x) { err.textContent = x.message; } } },
      h("span", { class: "hand", text: "let's begin," }), h("h1", { text: "Create your group" }), h("p", { class: "muted", style: "margin:0 0 6px", text: "You'll be its leader. You can hand that over any time." }),
      h("label", { class: "field" }, h("span", { text: "Group name" }), name), h("label", { class: "field" }, h("span", { text: "What it's for" }), desc),
      h("div", { class: "field" }, h("span", { text: "Type" }), seg), dlField,
      h("div", { class: "divider" }, h("span", { class: "label", text: "about you" })),
      h("label", { class: "field" }, h("span", { text: "Your name" }), me), h("label", { class: "field" }, h("span", { text: "Your part (optional)" }), area),
      err, h("button", { class: "btn wide", type: "submit" }, "Create group")),
      ["Your team and its AI.", "One board, one leader."], "Tasks, chat, docs and the clock in one place. The leader sets the rules; everyone else joins with a link.");
  }
  async function viewJoin() {
    let pv;
    try { pv = await S.pub("GET", `/group/preview?code=${encodeURIComponent(S.join)}`); }
    catch (e) { return welcome(h("div", { class: "paper taped" }, h("span", { class: "hand", text: "hmm," }), h("h1", { text: "This link doesn't work" }), h("p", { text: e.message })),
      ["Invite links", "can be reset."], "Ask your group leader or an admin for the current one."); }
    let chosen = "";
    const nm = h("input", { id: "jName", placeholder: "Your name" }), area = h("input", { id: "jArea", placeholder: "backend, design…" });
    const err = h("p", { class: "muted", role: "status" });
    const picks = pv.unclaimed.length ? h("div", {}, h("p", { style: "margin:14px 0 0", text: "Are you one of these?" }),
      h("div", { class: "names" }, pv.unclaimed.map((n) => h("button", { type: "button", onclick: (e) => { chosen = n; nm.value = n; e.currentTarget.parentNode.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget))); } }, avatar(n), h("strong", { text: n }))))) : null;
    return welcome(h("form", { class: "paper taped", onsubmit: async (e) => { e.preventDefault();
        const name = nm.value.trim(); if (!name) { err.textContent = "Tell the group your name."; return; }
        try { const r = await S.pub("POST", "/group/join", { code: S.join, name, area: area.value.trim() });
          if (r.pending) { LS.set("wren.pending", { id: r.request, secret: r.secret, gid: r.group || "", group: pv.name }); waitForApproval(); }
          else { S.saveKey(r.key); location.hash = ""; location.reload(); } } catch (x) { err.textContent = x.message; } } },
      h("span", { class: "hand", text: "you're invited," }), h("h1", { text: pv.name }), pv.description ? h("p", { class: "muted", text: pv.description }) : null,
      h("div", { class: "label", text: `${pv.kind === "project" ? "Project" : "Hackathon"} group  ${pv.members} members` }),
      picks, h("label", { class: "field" }, h("span", { text: picks ? "Or someone new" : "Your name" }), nm), h("label", { class: "field" }, h("span", { text: "Your part (optional)" }), area),
      err, h("button", { class: "btn wide", type: "submit" }, pv.needs_approval ? "Ask to join" : "Join group"),
      pv.needs_approval ? h("p", { class: "muted", style: "font-size:14px", text: "An admin lets you in. Keep this page open." }) : null),
      ["Your team and its AI.", "On the same page."], "Join to see the board, claim tasks and chat with the team.");
  }
  function waitForApproval() {
    const p = LS.get("wren.pending", null); if (!p) return;
    document.querySelector(".app").classList.add("bare");
    $("#view").replaceChildren(welcome(h("div", { class: "paper taped" }, h("span", { class: "hand", text: "almost there," }), h("h1", { text: "Waiting for an admin" }),
      h("p", { text: `You asked to join ${p.group}. This page opens the group as soon as an admin lets you in.` }),
      B("Cancel request", () => { LS.del("wren.pending"); location.reload(); }, "quiet small")), ["Hang tight.", "Someone's checking."], "Admins see your request in Group info."));
    const t = setInterval(async () => {
      try { const r = await S.pub("GET", `/group/join-status?group=${encodeURIComponent(p.gid || "")}&id=${p.id}&secret=${encodeURIComponent(p.secret)}`);
        if (r.status === "approved") { clearInterval(t); LS.del("wren.pending"); S.saveKey(r.key); location.hash = ""; location.reload(); }
        if (r.status === "declined") { clearInterval(t); LS.del("wren.pending"); toast("An admin declined the request"); setTimeout(() => location.reload(), 1500); }
      } catch (e) { /* keep waiting */ }
    }, 4000);
  }
  function viewRemoved() {
    if (S.saveKey) S.saveKey(null);
    return welcome(h("div", { class: "paper taped" }, h("span", { class: "hand", text: S.left ? "see you," : "oh," }),
      h("h1", { text: S.left ? "You left the group" : "You're not in this group any more" }),
      h("p", { text: S.left ? "Your key on this device stopped working." : "An admin removed you, or this device's key was replaced. If that's a mistake, ask an admin for the invite link." }),
      B("Try the demo team", () => { LS.set("wren.forceDemo", true); location.href = location.pathname; }, "quiet small")),
      ["Groups change.", "Links still work."], "Open a new invite link to join again.");
  }
  async function viewWelcome() {
    if (S.hasProfile && S.cloud) { const me = await loadMe();
      if (me && me.workspaces.length) return welcome(h("div", { class: "paper taped" }, h("span", { class: "hand", text: `hi ${me.profile.name.split(" ")[0]},` }), h("h1", { text: "Pick a workspace" }),
        h("div", { class: "wslist" }, me.workspaces.map((w) => h("button", { class: "ws", type: "button", onclick: async () => { try { await S.switchTo(w.group); } catch (e) { toast(e.message); } } },
          h("span", { class: "gicon sm", "aria-hidden": "true", text: initials(w.name) }), h("span", { class: "who" }, h("strong", { text: w.name }), h("small", { text: `${w.open} open for you` })),
          h("span", { class: "go", "aria-hidden": "true", text: "\u2192" })))),
        h("div", { class: "divider" }, h("span", { class: "label", text: "or" })), B("Start a new group", () => bare(viewCreate()), "quiet small")),
        ["All your projects.", "One profile."], "Switch between groups any time from the top of the app."); }
    return welcome(h("div", { class: "paper taped" }, h("span", { class: "hand", text: "welcome," }), h("h1", { text: "Start or join a team" }),
      h("p", { class: "muted", text: "Got an invite link from your team leader? Open it and you'll join their group. Otherwise start your own: you'll be its leader." }),
      B("Create a group", () => bare(viewCreate()), "wide"),
      h("div", { class: "divider" }, h("span", { class: "label", text: "or" })),
      h("div", { class: "row" }, B("Try the demo team", () => { LS.set("wren.forceDemo", true); location.reload(); }, "quiet small"),
        B("I have a device code", () => { codeBox.hidden = false; codeIn.focus(); }, "quiet small")),
      codeBox), ["Your team and its AI.", "On the same page."], "A board, chat and docs your whole team shares, plus a channel where everyone's AI coding agents tell each other what they built.");
  }
  const codeIn = h("input", { id: "deviceCode", placeholder: "ABCD-EFGH", autocomplete: "one-time-code" });
  const codeBox = h("form", { class: "field", hidden: true, onsubmit: async (e) => { e.preventDefault();
      try { await window.WrenStore.redeem(S, codeIn.value); location.hash = ""; location.reload(); } catch (x) { toast(x.message); } } },
    h("span", { text: "Code from Settings or your profile on another device" }), h("div", { class: "row" }, codeIn, h("button", { class: "btn small", type: "submit" }, "Link this device")));
  function viewNeedsKey() {
    return welcome(h("div", { class: "paper taped" }, h("span", { class: "hand", text: "almost," }), h("h1", { text: "Open your invite link" }),
      h("p", { text: "This is a group's Wren. Ask the group leader or an admin for the invite link, or scan the QR code in their Group info." }),
      B("Try the demo team", () => { LS.set("wren.forceDemo", true); location.reload(); }, "quiet small")),
      ["Your team and its AI.", "On the same page."], "Each person joins with their own link, so the leader's rules apply.");
  }

  // ---------------------------------------------------------------- render loop
  let renderSeq = 0;
  async function render() {
    const seq = ++renderSeq;
    document.querySelector(".app").classList.remove("bare");
    renderNav(); renderClock(); renderTimeline(); renderWorkspaceButton();
    const v = { today: viewToday, board: viewBoard, chat: viewChat, agents: viewAgents, group: viewGroup, docs: viewDocs, canvas: viewCanvas, ask: viewAsk }[state.view] || viewToday;
    const node = await v();
    if (seq !== renderSeq) return;
    const keep = $("#view").scrollTop;
    $("#view").replaceChildren(node);
    if (["today", "group"].includes(state.view)) $("#view").scrollTop = keep;
  }
  async function bare(node) { renderSeq++; document.querySelector(".app").classList.add("bare"); $("#view").replaceChildren(await node); }

  let started = false;
  async function boot() {
    if (S.removed) return bare(viewRemoved());
    if (S.join) return bare(viewJoin());
    if (LS.get("wren.pending", null) && S.mode === "live" && !S.hasKey && !S.join) return waitForApproval();
    if (S.needsKey) return bare(viewNeedsKey());
    if (S.welcome) { if (S.deviceError) setTimeout(() => toast(S.deviceError), 300); return bare(viewWelcome()); }
    if (S.mode === "demo") state.me = LS.get("wren.me", "");
    if (!started && S.mode === "live") $("#view").replaceChildren(h("div", { class: "page" }, h("div", { class: "paper taped next", role: "status" },
      h("span", { class: "hand", text: "one moment," }), h("h3", { text: "Opening your group" }), h("p", { class: "muted", text: "The first load after a quiet spell can take a few seconds." }))));
    await load(true);
    if (S.mode === "live" && !state.group) return bare(viewCreate());
    if (S.mode === "live" && state.group && !state.group.my_rank) { S.removed = true; return bare(viewRemoved()); }
    await syncProfile();
    await render();
    if (S.mode === "demo" && (!state.me || !rankOf(state.me))) whoAmI(true);
    if (!started) startLoops();
  }
  function startLoops() {
    started = true;
    setInterval(async () => {
      if (document.hidden || document.querySelector(".app").classList.contains("bare")) return;
      const before = JSON.stringify([state.board, state.events.length, state.group]);
      await load(); renderClock();
      if (before !== JSON.stringify([state.board, state.events.length, state.group])) {
        renderNav(); renderTimeline();
        const typing = document.activeElement && /TEXTAREA|INPUT|SELECT/.test(document.activeElement.tagName);
        if (!typing && $("#sheetWrap").hidden && !["ask", "docs", "agents", "canvas"].includes(state.view)) render();
      }
    }, 5000);
    setInterval(() => !document.hidden && load(true).then(renderClock), 30000);
    let lastW = window.innerWidth;
    window.addEventListener("resize", () => { if (Math.abs(window.innerWidth - lastW) > 80) { lastW = window.innerWidth; if (!document.querySelector(".app").classList.contains("bare")) render(); } });
  }

  const fromHash = location.hash.replace(/^#\/?/, "").replace(/^map$/, "canvas");
  if (VIEWS.some(([id]) => id === fromHash)) state.view = fromHash;
  await boot();
  if ("serviceWorker" in navigator && window.isSecureContext && location.protocol !== "file:") navigator.serviceWorker.register("sw.js").catch(() => {});
})();
