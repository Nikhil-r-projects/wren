// Wren cloud API — groups with a leader (WhatsApp-style), a shared task board, chat, docs, and the agent
// channel where teammates' AI coding agents tell each other what they built.
//
// Every request is authorised by a personal key (header X-Wren-Token), never by the public API key:
// the tables have row level security with no policies, and only this function (service role) touches them.
// The same rules as wren/group.py and wren/team.py on the laptop.
import { createClient } from "npm:@supabase/supabase-js@2.49.4";

const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, { auth: { persistSession: false } });

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "content-type, x-wren-token, x-wren-profile, authorization, apikey, x-client-info",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Max-Age": "86400",
};
const STATUSES = ["todo", "doing", "review", "done"];
const RULES: Record<string, string[]> = {
  edit_info: ["admins", "all"], add_members: ["admins", "all"], send_general: ["all", "admins"],
  create_tasks: ["all", "admins"], approve_joins: ["off", "on"], ask_wren: ["all", "admins", "off"],
};
const DEFAULT_RULES: Record<string, string> = { edit_info: "admins", add_members: "admins", send_general: "all", create_tasks: "all", approve_joins: "off", ask_wren: "all" };
const RULE_TEXT: Record<string, Record<string, string>> = {
  edit_info: { admins: "allowed only admins to edit group info", all: "allowed everyone to edit group info" },
  add_members: { admins: "allowed only admins to add members", all: "allowed everyone to add members" },
  send_general: { admins: "allowed only admins to send messages in #general", all: "allowed everyone to send messages in #general" },
  create_tasks: { admins: "allowed only admins to create tasks", all: "allowed everyone to create tasks" },
  approve_joins: { on: "turned on admin approval for new members", off: "turned off admin approval for new members" },
  ask_wren: { all: "let everyone use Ask Wren", admins: "allowed only admins to use Ask Wren", off: "turned off Ask Wren for the group" },
};
const SYMBOL_KINDS = ["endpoint", "function", "type", "component", "env", "table", "event", "file"];

class Conflict extends Error { constructor(public body: Doc) { super("conflict"); } }
class Fail extends Error { constructor(public status: number, msg: string) { super(msg); } }
const need = (ok: unknown, msg: string, status = 403) => { if (!ok) throw new Fail(status, msg); };
const now = () => new Date().toISOString();
const rand = (n: number) => { const b = new Uint8Array(n); crypto.getRandomValues(b); return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
async function sha(s: string) { const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)); return [...new Uint8Array(d)].map((x) => x.toString(16).padStart(2, "0")).join(""); }
function eq(a: string, b: string) { if (a.length !== b.length) return false; let r = 0; for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i); return r === 0; }
function cleanName(n: unknown) {
  const s = String(n ?? "").replace(/\s+/g, " ").trim();
  need(s.length >= 1 && s.length <= 40, "Names are 1 to 40 characters.", 400);
  need(!/[<>`\n\r]/.test(s), "Names can't contain < > or backticks.", 400);
  return s;
}
const str = (v: unknown, max: number) => String(v ?? "").slice(0, max);

// ---------------------------------------------------------------- storage
type Ev = { actor: string; verb: string; task?: string | null; channel?: string | null; detail?: string | null; agent?: string | null; data?: unknown };
// deno-lint-ignore no-explicit-any
type Doc = any;

async function loadGroup(gid: string): Promise<{ doc: Doc; version: number }> {
  const { data, error } = await db.from("groups").select("doc, version").eq("id", gid).maybeSingle();
  if (error) throw error;
  need(data, "This group no longer exists.", 404);
  const doc = data!.doc; doc.rules = { ...DEFAULT_RULES, ...(doc.rules || {}) };
  return { doc, version: data!.version };
}
async function addEvents(gid: string, evs: Ev[]) {
  if (!evs.length) return [];
  const { data, error } = await db.from("events").insert(evs.map((e) => ({ group_id: gid, ...e, detail: e.detail ? str(e.detail, 2000) : null }))).select("id");
  if (error) throw error;
  return data;
}
// Change a group's state safely when two people act at once: re-read and retry on a version clash.
async function mutate<T>(gid: string, fn: (doc: Doc, evs: Ev[]) => T | Promise<T>): Promise<T> {
  for (let i = 0; i < 5; i++) {
    const { doc, version } = await loadGroup(gid);
    const evs: Ev[] = [];
    const out = await fn(doc, evs);
    const { data, error } = await db.from("groups").update({ doc, version: version + 1 }).eq("id", gid).eq("version", version).select("id");
    if (error) throw error;
    if (data && data.length) { await addEvents(gid, evs); return out; }
  }
  throw new Fail(409, "Too many changes at once. Try again.");
}

// ---------------------------------------------------------------- members and rules
const mem = (d: Doc, n: unknown) => d.members.find((m: Doc) => m.name.toLowerCase() === String(n ?? "").toLowerCase());
const rank = (d: Doc, n: string) => mem(d, n)?.rank;
const isAdmin = (d: Doc, n: string) => ["leader", "admin"].includes(rank(d, n));
const leader = (d: Doc) => d.members.find((m: Doc) => m.rank === "leader")?.name;
function can(d: Doc, n: string, a: string) {
  if (!mem(d, n)) return false;
  if (a === "approve_joins") return isAdmin(d, n);
  const r = d.rules[a];
  if (r === "off") return false;
  return r === "all" || isAdmin(d, n);
}
const sys = (evs: Ev[], actor: string, text: string) => evs.push({ actor, verb: "group", detail: text, channel: "general" });

async function issueKey(gid: string, name: string, kind = "person", label: string | null = null, profile: string | null = null) {
  const key = (kind === "agent" ? "wa_" : "wm_") + rand(24);
  const { error } = await db.from("keys").insert({ key_hash: await sha(key), group_id: gid, name, kind, label, profile_id: profile });
  if (error) throw error;
  return key;
}
async function linkedNames(gid: string) {
  const { data } = await db.from("keys").select("name").eq("group_id", gid).eq("kind", "person");
  return new Set((data || []).map((r: Doc) => r.name.toLowerCase()));
}

// ---------------------------------------------------------------- profiles: one person across many groups
// What teammates see of a profile. Which other groups someone is in is never shown to anyone but them.
const pubProfile = (p: Doc) => ({ name: p.name, bio: p.bio || "", skills: p.skills || [], github: p.github || "", status: p.status || "", color: p.color ?? null });
function cleanProfile(b: Doc, base: Doc = {}) {
  const out: Doc = { ...base };
  if (b.name !== undefined) out.name = cleanName(b.name);
  if (b.bio !== undefined) out.bio = str(b.bio, 280).trim();
  if (b.status !== undefined) out.status = str(b.status, 80).trim();
  if (b.github !== undefined) { const g = str(b.github, 60).trim().replace(/^@|^https?:\/\/(www\.)?github\.com\//i, "").replace(/\/.*$/, "");
    need(!g || /^[A-Za-z0-9-]{1,39}$/.test(g), "That doesn't look like a GitHub username.", 400); out.github = g; }
  if (b.skills !== undefined) out.skills = (Array.isArray(b.skills) ? b.skills : String(b.skills).split(","))
    .map((x: unknown) => str(x, 30).replace(/[<>`]/g, "").trim()).filter(Boolean).slice(0, 12);
  if (b.color !== undefined) out.color = Number.isInteger(b.color) && b.color >= 0 && b.color < 5 ? b.color : null;
  return out;
}
async function profileOf(req: Request): Promise<{ id: string; doc: Doc } | null> {
  const k = req.headers.get("x-wren-profile") || "";
  if (!/^wp_/.test(k)) return null;
  const { data } = await db.from("profile_keys").select("profile_id").eq("key_hash", await sha(k)).maybeSingle();
  if (!data) return null;
  db.from("profile_keys").update({ last_used: now() }).eq("key_hash", await sha(k)).then(() => {});
  const { data: p } = await db.from("profiles").select("id, doc").eq("id", data.profile_id).maybeSingle();
  return p;
}
async function issueProfileKey(pid: string, label: string | null = null) {
  const key = "wp_" + rand(24);
  const { error } = await db.from("profile_keys").insert({ key_hash: await sha(key), profile_id: pid, label });
  if (error) throw error;
  return key;
}
// Every group this profile is in, with what's waiting there for its person. Groups it was removed from drop out.
async function workspaces(pid: string) {
  const { data } = await db.from("keys").select("group_id, name").eq("profile_id", pid).eq("kind", "person");
  const seen = new Map<string, string>(); for (const r of data || []) if (!seen.has(r.group_id)) seen.set(r.group_id, r.name);
  const out: Doc[] = [];
  for (const [gid, name] of seen) {
    const g = await loadGroup(gid).catch(() => null); if (!g) continue;
    const m = mem(g.doc, name); if (!m) continue;
    const d = g.doc, mine = allTasks(d).filter(([o, t]) => { const s = statusOf(t); return s !== "done" && ((t.claimed_by || "").toLowerCase() === m.name.toLowerCase() || (o === m.name && s === "todo")); });
    const review = allTasks(d).filter(([o, t]) => statusOf(t) === "review" && o === m.name && (t.claimed_by || o) !== o).length;
    const { data: last } = await db.from("events").select("t").eq("group_id", gid).order("id", { ascending: false }).limit(1);
    const c = clock(d);
    out.push({ group: gid, name: d.name, kind: d.kind, description: d.description || "", me: m.name, rank: m.rank, area: m.area || "", members: d.members.length,
      open: mine.length, review, requests: ["leader", "admin"].includes(m.rank) ? (d.requests || []).filter((r: Doc) => r.status === "pending").length : 0,
      deadline: d.deadline || null, left: c ? c.left : null, last: last?.[0]?.t || null });
  }
  return out.sort((a, b) => String(b.last || "").localeCompare(String(a.last || "")));
}
async function revoke(gid: string, name: string) { await db.from("keys").delete().eq("group_id", gid).ilike("name", name); }

