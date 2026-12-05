// Wren VS Code extension — plain JavaScript, no build step, no dependencies.
// Thin client for the local Wren engine (python -m wren serve) on 127.0.0.1.
"use strict";
const vscode = require("vscode");
const http = require("http");
const fs = require("fs");
const os = require("os");
const path = require("path");
const cp = require("child_process");

let engineProc = null;
let statusItem = null;
let revealLoopOn = false;
let provider = null;
const ACCENT = "#F2A541";

// ---------- engine connection ----------
function cfg() { return vscode.workspace.getConfiguration("wren"); }
function port() { return cfg().get("port") || 7373; }
function wrenHome() { return process.env.WREN_HOME || path.join(os.homedir(), ".wren"); }
function token() {
  try { return fs.readFileSync(path.join(wrenHome(), "token"), "utf8").trim(); } catch { return ""; }
}
function projectRoot() {
  const ed = vscode.window.activeTextEditor;
  if (ed) {
    const f = vscode.workspace.getWorkspaceFolder(ed.document.uri);
    if (f) return f.uri.fsPath;
  }
  const ws = vscode.workspace.workspaceFolders;
  return ws && ws.length ? ws[0].uri.fsPath : undefined;
}

function api(method, p, body, timeoutMs = 600000) {
  return new Promise((resolve, reject) => {
    const data = body ? Buffer.from(JSON.stringify(body)) : null;
    const req = http.request({
      host: "127.0.0.1", port: port(), path: p, method,
      headers: { "Content-Type": "application/json", "X-Wren-Token": token(), ...(data ? { "Content-Length": data.length } : {}) },
      timeout: timeoutMs,
    }, (res) => {
      let buf = "";
      res.on("data", (c) => (buf += c));
      res.on("end", () => {
        if (res.statusCode === 204) return resolve(null);
        let j = {};
        try { j = buf ? JSON.parse(buf) : {}; } catch { return reject(new Error("bad response from engine")); }
        if (res.statusCode >= 400) {
          const e = new Error(j.error || `HTTP ${res.statusCode}`); e.permission = j.permission; return reject(e);
        }
        resolve(j);
      });
    });
    req.on("error", reject);
    req.on("timeout", () => req.destroy(new Error("timeout")));
    if (data) req.write(data);
    req.end();
  });
}

async function alive() { try { await api("GET", "/health", null, 1500); return true; } catch { return false; } }

function pythonCandidates() {
  const set = cfg().get("python");
  if (set) return [set];
  return process.platform === "win32" ? ["py", "python", "python3"] : ["python3", "python"];
}

async function ensureEngine(interactive = true) {
  if (await alive()) return true;
  const root = projectRoot();
  for (const py of pythonCandidates()) {
    try {
      const args = ["-m", "wren", ...(root ? ["-C", root] : []), "serve"];
      engineProc = cp.spawn(py, args, { cwd: root || os.homedir(), detached: false, windowsHide: true });
      let failed = false;
      engineProc.on("error", () => { failed = true; });
      for (let i = 0; i < 40 && !failed; i++) {
        await new Promise((r) => setTimeout(r, 200));
        if (await alive()) { startRevealLoop(); return true; }
      }
    } catch { /* try next */ }
  }
  if (interactive) {
    const pick = await vscode.window.showErrorMessage(
      "Wren engine isn't running. Install it once: clone the Wren repo, run `pip install -e .` inside it, then `wren init`.",
      "Open setup guide");
    if (pick) vscode.env.openExternal(vscode.Uri.parse("https://github.com/Nikhil-r-projects/wren#install"));
  }
  return false;
}

async function call(method, p, body) {
  if (!(await ensureEngine())) throw new Error("engine not running");
  try { return await api(method, p, { ...(body || {}), project: projectRoot() }); }
  catch (e) {
    if (e.permission) {
      const pick = await vscode.window.showWarningMessage(
        `Wren needs the '${e.permission}' permission for this. Grant it?`, "Grant in terminal");
      if (pick) {
        const t = vscode.window.createTerminal("Wren");
        t.show(); t.sendText(`${pythonCandidates()[0]} -m wren permissions grant ${e.permission}`);
      }
    }
    throw e;
  }
}

