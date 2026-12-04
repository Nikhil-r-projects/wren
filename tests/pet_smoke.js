// Runs the website's Mishti for 3 simulated minutes and checks it behaves like the Python brain.
const fs = require("fs"), path = require("path"), assert = require("assert");
const { Pet, Ledge } = require(path.join(__dirname, "..", "site", "_src", "pet.js"));
const sheet = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "wren", "data", "cat", "sheet.json"), "utf8"));
let seed = 7; const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const scr = [0, 0, 1920, 1040], floor = new Ledge(0, 1920, 1040), win = new Ledge(400, 1200, 300, "window");
const p = new Pet(sheet, { x: 900, y: 200, rand });
const seen = new Set(); let onWindow = false;
for (let i = 0; i < 9000; i++) {
  p.step(0.02, i < 6000 ? [floor, win] : [floor], scr, [100, 100]);
  seen.add(p.state); if (p.ledge === win) onWindow = true;
  assert.ok(p.x >= 0 && p.x <= 1920 && p.y <= 1041, "left the screen");
  p.frame();
}
assert.ok(onWindow, "never perched on the window");
assert.strictEqual(p.ledge.kind, "floor", "should fall to the floor after the window closes");
for (const s of ["walk", "sit", "land"]) assert.ok(seen.has(s), "never " + s);
p.grab(p.x, p.y - 60); for (let k = 0; k < 6; k++) p.drag(p.x + 30 * k, 600 - 20 * k, k * 0.016); p.release();
assert.strictEqual(p.state, "fall"); assert.ok(p.vx > 0);
for (let i = 0; i < 400; i++) p.step(0.02, [floor], scr);
assert.strictEqual(p.y, 1040);
p.set("sit", 5); const h = p.hearts; for (let k = 0; k < 30; k++) p.hover(p.x + (k % 2 ? 15 : -15), p.y - 40, k * 0.03);
assert.ok(p.hearts > h, "petting gave no hearts");
p.setPlay("laser"); const x0 = p.x; for (let i = 0; i < 200; i++) p.step(0.02, [floor], scr, [x0 + 500, 1030]);
assert.ok(p.x - x0 > 300, "didn't chase the laser");
console.log("pet.js OK", [...seen].join(","));
