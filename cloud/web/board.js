/* Wren diagrams: the architecture sketches a team draws together on the Canvas. Boxes, circles, decisions,
   databases, groups, labelled arrows, text and freehand lines, kept with the group so everyone sees the same
   picture. Inspired by ProBu's high-level diagrams; it starts from a draft drawn from the project when you want.

   Saving: each change is saved a second later. Every diagram has a version; if a teammate saved in between,
   you choose whose version to keep instead of one silently overwriting the other. */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const TOOLS = [["select", "Select", "V", "M5 3l13 8-6 1.5L9 19z"], ["hand", "Pan", "H", "M8 11V5.5a1.5 1.5 0 0 1 3 0V10m0-.5V4a1.5 1.5 0 0 1 3 0v6m0-4.5a1.5 1.5 0 0 1 3 0V12m0-3a1.5 1.5 0 0 1 3 0v5a7 7 0 0 1-7 7h-1a7 7 0 0 1-6-3.5L4 13a1.5 1.5 0 0 1 2.6-1.5L8 13"],
    ["rect", "Box", "R", "M4 6h16v12H4z"], ["ellipse", "Circle", "O", "M12 5c5 0 8.5 3 8.5 7s-3.5 7-8.5 7-8.5-3-8.5-7 3.5-7 8.5-7z"], ["diamond", "Decision", "D", "M12 3l9 9-9 9-9-9z"],
    ["cyl", "Database", "C", "M5 6c0-1.7 3-3 7-3s7 1.3 7 3v12c0 1.7-3 3-7 3s-7-1.3-7-3zM5 6c0 1.7 3 3 7 3s7-1.3 7-3"], ["frame", "Group", "G", "M3 7h18v13H3zM3 7V4h7v3"],
    ["arrow", "Arrow", "A", "M5 19L19 5M11 5h8v8"], ["line", "Line", "L", "M5 19L19 5"], ["text", "Text", "T", "M5 5h14M12 5v14"], ["draw", "Pencil", "P", "M4 20l4-1L19 8l-3-3L5 16zM14 7l3 3"]];
  const SHAPE_TOOLS = ["rect", "ellipse", "diamond", "cyl", "frame"];
  const COLOURS = ["Plain", "Green", "Blue", "Violet", "Red", "Amber", "Teal"];
  const LS = () => window.WrenStore.LS;
  const uid = () => Math.random().toString(36).slice(2, 9);
  const clone = (x) => JSON.parse(JSON.stringify(x));
  function s(tag, attrs, ...kids) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null && v !== false) e.setAttribute(k, v);
    kids.flat(Infinity).forEach((k) => k != null && k !== false && e.append(k.nodeType ? k : document.createTextNode(String(k))));
    return e;
  }

  // ------------------------------------------------------------------ geometry
  const centre = (n) => [n.x + n.w / 2, n.y + n.h / 2];
  function route(a, b) {   // right-angled connector between two boxes, like a hand-drawn architecture sketch
    const [ax, ay] = centre(a), [bx, by] = centre(b), dx = bx - ax, dy = by - ay;
    if (Math.abs(dx) >= Math.abs(dy) * 0.8) {
      const x1 = dx > 0 ? a.x + a.w : a.x, x2 = dx > 0 ? b.x : b.x + b.w, mx = (x1 + x2) / 2;
      return { d: `M${x1} ${ay} H${mx} V${by} H${x2}`, lx: mx, ly: (ay + by) / 2 };
    }
    const y1 = dy > 0 ? a.y + a.h : a.y, y2 = dy > 0 ? b.y : b.y + b.h, my = (y1 + y2) / 2;
    return { d: `M${ax} ${y1} V${my} H${bx} V${y2}`, lx: (ax + bx) / 2, ly: my };
  }
  function wrap(text, maxChars) {
    const out = [];
    String(text || "").split("\n").forEach((para) => { let line = "";
      para.split(/\s+/).forEach((w) => { if (!w) return; if ((line + " " + w).trim().length > maxChars && line) { out.push(line); line = w; } else line = (line + " " + w).trim(); });
      out.push(line); });
    return out;
  }
  const inside = (n, f) => n !== f && n.x >= f.x - 1 && n.y >= f.y - 1 && n.x + n.w <= f.x + f.w + 1 && n.y + n.h <= f.y + f.h + 1;

  // ------------------------------------------------------------------ starting points
  function template() {
    const N = (id, t, x, y, w, h, text, c) => ({ id, t, x, y, w, h, text, c });
    return { nodes: [N("f1", "frame", 0, 0, 220, 170, "Clients", 3), N("f2", "frame", 300, 0, 220, 170, "Frontend", 6), N("f3", "frame", 600, 0, 220, 250, "Backend", 2),
      N("f4", "frame", 900, 0, 220, 170, "Data", 1), N("f5", "frame", 600, 300, 220, 120, "External services", 0),
      N("a", "rect", 20, 40, 180, 48, "Phone browser", 3), N("b", "rect", 20, 100, 180, 48, "Laptop browser", 3), N("c", "rect", 320, 60, 180, 48, "Web app", 6),
      N("d", "rect", 620, 40, 180, 48, "REST API", 2), N("e", "rect", 620, 100, 180, 48, "Auth", 4), N("g", "rect", 620, 170, 180, 48, "Background jobs", 2),
      N("h", "cyl", 920, 40, 180, 60, "Database", 1), N("i", "rect", 920, 110, 180, 48, "File storage", 1), N("j", "rect", 620, 340, 180, 48, "Email / OAuth", 0)],
      edges: [{ id: "e1", a: "a", b: "c", text: "HTTPS" }, { id: "e2", a: "b", b: "c", text: "" }, { id: "e3", a: "c", b: "d", text: "JSON" }, { id: "e4", a: "d", b: "h", text: "SQL" },
        { id: "e5", a: "d", b: "e", text: "", end: false }, { id: "e6", a: "g", b: "i", text: "" }, { id: "e7", a: "e", b: "j", text: "", dash: true }] };
  }
  // A first draft from what Wren already knows: a group per top folder, a box per file, arrows where one
  // person's file uses another's code (found in commits), databases for SQL tables.
  function fromProject(d) {
    const top = (f) => { const p = String(f || "").split("/"); return p.length > 1 ? p[0] : "(root)"; };
    const files = {}, tables = [];
    (d.symbols || []).forEach((x) => { if (x.kind === "table") { tables.push(x); return; } const f = x.file || "(no file)"; (files[f] = files[f] || { owner: x.owner, items: [] }).items.push(x); });
    (d.links || []).forEach((l) => { files[l.file] = files[l.file] || { owner: l.owner, items: [] }; });
    if (!Object.keys(files).length && !tables.length) {
      const mods = (d.plan && d.plan.modules) || [];
      if (!mods.length) return template();
      mods.forEach((m) => (m.paths || []).forEach((p) => { files[p] = { owner: m.owner, items: [] }; }));
    }
    const groups = {}; Object.entries(files).forEach(([f, v]) => (groups[top(f)] = groups[top(f)] || []).push([f, v]));
    if (tables.length) groups["Database"] = tables.map((t) => [t.file + "#" + t.name, { owner: t.owner, items: [t], table: true }]);
    const nodes = [], edges = [], idOf = {}; let col = 0, x = 0, y = 0, rowH = 0;
    Object.entries(groups).forEach(([g, list], gi) => {
      const c = (gi % 6) + 1, fh = 44 + list.length * 62;
      if (col === 4) { col = 0; x = 0; y += rowH + 80; rowH = 0; }
      const owners = [...new Set(list.map(([, v]) => v.owner))].join(", ");
      nodes.push({ id: "g" + gi, t: "frame", x, y, w: 230, h: fh, text: g === "Database" ? "Database" : `${g}/  \u00b7  ${owners}`, c });
      list.forEach(([f, v], i) => { const id = "n" + nodes.length; idOf[f] = id;
        const label = v.table ? v.items[0].name : f.split("/").slice(-2).join("/") + (v.items.length ? `\n${v.items.length} item${v.items.length > 1 ? "s" : ""}` : "");
        nodes.push({ id, t: v.table ? "cyl" : "rect", x: x + 20, y: y + 40 + i * 62, w: 190, h: v.table ? 54 : 50, text: label, c }); });
      rowH = Math.max(rowH, fh); x += 300; col++;
    });
    const symFile = {}; (d.symbols || []).forEach((x) => (symFile[x.kind + ":" + x.name] = x.kind === "table" ? x.file + "#" + x.name : x.file));
    const pairs = {};
    (d.links || []).forEach((l) => { const a = idOf[l.file], b = idOf[symFile[l.to_kind + ":" + l.to_name]]; if (!a || !b || a === b) return;
      (pairs[a + ">" + b] = pairs[a + ">" + b] || []).push(l.to_name); });
    Object.entries(pairs).forEach(([k, names]) => { const [a, b] = k.split(">"); edges.push({ id: "e" + edges.length, a, b, text: names[0].length > 22 ? names[0].slice(0, 21) + "\u2026" : names[0] + (names.length > 1 ? ` +${names.length - 1}` : "") }); });
    return { nodes, edges };
  }
  function mermaid(board) {
    const nodes = board.data.nodes, frames = nodes.filter((n) => n.t === "frame"), q = (t) => '"' + String(t || " ").replace(/"/g, "'").replace(/\n/g, "<br/>") + '"';
    const shape = (n) => n.t === "ellipse" ? `((${q(n.text)}))` : n.t === "diamond" ? `{${q(n.text)}}` : n.t === "cyl" ? `[(${q(n.text)})]` : `[${q(n.text)}]`;
    const out = ["flowchart LR"], placed = new Set();
    frames.forEach((f) => { out.push(`  subgraph ${f.id}[${q(f.text)}]`);
      nodes.filter((n) => n.t !== "frame" && n.t !== "draw" && inside(n, f) && !placed.has(n.id)).forEach((n) => { placed.add(n.id); out.push(`    ${n.id}${shape(n)}`); });
      out.push("  end"); });
    nodes.filter((n) => n.t !== "frame" && n.t !== "draw" && !placed.has(n.id)).forEach((n) => out.push(`  ${n.id}${shape(n)}`));
    board.data.edges.forEach((e) => out.push(`  ${e.a} ${e.dash ? (e.end === false ? "-.-" : "-.->") : e.end === false ? "---" : "-->"}${e.text ? `|${q(e.text)}|` : ""} ${e.b}`));
    return out.join("\n");
  }

  // ------------------------------------------------------------------ the editor
  function view(ctx) {
    const { h, B, toast, openSheet, call, me, demo } = ctx;
    const ls = LS();
    let boards = [], cur = null, tool = "select", sel = new Set(), selEdge = null, cam = { x: 40, y: 40, k: 1 };
    let undo = [], redo = [], dirty = false, saving = false, conflict = null, editing = null, saveTimer = null, busy = false;
    let theme = ls.get("wren.board.theme", document.documentElement.dataset.theme === "night" ? "dark" : "light");
    let font = ls.get("wren.board.font", "hand");
    const wrapEl = h("div", { class: "bd-wrap" });
    const status = h("span", { class: "bd-status", role: "status" });
    const tabs = h("div", { class: "bd-tabs", role: "tablist", "aria-label": "Diagrams" });
    const svg = s("svg", { class: "bd-svg", tabindex: "0", role: "application", "aria-label": "Diagram editor. Pick a tool, then draw on the paper." });
    const defs = s("defs", {}, s("marker", { id: "bd-arr", viewBox: "0 0 10 10", refX: "9", refY: "5", markerWidth: "7", markerHeight: "7", orient: "auto-start-reverse" }, s("path", { d: "M0 0L10 5L0 10z", class: "bd-mk" })),
      s("filter", { id: "bd-rough", x: "-5%", y: "-5%", width: "110%", height: "110%" }, s("feTurbulence", { type: "fractalNoise", baseFrequency: "0.03", numOctaves: "2", seed: "3" }), s("feDisplacementMap", { in: "SourceGraphic", scale: "2.6" })),
      s("pattern", { id: "bd-dots", width: "22", height: "22", patternUnits: "userSpaceOnUse" }, s("circle", { cx: "2", cy: "2", r: "1.1", class: "bd-dot" })));
    const world = s("g", {}); svg.append(defs, world);
    const stage = h("div", { class: "bd-stage" }, svg);
    const edit = h("textarea", { class: "bd-edit", hidden: true, rows: 2, "aria-label": "Text" });
    const selbar = h("div", { class: "bd-selbar", hidden: true });
    const zoomTxt = h("span", { class: "bd-zoom", text: "100%" });
    const toolbar = h("div", { class: "bd-tools", role: "toolbar", "aria-label": "Drawing tools" });
    const conflictBar = h("div", { class: "bd-conflict", hidden: true, role: "alert" });
    stage.append(edit, selbar, conflictBar);
    const readOnly = !ctx.canEdit;

    // ---- data helpers
    const N = () => (cur ? cur.data.nodes : []), E = () => (cur ? cur.data.edges : []);
    const byId = (id) => N().find((n) => n.id === id);
    function commit(fn) { if (readOnly || !cur) return; undo.push(clone(cur.data)); if (undo.length > 100) undo.shift(); redo = []; fn(); markDirty(); draw(); }
    function markDirty() { dirty = true; setStatus(); clearTimeout(saveTimer); saveTimer = setTimeout(save, 1100); }
    function setStatus() { status.textContent = readOnly ? "View only" : conflict ? "Not saved" : saving ? "Saving\u2026" : dirty ? "Unsaved changes" : cur ? `Saved${cur.updated_by ? `, last by ${cur.updated_by}` : ""}` : ""; }
    async function save() {
      if (!cur || !dirty || saving || conflict || readOnly) return;
      saving = true; setStatus(); const sent = clone(cur.data);
      try {
        const r = await call("POST", "/board/save", { id: cur.id, name: cur.name, data: sent, version: cur.version });
        cur.version = r.board.version; cur.updated_by = r.board.updated_by;
        if (JSON.stringify(sent) === JSON.stringify(cur.data)) dirty = false; else { saving = false; return save(); }
      } catch (e) {
        if (e.status === 409) showConflict(e.body || {}); else toast(e.message);
      }
      saving = false; setStatus();
    }
    function showConflict(body) {
      conflict = body; conflictBar.hidden = false;
      conflictBar.replaceChildren(h("span", { text: body.error || "Someone else changed this diagram." }),
        B("Load theirs", async () => { conflict = null; conflictBar.hidden = true; dirty = false; await open(cur.id); toast("Loaded the latest version"); }, "small"),
        B("Keep mine", async () => { const theirs = body.board || (await call("GET", `/board?id=${encodeURIComponent(cur.id)}`)).board;
          cur.version = theirs.version; conflict = null; conflictBar.hidden = true; dirty = true; await save(); toast("Saved your version over theirs"); }, "quiet small"));
      setStatus();
    }

    // ---- loading
    async function loadList() { try { boards = (await call("GET", "/boards")).boards || []; } catch (e) { boards = []; } renderTabs(); }
    async function open(id) {
      if (dirty) await save();
      try { const r = await call("GET", `/board?id=${encodeURIComponent(id)}`); cur = r.board; ls.set(`wren.board.last.${ctx.groupId}`, id); }
      catch (e) { toast(e.message); return; }
      undo = []; redo = []; sel.clear(); selEdge = null; dirty = false; conflict = null; conflictBar.hidden = true;
      renderTabs(); draw(); fit(); setStatus();
    }
    async function create(kind) {
      const data = kind === "project" ? fromProject(ctx.data) : kind === "template" ? template() : { nodes: [], edges: [] };
      const name = kind === "project" ? "Project map" : kind === "template" ? "High-level architecture" : "Untitled diagram";
      try { const r = await call("POST", "/board/save", { name, data }); boards.unshift(r.board); await open(r.board.id); toast(`Made \u201c${name}\u201d`); }
      catch (e) { toast(e.message); }
    }
    function newSheet() {
      openSheet(h("span", { class: "hand", text: "start drawing," }), h("h2", { id: "sheetTitle", text: "New diagram" }),
        h("div", { class: "bd-new" }, [["project", "Draw from the project", "A first draft from your team's code: a group per folder, a box per file, arrows where someone uses someone else's code."],
          ["template", "Web app template", "Clients, frontend, backend, data and external services, ready to rename."], ["blank", "Blank", "An empty page."]]
          .map(([k, t, d]) => h("button", { type: "button", class: "ws", onclick: () => { document.querySelector("[data-close]").click(); create(k); } },
            h("span", { class: "who" }, h("strong", { text: t }), h("small", { text: d })), h("span", { class: "go", "aria-hidden": "true", text: "\u2192" })))));
    }
    function boardMenu() {
      if (!cur) return;
      const nm = h("input", { id: "bdName", value: cur.name, maxlength: "60" });
      openSheet(h("h2", { id: "sheetTitle", text: "Diagram" }), h("label", { class: "field" }, h("span", { text: "Name" }), nm),
        h("div", { class: "row" }, B("Save name", () => { cur.name = nm.value.trim() || cur.name; const b = boards.find((x) => x.id === cur.id); if (b) b.name = cur.name; markDirty(); renderTabs(); document.querySelector("[data-close]").click(); }, "small"),
          B("Mermaid source", () => { const src = mermaid(cur);
            openSheet(h("h2", { id: "sheetTitle", text: "Mermaid source" }), h("p", { class: "muted", text: "Paste into a README, a GitHub issue or mermaid.live." }), h("pre", { class: "cmd", style: "max-height:46vh;overflow:auto", text: src }),
              B("Copy", async () => { try { await navigator.clipboard.writeText(src); toast("Copied"); } catch (e) { toast("Select the text to copy it"); } }, "wide")); }, "quiet small"),
          B("Download SVG", () => { document.querySelector("[data-close]").click(); exportSvg(); }, "quiet small")),
        readOnly ? null : h("div", { class: "row", style: "margin-top:18px" }, B("Delete this diagram", async () => {
          if (!confirm(`Delete \u201c${cur.name}\u201d for everyone in the group?`)) return;
          try { await call("POST", "/board/delete", { id: cur.id }); boards = boards.filter((b) => b.id !== cur.id); cur = null; document.querySelector("[data-close]").click();
            toast("Diagram deleted"); if (boards.length) open(boards[0].id); else { renderTabs(); draw(); } } catch (e) { toast(e.message); } }, "danger")));
    }
    function renderTabs() {
      tabs.replaceChildren(...[...boards.map((b) => h("button", { type: "button", role: "tab", class: "bd-tab", "aria-selected": String(!!cur && b.id === cur.id), onclick: () => open(b.id),
        ondblclick: () => cur && b.id === cur.id && boardMenu() }, cur && b.id === cur.id ? cur.name : b.name)),
        readOnly ? null : h("button", { type: "button", class: "bd-tab add", "aria-label": "New diagram", title: "New diagram", onclick: newSheet }, "+"),
        cur ? h("button", { type: "button", class: "bd-tab more", "aria-label": "Diagram options", title: "Rename, export, delete", onclick: boardMenu }, "\u2022\u2022\u2022") : null].filter(Boolean));
    }

    // ---- drawing
    function label(n, cx, cy, maxw, size, cls) {
      const ls_ = wrap(n.text, Math.max(4, Math.floor(maxw / (size * 0.52)))), lh = size * 1.25, y0 = cy - ((ls_.length - 1) * lh) / 2 + size * 0.35;
      return s("text", { class: cls || "bd-t", "font-size": size }, ls_.map((l, i) => s("tspan", { x: cx, y: y0 + i * lh }, l)));
    }
    function shape(n) {
      const g = s("g", { class: `bd-n c${n.c || 0}${sel.has(n.id) ? " sel" : ""}${n.dash ? " dash" : ""} t-${n.t}`, "data-n": n.id });
      const r = font === "hand" ? "url(#bd-rough)" : null;
      if (n.t === "frame") {
        g.append(s("rect", { class: "bd-frame", x: n.x, y: n.y, width: n.w, height: n.h, rx: "8", filter: r }),
          s("text", { class: "bd-ft", x: n.x + 12, y: n.y + 20 }, String(n.text || "Group").toUpperCase().slice(0, 48)));
      } else if (n.t === "text") {
        g.append(s("rect", { class: "bd-hit", x: n.x, y: n.y, width: n.w, height: n.h }), label(n, n.x + n.w / 2, n.y + n.h / 2, n.w, 18, "bd-t big"));
      } else if (n.t === "draw") {
        g.append(s("rect", { class: "bd-hit", x: n.x, y: n.y, width: n.w, height: n.h }),
          s("path", { class: "bd-ink", d: (n.pts || []).map((p, i) => `${i ? "L" : "M"}${n.x + p[0]} ${n.y + p[1]}`).join(" ") }));
      } else {
        const body = n.t === "ellipse" ? s("ellipse", { cx: n.x + n.w / 2, cy: n.y + n.h / 2, rx: n.w / 2, ry: n.h / 2 })
          : n.t === "diamond" ? s("polygon", { points: `${n.x + n.w / 2},${n.y} ${n.x + n.w},${n.y + n.h / 2} ${n.x + n.w / 2},${n.y + n.h} ${n.x},${n.y + n.h / 2}` })
          : n.t === "cyl" ? s("path", { d: `M${n.x} ${n.y + 9} a${n.w / 2} 9 0 0 1 ${n.w} 0 V${n.y + n.h - 9} a${n.w / 2} 9 0 0 1 -${n.w} 0 Z M${n.x} ${n.y + 9} a${n.w / 2} 9 0 0 0 ${n.w} 0` })
          : s("rect", { x: n.x, y: n.y, width: n.w, height: n.h, rx: "8" });
        body.setAttribute("class", "bd-shape"); if (r) body.setAttribute("filter", r);
        const inset = n.t === "diamond" ? n.w * 0.5 : n.t === "ellipse" ? n.w * 0.72 : n.w - 16;
        g.append(body, label(n, n.x + n.w / 2, n.y + n.h / 2 + (n.t === "cyl" ? 5 : 0), inset, 14));
      }
      if (sel.has(n.id) && sel.size === 1 && !readOnly) g.append(s("rect", { class: "bd-handle", "data-handle": n.id, x: n.x + n.w - 6, y: n.y + n.h - 6, width: 12, height: 12, rx: "2" }));
      return g;
    }
    function draw() {
      const content = s("g", { class: `bd-content font-${font}` });
      world.replaceChildren(s("rect", { class: "bd-bg", x: -20000, y: -20000, width: 40000, height: 40000, fill: "url(#bd-dots)" }), content);
      if (!cur) { world.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`); return; }
      const frames = N().filter((n) => n.t === "frame").sort((a, b) => b.w * b.h - a.w * a.h);
      frames.forEach((n) => content.append(shape(n)));
      const eg = s("g", {});
      E().forEach((e) => { const a = byId(e.a), b = byId(e.b); if (!a || !b) return; const r = route(a, b);
        eg.append(s("g", { class: `bd-e${e.dash ? " dash" : ""}${selEdge === e.id ? " sel" : ""}`, "data-e": e.id }, s("path", { class: "bd-ehit", d: r.d }),
          s("path", { class: "bd-line", d: r.d, "marker-end": e.end === false ? null : "url(#bd-arr)" }),
          e.text ? s("g", {}, s("rect", { class: "bd-elbg", x: r.lx - e.text.length * 3.4 - 6, y: r.ly - 10, width: e.text.length * 6.8 + 12, height: 20, rx: "4" }), s("text", { class: "bd-el", x: r.lx, y: r.ly + 4 }, e.text)) : null)); });
      content.append(eg);
      N().filter((n) => n.t !== "frame").forEach((n) => content.append(shape(n)));
      world.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`);
      zoomTxt.textContent = `${Math.round(cam.k * 100)}%`;
      wrapEl.className = `bd-wrap bd-${theme}`;
      renderSelbar();
    }
    function renderSelbar() {
      const items = [...sel].map(byId).filter(Boolean), e = selEdge && E().find((x) => x.id === selEdge);
      if (readOnly || (!items.length && !e)) { selbar.hidden = true; return; }
      selbar.hidden = false;
      const colourOf = items.length ? items[0].c || 0 : 0;
      selbar.replaceChildren(...[
        items.length ? h("div", { class: "bd-sw", role: "radiogroup", "aria-label": "Colour" }, COLOURS.map((c, i) => h("button", { type: "button", role: "radio", class: `c${i}`, "aria-checked": String(i === colourOf), "aria-label": c, title: c,
          onclick: () => commit(() => items.forEach((n) => (n.c = i))) }))) : null,
        h("button", { type: "button", class: "bd-sb", "aria-pressed": String(!!(items.length ? items[0].dash : e.dash)), onclick: () => commit(() => (items.length ? items.forEach((n) => (n.dash = !n.dash)) : (e.dash = !e.dash))) }, "Dashed"),
        e ? h("button", { type: "button", class: "bd-sb", "aria-pressed": String(e.end !== false), onclick: () => commit(() => (e.end = e.end === false ? true : false)) }, "Arrowhead") : null,
        items.length === 1 || e ? h("button", { type: "button", class: "bd-sb", onclick: () => startEdit(items[0] ? { node: items[0].id } : { edge: e.id }) }, "Edit text") : null,
        items.length ? h("button", { type: "button", class: "bd-sb", onclick: duplicate }, "Duplicate") : null,
        h("button", { type: "button", class: "bd-sb danger", onclick: remove }, "Delete")].filter(Boolean));
    }

    // ---- editing actions
    function remove() { commit(() => { const ids = sel; cur.data.nodes = N().filter((n) => !ids.has(n.id)); cur.data.edges = E().filter((e) => e.id !== selEdge && !ids.has(e.a) && !ids.has(e.b)); sel = new Set(); selEdge = null; }); }
    function duplicate() { const map = {}; commit(() => { [...sel].map(byId).forEach((n) => { const c = { ...clone(n), id: uid(), x: n.x + 24, y: n.y + 24 }; map[n.id] = c.id; N().push(c); });
      E().filter((e) => map[e.a] && map[e.b]).forEach((e) => E().push({ ...clone(e), id: uid(), a: map[e.a], b: map[e.b] })); sel = new Set(Object.values(map)); }); }
    function startEdit(target) {
      if (readOnly) return; editing = target;
      const n = target.node && byId(target.node), e = target.edge && E().find((x) => x.id === target.edge);
      if (!n && !e) { editing = null; return; }
      const r = stage.getBoundingClientRect(), svgR = svg.getBoundingClientRect();
      let x, y, w, hh;
      if (n) { x = n.x; y = n.t === "frame" ? n.y : n.y; w = n.w; hh = n.t === "frame" ? 30 : n.h; }
      else { const rt = route(byId(e.a), byId(e.b)); x = rt.lx - 80; y = rt.ly - 16; w = 160; hh = 32; }
      Object.assign(edit.style, { left: `${svgR.left - r.left + cam.x + x * cam.k}px`, top: `${svgR.top - r.top + cam.y + y * cam.k}px`,
        width: `${Math.max(120, w * cam.k)}px`, height: `${Math.max(34, hh * cam.k)}px`, fontSize: `${Math.max(13, 14 * cam.k)}px` });
      edit.value = n ? n.text || "" : e.text || ""; edit.hidden = false; edit.focus(); edit.select();
    }
    function endEdit(keep) {
      if (!editing) return; const t = editing; editing = null; edit.hidden = true;
      if (!keep) { svg.focus(); return; }
      const v = edit.value.slice(0, t.edge ? 120 : 300);
      const n = t.node && byId(t.node), e = t.edge && E().find((x) => x.id === t.edge);
      if (n && n.t === "text" && !v.trim()) { commit(() => { cur.data.nodes = N().filter((x) => x !== n); sel.delete(n.id); }); }
      else if ((n && n.text !== v) || (e && e.text !== v)) commit(() => { if (n) n.text = v; else e.text = v; });
      svg.focus();
    }
    edit.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { ev.preventDefault(); endEdit(false); } else if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); endEdit(true); } });
    edit.addEventListener("blur", () => endEdit(true));

    // ---- pointer
    const pts = new Map(); let act = null, pinch = null, lastUp = { t: 0, id: null };
    const toWorld = (cx, cy) => { const r = svg.getBoundingClientRect(); return [(cx - r.left - cam.x) / cam.k, (cy - r.top - cam.y) / cam.k]; };
    function hit(wx, wy, skipFrames) {
      const ns = N();
      const top = ns.filter((n) => n.t !== "frame").reverse().find((n) => wx >= n.x && wx <= n.x + n.w && wy >= n.y && wy <= n.y + n.h);
      if (top || skipFrames) return top || null;
      return ns.filter((n) => n.t === "frame").sort((a, b) => a.w * a.h - b.w * b.h).find((n) => wx >= n.x && wx <= n.x + n.w && wy >= n.y && wy <= n.y + n.h) || null;
    }
    function zoomAt(f, cx, cy) { const r = svg.getBoundingClientRect(), px = cx - r.left, py = cy - r.top, k = Math.min(3, Math.max(0.1, cam.k * f));
      cam.x = px - (px - cam.x) * (k / cam.k); cam.y = py - (py - cam.y) * (k / cam.k); cam.k = k; world.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`); zoomTxt.textContent = `${Math.round(k * 100)}%`; }
    svg.addEventListener("pointerdown", (ev) => {
      if (editing) endEdit(true);
      const handleEl = ev.target.closest && ev.target.closest("[data-handle]"), edgeEl = ev.target.closest && ev.target.closest("[data-e]");
      svg.setPointerCapture(ev.pointerId); pts.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), k: cam.k }; act = null; return; }
      const [wx, wy] = toWorld(ev.clientX, ev.clientY);
      const t = readOnly && tool !== "hand" ? "select" : tool;
      if (t === "hand" || ev.button === 1) { act = { pan: true, x: ev.clientX - cam.x, y: ev.clientY - cam.y }; return; }
      if (!cur) return;
      if (t === "select") {
        if (handleEl && !readOnly) { const n = byId(handleEl.dataset.handle); act = { resize: n, before: clone(cur.data) }; return; }
        const n = hit(wx, wy);
        if (!n && edgeEl) { selEdge = edgeEl.dataset.e; sel.clear(); draw(); act = { tap: { edge: selEdge } }; return; }
        if (!n) { if (sel.size || selEdge) { sel.clear(); selEdge = null; draw(); } act = { pan: true, x: ev.clientX - cam.x, y: ev.clientY - cam.y, tap: { bg: true } }; return; }
        selEdge = null;
        if (ev.shiftKey) { sel.has(n.id) ? sel.delete(n.id) : sel.add(n.id); } else if (!sel.has(n.id)) sel = new Set([n.id]);
        const moving = new Set(sel); [...sel].map(byId).filter((f) => f && f.t === "frame").forEach((f) => N().forEach((m) => inside(m, f) && moving.add(m.id)));
        act = readOnly ? { tap: { node: n.id } } : { move: [...moving].map((id) => { const m = byId(id); return [m, m.x, m.y]; }), sx: wx, sy: wy, before: clone(cur.data), tap: { node: n.id } };
        draw(); return;
      }
      if (SHAPE_TOOLS.includes(t)) { act = { make: { id: uid(), t, x: wx, y: wy, w: 1, h: 1, text: "", c: t === "frame" ? 2 : 0 }, sx: wx, sy: wy }; return; }
      if (t === "text") { commit(() => { const n = { id: uid(), t: "text", x: wx - 80, y: wy - 16, w: 160, h: 32, text: "", c: 0 }; N().push(n); sel = new Set([n.id]); }); setTool("select"); startEdit({ node: [...sel][0] }); return; }
      if (t === "arrow" || t === "line") { const a = hit(wx, wy); if (!a) { toast("Start an arrow on a shape, then drag to another"); return; } act = { link: a, end: t === "arrow", x: wx, y: wy }; return; }
      if (t === "draw") { act = { ink: [[wx, wy]] }; }
    });
    svg.addEventListener("pointermove", (ev) => {
      if (!pts.has(ev.pointerId)) return; pts.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (pinch && pts.size === 2) { const [a, b] = [...pts.values()]; zoomAt((pinch.k * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d) / cam.k, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); return; }
      if (!act) return; const [wx, wy] = toWorld(ev.clientX, ev.clientY);
      if (act.pan) { cam.x = ev.clientX - act.x; cam.y = ev.clientY - act.y; world.setAttribute("transform", `translate(${cam.x} ${cam.y}) scale(${cam.k})`); act.moved = true; return; }
      if (act.move) { const dx = wx - act.sx, dy = wy - act.sy; if (Math.abs(dx) + Math.abs(dy) < 2 && !act.moved) return; act.moved = true;
        act.move.forEach(([m, x, y]) => { m.x = Math.round(x + dx); m.y = Math.round(y + dy); }); draw(); return; }
      if (act.resize) { const n = act.resize; n.w = Math.max(30, Math.round(wx - n.x)); n.h = Math.max(20, Math.round(wy - n.y)); act.moved = true; draw(); return; }
      if (act.make) { const m = act.make; m.x = Math.min(wx, act.sx); m.y = Math.min(wy, act.sy); m.w = Math.abs(wx - act.sx); m.h = Math.abs(wy - act.sy); draw();
        world.querySelector(".bd-content").append(shape(m)); return; }
      if (act.link) { act.x = wx; act.y = wy; draw(); const a = act.link, [ax, ay] = centre(a);
        world.querySelector(".bd-content").append(s("path", { class: "bd-line ghost", d: `M${ax} ${ay} L${wx} ${wy}` })); return; }
      if (act.ink) { const last = act.ink[act.ink.length - 1]; if (Math.hypot(wx - last[0], wy - last[1]) < 2 / cam.k) return; act.ink.push([wx, wy]); draw();
        world.querySelector(".bd-content").append(s("path", { class: "bd-ink", d: act.ink.map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join(" ") })); }
    });
    function up(ev) {
      pts.delete(ev.pointerId); if (pts.size < 2) pinch = null;
      const a = act; act = null; if (!a) return;
      const [wx, wy] = toWorld(ev.clientX, ev.clientY);
      if (a.move && a.moved) { undo.push(a.before); redo = []; markDirty(); }
      if (a.resize && a.moved) { undo.push(a.before); redo = []; markDirty(); draw(); }
      if (a.make) { const m = a.make; if (m.w < 12 || m.h < 12) { const dw = m.t === "frame" ? 260 : m.t === "ellipse" || m.t === "diamond" ? 130 : 160, dh = m.t === "frame" ? 180 : m.t === "cyl" ? 64 : m.t === "diamond" ? 90 : 56; m.x = a.sx - dw / 2; m.y = a.sy - dh / 2; m.w = dw; m.h = dh; }
        m.x = Math.round(m.x); m.y = Math.round(m.y); m.w = Math.round(m.w); m.h = Math.round(m.h);
        commit(() => { N().push(m); sel = new Set([m.id]); }); setTool("select"); startEdit({ node: m.id }); }
      if (a.link) { const b = hit(wx, wy); draw();
        if (b && b.id !== a.link.id) { const e = { id: uid(), a: a.link.id, b: b.id, text: "" }; if (!a.end) e.end = false; commit(() => { E().push(e); selEdge = e.id; sel.clear(); }); setTool("select"); }
        else if (!b) toast("Let go on another shape to connect them"); }
      if (a.ink && a.ink.length > 1) { const xs = a.ink.map((p) => p[0]), ys = a.ink.map((p) => p[1]), x0 = Math.min(...xs), y0 = Math.min(...ys);
        commit(() => N().push({ id: uid(), t: "draw", x: Math.round(x0), y: Math.round(y0), w: Math.max(4, Math.round(Math.max(...xs) - x0)), h: Math.max(4, Math.round(Math.max(...ys) - y0)), c: 0, text: "",
          pts: a.ink.map((p) => [Math.round((p[0] - x0) * 10) / 10, Math.round((p[1] - y0) * 10) / 10]) })); }
      // a double tap edits text (pointer capture swallows the browser's own dblclick)
      if (a.tap && !a.moved) { const key = JSON.stringify(a.tap), now = Date.now();
        if (lastUp.id === key && now - lastUp.t < 350) { if (a.tap.node) startEdit({ node: a.tap.node }); else if (a.tap.edge) startEdit({ edge: a.tap.edge });
          else if (a.tap.bg && !readOnly) { commit(() => { const n = { id: uid(), t: "text", x: wx - 80, y: wy - 16, w: 160, h: 32, text: "", c: 0 }; N().push(n); sel = new Set([n.id]); }); startEdit({ node: [...sel][0] }); }
          lastUp = { t: 0, id: null }; } else lastUp = { t: now, id: key }; }
    }
    svg.addEventListener("pointerup", up); svg.addEventListener("pointercancel", up);
    svg.addEventListener("wheel", (ev) => { ev.preventDefault(); zoomAt(Math.exp(-ev.deltaY * (ev.ctrlKey ? 0.01 : 0.0015)), ev.clientX, ev.clientY); }, { passive: false });
    svg.addEventListener("keydown", (ev) => {
      if (editing) return; const k = ev.key, mod = ev.ctrlKey || ev.metaKey;
      if (mod && k.toLowerCase() === "z") { ev.preventDefault(); ev.shiftKey ? doRedo() : doUndo(); return; }
      if (mod && k.toLowerCase() === "y") { ev.preventDefault(); doRedo(); return; }
      if (mod && k.toLowerCase() === "d") { ev.preventDefault(); if (sel.size) duplicate(); return; }
      if ((k === "Delete" || k === "Backspace") && (sel.size || selEdge)) { ev.preventDefault(); remove(); return; }
      if (k === "Enter" && (sel.size === 1 || selEdge)) { ev.preventDefault(); startEdit(sel.size ? { node: [...sel][0] } : { edge: selEdge }); return; }
      if (k === "Escape") { sel.clear(); selEdge = null; setTool("select"); draw(); return; }
      if (k.startsWith("Arrow") && sel.size) { ev.preventDefault(); const d = ev.shiftKey ? 10 : 1;
        commit(() => [...sel].map(byId).forEach((n) => { n.x += k === "ArrowLeft" ? -d : k === "ArrowRight" ? d : 0; n.y += k === "ArrowUp" ? -d : k === "ArrowDown" ? d : 0; })); return; }
      if (!mod && !ev.altKey) { const t = TOOLS.find((x) => x[2] === k.toUpperCase()); if (t && (!readOnly || t[0] === "select" || t[0] === "hand")) setTool(t[0]); }
    });
    function doUndo() { if (!undo.length || readOnly) return; redo.push(clone(cur.data)); cur.data = undo.pop(); sel.clear(); selEdge = null; markDirty(); draw(); }
    function doRedo() { if (!redo.length || readOnly) return; undo.push(clone(cur.data)); cur.data = redo.pop(); sel.clear(); selEdge = null; markDirty(); draw(); }

    function fit() {
      const r = svg.getBoundingClientRect(); if (!r.width) return;
      if (!cur || !N().length) { cam = { x: r.width / 2 - 200, y: 60, k: 1 }; draw(); return; }
      const xs = N().map((n) => n.x), ys = N().map((n) => n.y), x2 = N().map((n) => n.x + n.w), y2 = N().map((n) => n.y + n.h);
      const minx = Math.min(...xs) - 40, miny = Math.min(...ys) - 40, w = Math.max(...x2) - minx + 40, hh = Math.max(...y2) - miny + 40;
      // Readable first: if the whole diagram would be tiny (a phone), fit its width or stay at half size and start top-left.
      const all = Math.min(r.width / w, r.height / hh);
      cam.k = all >= 0.5 ? Math.min(1.2, all) : Math.min(1.2, Math.max(0.5, r.width / w));
      cam.x = all >= 0.5 || cam.k * w <= r.width ? (r.width - w * cam.k) / 2 - minx * cam.k : 12 - minx * cam.k;
      cam.y = (r.width < 640 ? 20 : 64) - miny * cam.k; draw();
    }
    function exportSvg() {
      if (!cur) return;
      const c = world.querySelector(".bd-content"), bb = c.getBBox(), copy = svg.cloneNode(true), live = svg.querySelectorAll("*"), out = copy.querySelectorAll("*");
      live.forEach((el, i) => { const cs = getComputedStyle(el), o = out[i]; if (!o) return;
        ["fill", "stroke", "stroke-width", "stroke-dasharray", "fill-opacity", "opacity", "font-family", "font-size", "font-weight", "text-anchor", "letter-spacing", "display"].forEach((p) => { const v = cs.getPropertyValue(p); if (v) o.style.setProperty(p, v); }); });
      copy.querySelector(".bd-bg").remove(); copy.querySelectorAll(".bd-handle,.bd-ehit,.bd-hit").forEach((x) => x.remove());
      copy.querySelector("g").setAttribute("transform", ""); copy.setAttribute("xmlns", NS);
      copy.setAttribute("viewBox", `${bb.x - 24} ${bb.y - 24} ${bb.width + 48} ${bb.height + 48}`); copy.setAttribute("width", Math.round(bb.width + 48)); copy.setAttribute("height", Math.round(bb.height + 48));
      copy.style.background = getComputedStyle(stage).backgroundColor;
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(copy)], { type: "image/svg+xml" }));
      a.download = `${cur.name.replace(/[^\w -]/g, "").trim() || "diagram"}.svg`; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); toast("Downloaded the diagram");
    }

    // ---- toolbars
    function setTool(t) { tool = t; toolbar.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tool === t))); svg.dataset.tool = t; }
    toolbar.append(...TOOLS.filter(([id]) => !readOnly || id === "select" || id === "hand").map(([id, name, key, d]) => h("button", { type: "button", class: "bd-tool", "data-tool": id, title: `${name} (${key})`, "aria-label": `${name}, shortcut ${key}`, onclick: () => { setTool(id); svg.focus(); } },
      s("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, s("path", { d, fill: "none", stroke: "currentColor", "stroke-width": "1.7", "stroke-linejoin": "round", "stroke-linecap": "round" })), h("kbd", { text: key }))));
    const seg = (opts, val, on) => { const el = h("div", { class: "seg bd-seg", role: "group" }, opts.map(([v, l]) => h("button", { type: "button", "aria-pressed": String(v === val),
      onclick: (e) => { el.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget))); on(v); } }, l))); return el; };
    const style = h("div", { class: "bd-style" },
      readOnly ? null : h("div", { class: "bd-ur" }, h("button", { type: "button", class: "bd-sb", "aria-label": "Undo", title: "Undo (Ctrl+Z)", onclick: doUndo }, "\u21B6"), h("button", { type: "button", class: "bd-sb", "aria-label": "Redo", title: "Redo (Ctrl+Shift+Z)", onclick: doRedo }, "\u21B7")),
      seg([["dark", "Dark"], ["light", "Light"]], theme, (v) => { theme = v; ls.set("wren.board.theme", v); draw(); }),
      seg([["hand", "Hand-drawn"], ["clean", "Clean"], ["mono", "Mono"]], font, (v) => { font = v; ls.set("wren.board.font", v); draw(); }), status);
    const zoom = h("div", { class: "bd-zoombar" }, h("button", { type: "button", "aria-label": "Zoom out", onclick: () => { const r = svg.getBoundingClientRect(); zoomAt(0.8, r.left + r.width / 2, r.top + r.height / 2); } }, "\u2212"),
      zoomTxt, h("button", { type: "button", "aria-label": "Zoom in", onclick: () => { const r = svg.getBoundingClientRect(); zoomAt(1.25, r.left + r.width / 2, r.top + r.height / 2); } }, "+"),
      h("button", { type: "button", "aria-label": "Fit the diagram", title: "Fit", onclick: fit }, "\u2922"),
      h("button", { type: "button", "aria-label": "Full screen", title: "Full screen", onclick: () => { wrapEl.classList.toggle("full"); setTimeout(fit, 60); } }, "\u26F6"));
    stage.append(toolbar, zoom);
    const empty = h("div", { class: "bd-empty" }, h("span", { class: "hand", text: "nothing drawn yet," }), h("h3", { text: "Sketch how your project fits together" }),
      h("p", { class: "muted", text: "Start from a draft of your team's code, a web app template, or a blank page. Everyone in the group sees the same diagram." }),
      readOnly ? null : h("div", { class: "row" }, B("Draw from the project", () => create("project"), "small"), B("Web app template", () => create("template"), "quiet small"), B("Blank", () => create("blank"), "quiet small")));
    wrapEl.append(h("div", { class: "bd-top" }, tabs), style, stage, h("p", { class: "muted bd-help", text: readOnly ? "You can look around this diagram." :
      "Pick a shape and drag on the paper. Arrow: drag from one shape to another. Double-tap anything to write in it. Drag a group to move what's inside it." }));
    setTool("select");

    // ---- stay in step with teammates
    const poll = setInterval(async () => {
      if (!document.body.contains(wrapEl)) { clearInterval(poll); clearTimeout(saveTimer); if (dirty) save(); return; }
      if (document.hidden || busy || dirty || editing || act || conflict) return;
      busy = true;
      try { const list = (await call("GET", "/boards")).boards || [];
        const mine = cur && list.find((b) => b.id === cur.id);
        if (JSON.stringify(list.map((b) => [b.id, b.name])) !== JSON.stringify(boards.map((b) => [b.id, b.name]))) { boards = list; renderTabs(); }
        if (!cur && list.length) { await open(list[0].id); toast(`${list[0].updated_by || "A teammate"} started a diagram`); }
        else if (cur && !mine) { toast(`\u201c${cur.name}\u201d was deleted`); cur = null; if (list.length) await open(list[0].id); else draw(); }
        else if (mine && mine.version > cur.version && !dirty) { const r = await call("GET", `/board?id=${encodeURIComponent(cur.id)}`); cur = r.board; draw(); setStatus(); toast(`${mine.updated_by} updated the diagram`); }
      } catch (e) { /* offline for a moment */ }
      busy = false;
    }, demo ? 60000 : 5000);
    window.addEventListener("beforeunload", () => { if (dirty) save(); });

    (async () => { await loadList(); stage.classList.toggle("is-empty", !boards.length);
      if (!boards.length) { stage.append(empty); draw(); return; }
      const last = ls.get(`wren.board.last.${ctx.groupId}`, null); await open(boards.some((b) => b.id === last) ? last : boards[0].id); })();
    const obs = new MutationObserver(() => { if (cur && empty.isConnected) { empty.remove(); stage.classList.remove("is-empty"); } });
    obs.observe(tabs, { childList: true });
    return wrapEl;
  }

  window.WrenBoard = { view, fromProject, template, mermaid, route };
})();