function allTasks(d: Doc): [string, Doc][] { return Object.entries(d.tasks || {}).flatMap(([o, ts]) => (ts as Doc[]).map((t) => [o, t] as [string, Doc])); }
const statusOf = (t: Doc) => (STATUSES.includes(t.status) ? t.status : t.done ? "done" : "todo");
function findTask(d: Doc, id: string): [string, Doc] { const f = allTasks(d).find(([, t]) => t.id === id); need(f, `No task ${id}.`, 404); return f!; }
function releaseTasks(d: Doc, name: string) {
  for (const [, t] of allTasks(d)) if ((t.claimed_by || "").toLowerCase() === name.toLowerCase() && ["doing", "review"].includes(statusOf(t))) {
    t.status = "todo"; t.done = false; delete t.claimed_by; delete t.agent;
  }
}

async function view(gid: string, d: Doc, me: string) {
  const { data: ks } = await db.from("keys").select("name, profile_id").eq("group_id", gid).eq("kind", "person");
  const linked = new Set((ks || []).map((r: Doc) => r.name.toLowerCase()));
  const pidOf = new Map<string, string>(); for (const r of ks || []) if (r.profile_id) pidOf.set(r.name.toLowerCase(), r.profile_id);
  const pids = [...new Set(pidOf.values())];
  const { data: ps } = pids.length ? await db.from("profiles").select("id, doc").in("id", pids) : { data: [] };
  const prof = new Map((ps || []).map((p: Doc) => [p.id, pubProfile(p.doc)]));
  const out: Doc = { id: gid, name: d.name, description: d.description, kind: d.kind, deadline: d.deadline, created: d.created, created_by: d.created_by, rules: d.rules,
    members: d.members.map((m: Doc) => ({ ...m, linked: linked.has(m.name.toLowerCase()), profile: prof.get(pidOf.get(m.name.toLowerCase()) || "") || null })),
    leader: leader(d), me, my_rank: rank(d, me) || null };
  out.can = Object.fromEntries(Object.keys(RULES).map((a) => [a, can(d, me, a)]));
  if (out.can.add_members) out.invite = d.invite ? `${gid}.${d.invite}` : null;  // the group id travels inside the code
  out.requests = isAdmin(d, me) ? (d.requests || []).filter((q: Doc) => q.status === "pending").map((q: Doc) => ({ id: q.id, name: q.name, area: q.area, t: q.t })) : [];
  return out;
}
function clock(d: Doc) {
  if (d.hack) return hackStatus(d.hack);
  if (!d.deadline) return null;
  const start = Date.parse(d.created) / 1000, end = Date.parse(d.deadline + "T23:59:59Z") / 1000, n = Date.now() / 1000, left = Math.max(0, end - n);
  const dd = Math.floor(left / 86400), hh = Math.floor((left % 86400) / 3600);
  return { start, end, hours: Math.max(1, (end - start) / 3600), unit: "days", left: dd ? `${dd}d ${hh}h` : `${hh}h ${Math.floor((left % 3600) / 60)}m`,
    left_seconds: left, elapsed: `${Math.floor((n - start) / 86400)}d`, milestone: `Deadline ${d.deadline}`, milestone_due_in: "now", over: n >= end, plan: [] };
}
function fmt(sec: number) { sec = Math.max(0, Math.round(sec)); const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60); return h ? `${h}h ${String(m).padStart(2, "0")}m` : `${m}m`; }
function hackStatus(h: Doc) {
  const n = Date.now() / 1000, el = (n - h.start) / 3600; let milestone = "Submit", nxt: number | null = null;
  for (const [w, task] of h.plan || []) { const end = parseFloat(String(w).split("–")[1]); if (el < end) { milestone = task; nxt = end; break; } }
  return { ...h, left: fmt(h.end - n), left_seconds: Math.max(0, h.end - n), elapsed: fmt(n - h.start), milestone, milestone_due_in: nxt ? fmt(h.start + nxt * 3600 - n) : "now", over: n >= h.end };
}

