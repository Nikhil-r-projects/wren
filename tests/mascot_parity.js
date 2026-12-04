// Prints the JS mascot SVG for a fixed set of poses as JSON (compared with Python in test_wren.py).
const fs = require("fs"), path = require("path");
globalThis.WREN_MASCOTS = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "wren", "data", "mascots.json"), "utf8"));
const M = require(path.join(__dirname, "..", "site", "_src", "mascot.js"));
const cases = JSON.parse(process.argv[2]);
console.log(JSON.stringify(cases.map(([n, st, t, lx, ly]) => M.svgItems(M.scene(n, "#F2A541", M.pose(t, st, [lx, ly]))))));
