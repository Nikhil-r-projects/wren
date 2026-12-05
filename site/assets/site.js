// Shared site behaviour: theme, progress bar, menu, search, copy, back-to-top, loader, mascots.
(function () {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };
  window.wrenStore = store;

  // theme
  const saved = store.get("wren-theme");
  if (saved) document.documentElement.dataset.theme = saved;
  const tb = $("#themeBtn");
  const isDark = () => document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  if (tb) tb.textContent = isDark() ? "☀ Light" : "☾ Dark";
  if (tb) tb.onclick = () => {
    const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    const next = dark ? "light" : "dark";
    document.documentElement.dataset.theme = next; store.set("wren-theme", next);
    tb.textContent = next === "dark" ? "☀ Light" : "☾ Dark";
  };

  // loader
  addEventListener("load", () => { const l = $(".loader"); if (l) { l.classList.add("done"); setTimeout(() => l.remove(), 500); } });

  // progress + back to top
  const prog = $("#progress"), top = $("#toTop");
  addEventListener("scroll", () => {
    const h = document.documentElement, p = h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight);
    if (prog) prog.style.width = (p * 100).toFixed(1) + "%";
    if (top) top.style.display = h.scrollTop > 700 ? "block" : "none";
  }, { passive: true });
  if (top) top.onclick = () => scrollTo({ top: 0 });

  // mobile menu
  const mb = $("#menuBtn"), nav = $("nav.links");
  if (mb) {
    mb.onclick = () => { const o = nav.classList.toggle("open"); mb.setAttribute("aria-expanded", o); };
    nav.addEventListener("click", (e) => { if (e.target.tagName === "A") { nav.classList.remove("open"); mb.setAttribute("aria-expanded", false); } });
    addEventListener("keydown", (e) => { if (e.key === "Escape" && nav.classList.contains("open")) { nav.classList.remove("open"); mb.setAttribute("aria-expanded", false); mb.focus(); } });
  }

  // toast + copy buttons
  window.toast = (t) => { const el = $(".toast"); if (!el) return; el.textContent = t; el.style.display = "block"; clearTimeout(el._t); el._t = setTimeout(() => (el.style.display = "none"), 1800); };
  $$("pre").forEach((pre) => {
    if (pre.closest(".mockwin")) return;
    const b = document.createElement("button"); b.className = "icon-btn copy"; b.type = "button"; b.textContent = "Copy";
    b.onclick = async () => { try { await navigator.clipboard.writeText(pre.querySelector("code")?.innerText || pre.innerText); b.textContent = "Copied!"; } catch { b.textContent = "Select & copy"; } setTimeout(() => (b.textContent = "Copy"), 1500); };
    pre.appendChild(b);
  });

  // footer year
  $$(".year").forEach((e) => (e.textContent = new Date().getFullYear()));

  // site search over headings, cards, FAQ, specialists
  const input = $("#q"), box = $("#results");
  if (input) {
    const idx = [];
    $$("main section[id]").forEach((s) => {
      $$("h2,h3,summary,.card p,td", s).forEach((el) => idx.push({ id: s.id, title: el.closest(".card")?.querySelector("h3")?.textContent || s.querySelector("h2")?.textContent || "", text: el.textContent.trim() }));
    });
    (window.WREN_SPECIALISTS || []).forEach((p) => idx.push({ href: "customize.html#pins", title: "Specialist: " + p.id, text: p.line }));
    const run = () => {
      const q = input.value.trim().toLowerCase(); box.innerHTML = "";
      if (q.length < 2) { box.style.display = "none"; return; }
      const hits = idx.filter((i) => (i.title + " " + i.text).toLowerCase().includes(q)).slice(0, 8);
      box.innerHTML = hits.length ? hits.map((h) => `<a href="${esc(h.href || "#" + h.id)}"><b>${esc(h.title)}</b><small>${esc(h.text.slice(0, 90))}</small></a>`).join("") : "<div style='padding:8px'>No results</div>";
      box.style.display = "block";
    };
    input.addEventListener("input", run);
    input.addEventListener("keydown", (e) => { if (e.key === "Escape") { input.value = ""; run(); } if (e.key === "ArrowDown") box.querySelector("a")?.focus(); });
    document.addEventListener("click", (e) => { if (!e.target.closest(".search")) box.style.display = "none"; });
  }
  function esc(s) { return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

  // mascots: drawn by mascot.js, the JS twin of the desktop mascot's engine
  window.mascotSVG = (name, accent) => window.WrenMascot.frame(name, accent || "#F2A541", 1, "idle", [0, 0]);
  $$("[data-mascot]").forEach((el) => (el.innerHTML = mascotSVG(el.dataset.mascot, el.dataset.accent)));
  $$("[data-live]").forEach((el) => window.WrenMascot.live(el, { name: el.dataset.live }));

  // hero: the bird acts out what Wren does (click it to skip ahead)
  const hero = $("#heroMascot"), bubble = $("#heroBubble");
  if (hero && bubble && window.WrenPet && window.WREN_CAT) {
    const beats = [["idle", "“Only 5% of drivers will install this. Who's the real user — the traffic police?”"],
      ["working", "Reading 9 sources… scoring how far each one can be trusted."],
      ["alert", "Found it already built: namma-traffic. Name it before the judges do."],
      ["happy", "New angle survives the critique. Judge score 8.1 — build it!"],
      ["idle", "Psst — drag me, pet me, or come play →"]];
    const cv = document.createElement("canvas"); hero.appendChild(cv);
    const ctx = cv.getContext("2d"), img = new Image(); img.src = "assets/cat/sheet.png";
    const pet = new WrenPet.Pet(window.WREN_CAT, { x: 120, y: 10, scale: 4 });
    let W = 0, H = 0, i = 0, timer, last = performance.now(), mood = "idle", press = null, drag = false, pointer = null;
    const fit = () => { const r = hero.getBoundingClientRect(), d = devicePixelRatio || 1; W = r.width; H = r.height; cv.width = W * d; cv.height = H * d; cv.style.width = W + "px"; cv.style.height = H + "px"; ctx.setTransform(d, 0, 0, d, 0, 0); pet.scale = Math.max(3, Math.min(5, Math.round(W / 70))); };
    fit(); addEventListener("resize", fit);
    const show = () => { const [st, line] = beats[i % beats.length]; mood = st; bubble.classList.remove("in"); void bubble.offsetWidth; bubble.textContent = line; bubble.classList.add("in"); };
    const next = () => { i++; show(); clearTimeout(timer); timer = setTimeout(next, 4200); };
    const loc = (e) => { const r = hero.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    hero.addEventListener("pointerdown", (e) => { const [x, y] = loc(e); if (pet.hit(x, y)) { press = [x, y]; hero.setPointerCapture(e.pointerId); } });
    hero.addEventListener("pointermove", (e) => { const [x, y] = loc(e); pointer = [x, y]; const t = performance.now() / 1000;
      if (press && !drag && Math.abs(x - press[0]) + Math.abs(y - press[1]) > 5) { drag = true; pet.grab(x, y); }
      if (drag) pet.drag(x, y, t); else pet.hover(x, y, t); });
    hero.addEventListener("pointerup", () => { if (drag) pet.release(); else if (press) next(); press = null; drag = false; });
    hero.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); next(); } });
    const loop = (now) => { const dt = (now - last) / 1000; last = now;
      pet.step(dt, [new WrenPet.Ledge(10, W - 10, H - 6, "floor")], [0, 0, W, H], pointer, mood === "idle" ? "idle" : mood);
      ctx.clearRect(0, 0, W, H); if (img.complete) WrenPet.draw(ctx, pet, img); requestAnimationFrame(loop); };
    requestAnimationFrame(loop); show(); timer = setTimeout(next, 4200);
  }
})();