// ---------------------------------------------------------------- agent channel
// Notes are events in #agents. "built"/"changed" notes carry symbols that go into the shared registry;
// if a teammate's agent already declared the same name with a different signature, both are told.
function normSym(s: Doc) {
  const kind = SYMBOL_KINDS.includes(s?.kind) ? s.kind : "function";
  return { kind, name: str(s?.name, 200).trim(), signature: str(s?.signature, 400).trim() || null, file: str(s?.file, 300) || null };
}
async function agentNote(gid: string, d: Doc, who: Who, b: Doc) {
  const kind = ["built", "changed", "needs", "question", "answer", "note", "removed"].includes(b.kind) ? b.kind : "note";
  const symbols = (Array.isArray(b.symbols) ? b.symbols : []).slice(0, 200).map(normSym).filter((s: Doc) => s.name);
  const files = (Array.isArray(b.files) ? b.files : []).slice(0, 200).map((f: unknown) => str(f, 300));
  const to = b.to ? (Array.isArray(b.to) ? b.to : [b.to]).map((x: unknown) => String(x)).filter((n: string) => mem(d, n)).map((n: string) => mem(d, n).name) : [];
  const summary = str(b.summary, 1500).trim() || (symbols.length ? `${kind} ${symbols.length} item(s)` : "");
  need(summary, "Say what the note is about.", 400);
  const conflicts: Doc[] = [];
  if (["built", "changed"].includes(kind) && symbols.length) {
    const { data: existing } = await db.from("symbols").select("*").eq("group_id", gid).in("name", symbols.map((s: Doc) => s.name));
    for (const s of symbols) {
      const old = (existing || []).find((e: Doc) => e.kind === s.kind && e.name === s.name);
      if (old && old.owner !== who.name && old.signature && s.signature && old.signature !== s.signature)
        conflicts.push({ kind: s.kind, name: s.name, theirs: old.signature, theirs_owner: old.owner, theirs_file: old.file, ours: s.signature });
    }
    const rows = symbols.filter((s: Doc) => !conflicts.some((c) => c.name === s.name && c.kind === s.kind))
      .map((s: Doc) => ({ group_id: gid, ...s, owner: who.name, agent: who.agent, updated_at: now() }));
    if (rows.length) { const { error } = await db.from("symbols").upsert(rows); if (error) throw error; }
  }
  if (kind === "removed" && symbols.length)
    for (const s of symbols) await db.from("symbols").delete().eq("group_id", gid).eq("kind", s.kind).eq("name", s.name).eq("owner", who.name);
  // "uses": names from teammates' registry that this commit's code calls, by file. They draw the canvas's code links.
  const uses = (Array.isArray(b.uses) ? b.uses : []).slice(0, 300).map((u: Doc) => ({ ...normSym(u), file: str(u?.file, 300) || "(unknown file)" })).filter((u: Doc) => u.name);
  let linked = 0;
  if (uses.length) {
    const { data: known } = await db.from("symbols").select("kind, name, owner").eq("group_id", gid).in("name", uses.map((u: Doc) => u.name));
    const rows = uses.map((u: Doc) => { const k = (known || []).find((s: Doc) => s.name === u.name && s.kind === u.kind) || (known || []).find((s: Doc) => s.name === u.name);
      return k && k.owner !== who.name ? { group_id: gid, owner: who.name, file: u.file, to_kind: k.kind, to_name: k.name, to_owner: k.owner, updated_at: now() } : null; }).filter(Boolean);
    if (rows.length) { const { error } = await db.from("links").upsert(rows); if (error) throw error; linked = rows.length; }
  }
  const evs: Ev[] = [{ actor: who.name, agent: who.agent, verb: "agent", channel: "agents", task: b.task_id ? str(b.task_id, 40) : null, detail: summary,
    data: { kind, symbols, files, to, reply_to: b.reply_to ?? null, ...(linked ? { uses: linked } : {}) } }];
  for (const c of conflicts) evs.push({ actor: who.name, agent: who.agent, verb: "agent", channel: "agents", detail:
    `Conflict on ${c.kind} ${c.name}: ${c.theirs_owner} has \`${c.theirs}\`${c.theirs_file ? ` in ${c.theirs_file}` : ""}, ${who.name} has \`${c.ours}\`. Agree on one before merging.`,
    data: { kind: "conflict", to: [c.theirs_owner, who.name], symbols: [{ kind: c.kind, name: c.name }] } });
  const ids = await addEvents(gid, evs);
  return { id: ids[0]?.id, conflicts };
}

