// Loads extension.js against a fake `vscode` module: activation, commands, webview HTML, showMe.
const Module = require("module");
const path = require("path");
const fs = require("fs");
const os = require("os");
const assert = require("assert");

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "wrenext-"));
fs.writeFileSync(path.join(tmp, "a.py"), "line1\nline2\nline3\n");
const calls = { commands: {}, decorations: 0, shown: [] };
const Range = function (a, b, c, d) { this.start = { line: a, character: b }; this.end = { line: c, character: d }; };
const fakeEditor = {
  setDecorations: () => calls.decorations++, revealRange: () => {}, selection: null,
};
const vscode = {
  workspace: {
    getConfiguration: () => ({ get: (k) => ({ port: 1, autoStart: false, revealSeconds: 0.01 }[k]) }),
    workspaceFolders: [{ uri: { fsPath: tmp } }], getWorkspaceFolder: () => null,
    openTextDocument: async (p) => ({ lineCount: 3, lineAt: () => ({ text: "line2" }), uri: p }),
    asRelativePath: (u) => u,
  },
  window: {
    activeTextEditor: null,
    registerWebviewViewProvider: () => ({ dispose() {} }),
    createStatusBarItem: () => ({ show() {}, dispose() {} }),
    createTextEditorDecorationType: () => ({ dispose() {} }),
    showTextDocument: async (d) => { calls.shown.push(d.uri); return fakeEditor; },
    showErrorMessage: async () => undefined, showWarningMessage: async () => undefined,
    showInformationMessage: async () => undefined,
  },
  commands: { registerCommand: (id, fn) => { calls.commands[id] = fn; return { dispose() {} }; }, executeCommand: async () => {} },
  Uri: { file: (p) => ({ fsPath: p }), parse: (p) => ({ p }) },
  Range, Selection: function (a, b) { this.a = a; this.b = b; },
  TextEditorRevealType: { InCenter: 2 }, OverviewRulerLane: { Full: 7 }, StatusBarAlignment: { Right: 2 },
  ViewColumn: { Beside: -2 }, ProgressLocation: { Notification: 15 }, env: { clipboard: { writeText: async () => {} } },
};
const orig = Module._load;
Module._load = function (req, ...rest) { return req === "vscode" ? vscode : orig.call(this, req, ...rest); };

const ext = require(path.join(__dirname, "..", "vscode-extension", "extension.js"));
const subs = [];
ext.activate({ subscriptions: subs });
const pkg = require(path.join(__dirname, "..", "vscode-extension", "package.json"));
for (const c of pkg.contributes.commands) assert.ok(calls.commands[c.command], "command not registered: " + c.command);

const panel = new ext._internal.Panel({});
const html = panel.html({ cspSource: "vscode-resource:", asWebviewUri: (u) => u.fsPath });
assert.ok(html.includes("Content-Security-Policy") && html.includes("Show me"));
const scriptBody = html.split(/<script nonce="[^"]+">/)[1].split("</script>")[0];
new Function("acquireVsCodeApi", "document", "window", "return 0;" + scriptBody); // parses

(async () => {
  await panel.onMessage({ type: "showMe", file: "a.py", line: 2 });
  assert.strictEqual(calls.decorations, 2);
  assert.ok(calls.shown[0].endsWith("a.py"));
  await panel.onMessage({ type: "showMe", file: "../../etc/passwd", line: 1 });
  assert.strictEqual(calls.shown.length, 1, "must refuse paths outside the project");
  subs.forEach((s) => s.dispose && s.dispose());
  ext.deactivate();
  console.log("extension smoke OK:", Object.keys(calls.commands).length, "commands");
  process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
