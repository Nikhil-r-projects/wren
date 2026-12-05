/* Mishti — Wren's cartoon cat. Original design: a cream-and-ginger chibi cat with big glossy eyes and a teal
   scarf with a little "W" tag. Pure SVG, no images, so she stays crisp at any size and can be recoloured live.

   const m = Mishti.create(element, { fur: "Ginger", eyes: "Green", scarf: "#2FB8A6" });
   m.pose("sit" | "sleep" | "alert" | "happy" | "paw" | "groom" | "pounce" | "xray" | "work");
   m.colors({ fur, eyes, scarf });  m.look(x, y) // -1..1;  m.pet() // hearts
*/
(function () {
  "use strict";
  const FURS = {
    Ginger: { base: "#FFF6EC", patch: "#F2A04A", stripe: "#D97A2B", ear: "#F7B8C2" },
    Tabby: { base: "#F4F1F6", patch: "#A4A0B3", stripe: "#6F6A82", ear: "#F2B8C6" },
    Calico: { base: "#FFF6EC", patch: "#E9A25A", stripe: "#3E3636", ear: "#F7B8C2" },
    Midnight: { base: "#4A4558", patch: "#2E2A39", stripe: "#1D1A25", ear: "#C98CA0" },
    Snow: { base: "#FFFFFF", patch: "#EEE8F0", stripe: "#D6CFDD", ear: "#F7C3CF" },
  };
  const EYES = { Green: ["#B8EE7A", "#3E9B4F"], Amber: ["#FFE08A", "#D38A16"], Blue: ["#BFE8FF", "#2F7FD3"], Violet: ["#E2C6FF", "#7A4FD6"] };
  const INK = "#4A2E22";
  let uid = 0;

  function svg(id, c) {
    const f = FURS[c.fur] || FURS.Ginger, e = EYES[c.eyes] || EYES.Green;
    const eye = (cx, side) => `
      <g class="m-eye" data-side="${side}" style="transform-origin:${cx}px 112px">
        <ellipse cx="${cx}" cy="112" rx="18" ry="21" fill="url(#${id}-iris)" stroke="${INK}" stroke-width="3"/>
        <g class="m-pupil"><ellipse class="m-pupil-core" cx="${cx}" cy="114" rx="9.5" ry="13" fill="#1D1420"/>
          <circle cx="${cx - 5}" cy="104" r="5.6" fill="#fff"/><circle cx="${cx + 5.5}" cy="120" r="2.6" fill="#fff" opacity=".9"/></g>
      </g>`;
    return `
<svg viewBox="0 0 240 262" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Mishti, Wren's cat" style="overflow:visible;width:100%;height:100%">
  <defs>
    <radialGradient id="${id}-iris" cx="45%" cy="38%" r="70%"><stop offset="0" stop-color="${e[0]}"/><stop offset="1" stop-color="${e[1]}"/></radialGradient>
    <radialGradient id="${id}-xray" cx="50%" cy="40%" r="70%"><stop offset="0" stop-color="#E9FFFF"/><stop offset="1" stop-color="#2FD4E8"/></radialGradient>
    <filter id="${id}-soft" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="6" stdDeviation="6" flood-color="#000" flood-opacity=".28"/></filter>
  </defs>
  <g class="m-all" filter="url(#${id}-soft)" style="transform-origin:120px 255px">
    <g class="m-tail" style="transform-origin:160px 238px">
      <path d="M158 240 C200 240 214 200 198 168 C192 156 182 152 176 158" fill="none" stroke="${INK}" stroke-width="23" stroke-linecap="round"/>
      <path class="m-patch-s" d="M158 240 C200 240 214 200 198 168 C192 156 182 152 176 158" fill="none" stroke="${f.patch}" stroke-width="16" stroke-linecap="round"/>
      <path class="m-stripe-s" d="M196 212 l10 4 M201 190 l11 -1 M192 170 l8 -6" stroke="${f.stripe}" stroke-width="4" stroke-linecap="round"/>
    </g>
    <g class="m-body" style="transform-origin:120px 255px">
      <path class="m-base" d="M70 252 C58 206 70 150 120 146 C170 150 182 206 170 252 Z" fill="${f.base}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
      <path class="m-patch" d="M73 236 C66 202 78 166 102 152 C94 186 94 216 100 246 Z" fill="${f.patch}"/>
      <path class="m-patch" d="M167 236 C174 202 162 166 138 152 C146 186 146 216 140 246 Z" fill="${f.patch}"/>
      <g class="m-leg m-leg-l" style="transform-origin:99px 196px">
        <path class="m-base" d="M86 196 C84 222 84 238 88 250 L110 250 C113 236 113 220 111 196 Z" fill="${f.base}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
        <ellipse class="m-base" cx="99" cy="249" rx="15" ry="8.5" fill="${f.base}" stroke="${INK}" stroke-width="3"/>
        <path d="M94 246 v5 M104 246 v5" stroke="${INK}" stroke-width="2" stroke-linecap="round"/>
      </g>
      <g class="m-leg m-leg-r" style="transform-origin:141px 196px">
        <path class="m-base" d="M129 196 C127 220 127 236 130 250 L152 250 C156 238 156 222 154 196 Z" fill="${f.base}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
        <ellipse class="m-base" cx="141" cy="249" rx="15" ry="8.5" fill="${f.base}" stroke="${INK}" stroke-width="3"/>
        <path d="M136 246 v5 M146 246 v5" stroke="${INK}" stroke-width="2" stroke-linecap="round"/>
      </g>
    </g>
    <g class="m-head" style="transform-origin:120px 160px">
      <g class="m-ear m-ear-l" style="transform-origin:78px 74px">
        <path class="m-patch" d="M64 86 L58 28 C72 30 92 46 102 58 Z" fill="${f.patch}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
        <path class="m-earin" d="M69 74 L66 42 C75 46 85 54 91 61 Z" fill="${f.ear}"/>
      </g>
      <g class="m-ear m-ear-r" style="transform-origin:162px 74px">
        <path class="m-patch" d="M176 86 L182 28 C168 30 148 46 138 58 Z" fill="${f.patch}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
        <path class="m-earin" d="M171 74 L174 42 C165 46 155 54 149 61 Z" fill="${f.ear}"/>
      </g>
      <path class="m-base" d="M46 114 C44 70 80 46 120 46 C160 46 196 70 194 114 C192 150 162 170 120 170 C78 170 48 150 46 114 Z" fill="${f.base}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
      <path class="m-patch" d="M54 96 C62 64 90 49 120 49 C150 49 178 64 186 96 C172 84 152 82 140 88 C132 76 108 76 100 88 C88 82 68 84 54 96 Z" fill="${f.patch}"/>
      <path class="m-patch" d="M176 116 C186 122 188 138 180 146 C172 140 170 126 176 116 Z" fill="${f.patch}" opacity=".9"/>
      <path class="m-stripe" d="M112 56 v12 M120 54 v14 M128 56 v12" stroke="${f.stripe}" stroke-width="4" stroke-linecap="round"/>
      <g class="m-eyes">${eye(90, "l")}${eye(150, "r")}</g>
      <g class="m-closed" style="display:none"><path class="m-c-sleep" d="M74 114 Q90 126 106 114 M134 114 Q150 126 166 114" fill="none" stroke="${INK}" stroke-width="4" stroke-linecap="round"/>
        <path class="m-c-happy" d="M76 118 Q90 100 104 118 M136 118 Q150 100 164 118" fill="none" stroke="${INK}" stroke-width="4" stroke-linecap="round" style="display:none"/></g>
      <ellipse cx="74" cy="136" rx="12" ry="6.5" fill="#FF8FA3" opacity=".45"/><ellipse cx="166" cy="136" rx="12" ry="6.5" fill="#FF8FA3" opacity=".45"/>
      <path d="M113 129 Q120 125 127 129 Q122 137 120 137 Q118 137 113 129 Z" fill="#F28CA0" stroke="${INK}" stroke-width="2" stroke-linejoin="round"/>
      <path class="m-mouth" d="M109 141 Q114.5 147 120 141 Q125.5 147 131 141" fill="none" stroke="${INK}" stroke-width="2.6" stroke-linecap="round"/>
      <path class="m-mouth-open" d="M112 141 Q120 156 128 141 Z" fill="#E86A80" stroke="${INK}" stroke-width="2.4" stroke-linejoin="round" style="display:none"/>
      <path d="M62 128 L28 121 M62 135 L26 138 M178 128 L212 121 M178 135 L214 138" stroke="${INK}" stroke-width="1.6" stroke-linecap="round" opacity=".7"/>
      <g class="m-scarf">
        <path class="m-scarf-c" d="M76 158 C100 176 140 176 164 158 L162 172 C140 188 100 188 78 172 Z" fill="${c.scarf}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
        <path class="m-scarf-c" d="M110 178 L130 178 L121 200 Z" fill="${c.scarf}" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>
        <circle cx="120" cy="183" r="6.5" fill="#F7C948" stroke="${INK}" stroke-width="2"/><text x="120" y="186" font-size="7" font-weight="700" text-anchor="middle" fill="${INK}" font-family="system-ui">W</text>
      </g>
    </g>
    <g class="m-fx"></g>
  </g>
</svg>`;
  }

  const POSES = {
    sit: { all: "", head: "", body: "", legL: "", legR: "", earL: "", earR: "", tail: "", eyes: "open", mouth: "smile" },
    sleep: { all: "translateY(6px)", head: "translateY(18px) rotate(-8deg)", body: "scaleY(.92)", legL: "", legR: "", earL: "rotate(-14deg)", earR: "rotate(14deg)", tail: "rotate(30deg)", eyes: "sleep", mouth: "smile" },
    alert: { all: "translateY(10px)", head: "translateY(6px)", body: "scaleY(.9) scaleX(1.06)", legL: "rotate(6deg)", legR: "rotate(-6deg)", earL: "rotate(-6deg) translateY(-6px)", earR: "rotate(6deg) translateY(-6px)", tail: "rotate(-34deg)", eyes: "wide", mouth: "smile" },
    happy: { all: "translateY(-6px)", head: "rotate(-6deg)", body: "", legL: "", legR: "", earL: "", earR: "", tail: "rotate(-18deg)", eyes: "happy", mouth: "open" },
    paw: { all: "", head: "rotate(7deg)", body: "", legL: "", legR: "rotate(-128deg) translateY(-4px)", earL: "", earR: "rotate(8deg)", tail: "rotate(-12deg)", eyes: "open", mouth: "smile" },
    groom: { all: "", head: "rotate(-10deg) translateY(6px)", body: "", legL: "rotate(118deg) translate(-4px,-8px)", legR: "", earL: "rotate(-6deg)", earR: "", tail: "rotate(14deg)", eyes: "sleep", mouth: "open" },
    pounce: { all: "translateY(-10px)", head: "translateY(-4px)", body: "scaleY(1.04)", legL: "rotate(150deg) translateY(-6px)", legR: "rotate(-150deg) translateY(-6px)", earL: "rotate(-18deg)", earR: "rotate(18deg)", tail: "rotate(-40deg)", eyes: "wide", mouth: "open" },
    xray: { all: "", head: "", body: "", legL: "", legR: "", earL: "rotate(-4deg)", earR: "rotate(4deg)", tail: "rotate(-8deg)", eyes: "xray", mouth: "smile" },
    work: { all: "", head: "rotate(4deg) translateY(4px)", body: "", legL: "rotate(-30deg)", legR: "rotate(30deg)", earL: "", earR: "rotate(10deg)", tail: "rotate(-6deg)", eyes: "open", mouth: "smile" },
  };

  function create(el, opts = {}) {
    const id = "mishti" + (++uid);
    const c = Object.assign({ fur: "Ginger", eyes: "Green", scarf: "#2FB8A6" }, opts);
    el.innerHTML = svg(id, c);
    const q = (s) => el.querySelector(s), qa = (s) => [...el.querySelectorAll(s)];
    const parts = { all: q(".m-all"), head: q(".m-head"), body: q(".m-body"), legL: q(".m-leg-l"), legR: q(".m-leg-r"), earL: q(".m-ear-l"), earR: q(".m-ear-r"), tail: q(".m-tail") };
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    Object.values(parts).forEach((p) => { p.style.transformBox = "view-box"; p.style.transition = reduce ? "none" : "transform .45s cubic-bezier(.34,1.4,.64,1)"; });
    let current = "sit", lookX = 0, lookY = 0, raf = 0, t0 = performance.now(), nextBlink = 1200;
    function eyesMode(mode) {
      const open = mode === "open" || mode === "wide" || mode === "xray";
      q(".m-eyes").style.display = open ? "" : "none";
      q(".m-closed").style.display = open ? "none" : "";
      q(".m-c-sleep").style.display = mode === "sleep" ? "" : "none";
      q(".m-c-happy").style.display = mode === "happy" ? "" : "none";
      qa(".m-pupil-core").forEach((p) => { p.setAttribute("rx", mode === "wide" ? 13 : 9.5); p.setAttribute("ry", mode === "wide" ? 16 : 13); });
      qa(".m-eye > ellipse:first-child").forEach((e) => e.setAttribute("fill", `url(#${id}-${mode === "xray" ? "xray" : "iris"})`));
    }
    function pose(name) {
      const P = POSES[name] || POSES.sit; current = name;
      parts.all.style.transform = P.all; parts.head.style.transform = P.head; parts.body.style.transform = P.body;
      parts.legL.style.transform = P.legL; parts.legR.style.transform = P.legR; parts.earL.style.transform = P.earL; parts.earR.style.transform = P.earR;
      parts.tail.dataset.base = P.tail; eyesMode(P.eyes);
      q(".m-mouth").style.display = P.mouth === "open" ? "none" : ""; q(".m-mouth-open").style.display = P.mouth === "open" ? "" : "none";
      const fx = q(".m-fx"); fx.innerHTML = name === "sleep" ? `<text x="186" y="52" font-size="22" font-family="system-ui" font-weight="700" fill="#CFE3FF" class="m-z">z</text><text x="204" y="30" font-size="16" fill="#CFE3FF" font-family="system-ui" font-weight="700">z</text>` : "";
      return api;
    }
    function colors(o) {
      Object.assign(c, o); const f = FURS[c.fur] || FURS.Ginger, e = EYES[c.eyes] || EYES.Green;
      qa(".m-base").forEach((n) => n.setAttribute("fill", f.base)); qa(".m-patch").forEach((n) => n.setAttribute("fill", f.patch));
      q(".m-patch-s").setAttribute("stroke", f.patch); q(".m-stripe-s").setAttribute("stroke", f.stripe); q(".m-stripe").setAttribute("stroke", f.stripe);
      qa(".m-earin").forEach((n) => n.setAttribute("fill", f.ear)); qa(".m-scarf-c").forEach((n) => n.setAttribute("fill", c.scarf));
      const stops = el.querySelectorAll(`#${id}-iris stop`); stops[0].setAttribute("stop-color", e[0]); stops[1].setAttribute("stop-color", e[1]);
      return api;
    }
    function look(x, y) { lookX = Math.max(-1, Math.min(1, x)); lookY = Math.max(-1, Math.min(1, y)); }
    function pet() {
      const fx = q(".m-fx"); const h = document.createElementNS("http://www.w3.org/2000/svg", "text");
      h.textContent = "♥"; h.setAttribute("x", 100 + Math.random() * 40); h.setAttribute("y", 50); h.setAttribute("font-size", 26); h.setAttribute("fill", "#FF7A93");
      h.style.transition = "transform 1.2s ease-out, opacity 1.2s ease-out"; fx.appendChild(h);
      requestAnimationFrame(() => { h.style.transform = `translate(${(Math.random() - .5) * 60}px,-70px)`; h.style.opacity = 0; }); setTimeout(() => h.remove(), 1300);
      const was = current; pose("happy"); setTimeout(() => current === "happy" && pose(was === "happy" ? "sit" : was), 900);
    }
    function tick(now) {
      raf = requestAnimationFrame(tick);
      const t = (now - t0) / 1000;
      if (!reduce) {
        const sway = current === "sleep" ? Math.sin(t * .8) * 3 : current === "alert" || current === "pounce" ? Math.sin(t * 14) * 5 : Math.sin(t * 1.6) * 9;
        parts.tail.style.transform = `${parts.tail.dataset.base || ""} rotate(${sway}deg)`;
        if (current !== "sleep") { const br = Math.sin(t * 2.2) * .008; parts.body.style.scale = String(1 + br); }
        if (now - t0 > nextBlink && ["open"].includes((POSES[current] || {}).eyes)) {
          qa(".m-eye").forEach((e) => (e.style.transform = "scaleY(.08)")); setTimeout(() => qa(".m-eye").forEach((e) => (e.style.transform = "")), 130);
          nextBlink = now - t0 + 2200 + Math.random() * 3200;
        }
      }
      qa(".m-pupil").forEach((p) => (p.style.transform = `translate(${lookX * 5}px,${lookY * 4}px)`));
      q(".m-head").style.translate = `${lookX * 3}px ${lookY * 2}px`;
    }
    qa(".m-eye").forEach((e) => { e.style.transformBox = "view-box"; e.style.transition = "transform .09s"; });
    raf = requestAnimationFrame(tick);
    const api = { pose, colors, look, pet, get current() { return current; }, destroy() { cancelAnimationFrame(raf); el.innerHTML = ""; } };
    pose("sit");
    return api;
  }
  window.Mishti = { create, FURS, EYES };
})();