// ---------------------------------------------------------------- diagrams (Canvas → Diagrams)
// Same checks as wren/boards.py: only known shapes, finite numbers, short text, a size cap.
const SHAPES = ["rect", "ellipse", "diamond", "cyl", "text", "frame", "draw"];
const num = (v: unknown, lo = -1e6, hi = 1e6) => { const n = Number(v); return Number.isFinite(n) ? Math.round(Math.min(hi, Math.max(lo, n)) * 10) / 10 : 0; };
function cleanBoard(d: Doc) {
  const nodes = (Array.isArray(d?.nodes) ? d.nodes : []).slice(0, 400).filter((n: Doc) => SHAPES.includes(n?.t)).map((n: Doc) => {
    const o: Doc = { id: str(n.id, 24).replace(/[^\w-]/g, "") || rand(6), t: n.t, x: num(n.x), y: num(n.y), w: num(n.w, 4, 5000), h: num(n.h, 4, 5000),
      text: str(n.text, 300), c: Number.isInteger(n.c) && n.c >= 0 && n.c <= 6 ? n.c : 0 };
    if (n.dash) o.dash = true;
    if (n.t === "draw") o.pts = (Array.isArray(n.pts) ? n.pts : []).slice(0, 2000).map((p: Doc) => [num(p?.[0]), num(p?.[1])]);
    return o; });
  const ids = new Set(nodes.map((n: Doc) => n.id));
  const edges = (Array.isArray(d?.edges) ? d.edges : []).slice(0, 600).filter((e: Doc) => ids.has(e?.a) && ids.has(e?.b) && e.a !== e.b).map((e: Doc) => {
    const o: Doc = { id: str(e.id, 24).replace(/[^\w-]/g, "") || rand(6), a: e.a, b: e.b, text: str(e.text, 120) };
    if (e.dash) o.dash = true; if (e.end === false) o.end = false; return o; });
  const out = { nodes, edges };
  need(JSON.stringify(out).length < 300_000, "This diagram is too big to save. Split it into two.", 413);
  return out;
}

// ---------------------------------------------------------------- request handling
type Who = { gid: string; name: string; kind: string; agent: string | null; profile: string | null; hash: string };
async function whoIs(req: Request): Promise<Who | null> {
  const key = req.headers.get("x-wren-token") || "";
  if (!/^w[ma]_/.test(key)) return null;
  const hash = await sha(key);
  const { data } = await db.from("keys").select("group_id, name, kind, label, profile_id").eq("key_hash", hash).maybeSingle();
  if (!data) return null;
  db.from("keys").update({ last_used: now() }).eq("key_hash", hash).then(() => {});
  return { gid: data.group_id, name: data.name, kind: data.kind, agent: data.kind === "agent" ? (data.label || "AI agent") : null, profile: data.profile_id || null, hash };
}

// /profile/create and /me…: the person's own profile and their list of groups ("workspaces").
async function profileRoute(req: Request, path: string, b: Doc): Promise<unknown> {
  const M = req.method;
  if (M === "POST" && path === "/profile/create") {
    const doc = { ...cleanProfile({ bio: "", skills: [], github: "", status: "", ...b, name: b.name }), created: now() };
    const id = rand(9).toLowerCase().replace(/[^a-z0-9]/g, "x");
    const { error } = await db.from("profiles").insert({ id, doc }); if (error) throw error;
    const key = await issueProfileKey(id, str(b.label, 40) || null);
    const who = await whoIs(req);   // signing up from inside a group: that membership becomes the first workspace
    if (who && who.kind === "person" && !who.profile) await db.from("keys").update({ profile_id: id }).eq("key_hash", who.hash);
    return { key, profile: { id, ...pubProfile(doc) } };
  }
  const p = await profileOf(req);
  if (!p) throw new Fail(401, "Your profile key doesn't work on this device any more. Sign in again with a code from another device.");
  if (M === "GET" && path === "/me") return { profile: { id: p.id, ...pubProfile(p.doc) }, workspaces: await workspaces(p.id) };
  if (M !== "POST") throw new Fail(404, "not found");
  if (path === "/me/update") {
    const doc = cleanProfile(b, p.doc); await db.from("profiles").update({ doc }).eq("id", p.id);
    return { profile: { id: p.id, ...pubProfile(doc) } };
  }
  if (path === "/me/attach") {   // a group key on this device joins the profile
    const who = await whoIs(req); need(who, "That group key doesn't work any more.", 400);
    need(who!.kind === "person", "Only a person's key can join a profile.", 400);
    need(!who!.profile || who!.profile === p.id, "That group membership belongs to another profile.");
    await db.from("keys").update({ profile_id: p.id }).eq("key_hash", who!.hash);
    return { ok: true, group: who!.gid };
  }
  if (path === "/me/open") {   // a key for one of the profile's groups, for a device that hasn't opened it yet
    const gid = str(b.group, 40);
    const { data } = await db.from("keys").select("name").eq("profile_id", p.id).eq("group_id", gid).eq("kind", "person").limit(1);
    need(data && data.length, "You're not in that group.", 404);
    const { doc: d } = await loadGroup(gid); const m = mem(d, data![0].name); need(m, "You're not in that group any more.", 404);
    return { key: await issueKey(gid, m.name, "person", null, p.id), group: gid, name: m.name };
  }
  if (path === "/me/device-code") {
    const code = Array.from(crypto.getRandomValues(new Uint8Array(8)), (x) => "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"[x % 32]).join("");
    await db.from("device_codes").insert({ code_hash: await sha(code), group_id: null, profile_id: p.id, name: p.doc.name, kind: "profile", label: null,
      expires_at: new Date(Date.now() + 15 * 60000).toISOString() });
    return { code: `${code.slice(0, 4)}-${code.slice(4)}`, expires_in: 900, kind: "profile" };
  }
  throw new Fail(404, "not found");
}

function board(d: Doc) {
  const c: Doc = { todo: [], doing: [], review: [], done: [] };
  for (const [o, t] of allTasks(d)) c[statusOf(t)].push({ id: t.id, owner: o, do: t.do, due: t.due, claimed_by: t.claimed_by || null, agent: t.agent || null, created_by: t.created_by || null });
  return c;
}
function seedTasks(members: Doc[]) { return Object.fromEntries(members.map((m: Doc) => [m.name, []])); }