// ---------- "Show me": open file, arrow in gutter, highlight, note ----------
const deco = () => vscode.window.createTextEditorDecorationType({
  gutterIconPath: vscode.Uri.file(path.join(__dirname, "media", "arrow.svg")),
  gutterIconSize: "contain",
  backgroundColor: "rgba(242,165,65,0.18)",
  isWholeLine: true,
  borderWidth: "0 0 0 3px", borderStyle: "solid", borderColor: ACCENT,
  overviewRulerColor: ACCENT, overviewRulerLane: vscode.OverviewRulerLane.Full,
});

async function showMe(file, line = 1, note = "") {
  const root = projectRoot();
  const abs = path.resolve(root || "", file);
  const rel = path.relative(root || "", abs);
  if (!root || rel.startsWith("..") || path.isAbsolute(rel)) { vscode.window.showWarningMessage(`Wren: refused to open ${file} (outside the project)`); return; }
  if (!fs.existsSync(abs)) { vscode.window.showWarningMessage(`Wren: can't find ${file}`); return; }
  const doc = await vscode.workspace.openTextDocument(abs);
  const ed = await vscode.window.showTextDocument(doc, { preview: false });
  const ln = Math.max(0, Math.min(doc.lineCount - 1, (line || 1) - 1));
  const range = new vscode.Range(ln, 0, ln, doc.lineAt(ln).text.length);
  ed.selection = new vscode.Selection(range.start, range.start);
  ed.revealRange(range, vscode.TextEditorRevealType.InCenter);
  const d = deco();
  const after = vscode.window.createTextEditorDecorationType({
    after: { contentText: `  ◀ Wren${note ? ": " + note : ": here"}`, color: ACCENT, fontStyle: "italic", margin: "0 0 0 1em" },
  });
  ed.setDecorations(d, [range]);
  ed.setDecorations(after, [range]);
  setTimeout(() => { d.dispose(); after.dispose(); }, (cfg().get("revealSeconds") || 8) * 1000);
}

async function showProposal(item) {
  const root = projectRoot();
  const target = path.join(root, item.file);
  const proposed = path.join(root, ".wren", "proposals", `${item.proposal}.new`);
  if (!fs.existsSync(proposed)) return showMe(item.file, item.line, item.note);
  const left = fs.existsSync(target) ? vscode.Uri.file(target) : vscode.Uri.parse("untitled:" + target);
  await vscode.commands.executeCommand("vscode.diff", left, vscode.Uri.file(proposed), `Wren proposal: ${item.file}`);
  const pick = await vscode.window.showInformationMessage(`Wren suggests a change to ${item.file}: ${item.note}`, "Apply", "Discard");
  if (pick === "Apply") {
    fs.writeFileSync(target, fs.readFileSync(proposed));
    vscode.window.showInformationMessage(`Applied to ${item.file}`);
    showMe(item.file, 1, "applied");
  }
  if (pick) { try { fs.unlinkSync(proposed); } catch { /* ignore */ } }
}

async function startRevealLoop() {
  if (revealLoopOn) return;
  revealLoopOn = true;
  while (revealLoopOn) {
    try {
      const item = await api("GET", "/reveal/next?wait=25", null, 30000);
      if (item) item.proposal ? await showProposal(item) : await showMe(item.file, item.line, item.note);
    } catch {
      await new Promise((r) => setTimeout(r, 5000));
      if (!(await alive())) continue;
    }
  }
}

