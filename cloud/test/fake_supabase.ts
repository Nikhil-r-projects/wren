// In-memory stand-in for the parts of supabase-js the wren function uses, so its logic can be tested offline.
// deno-lint-ignore-file no-explicit-any
const tables: Record<string, any[]> = { groups: [], keys: [], events: [], symbols: [], device_codes: [], profiles: [], profile_keys: [], links: [], boards: [] };
let nextId = 1;
const PK: Record<string, string[]> = { groups: ["id"], keys: ["key_hash"], symbols: ["group_id", "kind", "name"], device_codes: ["code_hash"], profiles: ["id"], profile_keys: ["key_hash"], links: ["group_id", "owner", "file", "to_kind", "to_name"], boards: ["group_id", "id"] };
class Q {
  filters: ((r: any) => boolean)[] = []; op = "select"; payload: any = null; ret = false; single = false; ord: [string, boolean][] = []; lim = 0; count = false;
  constructor(public t: string) {}
  select(_c?: string, o?: { count?: string }) { if (this.op === "select") { if (o?.count) this.count = true; } else this.ret = true; return this; }
  insert(p: any) { this.op = "insert"; this.payload = Array.isArray(p) ? p : [p]; return this; }
  update(p: any) { this.op = "update"; this.payload = p; return this; }
  upsert(p: any) { this.op = "upsert"; this.payload = Array.isArray(p) ? p : [p]; return this; }
  delete() { this.op = "delete"; return this; }
  eq(c: string, v: any) { this.filters.push((r) => r[c] === v); return this; }
  ilike(c: string, v: string) { this.filters.push((r) => String(r[c]).toLowerCase() === String(v).toLowerCase()); return this; }
  in(c: string, v: any[]) { this.filters.push((r) => v.includes(r[c])); return this; }
  gt(c: string, v: any) { this.filters.push((r) => r[c] > v); return this; }
  order(c: string, o?: { ascending?: boolean }) { this.ord.push([c, o?.ascending !== false]); return this; }
  limit(n: number) { this.lim = n; return this; }
  maybeSingle() { this.single = true; return this; }
  then(res: any, rej?: any) { try { res(this.run()); } catch (e) { rej ? rej(e) : res({ data: null, error: e }); } }
  run() {
    const rows = tables[this.t]; const clone = (x: any) => JSON.parse(JSON.stringify(x));
    const match = rows.filter((r) => this.filters.every((f) => f(r)));
    if (this.op === "insert") {
      for (const p of this.payload) {
        const r = { ...clone(p) }; if (this.t === "events") { r.id = nextId++; r.t = r.t || new Date().toISOString(); }
        const pk = PK[this.t]; if (pk && rows.some((x) => pk.every((k) => x[k] === r[k]))) return { data: null, error: new Error("duplicate key") };
        if (this.t === "groups") r.version = r.version || 1; rows.push(r);
      }
      return { data: this.payload.map((_: any, i: number) => ({ id: rows[rows.length - this.payload.length + i].id })), error: null };
    }
    if (this.op === "upsert") { const pk = PK[this.t]; for (const p of this.payload) { const i = rows.findIndex((x) => pk.every((k) => x[k] === p[k])); if (i >= 0) rows[i] = { ...rows[i], ...clone(p) }; else rows.push(clone(p)); } return { data: null, error: null }; }
    if (this.op === "update") { for (const r of match) Object.assign(r, clone(this.payload)); return { data: match.map((r) => ({ id: r.id })), error: null }; }
    if (this.op === "delete") { tables[this.t] = rows.filter((r) => !match.includes(r)); return { data: null, error: null }; }
    if (this.count) return { data: null, count: match.length, error: null };
    let out = match.map(clone);
    for (const [c, asc] of [...this.ord].reverse()) out.sort((a, b) => (a[c] < b[c] ? -1 : a[c] > b[c] ? 1 : 0) * (asc ? 1 : -1));
    if (this.lim) out = out.slice(0, this.lim);
    return { data: this.single ? out[0] ?? null : out, error: null };
  }
}
export function createClient() { return { from: (t: string) => new Q(t) }; }
export const __tables = tables;