async function route(req: Request, path: string, q: URLSearchParams, b: Doc): Promise<unknown> {
  const M = req.method;
  // ---- public: create, join, device links
  if (M === "GET" && path === "/health") return { ok: true };
  if (path === "/profile/create" || path === "/me" || path.startsWith("/me/")) return await profileRoute(req, path, b);
  if (M === "POST" && path === "/group/create") {
    const name = cleanName(b.me); const kind = b.kind === "project" ? "project" : "hackathon";
    const gid = rand(9).toLowerCase().replace(/[^a-z0-9]/g, "x");
    const t = now();
    const doc = { name: str(b.name, 60).trim() || "Our team", description: str(b.description, 500), kind, deadline: b.deadline ? str(b.deadline, 10) : null,
      created: t, created_by: name, members: [{ name, rank: "leader", area: str(b.area, 30), joined: t, added_by: name }], rules: { ...DEFAULT_RULES },
      invite: rand(9), requests: [], tasks: { [name]: [] }, plan: null, docs: [], hack: null };
    need(doc.name.trim(), "Give the group a name.", 400);
    const { error } = await db.from("groups").insert({ id: gid, doc });
    if (error) throw error;
    await addEvents(gid, [{ actor: name, verb: "group", channel: "general", detail: `created the group \u201c${doc.name}\u201d` }]);
    return { key: await issueKey(gid, name), group: gid };
  }
  if (path === "/group/preview" || path === "/group/join") {
    const code = String((M === "GET" ? q.get("code") : b.code) || "");
    const gid = code.split(".")[0];
    const { doc: d } = await loadGroup(gid).catch(() => { throw new Fail(403, "This invite link was reset or turned off. Ask an admin for a new one."); });
    need(d.invite && eq(code.split(".")[1] || "", d.invite), "This invite link was reset or turned off. Ask an admin for a new one.");
    const linked = await linkedNames(gid);
    if (M === "GET") return { name: d.name, description: d.description, kind: d.kind, members: d.members.length,
      unclaimed: d.members.filter((m: Doc) => !linked.has(m.name.toLowerCase())).map((m: Doc) => m.name), needs_approval: d.rules.approve_joins === "on" };
    const name = cleanName(b.name);
    need(!linked.has(name.toLowerCase()), `${name} has already joined from another device. Pick your own name.`);
    if (d.rules.approve_joins === "on") {
      const rid = rand(4), secret = rand(16);
      await mutate(gid, async (doc, evs) => {
        need((doc.requests || []).filter((r: Doc) => r.status === "pending").length < 50, "Too many people are waiting. Ask an admin.");
        doc.requests = [...(doc.requests || []).slice(-100), { id: rid, name, area: str(b.area, 30), t: now(), secret: await sha(secret), status: "pending" }];
        sys(evs, name, "asked to join");
      });
      return { pending: true, request: rid, secret, group: gid };
    }
    await mutate(gid, (doc, evs) => admit(doc, evs, name, str(b.area, 30), null));
    return { pending: false, name, key: await issueKey(gid, name), group: gid };
  }
  if (M === "GET" && path === "/group/join-status") {
    const gid = String(q.get("group") || "");
    const out = await mutate(gid, async (doc) => {
      const r = (doc.requests || []).find((x: Doc) => x.id === q.get("id"));
      need(r && eq(r.secret, await sha(String(q.get("secret") || ""))), "Unknown join request.");
      if (r.status === "approved" && r.key) { const key = r.key; delete r.key; r.status = "done"; return { status: "approved", name: r.name, key }; }
      return { status: r.status };
    });
    return out;
  }
  if (M === "POST" && path === "/device/redeem") {
    const code = String(b.code || "").replace(/[^A-Za-z0-9]/g, "").toUpperCase();
    const { data } = await db.from("device_codes").select("*").eq("code_hash", await sha(code)).maybeSingle();
    need(data && Date.parse(data.expires_at) > Date.now(), "That code expired or was already used. Make a new one in Settings.");
    await db.from("device_codes").delete().eq("code_hash", await sha(code));
    if (data.kind === "profile") {
      const { data: pr } = await db.from("profiles").select("id, doc").eq("id", data.profile_id).maybeSingle(); need(pr, "That profile was deleted.", 404);
      return { kind: "profile", profile_key: await issueProfileKey(pr!.id, "linked device"), profile: { id: pr!.id, ...pubProfile(pr!.doc) }, workspaces: await workspaces(pr!.id) };
    }
    const { doc: d } = await loadGroup(data.group_id);
    need(mem(d, data.name), "You're not in this group any more.");
    const label = data.kind === "agent" ? str(b.label || data.label, 40) || "AI agent" : null;
    const key = await issueKey(data.group_id, data.name, data.kind, label, data.kind === "person" ? data.profile_id || null : null);
    if (data.kind === "agent") await addEvents(data.group_id, [{ actor: data.name, agent: label, verb: "agent", channel: "agents", detail: `${label} joined the agent channel for ${data.name}`, data: { kind: "note" } }]);
    return { key, group: data.group_id, name: data.name, kind: data.kind, label, group_name: d.name };
  }

  // ---- everything else needs a key
  const who = await whoIs(req);
  if (!who) throw new Fail(401, "This key no longer works. You may have been removed from the group.");
  const gid = who.gid;
  const { doc: d } = await loadGroup(gid);
  need(mem(d, who.name), "You're not in this group any more.", 401);
  const me = who.name;

  if (M === "GET") {
    if (path === "/group") return { group: await view(gid, d, me) };
    if (path === "/team/plan") {
      const plan = d.plan || {};
      return { idea: d.name, members: d.members.map((m: Doc) => ({ name: m.name, role: m.area })), modules: plan.modules || [], endpoints: plan.endpoints || [],
        hack: clock(d), me, group: await view(gid, d, me), who: who.kind };
    }
    if (path === "/team/board") return board(d);
    if (path === "/team/activity" || path === "/agents/inbox" || path === "/agents/feed") {
      const limit = Math.min(300, Math.max(1, Number(q.get("limit") || 100)));
      let qq = db.from("events").select("id, t, actor, verb, task, channel, detail, agent, data").eq("group_id", gid).order("id", { ascending: false }).limit(limit);
      if (path !== "/team/activity" || q.get("channel")) qq = qq.eq("channel", path === "/team/activity" ? q.get("channel")! : "agents");
      if (q.get("since")) qq = qq.gt("id", Number(q.get("since")));
      const { data, error } = await qq; if (error) throw error;
      let evs = (data || []).reverse();
      if (path === "/agents/inbox") evs = evs.filter((e: Doc) => e.actor !== me && (!e.data?.to?.length || e.data.to.includes(me)) || (e.data?.kind === "conflict" && e.data?.to?.includes(me)));
      return { events: evs, last: evs.length ? evs[evs.length - 1].id : Number(q.get("since") || 0), me, agent: who.agent };
    }
    if (path === "/agents/registry") {
      const { data } = await db.from("symbols").select("kind, name, owner, agent, signature, file, updated_at").eq("group_id", gid).order("owner").order("kind").order("name");
      const { data: links } = await db.from("links").select("owner, file, to_kind, to_name, to_owner, updated_at").eq("group_id", gid);
      return { symbols: data || [], links: links || [] };
    }
    if (path === "/boards") {
      const { data } = await db.from("boards").select("id, name, version, created_by, updated_by, updated_at").eq("group_id", gid).order("updated_at", { ascending: false });
      return { boards: data || [] };
    }
    if (path === "/board") {
      const { data } = await db.from("boards").select("id, name, data, version, created_by, updated_by, updated_at").eq("group_id", gid).eq("id", String(q.get("id") || "")).maybeSingle();
      need(data, "That diagram was deleted.", 404); return { board: data };
    }
    if (path === "/team/docs") return { docs: (d.docs || []).map((x: Doc) => ({ path: x.path, title: x.title, kind: x.kind, updated: x.updated })) };
    if (path === "/team/doc") { const x = (d.docs || []).find((y: Doc) => y.path === q.get("path")); need(x, "No such doc.", 404); return { path: x.path, text: x.text }; }
    if (path === "/connect") return { urls: {} };
    throw new Fail(404, "not found");
  }

  // ---- POST, by people and their agents
  if (path === "/agents/note") return await agentNote(gid, d, who, b);
  if (path === "/device/code") {
    const kind = b.kind === "agent" ? "agent" : "person";
    const code = Array.from(crypto.getRandomValues(new Uint8Array(8)), (x) => "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"[x % 32]).join("");
    await db.from("device_codes").insert({ code_hash: await sha(code), group_id: gid, name: me, kind, label: kind === "agent" ? str(b.label, 40) || "AI agent" : null, profile_id: who.profile,
      expires_at: new Date(Date.now() + 15 * 60000).toISOString() });
    return { code: `${code.slice(0, 4)}-${code.slice(4)}`, expires_in: 900, kind };
  }
  if (who.kind === "agent" && path.startsWith("/group/")) throw new Fail(403, "AI agents can't change the group. Ask a person.");
  if (path === "/board/save" || path === "/board/delete") {
    need(who.kind === "person", "AI agents can read diagrams but not change them.");
    const id = str(b.id, 24).replace(/[^\w-]/g, "");
    if (path === "/board/delete") {
      const { data: cur } = await db.from("boards").select("name, created_by").eq("group_id", gid).eq("id", id).maybeSingle(); need(cur, "That diagram was already deleted.", 404);
      need(isAdmin(d, me) || cur!.created_by === me, "Only admins or the person who made it can delete a diagram.");
      await db.from("boards").delete().eq("group_id", gid).eq("id", id);
      await addEvents(gid, [{ actor: me, verb: "group", channel: "general", detail: `deleted the diagram \u201c${cur!.name}\u201d` }]);
      return { ok: true };
    }
    const name = str(b.name, 60).trim() || "Untitled diagram", data = cleanBoard(b.data || {});
    if (!id) {
      const { count } = await db.from("boards").select("id", { count: "exact", head: true }).eq("group_id", gid);
      need((count || 0) < 20, "A group can keep 20 diagrams. Delete one first.");
      const nid = rand(6).replace(/[^\w-]/g, "x");
      const { error } = await db.from("boards").insert({ group_id: gid, id: nid, name, data, version: 1, created_by: me, updated_by: me, updated_at: now() }); if (error) throw error;
      await addEvents(gid, [{ actor: me, verb: "group", channel: "general", detail: `drew a new diagram \u201c${name}\u201d on the Canvas` }]);
      return { board: { id: nid, name, data, version: 1, created_by: me, updated_by: me } };
    }
    const { data: cur } = await db.from("boards").select("name, data, version, updated_by, updated_at").eq("group_id", gid).eq("id", id).maybeSingle();
    need(cur, "That diagram was deleted.", 404);
    if (Number(b.version) !== cur!.version) throw new Conflict({ error: `${cur!.updated_by} changed this diagram while you were editing.`, board: { id, ...cur } });
    const { data: upd, error } = await db.from("boards").update({ name, data, version: cur!.version + 1, updated_by: me, updated_at: now() })
      .eq("group_id", gid).eq("id", id).eq("version", cur!.version).select("id");
    if (error) throw error;
    if (!upd || !upd.length) throw new Conflict({ error: "Someone saved this diagram a moment ago.", board: null });
    return { board: { id, name, version: cur!.version + 1, updated_by: me } };
  }
  if (path === "/cloud/push") {
    return await mutate(gid, (doc, evs) => {
      if (b.plan) { need(isAdmin(doc, me), "Only admins can replace the team contract."); doc.plan = { modules: (b.plan.modules || []).slice(0, 50), endpoints: (b.plan.endpoints || []).slice(0, 200) }; }
      if (Array.isArray(b.docs)) {
        const docs = new Map((doc.docs || []).map((x: Doc) => [x.path, x]));
        for (const x of b.docs.slice(0, 60)) { const path = str(x.path, 200); if (!path || !/\.md$/i.test(path)) continue;
          docs.set(path, { path, title: str(x.title, 80) || path.split("/").pop()!.replace(/\.md$/i, ""), kind: str(x.kind, 20) || "doc", text: str(x.text, 200000), updated: now() }); }
        doc.docs = [...docs.values()].slice(0, 120);
      }
      if (b.hack && isAdmin(doc, me)) doc.hack = { start: +b.hack.start, end: +b.hack.end, hours: +b.hack.hours, plan: (b.hack.plan || []).slice(0, 20) };
      if (Array.isArray(b.tasks) && isAdmin(doc, me)) for (const t of b.tasks.slice(0, 300)) {
        const owner = mem(doc, t.owner)?.name; if (!owner || allTasks(doc).some(([, x]) => x.id === t.id)) continue;
        (doc.tasks[owner] = doc.tasks[owner] || []).push({ id: str(t.id, 30), due: str(t.due, 30), do: str(t.do, 600), status: "todo", done: false, created_by: me });
      }
      sys(evs, me, "synced the team contract and docs from the repo");
      return { ok: true, docs: (doc.docs || []).length };
    });
  }
  if (path === "/ask") {
    need(can(d, me, "ask_wren"), "The group's settings don't let you use Ask Wren.");
    const bq = board(d), ql = String(b.question || "").toLowerCase();
    const mine = [...bq.doing, ...bq.todo].filter((t: Doc) => t.owner === me || t.claimed_by === me);
    let answer = `The board has ${bq.todo.length} to do, ${bq.doing.length} in progress and ${bq.review.length} in review. For answers from your code, ask on the laptop: \`wren ask "…"\`.`;
    if (/review|wait|block/.test(ql)) answer = bq.review.length ? `Waiting for review: ${bq.review.map((t: Doc) => `${t.id} (${t.agent ? t.agent + " for " : ""}${t.claimed_by || t.owner})`).join(", ")}.` : "Nothing is waiting for review.";
    else if (/next|what should|do now|todo/.test(ql)) answer = mine.length ? `Next for you: ${mine[0].id} — ${mine[0].do}` : "Nothing has your name on it. Claim something from To do.";
    else if (/built|exist|api|endpoint|function/.test(ql)) {
      const { data } = await db.from("symbols").select("kind, name, owner, signature").eq("group_id", gid).limit(40);
      answer = data?.length ? "Built so far:\n" + data.map((s: Doc) => `- ${s.kind} ${s.signature || s.name} (${s.owner})`).join("\n") : "Nobody's agent has reported building anything yet.";
    }
    return { answer, refs: [] };
  }
  if (path === "/team/post") {
    const text = str(b.text, 2000).trim(); need(text, "Write a message first.", 400);
    const ch = str(b.channel || "general", 40).replace(/^#/, "") || "general";
    need(ch !== "general" || can(d, me, "send_general"), "Only admins can send messages in #general.");
    await addEvents(gid, [{ actor: me, agent: who.agent, verb: "post", channel: ch, detail: text, task: b.task_id ? str(b.task_id, 40) : null }]);
    return { ok: true };
  }
  if (path === "/team/comment") {
    findTask(d, b.task_id); const text = str(b.text, 2000).trim(); need(text, "Write a comment first.", 400);
    await addEvents(gid, [{ actor: me, agent: who.agent, verb: "comment", task: b.task_id, detail: text }]);
    return { ok: true };
  }
  if (path === "/team/move") {
    return await mutate(gid, (doc, evs) => {
      const [owner, t] = findTask(doc, b.task_id);
      if (b.status === "claim") {
        need(!(["doing", "review"].includes(statusOf(t)) && t.claimed_by && t.claimed_by !== me), `${t.id} is already claimed by ${t.claimed_by}${t.agent ? ` (${t.agent})` : ""}. Comment on it or ask them first.`);
        Object.assign(t, { status: "doing", done: false, claimed_by: me }); if (who.agent) t.agent = who.agent; else delete t.agent;
        evs.push({ actor: me, agent: who.agent, verb: "claimed", task: t.id, detail: str(t.do, 120) }); return { task: t, owner };
      }
      need(STATUSES.includes(b.status), "Unknown status.", 400);
      need(!(who.agent && b.status === "done"), "An AI agent can move a task to review, not done. A teammate checks it and marks it done.");
      t.status = b.status; t.done = b.status === "done";
      if (b.status === "todo") { delete t.claimed_by; delete t.agent; } else if (!t.claimed_by) t.claimed_by = me;
      if (b.status === "done") t.done_by = me;
      evs.push({ actor: me, agent: who.agent, verb: b.status, task: t.id, detail: str(b.note, 500) || null }); return { task: t, owner };
    });
  }
  if (path === "/team/task") {
    return await mutate(gid, (doc, evs) => {
      need(can(doc, me, "create_tasks"), "Only admins can create tasks in this group.");
      const text = str(b.text, 600).trim(); need(text, "Say what the task is.", 400);
      const owner = mem(doc, b.owner || me)?.name; need(owner, "Pick someone in the group.", 400);
      const n = 1 + Math.max(0, ...allTasks(doc).map(([, x]) => (/^t-\d+$/.test(x.id) ? +x.id.slice(2) : 0)));
      const t = { id: `t-${n}`, due: str(b.due, 30) || "no date", do: text, status: "todo", done: false, created_by: me };
      (doc.tasks[owner] = doc.tasks[owner] || []).push(t);
      evs.push({ actor: me, agent: who.agent, verb: "created", task: t.id, detail: text.slice(0, 120) + (owner !== me ? ` (for ${owner})` : "") });
      return { task: t, owner };
    });
  }
  if (path === "/team/task/assign" || path === "/team/task/delete") {
    return await mutate(gid, (doc, evs) => {
      const [owner, t] = findTask(doc, b.task_id);
      if (path.endsWith("assign")) {
        need(isAdmin(doc, me) || owner === me, "Only admins (or the task's owner) can do that.");
        const to = mem(doc, b.owner)?.name; need(to, "Pick someone in the group.", 400);
        doc.tasks[owner] = doc.tasks[owner].filter((x: Doc) => x.id !== t.id); (doc.tasks[to] = doc.tasks[to] || []).push(t);
        evs.push({ actor: me, verb: "assigned", task: t.id, detail: `to ${to}` }); return { task: t, owner: to };
      }
      need(isAdmin(doc, me) || t.created_by === me, "Only admins (or the task's owner) can do that.");
      doc.tasks[owner] = doc.tasks[owner].filter((x: Doc) => x.id !== t.id);
      evs.push({ actor: me, verb: "deleted", task: t.id, detail: str(t.do, 120) }); return { ok: true };
    });
  }

  // ---- group admin, people only
  if (path.startsWith("/group/")) {
    const a = path.slice("/group/".length);
    let left = false;
    await mutate(gid, async (doc, evs) => {
      if (a === "update") {
        need(can(doc, me, "edit_info"), "Only admins can change the group's info.");
        if (b.name != null && String(b.name).trim() && b.name !== doc.name) { doc.name = str(b.name, 60).trim(); sys(evs, me, `changed the group name to \u201c${doc.name}\u201d`); }
        if (b.description != null && b.description !== doc.description) { doc.description = str(b.description, 500); sys(evs, me, "changed the group description"); }
        if (b.kind && b.kind !== doc.kind) { need(["hackathon", "project"].includes(b.kind), "A group is a hackathon or a project.", 400); doc.kind = b.kind; sys(evs, me, `made this a ${b.kind} group`); }
        if (b.deadline !== undefined && b.deadline !== "" && (b.deadline || null) !== doc.deadline) { doc.deadline = b.deadline ? str(b.deadline, 10) : null; sys(evs, me, doc.deadline ? `set the deadline to ${doc.deadline}` : "removed the deadline"); }
      } else if (a === "rules") {
        need(isAdmin(doc, me), "Only admins can change group settings.");
        for (const [k, v] of Object.entries(b)) if (k in RULES) { need(RULES[k].includes(String(v)), `Unknown setting ${k}=${v}.`, 400); if (doc.rules[k] !== v) { doc.rules[k] = v; sys(evs, me, RULE_TEXT[k][String(v)]); } }
      } else if (a === "invite") {
        need(can(doc, me, "add_members"), "Only admins can share the invite link.");
        if (b.action === "reset" || (b.action === "create" && !doc.invite)) { doc.invite = rand(9); if (b.action === "reset") sys(evs, me, "reset the invite link"); }
        if (b.action === "revoke") { doc.invite = null; sys(evs, me, "turned off the invite link"); }
      } else if (a === "request") {
        need(isAdmin(doc, me), "Only admins can approve new members.");
        const r = (doc.requests || []).find((x: Doc) => x.id === b.id && x.status === "pending"); need(r, "That request was already handled.");
        if (b.approve) { need(!(await linkedNames(gid)).has(r.name.toLowerCase()), `${r.name} has already joined from another device.`);
          admit(doc, evs, r.name, r.area, me); r.status = "approved"; r.key = await issueKey(gid, mem(doc, r.name).name); }
        else { r.status = "declined"; sys(evs, me, `declined ${r.name}'s request to join`); }
      } else if (a === "add") {
        need(can(doc, me, "add_members"), "Only admins can add members."); const n = cleanName(b.name); need(!mem(doc, n), `${n} is already in the group.`);
        doc.members.push({ name: n, rank: "member", area: str(b.area, 30), joined: now(), added_by: me }); doc.tasks[n] = doc.tasks[n] || []; sys(evs, me, `added ${n}`);
      } else if (a === "admin") {
        const m = mem(doc, b.name); need(m, `${b.name} isn't in the group.`, 400);
        if (b.make !== false) { need(isAdmin(doc, me), "Only admins can make someone an admin."); need(m.rank === "member", `${m.name} is already ${m.rank === "leader" ? "the leader" : "an admin"}.`); m.rank = "admin"; sys(evs, me, `made ${m.name} an admin`); }
        else { need(m.rank === "admin", `${m.name} isn't an admin.`); need(rank(doc, me) === "leader" || m.name === me, "Only the leader can dismiss an admin.");
          m.rank = "member"; sys(evs, me, m.name === me ? "stepped down as admin" : `dismissed ${m.name} as admin`); }
      } else if (a === "leader") {
        need(rank(doc, me) === "leader", "Only the leader can hand over leadership."); const m = mem(doc, b.name); need(m, `${b.name} isn't in the group.`, 400);
        need(m.rank !== "leader", "You're already the leader."); mem(doc, me).rank = "admin"; m.rank = "leader"; sys(evs, me, `made ${m.name} the group leader`);
      } else if (a === "remove") {
        const m = mem(doc, b.name); need(m, `${b.name} isn't in the group.`, 400); need(m.name !== me, "To leave, use Leave group.");
        need(isAdmin(doc, me), "Only admins can remove members."); need(m.rank !== "leader", "Nobody can remove the leader. The leader can hand over leadership first.");
        need(m.rank !== "admin" || rank(doc, me) === "leader", "Only the leader can remove an admin.");
        doc.members = doc.members.filter((x: Doc) => x !== m); releaseTasks(doc, m.name); sys(evs, me, `removed ${m.name}`);
      } else if (a === "leave") {
        const m = mem(doc, me); need(doc.members.length > 1, "You're the only member. Add someone before leaving.");
        if (m.rank === "leader") {
          const rest = doc.members.filter((x: Doc) => x !== m).sort((x: Doc, y: Doc) => (x.joined < y.joined ? -1 : 1));
          const nxt = (b.new_leader && mem(doc, b.new_leader) !== m && mem(doc, b.new_leader)) || rest.find((x: Doc) => x.rank === "admin") || rest[0];
          nxt.rank = "leader"; sys(evs, me, `left and made ${nxt.name} the group leader`);
        } else sys(evs, me, "left");
        doc.members = doc.members.filter((x: Doc) => x !== m); releaseTasks(doc, me); left = true;
      } else throw new Fail(404, "not found");
    });
    if (a === "remove") await revoke(gid, mem(d, b.name).name);
    if (left) { await revoke(gid, me); return { left: true }; }
    const fresh = await loadGroup(gid);
    return { group: await view(gid, fresh.doc, me) };
  }
  throw new Fail(404, "not found");
}

function admit(doc: Doc, evs: Ev[], name: string, area: string, by: string | null) {
  const m = mem(doc, name);
  if (!m) { doc.members.push({ name, rank: "member", area, joined: now(), added_by: by || "invite link" }); doc.tasks[name] = doc.tasks[name] || [];
    sys(evs, name, by ? `joined (approved by ${by})` : "joined using the invite link"); }
  else sys(evs, m.name, "joined from their device");
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  const url = new URL(req.url);
  const path = url.pathname.replace(/^\/(functions\/v1\/)?wren/, "") || "/";
  try {
    let body: Doc = {};
    if (req.method === "POST") { const t = await req.text(); need(t.length < 400_000, "Request too large.", 413); body = t ? JSON.parse(t) : {}; }
    const out = await route(req, path, url.searchParams, body);
    return new Response(JSON.stringify(out), { headers: { ...CORS, "Content-Type": "application/json" } });
  } catch (e) {
    if (e instanceof Conflict) return new Response(JSON.stringify(e.body), { status: 409, headers: { ...CORS, "Content-Type": "application/json" } });
    const status = e instanceof Fail ? e.status : e instanceof SyntaxError ? 400 : 500;
    const msg = e instanceof Fail ? e.message : status === 400 ? "Bad request." : "Something went wrong on the server.";
    if (status === 500) console.error(e);
    return new Response(JSON.stringify({ error: msg }), { status, headers: { ...CORS, "Content-Type": "application/json" } });
  }
});