// ---------- status bar: brain + hackathon clock ----------
async function refreshStatus() {
  if (!statusItem) return;
  try {
    const s = await api("GET", "/status", null, 5000);
    const clock = s.hack ? ` · ⏱ ${s.hack.left}` : "";
    statusItem.text = `$(sparkle) Wren${clock}`;
    statusItem.tooltip = s.hack ? `Now: ${s.hack.milestone}\nBrain: ${s.brain}` : `Brain: ${s.brain} · click to open`;
  } catch { statusItem.text = "$(circle-slash) Wren"; statusItem.tooltip = "Engine offline — click to start"; }
}

// ---------- the side panel ----------
class Panel {
  constructor(ctx) { this.ctx = ctx; this.view = null; }
  resolveWebviewView(view) {
    this.view = view;
    view.webview.options = { enableScripts: true };
    view.webview.html = this.html(view.webview);
    view.webview.onDidReceiveMessage((m) => this.onMessage(m));
  }
  post(msg) { if (this.view) this.view.webview.postMessage(msg); }
  async onMessage(m) {
    try {
      if (m.type === "showMe") return showMe(m.file, m.line, m.note || "");
      if (m.type === "copy") { await vscode.env.clipboard.writeText(m.text); return vscode.window.showInformationMessage("Copied"); }
      if (m.type === "ask") { const r = await call("POST", "/ask", { question: m.text }); return this.post({ type: "answer", id: m.id, text: r.answer, refs: r.refs }); }
      if (m.type === "prompt") { const r = await call("POST", "/prompt", { description: m.text }); return this.post({ type: "answer", id: m.id, text: r.prompt, copy: true, refs: r.refs.slice(0, 5) }); }
      if (m.type === "review") {
        const r = await call("POST", "/review", {});
        const refs = r.builtin.slice(0, 12).map((f) => ({ file: f.file, line: f.line, label: `${f.severity} · ${path.basename(f.file)}:${f.line}` }));
        return this.post({ type: "answer", id: m.id, text: r.markdown, refs });
      }
      if (m.type === "research") {
        const { job } = await call("POST", "/research", { topic: m.text, hours: m.hours || 24 });
        for (;;) {
          await new Promise((r) => setTimeout(r, 1500));
          const j = await api("GET", `/jobs/${job}`);
          if (j.status === "running") { this.post({ type: "progress", id: m.id, text: `Researching… ${j.stage}` }); continue; }
          if (j.report) {
            const doc = await vscode.workspace.openTextDocument(j.report);
            await vscode.window.showTextDocument(doc, { preview: false, viewColumn: vscode.ViewColumn.Beside });
            vscode.commands.executeCommand("markdown.showPreview", doc.uri);
          }
          return this.post({ type: "answer", id: m.id, text: j.status === "done" ? `Done — judge score ${j.score}/10. Report opened beside your code.` : `⚠ ${j.error}` });
        }
      }
    } catch (e) { this.post({ type: "answer", id: m.id, text: `⚠ ${e.message}` }); }
  }
  html(webview) {
    const nonce = Math.random().toString(36).slice(2);
    const logo = webview.asWebviewUri(vscode.Uri.file(path.join(__dirname, "media", "wren.svg")));
    return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src ${webview.cspSource}; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';">
<style>
body{font-family:var(--vscode-font-family);font-size:13px;color:var(--vscode-foreground);padding:8px}
.top{display:flex;align-items:center;gap:8px;margin-bottom:8px}.top img{width:28px}
.tabs{display:flex;flex-wrap:wrap;gap:4px;margin:6px 0}
.tabs button{background:none;border:1px solid var(--vscode-panel-border);color:var(--vscode-foreground);border-radius:6px;padding:3px 8px;cursor:pointer}
.tabs button.on{border-color:${ACCENT};color:${ACCENT}}
.m{white-space:pre-wrap;padding:8px;border-radius:6px;margin:6px 0;line-height:1.45}
.u{background:var(--vscode-input-background)}.w{border-left:3px solid ${ACCENT};background:var(--vscode-editor-inactiveSelectionBackground)}
.ref{display:inline-block;margin:6px 4px 0 0;padding:2px 8px;border:1px solid ${ACCENT};color:${ACCENT};border-radius:99px;background:none;cursor:pointer;font-size:12px}
textarea{width:100%;box-sizing:border-box;min-height:58px;background:var(--vscode-input-background);color:var(--vscode-input-foreground);border:1px solid var(--vscode-input-border,transparent);border-radius:6px;padding:6px;font:inherit;resize:vertical}
.send{width:100%;margin-top:6px;background:${ACCENT};color:#1c1c1c;border:0;border-radius:6px;padding:6px;font-weight:600;cursor:pointer}
.hint{opacity:.7;font-size:12px}
</style></head><body>
<div class="top"><img src="${logo}" alt=""><b>Wren</b><span class="hint">hackathon co-pilot</span></div>
<div class="tabs"><button data-m="ask" class="on">Ask</button><button data-m="research">Research</button><button data-m="prompt">Prompt Pro</button><button data-m="review">Review</button></div>
<div id="hint" class="hint">Ask anything about your project. Answers point at code with “Show me”.</div>
<div id="log"></div>
<textarea id="q" placeholder="Where is login handled? What should I build next?"></textarea>
<button class="send" id="go">Send</button>
<script nonce="${nonce}">
const vs=acquireVsCodeApi();let mode="ask",n=0;const log=document.getElementById("log"),q=document.getElementById("q");
const hints={ask:["Ask anything about your project. Answers point at code with “Show me”.","Where is login handled? What should I build next?"],
research:["Paste a problem statement or track. Wren researches papers, repos and past hackathons, attacks the idea with real-world constraints, then plans and pitches it.","e.g. Reduce traffic signal violations in Bengaluru"],
prompt:["Describe what you want your AI to build. Wren turns it into a professional prompt grounded in your files.","e.g. add a leaderboard page that shows top reporters"],
review:["Runs CodeRabbit (if installed) + Wren's vulnerability scanner. Click a finding to jump to it.","(no input needed — press Send)"]};
document.querySelectorAll("[data-m]").forEach(b=>b.onclick=()=>{document.querySelectorAll("[data-m]").forEach(x=>x.classList.remove("on"));b.classList.add("on");mode=b.dataset.m;document.getElementById("hint").textContent=hints[mode][0];q.placeholder=hints[mode][1]});
function add(cls,text,id){const d=document.createElement("div");d.className="m "+cls;d.textContent=text;if(id)d.id="r"+id;log.appendChild(d);d.scrollIntoView();return d}
function send(){const t=q.value.trim();if(!t&&mode!=="review")return;q.value="";const id=++n;if(t)add("u",t);add("w","…",id);vs.postMessage({type:mode,text:t,id})}
document.getElementById("go").onclick=send;q.addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey))send()});
window.addEventListener("message",e=>{const m=e.data,d=document.getElementById("r"+m.id);if(!d)return;d.textContent=m.text;
 if(m.copy){const b=document.createElement("button");b.className="ref";b.textContent="Copy prompt";b.onclick=()=>vs.postMessage({type:"copy",text:m.text});d.appendChild(document.createElement("br"));d.appendChild(b)}
 (m.refs||[]).forEach(r=>{const b=document.createElement("button");b.className="ref";b.textContent="Show me · "+r.label;b.onclick=()=>vs.postMessage({type:"showMe",file:r.file,line:r.line});d.appendChild(b)})});
