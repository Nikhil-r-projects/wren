// ================================================================ the opening story
// Night sky → down the chimney → a warm room where Mishti plays with a yarn ball →
// she leaps at you, cracks the glass and slides down it. Camera follows the scroll;
// everything that moves (smoke, embers, ball, cat, the slide) is simulated with real
// gravity, bounce and friction, in a fixed-step physics loop.
const Story = (() => {
  const cv = $("world"), cx = cv.getContext("2d");
  const smear = $("smear"), mx = smear.getContext("2d");
  const catEl = $("roomCat"), ballEl = $("ball");
  const roomCat = Mishti.create(catEl, colorsOf(cfg));
  let VW = 0, VH = 0, DPR = 1, room = null;          // room = cached background, redrawn on resize
  const photo = new Image(); photo.crossOrigin = "anonymous";
  photo.src = "https://images.unsplash.com/photo-1698170923464-e46a80163f0c?w=500&q=75&auto=format&fit=crop";
  photo.onload = () => { room = null; };
  const rnd = (a, b) => a + Math.random() * (b - a);

  function size() {
    DPR = Math.min(2, devicePixelRatio || 1); VW = innerWidth; VH = innerHeight;
    for (const c of [cv, smear]) { c.width = VW * DPR; c.height = VH * DPR; }
    room = null;
  }
  size(); addEventListener("resize", size);

  // ------------------------------------------------------------ where we are in the story (0..4)
  const ORDER = ["wake", "chimney", "hour", "pounce"].map((id) => document.getElementById(id));
  function storyPos() {
    const y = scrollY;
    for (let i = 0; i < ORDER.length; i++) {
      const s = ORDER[i], top = s.offsetTop, h = s.offsetHeight;
      if (y < top + h) return i + clamp((y - top) / Math.max(1, h - VH * .6));
    }
    const last = ORDER[3]; return 4 + (y - last.offsetTop - last.offsetHeight) / VH;
  }

  // ------------------------------------------------------------ outside: sky, house, chimney smoke
  const skyStars = Array.from({ length: 160 }, () => [rnd(-700, 1700), rnd(-500, 330), rnd(.6, 2.2), rnd(0, 6)]);
  let smoke = [];
  function stepSmoke(dt) {
    if (smoke.length < 70 && Math.random() < dt * 22) smoke.push({ x: 615 + rnd(-6, 6), y: 192, vx: rnd(-6, 6), vy: rnd(-34, -22), r: rnd(5, 9), life: 0 });
    for (const p of smoke) {                         // warm air rises (buoyancy), drag slows it, a breeze pushes it
      p.vy += -14 * dt; p.vx += 10 * dt; p.vx *= 1 - .4 * dt; p.vy *= 1 - .25 * dt;
      p.x += p.vx * dt; p.y += p.vy * dt; p.r += 7 * dt; p.life += dt;
    }
    smoke = smoke.filter((p) => p.life < 7);
  }
  function drawOutside(t, now) {
    const k = Math.max(VW / 1000, VH / 625), z = Math.exp(Math.log(34) * Math.pow(t, 1.9));
    const wide = VW > 720, ccx = lerp(wide ? 330 : 520, 615, ease(clamp(t * 1.15))), ccy = lerp(wide ? 330 : 520, 200, ease(clamp(t * 1.1)));
    cx.setTransform(DPR * k * z, 0, 0, DPR * k * z, DPR * (VW / 2 - ccx * k * z), DPR * (VH / 2 - ccy * k * z));
    const g = cx.createLinearGradient(0, -400, 0, 625); g.addColorStop(0, "#0B0A22"); g.addColorStop(.6, "#2B2152"); g.addColorStop(1, "#4A2E5E");
    cx.fillStyle = g; cx.fillRect(-3000, -3000, 7000, 7000);
    cx.fillStyle = "#FFF3D6";
    for (const s of skyStars) { cx.globalAlpha = .4 + .4 * Math.sin(now / 800 + s[3]); cx.fillRect(s[0], s[1], s[2], s[2]); }
    cx.globalAlpha = 1;
    const mg = cx.createRadialGradient(830, 110, 30, 830, 110, 160); mg.addColorStop(0, "rgba(255,243,214,.35)"); mg.addColorStop(1, "rgba(255,243,214,0)");
    cx.fillStyle = mg; cx.fillRect(600, -100, 460, 420);
    cx.fillStyle = "#FFF3D6"; cx.beginPath(); cx.arc(830, 110, 44, 0, 7); cx.fill();
    cx.fillStyle = "#2B2152"; cx.beginPath(); cx.arc(848, 98, 40, 0, 7); cx.fill();
    // hills and trees
    cx.fillStyle = "#1B1636"; cx.beginPath(); cx.moveTo(-600, 470);
    for (let x = -600; x <= 1700; x += 50) cx.lineTo(x, 430 + Math.sin(x / 140) * 30 + Math.sin(x / 47) * 8);
    cx.lineTo(1700, 900); cx.lineTo(-600, 900); cx.fill();
    cx.fillStyle = "#140F2A"; cx.fillRect(-1000, 520, 3000, 600);
    for (const tx of [150, 205, 820, 880]) { cx.beginPath(); cx.moveTo(tx, 330); cx.lineTo(tx - 32, 530); cx.lineTo(tx + 32, 530); cx.fill(); }
    // smoke (behind the chimney cap)
    for (const p of smoke) { cx.fillStyle = `rgba(190,180,210,${.22 * (1 - p.life / 7)})`; cx.beginPath(); cx.arc(p.x, p.y, p.r, 0, 7); cx.fill(); }
    // the house
    cx.fillStyle = "#3A2A4F"; cx.fillRect(310, 330, 380, 210);
    cx.fillStyle = "#6E3B3B"; cx.fillRect(588, 196, 54, 110);                          // chimney
    cx.strokeStyle = "rgba(0,0,0,.25)"; cx.lineWidth = 1.2;
    for (let y = 204; y < 306; y += 9) { cx.beginPath(); cx.moveTo(588, y); cx.lineTo(642, y); cx.stroke();
      for (let x = 588 + ((y / 9) % 2 ? 9 : 0); x < 642; x += 18) { cx.beginPath(); cx.moveTo(x, y); cx.lineTo(x, y + 9); cx.stroke(); } }
    cx.fillStyle = "#5A2F31"; cx.fillRect(583, 190, 64, 9);
    cx.fillStyle = "#07050C"; cx.fillRect(591, 191, 48, 5);                            // the opening we fall into
    cx.fillStyle = "#24193A"; cx.beginPath(); cx.moveTo(270, 342); cx.lineTo(500, 205); cx.lineTo(730, 342); cx.closePath(); cx.fill();
    cx.strokeStyle = "#E9D9C4"; cx.lineWidth = 4; cx.stroke();
    const win = (x, y, w, h) => {                                                       // warm lit windows
      const wg = cx.createRadialGradient(x + w / 2, y + h / 2, 4, x + w / 2, y + h / 2, w * 1.6); wg.addColorStop(0, "rgba(242,165,65,.35)"); wg.addColorStop(1, "rgba(242,165,65,0)");
      cx.fillStyle = wg; cx.fillRect(x - w, y - h, w * 3, h * 3);
      cx.fillStyle = "#F7C46B"; cx.fillRect(x, y, w, h); cx.strokeStyle = "#E9D9C4"; cx.lineWidth = 4; cx.strokeRect(x, y, w, h);
      cx.beginPath(); cx.moveTo(x + w / 2, y); cx.lineTo(x + w / 2, y + h); cx.moveTo(x, y + h / 2); cx.lineTo(x + w, y + h / 2); cx.lineWidth = 3; cx.stroke();
    };
    win(350, 380, 80, 70); win(570, 380, 80, 70);
    // a little cat silhouette in the left window, tail swaying
    cx.fillStyle = "#2A1B2E"; cx.beginPath(); cx.ellipse(380, 440, 13, 10, 0, 0, 7); cx.arc(380, 424, 8, 0, 7); cx.fill();
    cx.beginPath(); cx.moveTo(374, 419); cx.lineTo(375, 410); cx.lineTo(379, 417); cx.moveTo(381, 417); cx.lineTo(385, 410); cx.lineTo(386, 419); cx.fill();
    cx.strokeStyle = "#2A1B2E"; cx.lineWidth = 3; cx.beginPath(); cx.moveTo(392, 444); cx.quadraticCurveTo(404, 440 + Math.sin(now / 400) * 6, 400, 428); cx.stroke();
    cx.fillStyle = "#2A1B2E"; cx.fillRect(470, 450, 44, 90); cx.fillStyle = "#F2A541"; cx.beginPath(); cx.arc(506, 497, 3, 0, 7); cx.fill();
    // falling into the dark opening
    cx.setTransform(1, 0, 0, 1, 0, 0);
    const dark = clamp((t - .7) / .3); if (dark > 0) { cx.fillStyle = `rgba(7,5,12,${dark})`; cx.fillRect(0, 0, cv.width, cv.height); }
  }

  // ------------------------------------------------------------ the chimney shaft, looking down at the fire
  let embers = Array.from({ length: 90 }, () => ({ a: rnd(0, 6.3), r: rnd(.05, .9), d: rnd(.3, 14), v: rnd(.6, 1.4) }));
  let lastP = 0;
  function drawChimney(p, dt) {
    cx.setTransform(DPR, 0, 0, DPR, 0, 0);
    cx.fillStyle = "#0A0605"; cx.fillRect(0, 0, VW, VH);
    const F = Math.min(VW, VH) * .55, ccx = VW / 2, ccy = VH / 2, off = p * 26, fire = Math.pow(p, 1.6);
    const ring = (d) => ({ w: F * 1.15 / d, h: F * .85 / d });
    for (let n = 16; n >= 1; n--) {                               // far to near
      const d0 = n - (off % 1), d1 = d0 + 1; if (d0 <= .25) continue;
      const a = ring(d0), b = ring(d1);
      const light = clamp(.08 + fire * 1.2 / (1 + (16 - d1) * .25) + .5 / d0);
      const brick = (s) => `rgb(${Math.round(110 * s + 20 * fire)},${Math.round(48 * s + 10 * fire)},${Math.round(36 * s)})`;
      const quad = (pts, s) => { cx.fillStyle = brick(s); cx.beginPath(); pts.forEach(([x, y], i) => (i ? cx.lineTo(x, y) : cx.moveTo(x, y))); cx.closePath(); cx.fill(); };
      const A = [[ccx - a.w, ccy - a.h], [ccx + a.w, ccy - a.h], [ccx + a.w, ccy + a.h], [ccx - a.w, ccy + a.h]];
      const B = [[ccx - b.w, ccy - b.h], [ccx + b.w, ccy - b.h], [ccx + b.w, ccy + b.h], [ccx - b.w, ccy + b.h]];
      quad([A[0], A[1], B[1], B[0]], light * .8); quad([A[1], A[2], B[2], B[1]], light); quad([A[2], A[3], B[3], B[2]], light * .9); quad([A[3], A[0], B[0], B[3]], light * .7);
      cx.strokeStyle = `rgba(20,8,6,${.55})`; cx.lineWidth = Math.max(1, 3 / d0);
      cx.strokeRect(ccx - a.w, ccy - a.h, a.w * 2, a.h * 2);
      const stag = (Math.floor(off) + n) % 2 ? .5 : 0;              // staggered brick joints
      for (let j = 0; j < 4; j++) { const f = (j + stag) / 4;
        for (const [p0, p1, q0, q1] of [[A[0], A[1], B[0], B[1]], [A[1], A[2], B[1], B[2]], [A[2], A[3], B[2], B[3]], [A[3], A[0], B[3], B[0]]]) {
          cx.beginPath(); cx.moveTo(lerp(p0[0], p1[0], f), lerp(p0[1], p1[1], f)); cx.lineTo(lerp(q0[0], q1[0], f), lerp(q0[1], q1[1], f)); cx.stroke(); } }
    }
    const gr = cx.createRadialGradient(ccx, ccy, 0, ccx, ccy, F * (.25 + fire * 2.5));
    gr.addColorStop(0, `rgba(255,214,140,${.25 + fire * .75})`); gr.addColorStop(.4, `rgba(242,120,50,${.15 + fire * .5})`); gr.addColorStop(1, "rgba(242,120,50,0)");
    cx.fillStyle = gr; cx.fillRect(0, 0, VW, VH);
    // embers ride the hot air up towards us; our fall adds to their speed
    const fall = Math.max(0, (p - lastP) / Math.max(dt, 1e-3)) * 26; lastP = p;
    for (const e of embers) {
      e.d -= (e.v * (.8 + fire * 2) + fall * .6) * dt; e.a += dt * .3;
      if (e.d < .25) Object.assign(e, { a: rnd(0, 6.3), r: rnd(.05, .9), d: rnd(10, 16), v: rnd(.6, 1.4) });
      const s = F / e.d, x = ccx + Math.cos(e.a) * e.r * s * 1.1, y = ccy + Math.sin(e.a) * e.r * s * .8, sz = Math.min(6, 2.4 / e.d * 3);
      cx.fillStyle = `rgba(255,${150 + Math.round(80 * Math.random())},80,${clamp(1.4 - e.d / 12)})`; cx.fillRect(x, y, sz, sz);
    }
    const out = clamp((p - .85) / .15); if (out > 0) { cx.fillStyle = `rgba(255,200,140,${out})`; cx.fillRect(0, 0, VW, VH); }
  }

  // ------------------------------------------------------------ the room
  function roomFrame() {
    const mob = VW < 720;
    if (mob) { const k = VW / 600; return { k, ox: VW / 2 - 330 * k, oy: VH * .37 - 545 * k, mob }; }
    const k = Math.max(VW / 1000, VH / 625); return { k, ox: (VW - 1000 * k) / 2, oy: (VH - 625 * k) / 2, mob };
  }
  const FLOOR = 545;
  function buildRoom() {
    const R = roomFrame(), c = document.createElement("canvas"); c.width = VW * DPR; c.height = VH * DPR;
    const g = c.getContext("2d"); const wallTop = R.oy + 470 * R.k;
    g.setTransform(DPR, 0, 0, DPR, 0, 0);
    g.fillStyle = "#33244A"; g.fillRect(0, 0, VW, wallTop); g.fillStyle = "#5A3826"; g.fillRect(0, wallTop, VW, VH);
    g.setTransform(DPR * R.k, 0, 0, DPR * R.k, DPR * R.ox, DPR * R.oy);
    const W0 = -R.ox / R.k - 50, W1 = (VW - R.ox) / R.k + 50, B1 = (VH - R.oy) / R.k + 50;
    const wg = g.createLinearGradient(0, -200, 0, 470); wg.addColorStop(0, "#2A1E40"); wg.addColorStop(1, "#46305A"); g.fillStyle = wg; g.fillRect(W0, -600, W1 - W0, 1070);
    g.fillStyle = "rgba(255,255,255,.025)"; for (let x = Math.floor(W0 / 40) * 40; x < W1; x += 40) g.fillRect(x, -600, 14, 1070);
    // window with the night outside
    g.fillStyle = "#1C1840"; g.fillRect(70, 80, 190, 250); const ng = g.createLinearGradient(0, 80, 0, 330); ng.addColorStop(0, "#1B1846"); ng.addColorStop(1, "#4B3164"); g.fillStyle = ng; g.fillRect(78, 88, 174, 234);
    g.fillStyle = "#FFF3D6"; g.beginPath(); g.arc(205, 135, 20, 0, 7); g.fill(); g.fillStyle = "#1E1A4A"; g.beginPath(); g.arc(214, 129, 18, 0, 7); g.fill();
    for (const [x, y] of [[100, 120], [140, 160], [230, 200], [120, 250], [180, 230]]) { g.fillStyle = "#FFF3D6"; g.fillRect(x, y, 2, 2); }
    g.strokeStyle = "#E9D9C4"; g.lineWidth = 8; g.strokeRect(74, 84, 182, 242); g.lineWidth = 5; g.beginPath(); g.moveTo(165, 84); g.lineTo(165, 326); g.moveTo(74, 205); g.lineTo(256, 205); g.stroke();
    g.fillStyle = "#C8674A"; g.beginPath(); g.moveTo(40, 60); g.quadraticCurveTo(70, 220, 52, 360); g.lineTo(30, 360); g.lineTo(28, 60); g.fill();
    g.beginPath(); g.moveTo(290, 60); g.quadraticCurveTo(262, 220, 278, 360); g.lineTo(300, 360); g.lineTo(302, 60); g.fill();
    g.fillStyle = "#8A4A36"; g.fillRect(20, 52, 290, 10);
    // the framed photo of a real ginger cat (Mauro Lima, Unsplash)
    g.fillStyle = "#E9D9C4"; g.fillRect(352, 96, 118, 146); g.fillStyle = "#2A1B2E"; g.fillRect(360, 104, 102, 130);
    if (photo.complete && photo.naturalWidth) { const iw = photo.naturalWidth, ih = photo.naturalHeight, ar = 102 / 130, sw = Math.min(iw, ih * ar), sh = sw / ar;
      g.drawImage(photo, (iw - sw) / 2, (ih - sh) * .25, sw, sh, 360, 104, 102, 130); }
    // clock: two minutes to the deadline
    g.fillStyle = "#F6EBDD"; g.beginPath(); g.arc(560, 140, 34, 0, 7); g.fill(); g.strokeStyle = "#4A2E22"; g.lineWidth = 4; g.stroke();
    g.lineCap = "round"; g.beginPath(); g.moveTo(560, 140); g.lineTo(558, 116); g.moveTo(560, 140); g.lineTo(551, 114); g.stroke();
    // desk + laptop
    g.fillStyle = "#7A4B32"; g.fillRect(500, 380, 260, 16); g.fillRect(512, 396, 12, 80); g.fillRect(736, 396, 12, 80);
    g.fillStyle = "#2B2B36"; g.fillRect(560, 312, 130, 70); g.fillStyle = "#123B3A"; g.fillRect(566, 318, 118, 58);
    ["#2FB8A6", "#F7C948", "#F2A541", "#CFE3FF", "#2FB8A6"].forEach((col, i) => { g.fillStyle = col; g.fillRect(574 + (i % 2) * 10, 326 + i * 10, 40 + ((i * 37) % 50), 4); });
    g.fillStyle = "#3A3A48"; g.fillRect(546, 380, 158, 6);
    g.fillStyle = "#F6EBDD"; g.fillRect(720, 360, 18, 20); g.fillStyle = "#4A2E22"; g.fillRect(722, 356, 14, 5);  // mug
    // lamp glow
    const lg = g.createRadialGradient(300, 300, 10, 300, 300, 420); lg.addColorStop(0, "rgba(255,200,120,.20)"); lg.addColorStop(1, "rgba(255,200,120,0)"); g.fillStyle = lg; g.fillRect(-200, -200, 1000, 900);
    g.fillStyle = "#4A2E22"; g.fillRect(296, 250, 6, 220); g.fillStyle = "#F7C46B"; g.beginPath(); g.moveTo(270, 250); g.lineTo(330, 250); g.lineTo(316, 210); g.lineTo(284, 210); g.fill();
    // floor
    g.fillStyle = "#2A1E33"; g.fillRect(W0, 462, W1 - W0, 12);
    const fg = g.createLinearGradient(0, 470, 0, 625); fg.addColorStop(0, "#5A3826"); fg.addColorStop(1, "#3B2418"); g.fillStyle = fg; g.fillRect(W0, 474, W1 - W0, B1 - 474);
    g.strokeStyle = "rgba(0,0,0,.25)"; g.lineWidth = 2; for (let y = 486, s = 12; y < B1; y += s, s *= 1.25) { g.beginPath(); g.moveTo(W0, y); g.lineTo(W1, y); g.stroke(); }
    for (let x = Math.floor(W0 / 120) * 120; x < W1; x += 120) { g.beginPath(); g.moveTo(500 + (x - 500) * .55, 474); g.lineTo(500 + (x - 500) * 1.6, B1); g.stroke(); }
    g.fillStyle = "#2B6F6A"; g.beginPath(); g.ellipse(330, 556, 270, 48, 0, 0, 7); g.fill();
    g.strokeStyle = "#F7C948"; g.lineWidth = 4; g.beginPath(); g.ellipse(330, 556, 250, 40, 0, 0, 7); g.stroke();
    return { c, R };
  }

  // ------------------------------------------------------------ physics bodies (room units, y down)
  const G = 2600;                                                // gravity, room units / s²
  const ball = { x: 360, y: FLOOR - 19, vx: 0, vy: 0, a: 0, r: 19 };
  const cat = { x: 220, y: FLOOR, vx: 0, vy: 0, ground: true, face: 1, cool: .6, jcool: 2, paw: 0, sq: 1, sqv: 0 };
  let mode = "play", mt = 0, leap = null, slide = null, trails = [];
  function bounds(R) {
    let lo = (-R.ox) / R.k + 70, hi = (VW - R.ox) / R.k - 70;
    if (!R.mob) hi = Math.min(hi, (VW - Math.min(620, VW * .46) - R.ox) / R.k - 40);   // keep out from under the text
    return [Math.max(lo, 60), Math.max(lo + 200, hi)];
  }
  function stepPlay(dt, R) {
    const [lo, hi] = bounds(R);
    // ball: gravity, bounce with energy loss, rolling friction, walls, spin from rolling
    ball.vy += G * dt; ball.x += ball.vx * dt; ball.y += ball.vy * dt;
    if (ball.y > FLOOR - ball.r) {
      const hit = ball.vy; ball.y = FLOOR - ball.r;
      if (hit > 0) { ball.vy = -hit * .62; if (Math.abs(ball.vy) < 70) ball.vy = 0; if (hit > 260) thump(Math.min(.12, hit / 9000)); }
      ball.vx *= Math.exp(-1.7 * dt);
    }
    if (ball.x < lo) { ball.x = lo; ball.vx = Math.abs(ball.vx) * .6; } if (ball.x > hi) { ball.x = hi; ball.vx = -Math.abs(ball.vx) * .6; }
    ball.a += ball.vx * dt / ball.r;
    // ball against the cat's body (a soft circle)
    const bx = ball.x - cat.x, by = ball.y - (cat.y - 70), dd = Math.hypot(bx, by), minD = ball.r + 58;
    if (dd < minD && dd > 0) { const nx = bx / dd, ny = by / dd, vn = ball.vx * nx + ball.vy * ny;
      ball.x = cat.x + nx * minD; ball.y = cat.y - 70 + ny * minD; if (vn < 0) { ball.vx -= 1.5 * vn * nx; ball.vy -= 1.5 * vn * ny; } }
    if (mode !== "play") return;
    // cat: chase with a spring-damper, bat the ball, jump at it when it's in the air
    cat.cool -= dt; cat.jcool -= dt; cat.paw -= dt;
    const side = ball.x >= cat.x ? 1 : -1, target = ball.x - side * 64, dist = Math.abs(ball.x - cat.x);
    if (cat.ground) { const ax = clamp((target - cat.x) * 11 - cat.vx * 5.5, -2800, 2800); cat.vx += ax * dt; cat.face = side; }
    if (cat.ground && dist < 82 && cat.cool <= 0 && ball.y > FLOOR - 110) {
      ball.vx = side * rnd(430, 780); ball.vy = -rnd(380, 900); cat.cool = rnd(.55, 1.2); cat.paw = .32; tap();
    }
    if (cat.ground && cat.jcool <= 0 && ball.y < FLOOR - 140 && ball.vy < 200 && dist < 190) { cat.vy = -rnd(950, 1150); cat.vx += side * 160; cat.ground = false; cat.jcool = rnd(1.6, 3); }
    integrateCat(dt, lo, hi);
  }
  function integrateCat(dt, lo, hi) {
    cat.vy += G * dt; cat.x += cat.vx * dt; cat.y += cat.vy * dt;
    if (cat.y >= FLOOR) { if (!cat.ground && cat.vy > 300) cat.sqv -= cat.vy * .0009; cat.y = FLOOR; cat.vy = 0; cat.ground = true; cat.vx *= Math.exp(-6 * dt); }
    cat.x = clamp(cat.x, lo + 20, hi - 20);
    cat.sqv += ((1 - cat.sq) * 260 - cat.sqv * 14) * dt; cat.sq += cat.sqv * dt;     // squash spring after landing
  }

  // the leap: a real projectile in 3D, projected through a pinhole camera onto your screen
  function startLeap(R) {
    const Z0 = 1000, Zg = R.mob ? 380 : 430, vz = -1150, T = (Z0 - Zg) / -vz;
    const hc = catHeight(R);                                            // her size in the room, px
    const Xc = (VW / 2 - R.ox) / R.k, Yc = (VH / 2 - R.oy) / R.k;          // room point under screen centre
    const feetTargetPx = VH / 2 + .5 * hc * (Z0 / Zg);                    // land with her body centred on the glass
    const Yt = Yc + (feetTargetPx - VH / 2) / R.k / (Z0 / Zg);
    leap = { X: cat.x, Y: cat.y, Z: Z0, vx: (Xc - cat.x) / T, vy: (Yt - cat.y - .5 * G * T * T) / T, vz, Z0, Zg, Xc, Yc };
    meow();
  }
  function catHeight(R) { return 196 * R.k; }

  // ------------------------------------------------------------ drawing the cat and ball as DOM over the canvas
  function placeCat(sx, sy, scale, rot, flip, sqx = 1, sqy = 1) {
    const w = 180 * scale, h = w * 262 / 240;
    catEl.style.width = w + "px"; catEl.style.height = h + "px";
    catEl.style.transform = `translate(${sx - w / 2}px,${sy - h * .975}px) rotate(${rot}rad) scale(${flip * sqx},${sqy})`;
  }
  let lastCatPose = "";
  const setPose = (p) => { if (p !== lastCatPose) { lastCatPose = p; roomCat.pose(p); } };

  // ------------------------------------------------------------ the main step, called every frame
  let acc = 0, prevS = 0;
  function frame(now, dt) {
    const s = storyPos(); prevS = s;
    const vis = s < 4.35;
    const fade = s < 4 ? 1 : clamp(1 - (s - 4) / .18);
    cv.style.opacity = fade; $("crack").style.opacity = fade; smear.style.opacity = fade;
    if (!vis) { catEl.style.opacity = 0; ballEl.style.opacity = 0; return s; }
    if (s < 1) { stepSmoke(dt); drawOutside(s, now); hideBodies(); copyFade(s); return s; }
    if (s < 2) { drawChimney(s - 1, dt); hideBodies(); copyFade(s); return s; }
    // the room
    if (!room) room = buildRoom();
    const R = room.R;
    cx.setTransform(1, 0, 0, 1, 0, 0); cx.drawImage(room.c, 0, 0);
    const enter = clamp((s - 2) / .12); if (enter < 1) { cx.fillStyle = `rgba(255,200,140,${1 - enter})`; cx.fillRect(0, 0, cv.width, cv.height); }
    // story beats inside the pounce chapter
    const p = s - 3;
    if (p < .06 && mode !== "play") reset();
    if (mode === "play" && p > .1) { mode = "windup"; mt = 0; }
    acc += Math.min(dt, .05); const h = 1 / 120;
    while (acc >= h) { acc -= h; step(h, R); }
    copyFade(s);
    draw(R, now);
    catEl.style.opacity = mode === "gone" ? 0 : fade; ballEl.style.opacity = fade;
    return s;
  }
  function step(h, R) {
    stepPlay(h, R);
    const [lo, hi] = bounds(R);
    if (mode === "windup") {                       // walk to the middle, crouch, wiggle, then go
      mt += h; const mid = clamp((VW / 2 - R.ox) / R.k, lo + 40, hi - 40);
      const ax = clamp((mid - cat.x) * 14 - cat.vx * 7, -2800, 2800); cat.vx += ax * h; cat.face = 1; integrateCat(h, lo - 400, hi + 400);
      if (mt > 1.1 && cat.ground) { mode = "leap"; startLeap(R); }
    } else if (mode === "leap") {
      const L = leap; L.vy += G * h; L.X += L.vx * h; L.Y += L.vy * h; L.Z += L.vz * h;
      if (L.Z <= L.Zg) { L.Z = L.Zg; mode = "stuck"; mt = 0; const P = project(R, L.X, L.Y - 100, L.Z); impact(P.x, P.y); }
    } else if (mode === "stuck") {
      mt += h; if (mt > .35) { mode = "slide"; const P = project(R, leap.X, leap.Y, leap.Z); slide = { x: P.x, y: P.y, vx: rnd(-20, 20), vy: 0, rot: 0, grip: .25, sc: leap.Z0 / leap.Z }; }
    } else if (mode === "slide") {
      // sliding down a vertical pane: gravity minus kinetic friction from her paw pads,
      // with stick-slip — pads grab (static friction) for a moment, then let go with a squeak
      const S = slide, g = 2400, mu = .45;
      S.grip -= h;
      if (S.grip > 0) { S.vy *= Math.exp(-30 * h); }
      else { S.vy += g * (1 - mu) * h; if (Math.random() < h * 2.2 && S.vy > 120) { S.grip = rnd(.05, .12); squeak(); } }
      S.vx += rnd(-60, 60) * h; S.vx *= Math.exp(-2 * h); S.x += S.vx * h; S.y += S.vy * h; S.rot += (S.vx * .0006 - S.rot) * 4 * h;
      const hc = catHeight(R) * S.sc, w = hc * 240 / 262;
      trails.push([S.x - w * .2, S.y - hc * .8, S.x + w * .2, S.y - hc * .8, w * .035]);
      if (S.y - hc > VH + 20) { mode = "gone"; }
    }
  }
  function project(R, X, Y, Z) { const f = 1000 / Z; return { x: R.ox + (leap.Xc + (X - leap.Xc) * f) * R.k, y: R.oy + (leap.Yc + (Y - leap.Yc) * f) * R.k, f }; }
  function reset() {
    mode = "play"; leap = slide = null; trails = []; uncrack(); mx.clearRect(0, 0, smear.width, smear.height);
    cat.y = FLOOR; cat.vy = 0; cat.ground = true; catEl.style.zIndex = 13;
  }
  function impact(x, y) {
    crack(x, y); catEl.style.zIndex = 30; cat.sq = .8; cat.sqv = 0;
  }
  function hideBodies() { catEl.style.opacity = 0; ballEl.style.opacity = 0; }
  function draw(R, now) {
    const toS = (x, y) => [R.ox + x * R.k, R.oy + y * R.k];
    // ball (always in the room) + shadows on the floor
    const [bx, by] = toS(ball.x, ball.y), br = ball.r * R.k;
    ballEl.style.opacity = 1; ballEl.style.width = ballEl.style.height = br * 2 + "px";
    ballEl.style.transform = `translate(${bx - br}px,${by - br}px) rotate(${ball.a}rad)`;
    const shadow = (x, y, w) => { const hgt = clamp((FLOOR - y) / 400); const [sx, sy] = toS(x, FLOOR + 2);
      cx.fillStyle = `rgba(0,0,0,${.28 * (1 - hgt)})`; cx.beginPath(); cx.ellipse(sx * DPR, sy * DPR, w * R.k * DPR * (1 - hgt * .5), 7 * R.k * DPR, 0, 0, 7); cx.fill(); };
    shadow(ball.x, ball.y, 20);
    catEl.style.opacity = mode === "gone" ? 0 : 1;
    if (mode === "play" || mode === "windup") {
      shadow(cat.x, cat.y, 62);
      const [sx, sy] = toS(cat.x, cat.y);
      let pose = cat.paw > 0 ? "paw" : !cat.ground ? "pounce" : Math.abs(cat.vx) > 140 ? "alert" : "sit";
      let wig = 0;
      if (mode === "windup") { pose = mt > .3 ? "alert" : "sit"; if (mt > .45) wig = Math.sin(now / 45) * .05; }
      setPose(pose);
      placeCat(sx, sy, R.k, clamp(cat.vx * .00035, -.18, .18) + wig, cat.face, 2 - cat.sq, cat.sq);
      roomCat.look(cat.face * .5 + (ball.x - cat.x) / 300, (ball.y - (cat.y - 140)) / 300);
      if (mode === "windup" && mt > .45) roomCat.look(0, .3);
    } else if (mode === "leap") {
      const L = leap, P = project(R, L.X, L.Y, L.Z);
      setPose("pounce"); placeCat(P.x, P.y, R.k * P.f, 0, 1); roomCat.look(0, 0);
    } else if (mode === "stuck") {
      const P = project(R, leap.X, leap.Y, leap.Z), q = Math.sin(clamp(mt / .35) * Math.PI) * .08;
      setPose("pounce"); placeCat(P.x, P.y, R.k * P.f, 0, 1, 1 + q, 1 - q);
    } else if (mode === "slide") {
      setPose("pounce"); placeCat(slide.x, slide.y, R.k * slide.sc, slide.rot, 1);
      // paw-pad smears left on the glass as she slides
      mx.setTransform(DPR, 0, 0, DPR, 0, 0); mx.lineCap = "round"; mx.strokeStyle = "rgba(235,240,255,.05)";
      for (let i = Math.max(1, trails.length - 2); i < trails.length; i++) { const a = trails[i - 1], b = trails[i];
        mx.lineWidth = b[4]; mx.beginPath(); mx.moveTo(a[0], a[1]); mx.lineTo(b[0], b[1]); mx.moveTo(a[2], a[3]); mx.lineTo(b[2], b[3]); mx.stroke(); }
    }
    // the words appear once she has slid past them
    $("pounceCopy").style.opacity = mode === "gone" ? 1 : mode === "slide" ? clamp(((slide.y - catHeight(R) * slide.sc) / VH - .45) * 4) : 0;
  }
  function copyFade(s) {
    $("wakeCopy").style.opacity = clamp(1 - (s - .35) / .3);
    $("chimCopy").style.opacity = clamp(Math.min((s - 1.15) / .15, (1.8 - s) / .15));
  }
  function recolor() { roomCat.colors(colorsOf(cfg)); }
  const api = { frame, recolor, get mode() { return mode; } }; window.__story = api; return api;
})();
