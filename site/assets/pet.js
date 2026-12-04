// Mishti in the browser: a JavaScript twin of wren/pet.py (same physics constants, states and sprite
// sheet). Used by the website's playground and hero. Smoke-tested by tests/pet_smoke.js.
(function (root) {
  "use strict";
  const GRAVITY = 2200, WALK = 70, RUN = 260;

  class Ledge { constructor(x0, x1, y, kind = "floor") { Object.assign(this, { x0, x1, y, kind }); } holds(x) { return this.x0 <= x && x <= this.x1; } }

  class Toy {
    constructor(kind, x, y) { Object.assign(this, { kind, x, y, vx: 0, vy: 0, held: false }); }
    step(dt, ledges, scr) {
      if (this.held) return;
      const [x0, , x1] = scr;
      this.vy += GRAVITY * dt;
      let ny = this.y + this.vy * dt;
      this.x += this.vx * dt;
      if (this.x < x0 + 8 || this.x > x1 - 8) { this.vx = -this.vx * 0.7; this.x = Math.min(Math.max(this.x, x0 + 8), x1 - 8); }
      for (const L of ledges) {
        if (L.holds(this.x) && this.y <= L.y && L.y <= ny && this.vy > 0) {
          ny = L.y; this.vy = Math.abs(this.vy) > 160 ? -this.vy * 0.45 : 0; this.vx *= 0.92;
        }
      }
      this.y = ny;
      if (Math.abs(this.vx) < 4) this.vx = 0;
    }
  }

  const ANIM_FOR = { sit: "sit", walk: "walk", run: "run", sleep: "sleep", groom: "groom", stretch: "stretch", meow: "meow",
    jump: "jump", fall: "fall", land: "land", held: "dangle", happy: "happy", alert: "alert", work: "work", sad: "sad", bat: "bat" };

  class Pet {
    constructor(sheet, opts = {}) {
      this.S = sheet;
      Object.assign(this, { x: 300, y: 100, scale: 3, vx: 0, vy: 0, facing: 1, state: "fall", stateT: 0, stateLen: 0,
        targetX: null, ledge: null, play: null, toy: null, hearts: 0, animT: 0, petMotion: [], dragHist: [], grabDx: 0, fx: [] }, opts);
      this.rand = opts.rand || Math.random;
    }
    get size() { return [this.S.frame[0] * this.scale, this.S.frame[1] * this.scale]; }
    bbox() { const [w, h] = this.size, g = this.S.ground * this.scale; return [this.x - w / 2, this.y - g, this.x + w / 2, this.y - g + h]; }
    hit(px, py) { const [x0, y0, x1, y1] = this.bbox(); return x0 + (x1 - x0) * 0.15 <= px && px <= x1 - (x1 - x0) * 0.15 && y0 + (y1 - y0) * 0.1 <= py && py <= y1; }
    set(state, len = 0) { if (state !== this.state) this.animT = 0; this.state = state; this.stateT = 0; this.stateLen = len; }
    grab(px, py) { this.set("held"); this.grabDx = this.x - px; this.dragHist = [[px, py, 0]]; this.ledge = null; }
    drag(px, py, t) { if (this.state !== "held") return; this.x = px + this.grabDx; this.y = py + 22 * this.scale; this.dragHist = this.dragHist.concat([[px, py, t]]).slice(-6); }
    release() {
      if (this.state !== "held") return;
      const h = this.dragHist;
      if (h.length >= 2 && h[h.length - 1][2] > h[0][2]) {
        const dt = h[h.length - 1][2] - h[0][2];
        this.vx = Math.max(-1600, Math.min(1600, (h[h.length - 1][0] - h[0][0]) / dt));
        this.vy = Math.max(-1600, Math.min(1600, (h[h.length - 1][1] - h[0][1]) / dt));
      } else { this.vx = this.vy = 0; }
      this.set("fall");
    }
    hover(px, py, t) {
      if (!this.hit(px, py) || ["held", "fall", "jump"].includes(this.state)) { this.petMotion = []; return; }
      this.petMotion = this.petMotion.filter((m) => t - m[1] < 1).concat([[px, t]]);
      let travel = 0;
      for (let i = 0; i < this.petMotion.length - 1; i++) travel += Math.abs(this.petMotion[i + 1][0] - this.petMotion[i][0]);
      if (travel > 40 * this.scale && this.state !== "happy") {
        this.hearts++; this.set("happy", 1.6); this.vx = 0;
        this.fx.push(["heart", this.x + (this.rand() * 16 - 8) * this.scale, this.y - 30 * this.scale, 1.2]);
        this.petMotion = [];
      }
    }
    poke() { if (this.ledge && !["held", "sleep"].includes(this.state)) this.set("meow", 0.6); else if (this.state === "sleep") this.set("alert", 0.5); }
    setPlay(mode) { this.play = mode; this.toy = (mode === "yarn" || mode === "mouse") ? new Toy(mode, this.x + 120 * this.facing, this.y - 200) : null; }
    ground(ledges) { let best = null; for (const L of ledges) if (L.holds(this.x) && Math.abs(L.y - this.y) < 1.5 && (!best || L.y < best.y)) best = L; return best; }
    jumpTo(L) {
      const tx = Math.min(Math.max(this.x, L.x0 + 40), L.x1 - 40), dy = L.y - this.y, apex = Math.min(dy, 0) - 60;
      const vy = -Math.sqrt(2 * GRAVITY * Math.max(10, -apex)), tUp = -vy / GRAVITY, tDown = Math.sqrt(2 * Math.max(1, L.y - (this.y + apex)) / GRAVITY);
      this.vx = (tx - this.x) / (tUp + tDown); this.vy = vy; this.facing = this.vx >= 0 ? 1 : -1; this.ledge = null; this.set("jump");
    }
    choose(ledges) {
      const L = this.ledge, win = ledges.find((w) => w.kind === "window" && w !== L);
      if (win && L && L.kind === "floor" && this.rand() < 0.35 && Math.abs(win.y - this.y) < 520) return this.jumpTo(win);
      const r = this.rand();
      if (r < 0.38) { const span = L ? L.x1 - L.x0 : 400; this.targetX = L ? Math.min(Math.max(this.x + (this.rand() * 1.2 - 0.6) * Math.min(span, 700), L.x0 + 20), L.x1 - 20) : this.x; this.set("walk"); }
      else if (r < 0.62) this.set("sit", 2.5 + this.rand() * 3.5);
      else if (r < 0.76) this.set("groom", 2 + this.rand() * 1.5);
      else if (r < 0.86) this.set("stretch", 1.4);
      else if (r < 0.93) this.set("meow", 0.7);
      else this.set("sleep", 8 + this.rand() * 12);
    }
    step(dt, ledges, scr, pointer = null, mood = "idle") {
      dt = Math.min(dt, 0.05);
      this.stateT += dt; this.animT += dt;
      this.fx = this.fx.map(([k, x, y, l]) => [k, x, y - 40 * dt, l - dt]).filter((f) => f[3] > 0);
      const [x0, , x1, y1] = scr;
      if (this.state === "jump" || this.state === "fall") {
        this.vy += GRAVITY * dt;
        const ny = this.y + this.vy * dt;
        this.x += this.vx * dt;
        if (this.x < x0 + 20 || this.x > x1 - 20) { this.vx = -this.vx * 0.5; this.x = Math.min(Math.max(this.x, x0 + 20), x1 - 20); }
        let landed = null;
        if (this.vy > 0) for (const L of [...ledges].sort((a, b) => a.y - b.y)) if (L.holds(this.x) && this.y <= L.y && L.y <= ny) { landed = L; break; }
        if (this.vy > 0 && this.state === "jump") this.state = "fall";
        if (landed) { this.y = landed.y; this.vx = this.vy = 0; this.ledge = landed; this.set("land", 0.25); }
        else { this.y = Math.min(ny, y1 + 400); if (this.y > y1 + 300) { this.y = y1 - 1; this.vy = 0; } }
        return;
      }
      if (this.state === "held") return;
      const g = this.ground(ledges);
      if (!g) { this.ledge = null; this.vy = 0; this.set("fall"); return; }
      this.ledge = g;
      if (mood === "working" && this.state !== "work") this.set("work");
      else if (mood === "alert" && this.state !== "alert") { this.set("alert", 3); this.fx.push(["bang", this.x, this.y - 34 * this.scale, 1]); }
      else if (mood === "happy" && this.state !== "happy") { this.set("happy", 2.5); this.fx.push(["heart", this.x, this.y - 34 * this.scale, 1.4]); }
      else if (mood === "sleep" && this.state !== "sleep") this.set("sleep", 3600);
      else if (mood === "sad" && this.state !== "sad") this.set("sad", 3);
      if (this.state === "work" && mood !== "working") this.set("stretch", 1.2);
      if (this.state === "sleep" && mood !== "sleep" && this.stateLen >= 3600) this.set("stretch", 1.2);
      if (this.state === "sleep" && Math.floor(this.stateT * 1.2) !== Math.floor((this.stateT - dt) * 1.2)) this.fx.push(["zzz", this.x + 10 * this.scale * this.facing, this.y - 22 * this.scale, 1.6]);
      if (this.play === "laser" && pointer && this.state !== "sleep") return this.chase(pointer[0], pointer[1], dt, null, ledges);
      if (this.toy) { this.toy.step(dt, ledges, scr); if (!this.toy.held && this.state !== "sleep") return this.chase(this.toy.x, this.toy.y, dt, this.toy, ledges); }
      if (this.state === "walk" && this.targetX !== null) {
        const d = this.targetX - this.x; this.facing = d > 0 ? 1 : -1;
        const sx = WALK * dt * this.facing;
        if (Math.abs(d) <= Math.abs(sx) || !g.holds(this.x + sx)) { this.targetX = null; this.set("sit", 1.5 + this.rand() * 2.5); } else this.x += sx;
        return;
      }
      if (["land", "sit", "groom", "stretch", "meow", "happy", "alert", "sad", "bat", "run"].includes(this.state) && this.stateLen && this.stateT >= this.stateLen) this.choose(ledges);
      else if (this.state === "sleep" && this.stateT >= this.stateLen && mood !== "sleep") this.set("stretch", 1.2);
      else if (this.state === "sit" && !this.stateLen) this.set("sit", 2);
    }
    chase(tx, ty, dt, toy = null, ledges = []) {
      const d = tx - this.x;
      if (Math.abs(d) < 14 * this.scale) {
        if (this.state !== "bat") this.set("bat", 0.36);
        if (toy && Math.abs(ty - this.y) < 30 * this.scale) {
          toy.vx = this.facing * (260 + this.rand() * 260); toy.vy = -(250 + this.rand() * 270);
          if (toy.kind === "mouse" && this.rand() < 0.25) this.fx.push(["heart", this.x, this.y - 34 * this.scale, 1.2]);
        } else if (!toy && ty < this.y - 60 * this.scale && this.stateT > 0.3) { this.vx = this.facing * 120; this.vy = -900; this.ledge = null; this.set("jump"); }
        return;
      }
      this.facing = d > 0 ? 1 : -1;
      const speed = Math.abs(d) > 60 ? RUN : WALK * 1.6, nx = this.x + speed * dt * this.facing;
      if (ty < this.y - 40 && Math.abs(d) < 260) {
        const up = [...ledges].sort((a, b) => b.y - a.y).find((L) => L.y < this.y - 20 && L.holds(tx) && L.y <= ty + 30);
        if (up) return this.jumpTo(up);
      }
      if (this.ledge && !this.ledge.holds(nx)) {
        if (ty > this.y + 20) { this.x = nx; this.ledge = null; this.vx = speed * 0.6 * this.facing; this.vy = -260; this.set("jump"); }
        else if (this.state !== "sit") this.set("sit");
        return;
      }
      this.x = nx;
      if (!["run", "walk"].includes(this.state)) this.set(speed === RUN ? "run" : "walk");
      else if (this.state === "walk" && speed === RUN) this.state = "run";
    }
    frame() {
      let name = ANIM_FOR[this.state] || "sit";
      if (name === "sit" && (this.animT % 4.3) < 0.12) name = "blink";
      const frames = this.S.animations[name], total = frames.reduce((a, f) => a + f.ms, 0) / 1000;
      const t = total ? this.animT % total : 0;
      let acc = 0;
      for (const f of frames) { acc += f.ms / 1000; if (t < acc) return [name, f.i, this.facing]; }
      return [name, frames[frames.length - 1].i, this.facing];
    }
  }

  // Draws a pet (and its toy + effects) onto a 2D canvas. img = the sheet.png Image.
  function draw(ctx, pet, img, opts = {}) {
    const [fw, fh] = pet.S.frame, s = pet.scale, g = pet.S.ground;
    ctx.imageSmoothingEnabled = false;
    const blit = (i, facing, x, y, sc) => ctx.drawImage(img, i * fw, facing >= 0 ? 0 : fh, fw, fh, Math.round(x), Math.round(y), fw * sc, fh * sc);
    const fxi = (k) => pet.S.animations["fx_" + k][0].i;
    if (pet.toy) blit(fxi(pet.toy.kind), 1, pet.toy.x - fw * s / 2, pet.toy.y - g * s, s);
    const [, i, facing] = pet.frame();
    blit(i, facing, pet.x - fw * s / 2, pet.y - g * s, s);
    for (const [k, x, y, life] of pet.fx) {
      ctx.globalAlpha = Math.min(1, life * 1.5);
      blit(fxi(k), 1, x - fw * (s - 1) / 2, y - fh * (s - 1) / 2, Math.max(2, s - 1));
      ctx.globalAlpha = 1;
    }
    if (pet.play === "laser" && opts.pointer) blit(fxi("laser"), 1, opts.pointer[0] - 20 * s, opts.pointer[1] - 20 * s, s);
  }

  root.WrenPet = { Pet, Toy, Ledge, draw };
  if (typeof module !== "undefined") module.exports = root.WrenPet;
})(typeof window !== "undefined" ? window : globalThis);