</script></body></html>`;
  }
}

// ---------- commands ----------
function activate(ctx) {
  provider = new Panel(ctx);
  ctx.subscriptions.push(vscode.window.registerWebviewViewProvider("wren.panel", provider, { webviewOptions: { retainContextWhenHidden: true } }));
  statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
  statusItem.command = "workbench.view.extension.wren";
  statusItem.show();
  ctx.subscriptions.push(statusItem);

  const reg = (id, fn) => ctx.subscriptions.push(vscode.commands.registerCommand(id, async (...a) => {
    try { await fn(...a); } catch (e) { vscode.window.showErrorMessage(`Wren: ${e.message}`); }
  }));
  const selection = () => { const ed = vscode.window.activeTextEditor; return ed ? ed.document.getText(ed.selection) : ""; };

  reg("wren.startEngine", async () => { if (await ensureEngine()) vscode.window.showInformationMessage("Wren engine running"); refreshStatus(); });
  reg("wren.ask", async () => {
    const sel = selection();
    const q = await vscode.window.showInputBox({ prompt: "Ask Wren about your project", value: sel ? `Explain / improve this:\n${sel.slice(0, 400)}` : "" });
    if (!q) return;
    const r = await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "Wren is thinking…" }, () => call("POST", "/ask", { question: q }));
    const doc = await vscode.workspace.openTextDocument({ content: `# ${q}\n\n${r.answer}\n`, language: "markdown" });
    await vscode.window.showTextDocument(doc, vscode.ViewColumn.Beside);
    if (r.refs && r.refs.length) {
      const pick = await vscode.window.showQuickPick(r.refs.map((x) => ({ label: `$(arrow-right) Show me ${x.label}`, x })), { placeHolder: "Jump to code Wren mentioned" });
      if (pick) showMe(pick.x.file, pick.x.line);
    }
  });
  reg("wren.research", async () => {
    const topic = await vscode.window.showInputBox({ prompt: "Problem statement / track to research" });
    if (!topic) return;
    const hours = Number(await vscode.window.showInputBox({ prompt: "Hackathon length (hours)", value: "24" })) || 24;
    vscode.commands.executeCommand("workbench.view.extension.wren");
    provider.onMessage({ type: "research", text: topic, hours, id: 0 });
  });
  reg("wren.enhancePrompt", async () => {
    const d = selection() || await vscode.window.showInputBox({ prompt: "Describe what you want your AI to do" });
    if (!d) return;
    const r = await call("POST", "/prompt", { description: d });
    await vscode.env.clipboard.writeText(r.prompt);
    const doc = await vscode.workspace.openTextDocument({ content: r.prompt, language: "markdown" });
    await vscode.window.showTextDocument(doc, vscode.ViewColumn.Beside);
    vscode.window.showInformationMessage("Pro prompt copied to clipboard.");
  });
  reg("wren.review", async () => {
    const r = await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "Wren review (CodeRabbit + scanner)…" }, () => call("POST", "/review", {}));
    const items = r.builtin.map((f) => ({ label: `${f.severity.toUpperCase()} · ${f.title}`, description: `${f.file}:${f.line}`, f }));
    if (!items.length) return vscode.window.showInformationMessage(`No built-in findings. CodeRabbit: ${r.coderabbit.ran ? "ran" : r.coderabbit.reason}`);
    const pick = await vscode.window.showQuickPick(items, { placeHolder: "Pick a finding — Wren will show you the line" });
    if (pick) showMe(pick.f.file, pick.f.line, pick.f.title);
  });
  reg("wren.hackStart", async () => {
    const h = await vscode.window.showInputBox({ prompt: "Hackathon length in hours", value: "24" });
    if (!h) return;
    const t = vscode.window.createTerminal("Wren");
    t.sendText(`${pythonCandidates()[0]} -m wren hack start ${Number(h) || 24}`); t.show();
    setTimeout(refreshStatus, 2500);
  });
  reg("wren.decide", async () => {
    const topic = await vscode.window.showInputBox({ prompt: "Problem statement / track" });
    if (!topic) return;
    const ideas = await vscode.window.showInputBox({ prompt: "Candidate ideas, separated by ;", placeHolder: "idea A; idea B; idea C" });
    if (!ideas) return;
    const r = await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "Mishti is reading 100+ papers and 50+ sources…" },
      () => call("POST", "/decide", { topic, ideas }));
    const doc = await vscode.workspace.openTextDocument({ content: r.markdown, language: "markdown" });
    await vscode.window.showTextDocument(doc, vscode.ViewColumn.Beside);
    vscode.window.showInformationMessage(`Build: ${r.pick} (${r.confidence} confidence)`);
  });
  reg("wren.teamCheck", async () => {
    const r = await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "Checking the team contract…" },
      () => call("POST", "/team/check", {}));
    if (!r.findings || !r.findings.length) return vscode.window.showInformationMessage(r.ok ? "Team check: contract, code and env agree. Safe to push." : r.markdown);
    const items = r.findings.map((f) => ({ label: `${f.severity.toUpperCase()} [${f.scenario}] ${f.title}`,
      description: f.file ? `${f.file}${f.line ? ":" + f.line : ""}` : "", detail: `Fix: ${f.fix}`, f }));
    const pick = await vscode.window.showQuickPick(items, { placeHolder: "Integration risks — pick one to jump to it", matchOnDetail: true });
    if (pick && pick.f.file) showMe(pick.f.file, pick.f.line || 1, pick.f.title);
  });
  reg("wren.debt", async () => {
    const r = await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "DebtSight is scanning the repo…" },
      () => call("POST", "/debt", {}));
    const items = (r.issues || []).map((i) => ({ label: `${i.severity.toUpperCase()} ${i.id} ${i.type.replace(/_/g, " ")}`,
      description: `${i.file}:${i.line}`, detail: i.details, i }));
    const s = r.summary;
    const pick = await vscode.window.showQuickPick(items, { placeHolder: `Grade ${s.grade} · debt ${s.debt_score}/100 · security ${s.security_score} · ${s.issues} items — pick one to jump`, matchOnDetail: true });
    if (pick && pick.i.file && pick.i.file !== ".") showMe(pick.i.file, pick.i.line || 1, pick.i.details);
  });
  reg("wren.teamFeature", async () => {
    const d = await vscode.window.showInputBox({ prompt: "What do you need from another teammate's module?", placeHolder: "add comments on reports" });
    if (!d) return;
    const t = vscode.window.createTerminal("Wren team");
    t.sendText(`${pythonCandidates()[0]} -m wren team feature ${JSON.stringify(d)}`); t.show();
  });
  reg("wren.setup", async () => {
    const t = vscode.window.createTerminal("Wren setup");
    t.sendText(`${pythonCandidates()[0]} -m wren setup`); t.show();
  });
  reg("wren.remember", async () => {
    const s = selection();
    if (!s) return;
    const ed = vscode.window.activeTextEditor;
    const where = `${vscode.workspace.asRelativePath(ed.document.uri)}:${ed.selection.start.line + 1}`;
    await call("POST", "/remember", { note: `${where}\n${s}`, title: `snippet ${where}` });
    vscode.window.showInformationMessage("Saved to Wren's second brain.");
  });
  reg("wren.mascot", async () => {
    const t = vscode.window.createTerminal({ name: "Wren mascot", hideFromUser: true });
    t.sendText(`${pythonCandidates()[0]} -m wren ${projectRoot() ? `-C "${projectRoot()}" ` : ""}mascot`);
  });
  reg("wren.openHud", async () => {
    await ensureEngine();
    vscode.env.openExternal(vscode.Uri.parse(`http://127.0.0.1:${port()}/hud?token=${token()}`));
  });

  if (cfg().get("autoStart")) ensureEngine(false).then((ok) => { if (ok) startRevealLoop(); refreshStatus(); });
  const timer = setInterval(refreshStatus, 15000);
  ctx.subscriptions.push({ dispose: () => clearInterval(timer) });
}

function deactivate() {
  revealLoopOn = false;
  if (engineProc) { try { engineProc.kill(); } catch { /* ignore */ } }
}

module.exports = { activate, deactivate, _internal: { Panel } };
