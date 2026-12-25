/* Wren canvas: the project drawn as cards and connections, at four levels (Contract first) (after Co-DNA's architecture /
   function flow / logic flow diagrams), built from what Wren already knows: who is in the group, what each
   person's code declares (the agent registry), which file uses whose code (links found in commits), the API
   contract, and the task board. No AI call, so it costs nothing and is the same for everyone.

   Pan by dragging the paper, zoom with the wheel, pinch or the buttons, drag cards to arrange them (kept per
   device), click a card to see its connections. Copy as Mermaid, or download the picture as SVG. */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const LEVELS = [["contract", "Contract"], ["team", "Team"], ["code", "Code"], ["work", "Work"]];
  const ABOUT = {
    team: "Who is in the project, which parts of the code they own, and whose code they rely on.",
    code: "Each person's files and what they declare. An arrow means a file uses someone else's endpoint, function, type or table.",
    work: "Every task by status. An arrow means one task mentions another; a coloured edge marks code that belongs to someone else.",
    contract: "Every endpoint in the team's API contract, drawn by Wren from the plan, the code agents report and the task board. Nobody draws it; it moves on its own as work lands.",
  };
  const KIND_LABEL = { endpoint: "endpoint", function: "function", type: "type", component: "component", env: "env", table: "table", event: "event", file: "file", planned: "planned" };
  const STATUS = [["todo", "To do"], ["doing", "In progress"], ["review", "In review"], ["done", "Done"]];

  function s(tag, attrs, ...kids) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null && v !== false) e.setAttribute(k, v);
    kids.flat(Infinity).forEach((k) => k != null && k !== false && e.append(k.nodeType ? k : document.createTextNode(String(k))));
    return e;
  }
  const clip = (t, n) => { t = String(t || ""); return t.length > n ? t.slice(0, n - 1) + "…" : t; };
  const folderOf = (f) => { const p = String(f || "").split("/"); return p.length > 1 ? p[0] + "/" : "(root)"; };

  // ------------------------------------------------------------------ graphs
  // node: { id, kind, x, y, w, h, title, sub, owner, rows?: [{ id, text, kind, planned }], lane }
  // edge: { from, fromRow?, to, toRow?, kind, label }
  function teamGraph(d) {
    const people = d.members, nodes = [], edges = [];
    const owns = {}; d.symbols.forEach((x) => { const f = folderOf(x.file); (owns[x.owner] = owns[x.owner] || {})[f] = ((owns[x.owner] || {})[f] || 0) + 1; });
    (d.plan.modules || []).forEach((m) => (m.paths || []).forEach((p) => { const f = folderOf(p.endsWith("/") ? p + "x" : p); (owns[m.owner] = owns[m.owner] || {})[f] = (owns[m.owner] || {})[f] || 0; }));
    const agents = {}; d.events.forEach((e) => { if (e.agent) (agents[e.actor] = agents[e.actor] || new Set()).add(e.agent); });
    d.tasks.forEach((t) => { if (t.agent) (agents[t.claimed_by || t.owner] = agents[t.claimed_by || t.owner] || new Set()).add(t.agent); });
    const open = {}; d.tasks.forEach((t) => { if (t.status !== "done") { const who = t.claimed_by || t.owner; open[who] = (open[who] || 0) + 1; } });
    people.forEach((m, i) => nodes.push({ id: "p:" + m.name, kind: "person", lane: 0, x: 0, y: i * 132, w: 250, h: 104, title: m.name, owner: m.name,
      sub: [m.rank === "leader" ? "Leader" : m.rank === "admin" ? "Admin" : "", m.area].filter(Boolean).join(", "),
      chips: [...(agents[m.name] || [])].slice(0, 3), meta: `${open[m.name] || 0} open task${open[m.name] === 1 ? "" : "s"}` }));
    const folders = {}; Object.entries(owns).forEach(([o, fs]) => Object.keys(fs).forEach((f) => (folders[f] = folders[f] || []).push(o)));
    Object.keys(folders).sort().forEach((f, i) => {
      const n = d.symbols.filter((x) => folderOf(x.file) === f).length;
      nodes.push({ id: "f:" + f, kind: "folder", lane: 1, x: 420, y: i * 92, w: 220, h: 66, title: f, sub: n ? `${n} item${n === 1 ? "" : "s"} built` : "in the plan, nothing built yet", owner: folders[f][0] });
      folders[f].forEach((o) => people.some((m) => m.name === o) && edges.push({ from: "p:" + o, to: "f:" + f, kind: "owns", label: "owns" }));
    });
    const pair = {}; d.links.forEach((l) => { if (l.owner !== l.to_owner) { const k = l.owner + "\u2192" + l.to_owner; pair[k] = (pair[k] || 0) + 1; } });
    Object.entries(pair).forEach(([k, n]) => { const [a, b] = k.split("\u2192"); edges.push({ from: "p:" + a, to: "p:" + b, kind: "uses", label: `uses ${n} thing${n === 1 ? "" : "s"} from`, short: `uses ${n}` }); });
    const asks = {}; d.events.forEach((e) => { const k = (e.data || {}).kind; if (["needs", "question"].includes(k)) ((e.data || {}).to || []).forEach((t) => { if (t !== e.actor) asks[e.actor + "\u2192" + t] = k; }); });
    Object.entries(asks).forEach(([k, kind]) => { const [a, b] = k.split("\u2192"); if (!pair[k]) edges.push({ from: "p:" + a, to: "p:" + b, kind: "asks", label: kind === "needs" ? "needs something from" : "asked", short: kind === "needs" ? "needs" : "asked" }); });
    return { nodes, edges };
  }

  function codeGraph(d) {
    const nodes = [], edges = [], lanes = d.members.map((m) => m.name);
    d.symbols.forEach((x) => { if (!lanes.includes(x.owner)) lanes.push(x.owner); });
    const files = {}; d.symbols.forEach((x) => { const f = x.file || "(no file)"; (files[x.owner + "|" + f] = files[x.owner + "|" + f] || { owner: x.owner, file: f, rows: [] }).rows.push(x); });
    d.links.forEach((l) => { const k = l.owner + "|" + l.file; if (!files[k]) { files[k] = { owner: l.owner, file: l.file, rows: [] }; if (!lanes.includes(l.owner)) lanes.push(l.owner); } });
    // The API contract: endpoints the plan says someone builds, drawn as planned until their code declares them.
    const modOwner = {}; (d.plan.modules || []).forEach((m) => (modOwner[m.name] = m.owner));
    const built = new Set(d.symbols.filter((x) => x.kind === "endpoint").map((x) => x.name));
    (d.plan.endpoints || []).forEach((e) => { const o = modOwner[e.owner] || e.owner, nm = `${e.method} ${e.path}`;
      if (built.has(nm) || !lanes.includes(o)) return;
      (files[o + "|contract"] = files[o + "|contract"] || { owner: o, file: "API contract (planned)", rows: [], planned: true }).rows.push({ kind: "endpoint", name: nm, signature: nm, planned: true }); });
    const lx = (i) => i * 330, ly = {};
    lanes.forEach((o, i) => { nodes.push({ id: "lane:" + o, kind: "lane", lane: i, x: lx(i), y: 0, w: 280, h: 46, title: o, owner: o }); ly[o] = 70; });
    Object.values(files).sort((a, b) => (a.planned ? 1 : 0) - (b.planned ? 1 : 0) || a.file.localeCompare(b.file)).forEach((f) => {
      const i = lanes.indexOf(f.owner), rows = f.rows.map((x) => ({ id: x.kind + ":" + x.name, text: x.signature || x.name, kind: x.planned ? "planned" : x.kind, planned: !!x.planned, name: x.name }));
      const h = 44 + Math.max(1, rows.length) * 24 + 8;
      nodes.push({ id: "file:" + f.owner + "|" + f.file, kind: f.planned ? "contract" : "file", lane: i, x: lx(i), y: ly[f.owner], w: 280, h, title: f.file, owner: f.owner, rows });
      ly[f.owner] += h + 22;
    });
    const rowOwner = {}; nodes.forEach((n) => (n.rows || []).forEach((r) => { if (!rowOwner[r.id] || !r.planned) rowOwner[r.id] = { node: n.id, owner: n.owner }; }));
    d.links.forEach((l) => { const t = rowOwner[l.to_kind + ":" + l.to_name]; if (!t) return;
      edges.push({ from: "file:" + l.owner + "|" + l.file, to: t.node, toRow: l.to_kind + ":" + l.to_name, kind: "uses", label: `uses ${l.to_name}` }); });
    (d.plan.endpoints || []).forEach((e) => { const t = rowOwner["endpoint:" + `${e.method} ${e.path}`]; if (!t) return;
      (e.consumers || []).map((c) => modOwner[c] || c).filter((c) => c !== t.owner && lanes.includes(c)).forEach((c) =>
        edges.push({ from: "lane:" + c, to: t.node, toRow: "endpoint:" + `${e.method} ${e.path}`, kind: "calls", label: `calls ${e.method} ${e.path} (contract)` })); });
    return { nodes, edges };
  }

  // The API contract, one card per endpoint, in the column that says where it stands. Status comes from facts, not
  // from anyone dragging a card: built = an agent's commit declared it; clash = a reported conflict names it or two
  // people declared it; being built = an open task mentions it; otherwise planned.
  const CONTRACT = [["todo", "Planned"], ["doing", "Being built"], ["done", "Built"], ["clash", "Clash"]];
  function contractGraph(d) {
    const nodes = [], edges = [], modOwner = {};
    (d.plan.modules || []).forEach((m) => (modOwner[m.name] = m.owner));
    const declared = {}; d.symbols.filter((x) => x.kind === "endpoint").forEach((x) => (declared[x.name] = declared[x.name] || new Set()).add(x.owner));
    const clashText = d.events.filter((e) => (e.data && e.data.kind) === "conflict" || e.verb === "conflict")
      .map((e) => [e.detail || "", ...((e.data && e.data.symbols) || []).map((x) => x.name || "")].join(" "));
    const lane = {}, y = {};
    CONTRACT.forEach(([st, label], i) => { lane[st] = i; y[st] = 70; nodes.push({ id: "lane:" + st, kind: "lane", lane: i, x: i * 290, y: 0, w: 250, h: 46, title: label, status: st }); });
    (d.plan.endpoints || []).forEach((e) => {
      const nm = `${e.method} ${e.path}`, owner = modOwner[e.owner] || e.owner, who = declared[nm] ? [...declared[nm]] : [];
      const tasks = d.tasks.filter((t) => String(t.do).includes(e.path) || (e.id && String(t.do).includes("`" + e.id)));
      const clash = who.length > 1 || clashText.some((c) => c.includes(e.path) || (e.id && new RegExp(`\\b${e.id}\\b`).test(c)));
      const st = clash ? "clash" : who.length ? "done" : tasks.some((t) => t.status === "doing" || t.status === "review") ? "doing" : "todo";
      const users = [...new Set((e.consumers || []).map((c) => modOwner[c] || c).filter((c) => c && c !== owner))];
      const sub = `${owner || "nobody"} owns it` + (users.length ? ` · ${users.join(", ")} calls it` : "") + (clash && who.length > 1 ? ` · declared by ${who.join(" and ")}` : "");
      const lines = Math.min(3, Math.ceil(sub.length / 30)), hgt = 58 + lines * 18 + (tasks.length ? 18 : 0);
      nodes.push({ id: "ep:" + nm, kind: "api", lane: lane[st], x: lane[st] * 290, y: y[st], w: 250, h: hgt, title: nm, sub, owner, status: st,
        chips: tasks.map((t) => t.id).slice(0, 4), chipLabel: "tasks" });
      y[st] += hgt + 18;
    });
    return { nodes, edges };
  }

  function workGraph(d) {
    const nodes = [], edges = [], ids = new Set(d.tasks.map((t) => t.id));
    const symOwner = {}; d.symbols.forEach((x) => { if (x.name.length > 3) symOwner[x.name] = x.owner; });
    STATUS.forEach(([st, label], i) => {
      nodes.push({ id: "lane:" + st, kind: "lane", lane: i, x: i * 290, y: 0, w: 250, h: 46, title: label, status: st });
      let y = 70;
      d.tasks.filter((t) => t.status === st).forEach((t) => {
        const who = t.claimed_by || t.owner, text = clip(String(t.do).replace(/`/g, ""), 96);
        const lines = Math.min(4, Math.ceil(text.length / 30)), h = 58 + lines * 18;
        const touches = [...new Set((String(t.do).match(/`([^`]+)`/g) || []).map((x) => x.slice(1, -1).replace(/\(.*$/, "")).filter((n) => symOwner[n] && symOwner[n] !== who))];
        nodes.push({ id: "t:" + t.id, kind: "task", lane: i, x: i * 290, y, w: 250, h, title: t.id, sub: text, owner: who, status: st, agent: t.agent || null,
          chips: touches.map((n) => `${symOwner[n]}'s ${n}`).slice(0, 2) });
        y += h + 18;
      });
    });
    d.tasks.forEach((t) => { (String(t.do).match(/\b[a-z]{1,3}-\d+\b/g) || []).forEach((m) => { if (ids.has(m) && m !== t.id) edges.push({ from: "t:" + t.id, to: "t:" + m, kind: "mentions", label: `mentions ${m}` }); }); });
    return { nodes, edges };
  }

  // ------------------------------------------------------------------ Mermaid, like Co-DNA's "Show Mermaid source"
  function mermaid(level, g) {
    const id = (x) => "n" + Math.abs([...x].reduce((a, c) => (a * 31 + c.charCodeAt(0)) | 0, 7)).toString(36);
    const q = (t) => '"' + String(t).replace(/"/g, "'").replace(/[<>]/g, "") + '"';
    const out = ["flowchart LR"];
    if (level === "team") {
      g.nodes.forEach((n) => out.push(`  ${id(n.id)}${n.kind === "person" ? `([${q(n.title + (n.sub ? ", " + n.sub : ""))}])` : `[${q(n.title)}]`}`));
    } else {
      const lanes = g.nodes.filter((n) => n.kind === "lane");
      lanes.forEach((l) => {
        out.push(`  subgraph ${id(l.id)}[${q(l.title)}]`);
        g.nodes.filter((n) => n.kind !== "lane" && n.lane === l.lane).forEach((n) => {
          if (n.rows) { out.push(`    subgraph ${id(n.id)}[${q(n.title)}]`); n.rows.forEach((r) => out.push(`      ${id(n.id + r.id)}[${q(r.text)}]`)); out.push("    end"); }
          else out.push(`    ${id(n.id)}[${q(n.title + ": " + (n.sub || ""))}]`);
        });
        out.push("  end");
      });
    }
    g.edges.forEach((e) => { const a = id(e.from), b = e.toRow ? id(e.to + e.toRow) : id(e.to);
      out.push(`  ${a} ${e.kind === "owns" ? "---" : e.kind === "asks" || e.kind === "calls" ? "-.->" : "-->"}${e.label ? `|${q(e.label)}|` : ""} ${b}`); });
    return out.join("\n");
  }

  // ------------------------------------------------------------------ the view
  function view(ctx) {
    const { h, toast, openSheet, avatarColor, data, groupId, B } = ctx;
    const LS = window.WrenStore.LS;
    let level = LS.get("wren.canvas.level", "contract");
    if (!LEVELS.some(([l]) => l === level)) level = "contract";
    let query = "", selected = null, cam = { x: 40, y: 30, k: 1 };
    const posKey = () => `wren.canvas.pos.${groupId}.${level}`;

    const wrap = h("div", { class: "canvas-wrap" });
    const svg = s("svg", { class: "canvas", role: "img", tabindex: "-1" });
    const world = s("g", { class: "world" });
    const defs = s("defs", {}, ["uses", "calls", "asks", "mentions"].map((k) => s("marker", { id: "cv-" + k, viewBox: "0 0 10 10", refX: "9", refY: "5", markerWidth: "7", markerHeight: "7", orient: "auto-start-reverse" },
      s("path", { d: "M0 0L10 5L0 10z", class: "mk mk-" + k }))));
    const grid = s("pattern", { id: "cv-dots", width: "24", height: "24", patternUnits: "userSpaceOnUse" }, s("circle", { cx: "2", cy: "2", r: "1.2", class: "dot" }));
    defs.append(grid);
    const bg = s("rect", { class: "bg", x: "-20000", y: "-20000", width: "40000", height: "40000", fill: "url(#cv-dots)" });
    svg.append(defs, world);
    const panel = h("aside", { class: "cv-panel", "aria-live": "polite" });
    const list = h("div", { class: "cv-list" });
    let g = null, byId = {};

    function build() {
      g = { contract: contractGraph, team: teamGraph, code: codeGraph, work: workGraph }[level](data);
      const saved = LS.get(posKey(), {}) || {};
      g.nodes.forEach((n) => { if (saved[n.id]) { n.x = saved[n.id][0]; n.y = saved[n.id][1]; } });
      byId = Object.fromEntries(g.nodes.map((n) => [n.id, n]));
      g.edges = g.edges.filter((e) => byId[e.from] && byId[e.to]);
    }
    const matches = (n) => !query || [n.title, n.sub, n.owner, ...(n.rows || []).map((r) => r.text)].join(" ").toLowerCase().includes(query);
    const neighbours = (id) => new Set(g.edges.flatMap((e) => (e.from === id ? [e.to] : e.to === id ? [e.from] : [])));

    function anchor(n, rowId, side) {
      const x = side === "r" ? n.x + n.w : n.x;
      if (rowId && n.rows) { const i = n.rows.findIndex((r) => r.id === rowId); if (i >= 0) return [x, n.y + 44 + i * 24 + 12]; }
      return [x, n.y + Math.min(n.h, 46) / 2 + (n.kind === "person" ? 20 : 0)];
    }
    function edgePath(e) {
      const a = byId[e.from], b = byId[e.to];
      if (a === b) return null;
      if (Math.abs(a.x - b.x) < 40) {   // same column: loop out to the left
        const [x1, y1] = anchor(a, null, "l"), [x2, y2] = anchor(b, e.toRow, "l"), bend = 60 + Math.min(160, Math.abs(y2 - y1) / 4);
        return `M${x1} ${y1} C ${x1 - bend} ${y1}, ${x2 - bend} ${y2}, ${x2} ${y2}`;
      }
      const ltr = a.x < b.x, [x1, y1] = anchor(a, null, ltr ? "r" : "l"), [x2, y2] = anchor(b, e.toRow, ltr ? "l" : "r"), dx = Math.max(60, Math.abs(x2 - x1) / 2) * (ltr ? 1 : -1);
      return `M${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
    }

    function card(n) {
      const live = matches(n), nb = selected ? neighbours(selected) : null;
      const dim = !live || (selected && n.id !== selected && !nb.has(n.id));
      const gEl = s("g", { class: `node k-${n.kind}${n.status ? " st-" + n.status : ""}${n.id === selected ? " sel" : ""}${dim ? " dim" : ""}`,
        transform: `translate(${n.x} ${n.y})`, tabindex: n.kind === "lane" && level !== "code" ? null : "0", role: "button",
        "aria-label": `${n.title}${n.sub ? ", " + n.sub : ""}${n.rows ? `, ${n.rows.length} items` : ""}`, "data-id": n.id });
      const col = n.owner ? avatarColor(n.owner) : null;
      if (n.kind === "lane") {
        gEl.append(s("rect", { class: "box", width: n.w, height: n.h, rx: "6" }),
          col != null ? s("circle", { class: "lane-dot c" + col, cx: "22", cy: "23", r: "9" }) : null,
          s("text", { x: col != null ? 40 : 16, y: "29", class: "t" }, clip(n.title, 26)));
        return gEl;
      }
      if (n.kind === "person") {
        gEl.append(s("rect", { class: "box", width: n.w, height: n.h, rx: "8" }), s("rect", { class: "tape", x: "18", y: "-8", width: "54", height: "16", rx: "1" }),
          s("circle", { class: "av c" + col, cx: "34", cy: "40", r: "18" }), s("text", { class: "avt", x: "34", y: "45" }, n.title.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase()),
          s("text", { x: "64", y: "36", class: "t" }, clip(n.title, 18)), s("text", { x: "64", y: "56", class: "sub" }, clip(n.sub || "member", 26)),
          s("text", { x: "18", y: "88", class: "meta" }, n.meta + (n.chips.length ? "  \u00b7  AI: " + n.chips.join(", ") : "")));
        return gEl;
      }
      if (n.kind === "folder") {
        gEl.append(s("path", { class: "box", d: `M0 10 Q0 4 6 4 H64 L74 14 H${n.w - 6} Q${n.w} 14 ${n.w} 20 V${n.h - 6} Q${n.w} ${n.h} ${n.w - 6} ${n.h} H6 Q0 ${n.h} 0 ${n.h - 6} Z` }),
          s("text", { x: "14", y: "38", class: "t mono" }, clip(n.title, 24)), s("text", { x: "14", y: "56", class: "sub" }, n.sub));
        return gEl;
      }
      if (n.kind === "task" || n.kind === "api") {
        gEl.append(s("rect", { class: "box", width: n.w, height: n.h, rx: n.kind === "api" ? "12" : "3" }), s("rect", { class: "stbar", width: "6", height: n.h }),
          s("text", { x: "18", y: "24", class: "t mono" }, clip(n.title, n.kind === "api" ? 24 : 40)), s("circle", { class: "av c" + col, cx: n.w - 22, cy: "19", r: "11" }),
          s("text", { class: "avt sm", x: n.w - 22, y: "23" }, (n.owner || "?").slice(0, 2).toUpperCase()));
        const words = String(n.sub).split(" "), lines = [""];
        words.forEach((w) => { if ((lines[lines.length - 1] + " " + w).trim().length > 30) lines.push(w); else lines[lines.length - 1] = (lines[lines.length - 1] + " " + w).trim(); });
        lines.slice(0, 4).forEach((l, i) => gEl.append(s("text", { x: "18", y: 46 + i * 18, class: "sub" }, l)));
        if (n.chips.length) gEl.append(s("text", { x: "18", y: n.h - 10, class: "chip" }, (n.chipLabel || "touches") + " " + n.chips.join(", ")));
        return gEl;
      }
      // file / contract card with one row per declared item
      gEl.append(s("rect", { class: "box", width: n.w, height: n.h, rx: "6" }), s("rect", { class: "head", width: n.w, height: "36", rx: "6" }), s("rect", { class: "head", y: "24", width: n.w, height: "12" }),
        s("text", { x: "14", y: "24", class: "t mono" }, clip(n.title, 32)));
      (n.rows.length ? n.rows : [{ text: "uses teammates' code", kind: "none" }]).forEach((r, i) => {
        const y = 44 + i * 24;
        gEl.append(s("g", { class: "row k-" + r.kind }, s("rect", { class: "pill", x: "10", y: y + 3, width: "62", height: "18", rx: "9" }),
          s("text", { x: "41", y: y + 16, class: "pk" }, KIND_LABEL[r.kind] || ""), s("text", { x: "80", y: y + 16, class: "sig mono" }, clip(r.text, 24)), s("title", {}, r.text)));
      });
      return gEl;
    }

    function draw() {
      const content = s("g", { class: "content" });
      world.replaceChildren(bg, content);
      const sel = selected;
      const edges = s("g", { class: "edges" });
      g.edges.forEach((e) => { const d = edgePath(e); if (!d) return;
        const on = sel && (e.from === sel || e.to === sel), dim = (sel && !on) || (query && !(matches(byId[e.from]) || matches(byId[e.to])));
        const col = e.kind === "uses" ? avatarColor(byId[e.to].owner) : null;
        edges.append(s("path", { class: `edge e-${e.kind}${on ? " on" : ""}${dim ? " dim" : ""}${col != null ? " c" + col : ""}`, d, "marker-end": e.kind === "owns" ? null : `url(#cv-${e.kind})`, "data-short": e.short || null },
          s("title", {}, `${byId[e.from].title} ${e.label || e.kind} ${e.toRow ? "" : byId[e.to].title}`.trim()))); });
      content.append(edges);
      g.nodes.forEach((n) => content.append(card(n)));
      if (level === "team") {   // few edges here, so say what each one means on the line itself
        const labels = s("g", { class: "elabels" });
        edges.querySelectorAll(".edge.e-uses,.edge.e-asks").forEach((p) => { if (p.classList.contains("dim")) return;
          const len = p.getTotalLength(); if (!len) return; const pt = p.getPointAtLength(len * 0.5), t = p.dataset.short; if (!t) return;
          const w = t.length * 6.8 + 14; labels.append(s("g", { class: "elabel", transform: `translate(${pt.x} ${pt.y})` }, s("rect", { x: -w / 2, y: -10, width: w, height: 20, rx: "10" }), s("text", { y: "4" }, t))); });
        content.append(labels);
      }
      world.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`);
      svg.setAttribute("aria-label", `${LEVELS.find(([l]) => l === level)[1]} canvas: ${g.nodes.filter((n) => n.kind !== "lane").length} cards, ${g.edges.length} connections`);
      listConnections();
    }

    function listConnections() {
      const es = g.edges.filter((e) => !query || matches(byId[e.from]) || matches(byId[e.to]));
      const say = (e) => `${byId[e.from].kind === "lane" ? byId[e.from].title + " (contract)" : byId[e.from].title} ${e.label || e.kind}${e.toRow ? ` (${byId[e.to].owner})` : ` ${byId[e.to].title}`}`;
      list.replaceChildren(h("h2", { class: "sec", text: `Connections (${es.length})` }),
        es.length ? h("ul", { class: "cv-edges" }, es.slice(0, 80).map((e) => h("li", {}, h("button", { type: "button", class: "linkish", onclick: () => select(e.from, true) }, say(e)))))
          : h("p", { class: "muted", text: level === "work" ? "No task mentions another yet. Write a task id like be-4 in a task to link them." : "No connections yet. They appear as teammates' commits use each other's code." }));
    }

    function select(id, center) {
      selected = id; draw();
      const n = byId[id]; if (!n) { panel.replaceChildren(); panel.hidden = true; return; }
      if (center) { const r = svg.getBoundingClientRect(); cam.x = r.width / 2 - (n.x + n.w / 2) * cam.k; cam.y = r.height / 2 - (n.y + n.h / 2) * cam.k; draw(); }
      const outs = g.edges.filter((e) => e.from === id), ins = g.edges.filter((e) => e.to === id);
      const line = (e, other) => h("li", {}, h("button", { type: "button", class: "linkish", onclick: () => select(other, true) }, `${e.label || e.kind} ${byId[other].title}`));
      panel.hidden = false;
      panel.replaceChildren(...[h("div", { class: "row", style: "justify-content:space-between" }, h("strong", { text: n.title }), h("button", { class: "x", type: "button", "aria-label": "Close", onclick: () => { selected = null; panel.hidden = true; draw(); } }, "\u00d7")),
        n.sub ? h("p", { class: "muted", style: "margin:2px 0 8px", text: n.sub }) : null,
        n.owner && n.kind !== "lane" ? h("p", { style: "margin:0 0 8px" }, "Owner: ", h("strong", { text: n.owner })) : null,
        n.rows && n.rows.length ? h("ul", { class: "cv-rows" }, n.rows.map((r) => h("li", {}, h("span", { class: "badge", text: KIND_LABEL[r.kind] || r.kind }), " ", h("code", { text: r.text })))) : null,
        outs.length ? h("div", {}, h("div", { class: "label", text: "Goes to" }), h("ul", { class: "cv-edges" }, outs.map((e) => line(e, e.to)))) : null,
        ins.length ? h("div", {}, h("div", { class: "label", text: "Comes from" }), h("ul", { class: "cv-edges" }, ins.map((e) => h("li", {}, h("button", { type: "button", class: "linkish", onclick: () => select(e.from, true) },
          `${byId[e.from].title} ${e.label || e.kind}`))))) : null,
        !outs.length && !ins.length ? h("p", { class: "muted", text: "Nothing connects to this yet." }) : null,
        n.kind === "task" && ctx.openTask ? B("Open task", () => ctx.openTask(n.title), "small quiet") : null].filter(Boolean));
    }

    // ---- pan, zoom, drag
    const pointers = new Map(); let drag = null, pinch = null, moved = false;
    const toWorld = (cx, cy) => { const r = svg.getBoundingClientRect(); return [(cx - r.left - cam.x) / cam.k, (cy - r.top - cam.y) / cam.k]; };
    function zoomAt(f, cx, cy) { const r = svg.getBoundingClientRect(); const px = cx - r.left, py = cy - r.top, k = Math.min(2.5, Math.max(0.2, cam.k * f));
      cam.x = px - (px - cam.x) * (k / cam.k); cam.y = py - (py - cam.y) * (k / cam.k); cam.k = k; world.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`); }
    svg.addEventListener("pointerdown", (e) => {
      const nodeEl = e.target.closest(".node"); const n = nodeEl && byId[nodeEl.dataset.id];   // read before capture retargets events to the svg
      svg.setPointerCapture(e.pointerId); pointers.set(e.pointerId, [e.clientX, e.clientY]); moved = false;
      if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), k: cam.k }; drag = null; return; }
      if (n && n.kind !== "lane") { const [wx, wy] = toWorld(e.clientX, e.clientY); drag = { node: n, dx: wx - n.x, dy: wy - n.y }; }
      else drag = { pan: true, x: e.clientX - cam.x, y: e.clientY - cam.y, node: null };
    });
    svg.addEventListener("pointermove", (e) => {
      if (!pointers.has(e.pointerId)) return; const last = pointers.get(e.pointerId); pointers.set(e.pointerId, [e.clientX, e.clientY]);
      if (Math.hypot(e.clientX - last[0], e.clientY - last[1]) > 3) moved = true;
      if (!moved) return;
      if (pinch && pointers.size === 2) { const [a, b] = [...pointers.values()]; const d = Math.hypot(a[0] - b[0], a[1] - b[1]); zoomAt((pinch.k * d / pinch.d) / cam.k, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); return; }
      if (!drag) return;
      if (drag.pan) { cam.x = e.clientX - drag.x; cam.y = e.clientY - drag.y; world.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`); svg.classList.add("panning"); }
      else { const [wx, wy] = toWorld(e.clientX, e.clientY); drag.node.x = Math.round(wx - drag.dx); drag.node.y = Math.round(wy - drag.dy); drag.dragging = true; draw(); }
    });
    const end = (e) => {
      pointers.delete(e.pointerId); svg.classList.remove("panning");
      if (pointers.size < 2) pinch = null;
      if (drag && drag.dragging) { const saved = LS.get(posKey(), {}) || {}; saved[drag.node.id] = [drag.node.x, drag.node.y]; LS.set(posKey(), saved); }
      else if (drag && !moved) { const n = drag.node;
        if (n && n.kind !== "lane") select(n.id); else if (!n && selected) { selected = null; panel.hidden = true; draw(); } }
      drag = null;
    };
    svg.addEventListener("pointerup", end); svg.addEventListener("pointercancel", end);
    svg.addEventListener("wheel", (e) => { e.preventDefault(); zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015)), e.clientX, e.clientY); }, { passive: false });
    svg.addEventListener("keydown", (e) => { const nodeEl = e.target.closest && e.target.closest(".node");
      if (nodeEl && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); select(nodeEl.dataset.id, true); }
      if (e.key === "Escape" && selected) { selected = null; panel.hidden = true; draw(); } });

    function fit() {
      const r = svg.getBoundingClientRect(); if (!r.width || !g.nodes.length) return;
      const bb = world.querySelector(".content").getBBox();
      const minx = bb.x - 24, miny = bb.y - 24, w = bb.width + 48, hh = bb.height + 48;
      const all = Math.min(r.width / w, r.height / hh);
      cam.k = all >= 0.62 ? Math.min(1.1, all) : Math.min(1.1, Math.max(0.62, Math.min(r.width / w, 1)));
      cam.x = Math.max(10, (r.width - w * cam.k) / 2) - minx * cam.k; cam.y = 14 - miny * cam.k; draw();
    }

    function exportSvg() {
      const css = getComputedStyle(document.documentElement), clone = svg.cloneNode(true);
      const bb = world.querySelector(".content").getBBox(); clone.setAttribute("viewBox", `${bb.x - 20} ${bb.y - 20} ${bb.width + 40} ${bb.height + 40}`);
      clone.querySelector(".world").setAttribute("transform", "");
      clone.setAttribute("xmlns", NS); clone.setAttribute("width", Math.round(bb.width + 40)); clone.setAttribute("height", Math.round(bb.height + 40));
      // Copy the computed look onto each element so the file looks the same outside the app.
      const live = svg.querySelectorAll("*"), copy = clone.querySelectorAll("*");
      live.forEach((el, i) => { const cs = getComputedStyle(el), c = copy[i]; if (!c) return;
        ["fill", "stroke", "stroke-width", "stroke-dasharray", "opacity", "font-family", "font-size", "font-weight", "text-anchor", "filter", "display"].forEach((p) => { const v = cs.getPropertyValue(p); if (v) c.style.setProperty(p, v); }); });
      clone.querySelector(".bg").remove();   // only after the look is copied: removing it first would shift every element by one
      clone.style.background = css.getPropertyValue("--bg");
      const blob = new Blob([new XMLSerializer().serializeToString(clone)], { type: "image/svg+xml" });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `wren-${level}-canvas.svg`; document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000); toast("Downloaded the picture");
    }
    function showMermaid() {
      const src = mermaid(level, g);
      openSheet(h("h2", { id: "sheetTitle", text: "Mermaid source" }),
        h("p", { class: "muted", text: "Paste this into a README, GitHub issue or mermaid.live to draw the same diagram anywhere." }),
        h("pre", { class: "cmd", style: "max-height:46vh;overflow:auto", text: src }),
        B("Copy", async () => { try { await navigator.clipboard.writeText(src); toast("Copied"); } catch (e) { toast("Select the text to copy it"); } }, "wide"));
    }

    // ---- toolbar
    const seg = h("div", { class: "seg", role: "group", "aria-label": "Level" }, LEVELS.map(([l, label]) => h("button", { type: "button", "aria-pressed": String(l === level),
      onclick: (e) => { level = l; LS.set("wren.canvas.level", l); selected = null; panel.hidden = true; seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget)));
        about.textContent = ABOUT[l]; showLevel(); } }, label)));
    const search = h("input", { type: "search", class: "cv-search", placeholder: "Find a person, file or name", "aria-label": "Find on the canvas",
      oninput: () => { query = search.value.trim().toLowerCase(); draw(); } });
    const about = h("p", { class: "muted cv-about", text: ABOUT[level] });
    const tool = (label, title, fn) => h("button", { class: "cv-tool", type: "button", title, "aria-label": title, onclick: fn }, label);
    const tools = h("div", { class: "cv-tools" }, tool("+", "Zoom in", () => { const r = svg.getBoundingClientRect(); zoomAt(1.25, r.left + r.width / 2, r.top + r.height / 2); }),
      tool("\u2212", "Zoom out", () => { const r = svg.getBoundingClientRect(); zoomAt(0.8, r.left + r.width / 2, r.top + r.height / 2); }), tool("Fit", "Fit everything", fit));
    const full = B("Full screen", () => { wrap.classList.toggle("full"); full.textContent = wrap.classList.contains("full") ? "Close full screen" : "Full screen"; setTimeout(fit, 60); }, "quiet small");
    const legend = h("div", { class: "legend cv-legend" }, h("span", {}, h("i", { class: "l-uses" }), "uses their code"), h("span", {}, h("i", { class: "l-calls" }), "calls it (contract)"),
      h("span", {}, h("i", { class: "l-asks" }), "asked or needs"), h("span", {}, h("i", { class: "l-owns" }), "owns"));
    const bar = h("div", { class: "cv-bar" }, search,
      h("div", { class: "row" }, full, B("Mermaid", showMermaid, "quiet small"), B("Download SVG", exportSvg, "quiet small"),
        B("Tidy up", () => { LS.del(posKey()); build(); draw(); fit(); toast("Cards back in their columns"); }, "quiet small")));
    const stage = h("div", { class: "cv-stage paper" }, svg, tools, panel);
    panel.hidden = true;
    const graphPart = h("div", { class: "cv-graph" }, bar, about, legend, stage, list);
    function showLevel() {
      legend.hidden = level === "contract";
      build(); draw(); requestAnimationFrame(() => requestAnimationFrame(fit));
    }
    seg.classList.add("cv-levels");
    wrap.append(seg, graphPart);
    showLevel();
    return wrap;
  }

  window.WrenCanvas = { view, graphs: { contract: contractGraph, team: teamGraph, code: codeGraph, work: workGraph }, mermaid };
})();
