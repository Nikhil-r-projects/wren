// JavaScript twin of wren/mascot_model.py (pose + scene + SVG). Kept in lock-step by
// tests/mascot_parity.js, which compares this output with the Python output path-for-path.
(function (root) {
  "use strict";
  const GROUND = 96;
  const D = () => root.WREN_MASCOTS;

  function shade(hex, f = 0.72) {
    let h = hex.replace("#", "");
    if (h.length === 3) h = [...h].map((c) => c + c).join("");
    return "#" + [0, 2, 4].map((i) => Math.max(0, Math.min(255, Math.trunc(parseInt(h.slice(i, i + 2), 16) * f))).toString(16).padStart(2, "0")).join("");
  }
  function colors(accent) {
    const p = D().palette;
    return { body: accent, shade: shade(accent), deep: shade(accent, 0.5), light: p.light, ink: p.ink };
  }
  const pyMod = (a, n) => ((a % n) + n) % n;
  function pulse(t, period, length, offset = 0) {
    const x = pyMod(t + offset, period);
    return x < length ? Math.sin((Math.PI * x) / length) : 0;
  }

  function pose(t, state = "idle", look = [0, 0]) {
    const lx = Math.max(-1, Math.min(1, look[0])), ly = Math.max(-1, Math.min(1, look[1]));
    const p = { state, dy: 0, sx: 1, sy: 1, rot: 0, parts: { tail: 0, head: 0, wing: 0 }, eye_scale: 1,
      look: [lx * 2.2, ly * 1.6], dots: 0, zzz: null, sparkles: [], bang: false };
    const breathe = Math.sin(t * 2.1);
    p.sy = 1 + 0.018 * breathe;
    p.sx = 1 - 0.010 * breathe;
    const blink = Math.max(pulse(t, 4.3, 0.16), pulse(t, 11.0, 0.14, 6.7));
    p.eye_scale = 1 - 0.9 * blink;
    if (state === "idle") {
      p.parts.tail = 16 * pulse(t, 3.1, 0.35);
      p.parts.head = 4 * Math.sin(t * 0.8) + 7 * pulse(t, 7.0, 1.2, 3);
      p.dy = -6 * pulse(t, 9.5, 0.45, 5);
    } else if (state === "working") {
      p.parts.head = 6 * Math.sin(t * 9);
      p.parts.tail = 8 * Math.abs(Math.sin(t * 4.5));
      p.dy = -1.5 * Math.abs(Math.sin(t * 9));
      p.dots = Math.floor(t * 3) % 4;
      p.look = [1.6, 1.2];
    } else if (state === "happy") {
      const hop = Math.abs(Math.sin(t * 6.0));
      p.dy = -14 * hop;
      p.sy = 1 - 0.10 * (1 - hop); p.sx = 1 + 0.08 * (1 - hop);
      p.parts.wing = -30 * Math.abs(Math.sin(t * 18));
      p.parts.tail = 18;
      p.eye_scale = 0.35;
      p.sparkles = [0, 1, 2, 3].map((i) => [pyMod(20 + 37 * i + t * 40, 100), 8 + 10 * ((i * 7) % 3), 0.5 + 0.5 * Math.sin(t * 8 + i)]);
    } else if (state === "alert") {
      p.rot = 4 * Math.sin(t * 22);
      p.parts.tail = 24;
      p.eye_scale = 1.25;
      p.bang = true;
    } else if (state === "sleep") {
      p.eye_scale = 0.06;
      p.sy = 1 + 0.035 * Math.sin(t * 1.2);
      p.parts.head = -10;
      p.parts.tail = -10;
      p.look = [0, 0];
      p.zzz = pyMod(t * 0.6, 1.0);
    }
    return p;
  }

  function rot(x, y, cx, cy, deg) {
    if (!deg) return [x, y];
    const a = (deg * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a);
    return [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c];
  }
  function transform(pts, sh, ch, p) {
    const part = sh.part || "body", piv = ch.pivots || {}, role = sh.role, out = [];
    for (let i = 0; i < pts.length; i += 2) {
      let x = pts[i], y = pts[i + 1];
      if (role === "eye" || role === "shine") {
        const ec = sh._ec;
        y = ec[1] + (y - ec[1]) * p.eye_scale;
        x += p.look[0]; y += p.look[1];
      }
      if (part in p.parts && part in piv) {
        [x, y] = sh.mirror ? rot(x, y, 100 - piv[part][0], piv[part][1], -p.parts[part]) : rot(x, y, piv[part][0], piv[part][1], p.parts[part]);
      }
      x = 50 + (x - 50) * p.sx;
      y = GROUND + (y - GROUND) * p.sy;
      [x, y] = rot(x, y, 50, GROUND, p.rot);
      out.push(x, y + p.dy);
    }
    return out;
  }
  function ellipsePts(cx, cy, rx, ry, n = 20) {
    const pts = [];
    for (let k = 0; k < n; k++) { const a = (2 * Math.PI * k) / n; pts.push(cx + rx * Math.cos(a), cy + ry * Math.sin(a)); }
    return pts;
  }
  function scene(name, accent, p) {
    const ch = D()[name] || D().wren, col = colors(accent), items = [];
    for (const sh0 of ch.shapes) {
      const fill = col[sh0.fill], t = sh0.type;
      if (t === "circle") {
        const rx = sh0.rx ?? sh0.r, ry = sh0.ry ?? sh0.r;
        const sh = Object.assign({}, sh0, { _ec: sh0.role === "shine" ? (sh0.eye || [sh0.cx, sh0.cy]) : [sh0.cx, sh0.cy] });
        items.push({ kind: "poly", fill, points: transform(ellipsePts(sh0.cx, sh0.cy, rx, ry), sh, ch, p), smooth: true });
      } else {
        const pts = transform(sh0.points, Object.assign({}, sh0, { _ec: [0, 0] }), ch, p);
        if (t === "stroke") items.push({ kind: "stroke", fill, points: pts, width: sh0.width || 2 });
        else items.push({ kind: "poly", fill, points: pts, smooth: t === "blob" });
      }
    }
    for (let i = 0; i < p.dots; i++) items.push({ kind: "dot", fill: col.body, cx: 80 + i * 6, cy: 10, r: 2.2 });
    for (const [sx, sy, a] of p.sparkles) items.push({ kind: "spark", fill: col.body, cx: sx, cy: sy, r: 2 + 2 * a });
    if (p.zzz !== null) { const z = p.zzz; items.push({ kind: "text", fill: col.body, x: 76 + 10 * z, y: 22 - 16 * z, text: "z", size: 9 + 7 * z, alpha: 1 - z }); }
    if (p.bang) items.push({ kind: "text", fill: col.body, x: 86, y: 18, text: "!", size: 20, alpha: 1 });
    return items;
  }

  function f(v) { let s = (Math.round(v * 100) / 100).toFixed(2); if (s.includes(".")) s = s.replace(/0+$/, "").replace(/\.$/, ""); return s === "-0" ? "-0" : s; }
  function closedPath(pts) {
    const P = []; for (let i = 0; i < pts.length; i += 2) P.push([pts[i], pts[i + 1]]);
    const n = P.length, mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const m0 = mid(P[0], P[1]);
    let d = `M${f(m0[0])},${f(m0[1])}`;
    for (let i = 1; i <= n; i++) { const c = P[i % n], nx = mid(P[i % n], P[(i + 1) % n]); d += `Q${f(c[0])},${f(c[1])} ${f(nx[0])},${f(nx[1])}`; }
    return d + "Z";
  }
  function openPath(pts) {
    const P = []; for (let i = 0; i < pts.length; i += 2) P.push([pts[i], pts[i + 1]]);
    if (P.length < 3) return "M" + P.map(([x, y]) => `${f(x)},${f(y)}`).join(" L");
    let d = `M${f(P[0][0])},${f(P[0][1])}`;
    for (let i = 1; i < P.length - 1; i++) {
      const end = i === P.length - 2 ? P[i + 1] : [(P[i][0] + P[i + 1][0]) / 2, (P[i][1] + P[i + 1][1]) / 2];
      d += `Q${f(P[i][0])},${f(P[i][1])} ${f(end[0])},${f(end[1])}`;
    }
    return d;
  }
  function svgItems(items) {
    return items.map((it) => {
      if (it.kind === "poly") {
        if (it.smooth) return `<path d="${closedPath(it.points)}" fill="${it.fill}"/>`;
        const pts = []; for (let i = 0; i < it.points.length; i += 2) pts.push(`${f(it.points[i])},${f(it.points[i + 1])}`);
        return `<polygon points="${pts.join(" ")}" fill="${it.fill}"/>`;
      }
      if (it.kind === "stroke") return `<path d="${openPath(it.points)}" fill="none" stroke="${it.fill}" stroke-width="${f(it.width)}" stroke-linecap="round" stroke-linejoin="round"/>`;
      if (it.kind === "spark") {
        const { cx, cy, r } = it;
        return `<path d="M${f(cx)},${f(cy - r)}L${f(cx + r * .3)},${f(cy - r * .3)}L${f(cx + r)},${f(cy)}L${f(cx + r * .3)},${f(cy + r * .3)}L${f(cx)},${f(cy + r)}L${f(cx - r * .3)},${f(cy + r * .3)}L${f(cx - r)},${f(cy)}L${f(cx - r * .3)},${f(cy - r * .3)}Z" fill="${it.fill}"/>`;
      }
      if (it.kind === "dot") return `<circle cx="${f(it.cx)}" cy="${f(it.cy)}" r="${f(it.r)}" fill="${it.fill}"/>`;
      if (it.kind === "text") return `<text x="${f(it.x)}" y="${f(it.y)}" font-size="${f(it.size)}" font-weight="800" font-family="Inter,system-ui,sans-serif" fill="${it.fill}" opacity="${f(it.alpha)}">${it.text}</text>`;
      return "";
    }).join("");
  }
  function frame(name, accent, t, state, look) {
    return `<svg viewBox="0 0 100 100" width="100%" height="100%" role="img" aria-label="${(D()[name] || D().wren).name}">${svgItems(scene(name, accent, pose(t, state, look)))}</svg>`;
  }

  // Live animated mascot in a page element. Eyes follow the pointer; respects reduced motion.
  function live(el, opts = {}) {
    const o = Object.assign({ name: "wren", accent: "#F2A541", state: "idle" }, opts);
    let look = [0, 0], t0 = performance.now(), raf;
    const reduce = root.matchMedia && root.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const onMove = (e) => {
      const r = el.getBoundingClientRect();
      look = [(e.clientX - (r.left + r.width / 2)) / 400, (e.clientY - (r.top + r.height / 2)) / 300];
    };
    root.addEventListener("pointermove", onMove, { passive: true });
    const tick = (now) => {
      const t = reduce ? 1 : (now - t0) / 1000;
      el.innerHTML = frame(o.name, o.accent, t, o.state, look);
      if (!reduce) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return { set(k) { Object.assign(o, k); if (reduce) el.innerHTML = frame(o.name, o.accent, 1, o.state, look); },
             stop() { cancelAnimationFrame(raf); root.removeEventListener("pointermove", onMove); } };
  }

  root.WrenMascot = { pose, scene, svgItems, frame, live, colors, shade };
  if (typeof module !== "undefined") module.exports = root.WrenMascot;
})(typeof window !== "undefined" ? window : globalThis);
