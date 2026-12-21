/* Wren app — one page for laptop and phone. Views: Today, Board, Chat, Docs, Map, Ask. */
(async function () {
  "use strict";
  const { LS, STATUSES } = window.WrenStore;
  let S = await window.WrenStore.connect();

  const LABEL = { todo: "To do", doing: "In progress", review: "In review", done: "Done" };
  const DONE_TOAST = { claim: "Claimed", doing: "Moved to In progress", review: "Sent for review", done: "Marked done", todo: "Put back in To do" };
  const state = { plan: null, board: { todo: [], doing: [], review: [], done: [] }, events: [], me: LS.get("wren.me", ""),
    view: "today", chan: "general", doc: null, docs: [], asked: [], lastEventKey: "" };

  // ---------------------------------------------------------------- small DOM helpers (text only, never innerHTML for data)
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
  const $ = (s) => document.querySelector(s);
  const NS = "http://www.w3.org/2000/svg";
  function s(tag, attrs, ...kids) { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    kids.flat().forEach((k) => k != null && e.append(k.nodeType ? k : document.createTextNode(String(k)))); return e; }
  // inline `code` and **bold**, safely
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
  const avatar = (name, agent, small) => agent
    ? h("span", { class: "av ai" + (small ? " sm" : ""), title: `${agent} (AI agent for ${name})`, text: "AI" })
    : h("span", { class: "av" + (small ? " sm" : ""), "data-c": tint(name), title: name, text: initials(name) });
  const hhmm = (t) => (t || "").slice(11, 16);
  const ICONS = {
    today: "M4 11.5 12 5l8 6.5V20h-5v-5H9v5H4z",
    board: "M4 5h4.5v14H4zM9.75 5h4.5v9h-4.5zM15.5 5H20v6h-4.5z",
    chat: "M4 5h16v11H9l-5 4z",
    docs: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
    map: "M5 6h5v4H5zM14 4h5v4h-5zM14 16h5v4h-5zM10 8h2v10h2M12 6h2",
    ask: "M12 3a8 8 0 1 0 4.5 14.6L21 20l-1.6-4.2A8 8 0 0 0 12 3zM9.5 9.5a2.5 2.5 0 1 1 3.3 2.4c-.6.2-.8.6-.8 1.1M12 15.6v.1",
  };
  const icon = (n) => s("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, s("path", { d: ICONS[n], fill: "none", stroke: "currentColor", "stroke-width": "1.8", "stroke-linejoin": "round", "stroke-linecap": "round" }));

  let toastTimer;
  function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("on"); clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("on"), 2600); }
  async function api(method, path, body) {
    try { return await S.call(method, path, body ? { me: state.me, ...body } : body); }
    catch (e) { toast(e.message); throw e; }
  }

  // ---------------------------------------------------------------- theme
  const applyTheme = () => { const t = LS.get("wren.theme", "auto"), r = document.documentElement;
    if (t !== "auto") r.dataset.theme = t; else if (r.dataset.theme === "night" || r.dataset.theme === "day") delete r.dataset.theme; };
  applyTheme();

  // ---------------------------------------------------------------- data
  async function load(full) {
    const tasks = [api("GET", "/team/board"), api("GET", "/team/activity?limit=80")];
    if (full || !state.plan) tasks.push(api("GET", "/team/plan"));
    const [board, act, plan] = await Promise.all(tasks).catch(() => [null, null, null]);
    if (board) state.board = board;
    if (act) state.events = act.events || [];
    if (plan) { state.plan = plan; if (!state.me && plan.me) { state.me = plan.me; LS.set("wren.me", plan.me); } }
    react();
  }
  const allTasks = () => STATUSES.flatMap((st) => state.board[st].map((t) => ({ ...t, status: st })));
  const taskById = (id) => allTasks().find((t) => t.id === id);
  const members = () => (state.plan && state.plan.members) || [];
  const holder = (t) => t.claimed_by || t.owner;
  // the owner reviews work someone else (or an agent) did; when the owner did it alone, any teammate can
  const waitingOnMe = () => !state.me ? [] : state.board.review.filter((t) =>
    t.owner === state.me ? (holder(t) !== state.me || !!t.agent) : (holder(t) === t.owner && !t.agent && holder(t) !== state.me));

  // ---------------------------------------------------------------- the tape-measure clock
  let mishti = null, perch = null;
  const laptop = window.matchMedia("(min-width: 1024px) and (pointer: fine)");
  function renderClock() {
    const c = $("#clock"); c.replaceChildren();
    const hk = state.plan && state.plan.hack;
    if (!hk) {
      c.append(h("div", { class: "no-clock" }, h("strong", { text: (state.plan && state.plan.idea) || "Wren" }),
        h("span", {}, "No hackathon clock yet. On the laptop run ", h("code", { text: "wren hack start 24" }), ".")));
      perch = null; return;
    }
    const total = hk.hours, el = Math.min(total, Math.max(0, (Date.now() / 1000 - hk.start) / 3600)), pct = (x) => `${(x / total) * 100}%`;
    c.append(h("div", { class: "clock-top" },
      h("span", { class: "left-big", text: hk.over ? "Time's up" : hk.left }), h("span", { class: "left-small", text: hk.over ? "submit what you have" : "left" }),
      h("span", { class: "milestone" }, "Now: ", h("b", { text: hk.milestone }), hk.milestone_due_in !== "now" ? ` (ends in ${hk.milestone_due_in})` : "")));
    const tape = h("div", { class: "tape", role: "img", "aria-label": `${hk.elapsed} gone of ${total} hours` }, h("div", { class: "tape-past", style: `width:${pct(el)}` }));
    const narrow = window.innerWidth < 640, every = total <= 12 ? 1 : narrow ? 6 : 2;
    for (let i = 0; i <= total * 2; i++) {
      const hr = i / 2, isHour = i % 2 === 0, label = isHour && hr % every === 0 && hr > 0 && hr < total;
      if (narrow && !isHour) continue;
      tape.append(h("i", { class: "tick" + (isHour ? " hour" : "") + (label ? " label" : ""), style: `left:${pct(hr)}` }, label ? h("span", { text: `${hr}h` }) : null));
    }
    (hk.plan || []).forEach(([w, task]) => { const [a, b] = w.replace("h", "").split("–").map(parseFloat);
      tape.append(h("span", { class: "ms" + (el >= a && el < b ? " now" : ""), style: `left:${pct(a)};width:${pct(b - a)}`, title: `${w}: ${task}`, text: task })); });
    tape.append(h("span", { class: "now-pin", style: `left:${pct(el)}`, "aria-hidden": "true" }));
    if (laptop.matches && window.Mishti) {
      if (!perch) { perch = h("div", { class: "perch", role: "button", tabindex: "0", "aria-label": "Mishti. Click to pet her." }); }
      perch.style.left = pct(el); tape.append(perch); c.classList.add("has-cat");
      if (!mishti) { mishti = window.Mishti.create(perch, {}); perch.addEventListener("click", () => mishti.pet());
        perch.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); mishti.pet(); } }); }
    } else { c.classList.remove("has-cat"); if (mishti) { mishti.destroy(); mishti = null; perch = null; } }
    c.append(tape, h("div", { class: "tape-room" }));
  }
  // Mishti follows the cursor with her eyes and reacts to the team (laptop only)
  window.addEventListener("pointermove", (e) => { if (!mishti || !perch) return; const r = perch.getBoundingClientRect();
    mishti.look((e.clientX - r.left - r.width / 2) / 400, (e.clientY - r.top - r.height / 2) / 300); });
  let idleTimer;
  function catMood(pose, ms) { if (!mishti) return; clearTimeout(idleTimer); mishti.pose(pose);
    idleTimer = setTimeout(() => { mishti && mishti.pose("sit"); idleTimer = setTimeout(() => mishti && mishti.pose("sleep"), 120000); }, ms || 2500); }
  function react() {
    const last = state.events[state.events.length - 1], key = last ? last.t + last.verb + (last.task || "") : "";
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
  const VIEWS = [["today", "Today"], ["board", "Board"], ["chat", "Chat"], ["docs", "Docs"], ["map", "Map"], ["ask", "Ask Wren"]];
  const PHONE = ["today", "board", "chat", "ask", "docs"];
  function renderNav() {
    const count = { today: waitingOnMe().length, board: state.board.review.length };
    const mk = (id, label) => h("button", { class: "nav", type: "button", "aria-current": state.view === id ? "page" : null, onclick: () => go(id) },
      icon(id), h("span", { text: id === "ask" && window.innerWidth < 1024 ? "Ask" : label }), count[id] ? h("span", { class: "count", text: count[id], "aria-label": `${count[id]} waiting` }) : null);
    $("#railLinks").replaceChildren(...VIEWS.map(([id, l]) => mk(id, l)));
    $("#tabbar").replaceChildren(...VIEWS.filter(([id]) => PHONE.includes(id)).map(([id, l]) => mk(id, l)));
  }
  function go(view, push = true) {
    state.view = view; if (push) { try { history.replaceState(null, "", `#${view}`); } catch (e) { /* sandboxed frames may refuse */ } }
    render(); $("#view").focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- timeline
  const VERB = { claimed: "claimed", doing: "started", review: "sent for review", done: "marked done", todo: "put back", comment: "commented on", post: "posted" };
  function eventLine(ev) {
    const who = ev.agent ? `${ev.agent}` : ev.actor;
    const p = h("p", {}, h("strong", { text: who }), ev.agent ? h("span", { class: "muted", text: ` for ${ev.actor}` }) : null, ` ${VERB[ev.verb] || ev.verb} `);
    if (ev.task) p.append(h("button", { class: "task-link", type: "button", onclick: () => openTask(ev.task), text: ev.task }));
    if (ev.channel) p.append(` in #${ev.channel}`);
    p.append(h("time", { datetime: ev.t, text: hhmm(ev.t) }));
    return h("li", {}, avatar(ev.actor, ev.agent), h("div", {}, p, ev.detail ? h("p", { class: "d" }, rich(ev.detail)) : null));
  }
  function timelineList(n) {
    const evs = state.events.slice(-n).reverse();
    return evs.length ? evs.map(eventLine) : [h("li", { class: "muted", text: "Nothing yet. Claim a task and it shows up here." })];
  }
  const renderTimeline = () => $("#timeline").replaceChildren(...timelineList(40));

  // ---------------------------------------------------------------- task actions
  async function act(id, status, note) {
    await api("POST", "/team/move", { task_id: id, status, note: note || "" });
    toast(`${DONE_TOAST[status]}: ${id}`); closeSheet(); await load(); await render();
  }
  function actionsFor(t) {
    const mine = holder(t) === state.me;
    if (t.status === "todo") return [h("button", { class: "btn", type: "button", onclick: () => act(t.id, "claim") }, "Claim it")];
    if (t.status === "doing") return mine
      ? [h("button", { class: "btn", type: "button", onclick: () => askNote(t, "review") }, "Send for review"),
         h("button", { class: "btn quiet", type: "button", onclick: () => act(t.id, "todo") }, "Put it back")]
      : [h("button", { class: "btn quiet", type: "button", onclick: () => act(t.id, "claim") }, `Take over from ${holder(t)}`)];
    if (t.status === "review") return [h("button", { class: "btn", type: "button", onclick: () => act(t.id, "done") }, "Looks good, mark done"),
      h("button", { class: "btn quiet", type: "button", onclick: () => askNote(t, "doing") }, "Needs work")];
    return [h("button", { class: "btn quiet", type: "button", onclick: () => act(t.id, "todo") }, "Reopen")];
  }
  function askNote(t, status) {
    const ta = h("textarea", { rows: 3, id: "note", placeholder: status === "review" ? "What changed, and how to check it" : "What needs fixing" });
    openSheet(h("h2", { id: "sheetTitle", text: status === "review" ? `Send ${t.id} for review` : `${t.id} needs work` }),
      h("label", { class: "field" }, h("span", { text: status === "review" ? "Note for the reviewer" : "What needs fixing" }), ta),
      h("div", { class: "row" }, h("button", { class: "btn", type: "button", onclick: async () => {
        const n = ta.value.trim(); if (status === "doing" && !n) { toast("Say what needs fixing first"); return; }
        if (status === "doing") await api("POST", "/team/comment", { task_id: t.id, text: n });
        act(t.id, status, n); } }, status === "review" ? "Send for review" : "Send back"),
      h("button", { class: "btn quiet", type: "button", onclick: () => openTask(t.id) }, "Cancel")));
    ta.focus();
  }
  function openTask(id) {
    const t = taskById(id); if (!t) { toast(`${id} isn't on the board any more`); return; }
    const i = STATUSES.indexOf(t.status);
    const thread = state.events.filter((e) => e.task === id);
    const ta = h("textarea", { rows: 2, placeholder: "Add a comment", "aria-label": "Comment" });
    openSheet(
      h("div", { class: "muted", text: `${t.id}, ${t.owner}'s task, due ${t.due.replace(/^by /, "by ")}` }),
      h("h2", { id: "sheetTitle", text: LABEL[t.status] }),
      h("div", { class: `steps st-${t.status}` }, STATUSES.map((st, k) => h("span", { class: k === i ? "on" : k < i ? "past" : "", text: LABEL[st] }))),
      h("p", { class: "do" }, rich(t.do)),
      t.status !== "todo" ? h("p", { class: "who" }, avatar(holder(t), t.agent, true), t.agent ? `${t.agent} is working on it for ${holder(t)}` : `${holder(t)} has it`) : null,
      h("div", { class: "row" }, actionsFor(t)),
      h("section", { class: "thread-mini" }, h("h3", { text: "Activity" }),
        h("ol", { class: "tl" }, thread.length ? thread.slice().reverse().map(eventLine) : h("li", { class: "muted", text: "No activity on this task yet." })),
        h("div", { class: "row" }, ta, h("button", { class: "btn small", type: "button", onclick: async () => {
          if (!ta.value.trim()) return; await api("POST", "/team/comment", { task_id: id, text: ta.value.trim() }); toast("Comment added"); await load(); await render(); openTask(id); } }, "Comment"))));
  }

  // ---------------------------------------------------------------- sheet
  let lastFocus = null;
  function openSheet(...kids) {
    lastFocus = lastFocus || document.activeElement;
    $("#sheet").replaceChildren(h("button", { class: "x", type: "button", "aria-label": "Close", "data-close": "", text: "✕" }), ...kids.flat(Infinity).filter((k) => k != null && k !== false));
    $("#sheetWrap").hidden = false;
    const f = $("#sheet").querySelector("button:not(.x), textarea, input"); (f || $("#sheet .x")).focus();
  }
  function closeSheet() { $("#sheetWrap").hidden = true; if (lastFocus) { lastFocus.focus && lastFocus.focus(); lastFocus = null; } }
  $("#sheetWrap").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#sheetWrap").hidden) closeSheet(); });

  // ---------------------------------------------------------------- views
  const page = (title, sub, ...kids) => h("div", { class: "page" }, h("div", { class: "page-head" }, h("h1", { text: title }),
    S.mode === "demo" ? h("span", { class: "mode-flag", text: "Demo team" }) : null, sub ? h("p", {}, sub) : null), ...kids);

  function viewToday() {
    const mine = allTasks().filter((t) => t.owner === state.me || holder(t) === state.me);
    const next = mine.find((t) => t.status === "doing" && holder(t) === state.me) || mine.find((t) => t.status === "todo");
    const hk = state.plan && state.plan.hack;
    const greet = state.me ? `${state.me}, here's your next move` : "Here's the team";
    const waiting = waitingOnMe();
    return page(greet, (state.plan && state.plan.idea) || "",
      next ? h("article", { class: "next" }, h("div", { class: "tid", text: `${next.id}, ${LABEL[next.status].toLowerCase()}` }),
        h("h3", {}, rich(next.do)), h("div", { class: "meta", text: `Due ${next.due}${hk ? `, ${hk.left} left overall` : ""}${next.agent ? `. ${next.agent} is on it with you.` : ""}` }),
        h("div", { class: "row" }, actionsFor(next), h("button", { class: "btn quiet", type: "button", onclick: () => openTask(next.id) }, "Details")))
        : h("div", { class: "empty" }, state.me ? "Nothing open with your name on it. Pick something from the board." : "Choose who you are in Settings to see your tasks.",
          " ", h("button", { class: "btn small quiet", type: "button", onclick: () => go("board") }, "Open the board")),
      h("h2", { class: "sec", text: waiting.length ? `Waiting on you (${waiting.length})` : "Waiting on you" }),
      waiting.length ? h("div", { class: "review-list" }, waiting.map((t) => h("div", { class: "rv" },
        h("div", {}, h("strong", { text: `${t.id} from ${t.agent ? `${t.agent} for ${holder(t)}` : holder(t)}` }), h("p", {}, rich(t.do))),
        h("button", { class: "btn small", type: "button", onclick: () => openTask(t.id) }, "Review"))))
        : h("p", { class: "muted", text: "Nobody is waiting on you right now." }),
      h("h2", { class: "sec", text: "Who's on what" }),
      h("div", { class: "crew" }, members().map((m) => {
        const doing = allTasks().filter((t) => t.status === "doing" && holder(t) === m.name);
        return h("div", { class: "mate" }, avatar(m.name), h("div", {}, h("strong", { text: `${m.name}${m.name === state.me ? " (you)" : ""}` }),
          h("p", {}, doing.length ? doing.map((t) => `${t.id}${t.agent ? ` with ${t.agent}` : ""}`).join(", ") : `Free, ${m.role}`)));
      })),
      h("section", { class: "today-tl" }, h("h2", { class: "sec", text: "Timeline" }), h("ol", { class: "tl" }, timelineList(12))));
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
    wrap.append(h("div", { class: "page", style: "padding-bottom:0" }, h("div", { class: "page-head", style: "margin-bottom:0" }, h("h1", { text: "Board" }),
      S.mode === "demo" ? h("span", { class: "mode-flag", text: "Demo team" }) : null,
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
    const chans = ["general", ...members().map((m) => m.role)];
    state.events.forEach((e) => e.channel && !chans.includes(e.channel) && chans.push(e.channel));
    const msgs = state.events.filter((e) => e.verb === "post" && (e.channel || "general") === state.chan);
    const list = h("div", { class: "msgs", "aria-live": "polite" }, msgs.length ? msgs.map((e) => h("div", { class: "msg" }, avatar(e.actor, e.agent),
      h("div", { class: "b" }, h("div", { class: "nm" }, e.agent ? `${e.agent}` : e.actor, e.agent ? h("small", { text: `for ${e.actor}` }) : null, h("small", { text: hhmm(e.t) })),
        h("p", {}, rich(e.detail)), e.task ? h("button", { class: "task-link", type: "button", onclick: () => openTask(e.task), text: e.task }) : null)))
      : h("p", { class: "muted", text: `No messages in #${state.chan} yet. Post a progress note so the team knows where you are.` }));
    const ta = h("textarea", { rows: 1, placeholder: `Message #${state.chan}`, "aria-label": `Message #${state.chan}` });
    const send = async () => { const text = ta.value.trim(); if (!text) return; ta.value = ""; await api("POST", "/team/post", { text, channel: state.chan }); await load(); await render(); };
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
    const view = h("div", { class: "chat" },
      h("nav", { class: "chans", "aria-label": "Channels" }, h("h2", { text: "Channels" }), chans.map((c) => h("button", { class: "chan", type: "button", "aria-current": String(c === state.chan),
        onclick: () => { state.chan = c; render(); } }, `#${c}`))),
      h("div", { class: "thread" }, list, h("div", { class: "compose" }, ta, h("button", { class: "btn", type: "button", onclick: send }, "Send"))));
    requestAnimationFrame(() => { list.scrollTop = list.scrollHeight; });
    return view;
  }

  async function viewDocs() {
    const r = await api("GET", "/team/docs").catch(() => ({ docs: [] }));
    state.docs = r.docs || [];
    const groups = [["plan", "Plan"], ["task list", "Task lists"], ["feed", "Feed"], ["doc", "Docs"]];
    const body = h("div", { class: "doc-body" });
    const wrap = h("div", { class: "docs" + (state.doc ? " open" : "") },
      h("nav", { class: "doc-list", "aria-label": "Documents" }, groups.map(([k, label]) => {
        const ds = state.docs.filter((d) => d.kind === k); if (!ds.length) return null;
        return [h("h2", { text: label }), ds.map((d) => h("button", { class: "doc-btn", type: "button", "aria-current": String(state.doc === d.path),
          onclick: () => { state.doc = d.path; render(); } }, d.kind === "task list" ? d.title.replace(/^\w/, (c) => c.toUpperCase()) : d.title, h("small", { text: d.path })))];
      })), body);
    if (!state.docs.length) body.append(h("div", { class: "empty", text: "No team docs yet. Run `wren team init` in your project and they appear here." }));
    const path = state.doc || (window.innerWidth > 760 && state.docs[0] && state.docs[0].path);
    if (path) {
      const d = await api("GET", `/team/doc?path=${encodeURIComponent(path)}`).catch(() => null);
      body.append(h("button", { class: "btn quiet small back", type: "button", onclick: () => { state.doc = null; render(); } }, "All docs"),
        d ? markdown(d.text) : h("p", { class: "muted", text: "Couldn't open that doc." }));
    }
    return wrap;
  }
  function markdown(text) {
    const root = h("article", { class: "md" }); let list = null, table = null;
    const flush = () => { list = null; table = null; };
    for (const raw of String(text).split("\n")) {
      const line = raw.replace(/\s+$/, "");
      let m;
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

  function viewMap() {
    const p = state.plan || {}, mods = p.modules || [], eps = p.endpoints || [];
    const legend = h("div", { class: "legend" }, h("span", {}, h("i", {}), "builds it"), h("span", {}, h("i", { class: "use" }), "calls it"));
    if (!mods.length) return page("Map", "", h("div", { class: "empty", text: "No team contract yet. Run `wren team init` to draw who owns what." }));
    const W = 900, rowM = 96, rowE = 58, H = Math.max(mods.length * rowM, eps.length * rowE) + 30;
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Which teammate builds and calls each endpoint" });
    const mY = (i) => 20 + i * ((H - 40) / mods.length) + ((H - 40) / mods.length - 76) / 2, eY = (i) => 20 + i * ((H - 40) / eps.length) + ((H - 40) / eps.length - 40) / 2;
    const modPos = {}; mods.forEach((m, i) => (modPos[m.name] = { x: 250, y: mY(i) + 38, lx: 30 }));
    const links = s("g", {});
    eps.forEach((e, i) => {
      const y = eY(i) + 20, x = 560, o = modPos[e.owner];
      if (o) links.append(s("path", { class: "own", d: `M${o.x} ${o.y - 8} C ${o.x + 150} ${o.y - 8}, ${x - 150} ${y - 4}, ${x} ${y - 4}` }));
      (e.consumers || []).filter((c) => c !== e.owner).forEach((c) => { const m = modPos[c]; if (m) links.append(s("path", { class: "use", d: `M${m.x} ${m.y + 10} C ${m.x + 150} ${m.y + 10}, ${x - 150} ${y + 6}, ${x} ${y + 6}` })); });
    });
    svg.append(links);
    mods.forEach((m, i) => svg.append(s("g", { class: "mod" }, s("rect", { x: 30, y: mY(i), width: 220, height: 76, rx: 4 }),
      s("text", { x: 46, y: mY(i) + 28, class: "t" }, `${m.owner}`), s("text", { x: 46, y: mY(i) + 49, class: "sub" }, m.name),
      s("text", { x: 46, y: mY(i) + 66, class: "sub" }, (m.paths || []).join(", ").slice(0, 28)))));
    eps.forEach((e, i) => svg.append(s("g", { class: "ep" }, s("rect", { x: 560, y: eY(i), width: 310, height: 40, rx: 3 }),
      s("text", { x: 574, y: eY(i) + 25, class: "meth", fill: e.method === "GET" ? "#8EC5FF" : "#F2A541" }, e.method),
      s("text", { x: 622, y: eY(i) + 25 }, e.path), s("title", {}, `${e.id}() — built by ${e.owner}, called by ${(e.consumers || []).join(", ")}`))));
    const list = h("div", { class: "map-list" }, h("h2", { class: "sec", text: "People" }), mods.map((m) => h("div", { class: "m" }, h("strong", { text: `${m.owner}, ${m.name}` }),
      h("p", { text: `Owns ${(m.paths || []).join(", ")}` }), h("p", { text: m.does || "" }))),
      h("h2", { class: "sec", text: "Endpoints" }), eps.map((e) => h("div", { class: "m" }, h("strong", {}, h("code", { text: `${e.method} ${e.path}` })),
        h("p", { text: `Built by ${(mods.find((m) => m.name === e.owner) || {}).owner || e.owner}, called by ${(e.consumers || []).join(" and ")}. Function: ${e.id}()` }))));
    return page("Map", "Who builds which endpoint, and who calls it. If two arrows cross on one endpoint, those people must talk before changing it.",
      legend, h("div", { class: "map" }, svg), list);
  }

  function viewAsk() {
    const qa = h("div", { class: "qa", "aria-live": "polite" });
    const intro = () => h("div", {}, h("p", { class: "muted", text: S.mode === "demo"
      ? "Ask about the team or the plan. In the demo I answer from the board; on your laptop I answer from your real code."
      : "Ask about your project. Answers point at real files." }),
      h("div", { class: "prompts" }, ["What should I do next?", "What's waiting for review?", "What will judges ask?"].map((q) =>
        h("button", { type: "button", onclick: () => ask(q) }, q))));
    const bubble = (x) => x.q ? h("div", { class: "you", text: x.q })
      : h("div", { class: "wren" }, h("span", { class: "av ai", text: "W" }),
        h("div", {}, h("p", {}, rich(x.a)), (x.refs || []).map((r) =>
          h("button", { class: "ref", type: "button", onclick: () => reveal(r) }, laptop.matches ? `Open ${r.label}` : r.label))));
    const show = () => {
      qa.replaceChildren(...(state.asked.length ? state.asked.map(bubble) : [intro()]));
      requestAnimationFrame(() => { qa.scrollTop = qa.scrollHeight; });
    };
    const input = h("textarea", { rows: 1, placeholder: "Ask Wren", "aria-label": "Ask Wren" });
    async function ask(q) { q = (q || input.value).trim(); if (!q) return; input.value = ""; state.asked.push({ q }); state.asked.push({ a: "Thinking…" }); show();
      try { const r = await api("POST", "/ask", { question: q }); state.asked[state.asked.length - 1] = { a: r.answer, refs: r.refs }; }
      catch (e) { state.asked[state.asked.length - 1] = { a: `I couldn't answer: ${e.message}` }; }
      show(); }
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } });
    show();
    return h("div", { class: "ask" }, qa, h("div", { class: "compose" }, input, h("button", { class: "btn", type: "button", onclick: () => ask() }, "Ask")));
  }
  async function reveal(r) {
    if (S.mode === "demo") { toast("In the real app this opens the file in VS Code"); return; }
    if (!laptop.matches) { toast(`${r.label} — open it on your laptop`); return; }
    await api("POST", "/reveal", { file: r.file, line: r.line || 1, note: r.label }); toast(`Opened ${r.label} in VS Code`);
  }

  // ---------------------------------------------------------------- settings, who am I, connect phone, install
  let installEvt = null;
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installEvt = e; });
  function whoAmI(first) {
    openSheet(h("h2", { id: "sheetTitle", text: first ? "Who are you on this team?" : "Switch person" }),
      h("p", { class: "muted", text: "Wren shows your tasks first and signs your messages with this name." }),
      h("div", { class: "names" }, members().map((m) => h("button", { type: "button", onclick: () => { state.me = m.name; LS.set("wren.me", m.name); closeSheet(); render(); } },
        avatar(m.name), h("span", {}, h("strong", { text: m.name }), h("br"), h("small", { class: "muted", text: m.role }))))));
  }
  function settings() {
    const theme = h("select", { id: "theme" }, [["auto", "Match my device"], ["night", "Night"], ["day", "Day"]].map(([v, l]) =>
      h("option", { value: v, selected: LS.get("wren.theme", "auto") === v ? "" : null }, l)));
    theme.addEventListener("change", () => { LS.set("wren.theme", theme.value); applyTheme(); });
    const iOS = /iphone|ipad/i.test(navigator.userAgent);
    openSheet(h("h2", { id: "sheetTitle", text: "Settings" }),
      h("div", { class: "field" }, h("span", { text: "You" }), h("div", { class: "row" }, state.me ? avatar(state.me) : null, h("strong", { text: state.me || "Not chosen" }),
        h("button", { class: "btn small quiet", type: "button", onclick: () => whoAmI(false) }, "Switch"))),
      h("label", { class: "field" }, h("span", { text: "Look" }), theme),
      h("div", { class: "field" }, h("span", { text: "Install" }),
        installEvt ? h("button", { class: "btn small", type: "button", onclick: async () => { installEvt.prompt(); installEvt = null; closeSheet(); } }, "Install Wren on this device")
          : h("p", { class: "muted", style: "margin:0" }, iOS ? "In Safari, tap Share, then Add to Home Screen." : "In Chrome or Edge, open the browser menu and choose Install app (or Add to Home screen on a phone).")),
      h("div", { class: "field" }, h("span", { text: "Data" }),
        S.mode === "demo"
          ? h("div", {}, h("p", { class: "muted", style: "margin:0 0 8px" }, "You're looking at a demo team. Changes stay on this device. To use your real project, run ", h("code", { text: "wren app" }), " on your laptop."),
            h("div", { class: "row" }, h("button", { class: "btn small quiet", type: "button", onclick: async () => { S.reset(); state.lastEventKey = ""; await load(true); closeSheet(); toast("Demo reset"); } }, "Reset the demo"),
              LS.get("wren.token", "") ? h("button", { class: "btn small quiet", type: "button", onclick: () => { LS.set("wren.forceDemo", false); location.reload(); } }, "Use my project") : null))
          : h("div", { class: "row" }, h("span", { class: "muted", text: "Connected to your Wren engine." }),
            h("button", { class: "btn small quiet", type: "button", onclick: () => { LS.set("wren.forceDemo", true); location.reload(); } }, "Try the demo team"))));
  }
  async function connectPhone() {
    const r = S.mode === "live" ? await api("GET", "/connect").catch(() => ({ urls: {} })) : { urls: {} };
    const urls = Object.entries(r.urls || {});
    const qr = (u) => { try { const q = window.qrcode(0, "M"); q.addData(u); q.make(); return h("div", { class: "qr" }, h("img", { src: q.createDataURL(6, 2), alt: "QR code for the phone link" })); } catch (e) { return null; } };
    openSheet(h("h2", { id: "sheetTitle", text: "Open Wren on your phone" }),
      urls.length ? urls.map(([k, u]) => h("div", { class: "field" }, h("span", { text: k === "wifi" ? "On the same Wi-Fi" : "From anywhere" }), qr(u),
        h("p", { class: "url", text: u.replace(/#t=.*/, "#t=…") }), h("p", { class: "muted", text: "Scan with the phone camera. The link carries your key, so share it only with your team." })))
        : h("div", {}, h("p", {}, "Phones can't see the app yet. On this laptop, stop Wren and run:"),
          h("p", {}, h("code", { text: "wren app --lan" }), " for phones on the same Wi-Fi, or"),
          h("p", {}, h("code", { text: "wren app --tunnel" }), " for an https link that works anywhere and installs like an app (needs free cloudflared)."),
          S.mode === "demo" ? h("p", { class: "muted", text: "This demo already works on a phone: open the same link there." }) : null));
  }
  document.querySelector(".rail-foot").addEventListener("click", (e) => { const b = e.target.closest("[data-act]"); if (!b) return;
    lastFocus = b; b.dataset.act === "connect" ? connectPhone() : settings(); });

  // ---------------------------------------------------------------- render loop
  let renderSeq = 0;
  async function render() {
    const seq = ++renderSeq;
    renderNav(); renderClock(); renderTimeline();
    const v = { today: viewToday, board: viewBoard, chat: viewChat, docs: viewDocs, map: viewMap, ask: viewAsk }[state.view] || viewToday;
    const node = await v();
    if (seq !== renderSeq) return;
    const keepScroll = $("#view").scrollTop;
    $("#view").replaceChildren(node);
    if (state.view === "today" || state.view === "map") $("#view").scrollTop = keepScroll;
  }
  // phone: Settings and Connect live at the bottom of Today
  const origToday = viewToday;
  function phoneFoot() { return h("div", { class: "row", style: "margin-top:28px" },
    h("button", { class: "btn quiet small", type: "button", onclick: settings }, "Settings"), h("button", { class: "btn quiet small", type: "button", onclick: () => go("map") }, "Team map")); }
  viewToday = function () { const p = origToday(); if (!window.matchMedia("(min-width:1024px)").matches) p.append(phoneFoot()); return p; }; // eslint-disable-line no-func-assign

  const fromHash = location.hash.replace(/^#\/?/, "");
  if (VIEWS.some(([id]) => id === fromHash)) state.view = fromHash;
  await load(true);
  await render();
  if (!state.me && members().length) whoAmI(true);

  // live updates: quick while visible, paused in the background; quiet re-render that keeps typing intact
  setInterval(async () => {
    if (document.hidden) return;
    const before = JSON.stringify([state.board, state.events.length]);
    await load(); renderClock();
    if (before !== JSON.stringify([state.board, state.events.length])) {
      renderNav(); renderTimeline();
      const typing = document.activeElement && /TEXTAREA|INPUT|SELECT/.test(document.activeElement.tagName);
      if (!typing && $("#sheetWrap").hidden && state.view !== "ask" && state.view !== "docs") render();
    }
  }, 5000);
  setInterval(() => !document.hidden && load(true).then(renderClock), 30000);
  let lastW = window.innerWidth;
  window.addEventListener("resize", () => { if (Math.abs(window.innerWidth - lastW) > 80) { lastW = window.innerWidth; render(); } });

  if ("serviceWorker" in navigator && window.isSecureContext && location.protocol !== "file:") navigator.serviceWorker.register("sw.js").catch(() => {});
})();
