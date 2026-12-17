"""Second brain: indexes the project, your notes, past research and (if present) a graphify
knowledge graph, then hands the AI only the most relevant chunks under a token budget."""
from __future__ import annotations

import json
import math
import os
import re
import time
from collections import Counter
from pathlib import Path

from wren.config import home, project_dir, project_state

SKIP_DIRS = {".git", "node_modules", "dist", "build", ".venv", "venv", "env", "__pycache__",
             ".next", ".nuxt", "target", ".idea", ".vscode", "coverage", ".pytest_cache",
             ".mypy_cache", "vendor", ".gradle", "Pods", ".dart_tool", "cache"}
TEXT_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".h",
            ".hpp", ".cs", ".rb", ".php", ".swift", ".dart", ".vue", ".svelte", ".html", ".css",
            ".scss", ".sql", ".sh", ".ps1", ".yml", ".yaml", ".toml", ".json", ".md", ".txt",
            ".ino", ".m", ".r", ".lua", ".gradle", ".xml", ".env.example", ".ipynb"}
MAX_FILE = 300_000
CHUNK_LINES, OVERLAP = 40, 6
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]+|\d+")
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
SYMBOL_RES = [
    re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*class\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\(|function|[A-Za-z_$][\w$]*\s*=>)"),
    re.compile(r"^\s*(?:public|private|protected)?\s*(?:static\s+)?[\w<>\[\]]+\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*\{"),
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:pub\s+)?fn\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:@app|@router)\.(?:get|post|put|delete|patch)\(\s*['\"]([^'\"]+)"),
    re.compile(r"^\s*(?:app|router)\.(?:get|post|put|delete|patch)\(\s*['\"]([^'\"]+)"),
]


def tokenize(text: str) -> list[str]:
    out = []
    for t in _TOKEN.findall(text):
        parts = [p for p in re.split(r"_", _CAMEL.sub("_", t)) if p]
        out.append(t.lower())
        if len(parts) > 1:
            out.extend(p.lower() for p in parts)
    return [t for t in out if len(t) > 1]


def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _is_text(p: Path) -> bool:
    name = p.name.lower()
    return p.suffix.lower() in TEXT_EXT or name in {"dockerfile", "makefile", "readme", "procfile"}


def iter_files(root: Path):
    ignore_extra = set()
    gi = root / ".wrenignore"
    if gi.exists():
        ignore_extra = {l.strip().strip("/") for l in gi.read_text().splitlines() if l.strip() and not l.startswith("#")}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and d not in ignore_extra and not (d.startswith(".") and d not in (".github", ".claude"))]
        for fn in fns:
            p = Path(dp) / fn
            if fn in ignore_extra or fn == ".env" or fn.endswith((".min.js", ".lock", "-lock.json")):
                continue
            if _is_text(p):
                try:
                    if p.stat().st_size <= MAX_FILE:
                        yield p
                except OSError:
                    continue


def chunk_file(path: Path, rel: str) -> tuple[list[dict], list[dict]]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return [], []
    chunks, symbols = [], []
    for i, line in enumerate(lines, 1):
        for rx in SYMBOL_RES:
            m = rx.match(line)
            if m:
                symbols.append({"name": m.group(1), "file": rel, "line": i})
                break
    step = CHUNK_LINES - OVERLAP
    for start in range(0, max(1, len(lines)), step):
        body = "\n".join(lines[start:start + CHUNK_LINES])
        if body.strip():
            chunks.append({"file": rel, "line": start + 1, "text": body, "kind": "code"})
        if start + CHUNK_LINES >= len(lines):
            break
    return chunks, symbols


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(d) for d in docs]
        self.lens = [len(d) for d in docs]
        self.avg = (sum(self.lens) / len(self.lens)) if self.lens else 1
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for d, ln in zip(self.docs, self.lens):
            s = 0.0
            for t in query:
                if t in d:
                    tf = d[t]
                    s += self.idf.get(t, 0) * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * ln / self.avg))
            out.append(s)
        return out


def _note_dirs(root: Path, extra: list[str] | None) -> list[tuple[Path, str]]:
    dirs = [(home() / "brain", "brain"), (root / ".wren" / "notes", "notes"),
            (root / ".wren" / "research", "research")]
    defaults = [Path.home() / "basic-memory", Path.home() / ".jarvis" / "vault"]
    for p in [*(Path(x).expanduser() for x in (extra or [])), *defaults]:
        if p.exists():
            dirs.append((p, f"vault:{p.name}"))
    return dirs


def load_graphify(root: Path, query_terms: set[str], limit: int = 25) -> list[dict]:
    """Read graphify output (graphify-out/GRAPH_REPORT.md + graph.json) if the user ran graphify.
    Schema-tolerant: works with node-link JSON (nodes + links/edges)."""
    out = []
    gdir = root / "graphify-out"
    report = gdir / "GRAPH_REPORT.md"
    if report.exists():
        txt = report.read_text(encoding="utf-8", errors="replace")
        out.append({"file": "graphify-out/GRAPH_REPORT.md", "line": 1, "text": txt[:2500], "kind": "graph", "boost": 2.0})
    gj = gdir / "graph.json"
    if not gj.exists() or not query_terms:
        return out
    try:
        g = json.loads(gj.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return out
    nodes = {str(n.get("id")): n for n in g.get("nodes", []) if isinstance(n, dict)}
    edges = g.get("links") or g.get("edges") or []

    def label(n):
        return str(n.get("label") or n.get("name") or n.get("id"))

    def nfile(n):
        f = n.get("source_file") or n.get("file") or n.get("path") or ""
        ln = n.get("source_location") or n.get("line") or ""
        return f"{f}:{ln}".strip(":") if f else ""

    hit = {nid for nid, n in nodes.items() if set(tokenize(label(n))) & query_terms}
    lines = []
    for e in edges:
        s, t = str(e.get("source")), str(e.get("target"))
        if s in hit or t in hit:
            a, b = nodes.get(s, {"id": s}), nodes.get(t, {"id": t})
            rel = e.get("relation") or e.get("type") or "relates to"
            conf = e.get("confidence") or ""
            loc = nfile(a) or nfile(b)
            lines.append(f"{label(a)} —{rel}→ {label(b)} {('[' + conf + ']') if conf else ''} {loc}".strip())
            if len(lines) >= limit:
                break
    if lines:
        out.append({"file": "graphify-out/graph.json", "line": 1, "text": "\n".join(lines), "kind": "graph", "boost": 3.0})
    return out


class Brain:
    def __init__(self, path=None, extra_paths: list[str] | None = None):
        self.root = project_dir(path)
        self.state = project_state(self.root)
        self.extra = extra_paths
        self.index_path = self.state / "index.json"
        self.chunks: list[dict] = []
        self.symbols: list[dict] = []
        self._bm25 = None

    # ---------- indexing ----------
    def build(self, force: bool = False) -> dict:
        old = {}
        if self.index_path.exists() and not force:
            try:
                old = json.loads(self.index_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                old = {}
        old_files = old.get("files", {})
        files, chunks, symbols = {}, [], []
        reused = 0
        for p in iter_files(self.root):
            rel = p.relative_to(self.root).as_posix()
            mt = p.stat().st_mtime
            prev = old_files.get(rel)
            if prev and prev["mtime"] == mt:
                files[rel] = prev
                reused += 1
            else:
                c, s = chunk_file(p, rel)
                files[rel] = {"mtime": mt, "chunks": c, "symbols": s}
            chunks.extend(files[rel]["chunks"])
            symbols.extend(files[rel]["symbols"])
        for d, label in _note_dirs(self.root, self.extra):
            for p in sorted(d.rglob("*.md"))[:2000]:
                try:
                    txt = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for i, part in enumerate(re.split(r"\n(?=#+ )", txt)):
                    if part.strip():
                        chunks.append({"file": f"{label}/{p.name}", "line": 1, "text": part[:3000],
                                       "kind": "note", "abs": str(p)})
        self.chunks, self.symbols = chunks, symbols
        self.index_path.write_text(json.dumps({"built": time.time(), "files": files}), encoding="utf-8")
        self._bm25 = None
        return {"files": len(files), "chunks": len(chunks), "symbols": len(symbols), "reused": reused}

    def ensure(self):
        if not self.chunks:
            self.build()

    def _engine(self):
        if self._bm25 is None:
            docs = [tokenize(c["file"] + " " + c["text"]) for c in self.chunks]
            self._bm25 = BM25(docs)
        return self._bm25

    # ---------- retrieval ----------
    def search(self, query: str, k: int = 8) -> list[dict]:
        self.ensure()
        q = tokenize(query)
        if not q or not self.chunks:
            return []
        sc = self._engine().scores(q)
        qs = set(q)
        boosted = []
        sym_files = {(s["file"]) for s in self.symbols if s["name"].lower() in qs}
        for c, s in zip(self.chunks, sc):
            if c["file"] in sym_files:
                s *= 1.5
            if c["kind"] == "note":
                s *= 1.15
            boosted.append(s)
        order = sorted(range(len(self.chunks)), key=lambda i: -boosted[i])
        return [{**self.chunks[i], "score": round(boosted[i], 3)} for i in order[:k] if boosted[i] > 0]

    def find_symbol(self, name: str) -> list[dict]:
        self.ensure()
        n = name.lower()
        exact = [s for s in self.symbols if s["name"].lower() == n]
        return exact or [s for s in self.symbols if n in s["name"].lower()][:10]

    def context(self, query: str, budget_tokens: int = 1800) -> tuple[str, list[dict]]:
        """Pack the best chunks into a budget. Returns (context_text, refs)."""
        self.ensure()
        terms = set(tokenize(query))
        parts, refs, used = [], [], 0
        for g in load_graphify(self.root, terms):
            t = est_tokens(g["text"])
            if used + t <= budget_tokens * 0.4:
                parts.append(f"### {g['file']}\n{g['text']}")
                used += t
        # symbol hits are gold: exact name, or every part of a snake/camel name is in the question
        def sym_hit(name):
            parts = set(tokenize(name)) - {name.lower()}
            return name.lower() in terms or (parts and parts <= terms) or (len(parts) >= 2 and len(parts & terms) >= 1 and any(len(p) > 3 for p in parts & terms))
        syms = sorted((s for s in self.symbols if sym_hit(s["name"])),
                      key=lambda s: (s["name"].lower() not in terms, s["file"]))[:12]
        if syms:
            block = "\n".join(f"- {s['name']} → {s['file']}:{s['line']}" for s in syms)
            parts.append("### symbols\n" + block)
            used += est_tokens(block)
            refs.extend({"file": s["file"], "line": s["line"], "label": s["name"]} for s in syms)
        for c in self.search(query, k=20):
            text = c["text"]
            t = est_tokens(text)
            if used + t > budget_tokens:
                if used + 120 > budget_tokens:
                    break
                keep = (budget_tokens - used) * 4
                text, t = text[:keep] + "\n…", (budget_tokens - used)
            parts.append(f"### {c['file']}:{c['line']}\n{text}")
            used += t
            if c["kind"] == "code":
                refs.append({"file": c["file"], "line": c["line"], "label": Path(c["file"]).name})
        return "\n\n".join(parts), refs

    # ---------- project awareness ----------
    def summary(self) -> dict:
        self.ensure()
        docs = {".md", ".txt", ".json", ".yml", ".yaml", ".toml", ".xml", ".ipynb"}
        langs = Counter(Path(c["file"]).suffix for c in self.chunks
                        if c["kind"] == "code" and Path(c["file"]).suffix not in docs)
        readme = next((c["text"][:600] for c in self.chunks if c["file"].lower() in ("readme.md", "readme")), "")
        return {"root": str(self.root), "name": self.root.name,
                "files": len({c['file'] for c in self.chunks if c['kind'] == 'code'}),
                "languages": [l for l, _ in langs.most_common(5) if l],
                "symbols": len(self.symbols), "readme": readme,
                "graphify": (self.root / "graphify-out").exists()}

    def remember(self, note: str, title: str = "") -> Path:
        d = self.state / "notes"
        d.mkdir(parents=True, exist_ok=True)
        who = os.environ.get("WREN_ME", "")
        if not who:
            from wren.config import load as load_cfg
            team_cfg = load_cfg().get("team")
            who = team_cfg.get("me", "") if isinstance(team_cfg, dict) else ""
        if isinstance(who, (int, float)) and not isinstance(who, bool):
            who = str(who)  # `wren config set team.me 0` stores a number: still that person's notes
        who = who if isinstance(who, str) else ""  # a list or object can't name anyone
        who = re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-")
        # one file per person per day: teammates' notes are committed and shared, and never conflict
        p = d / f"{time.strftime('%Y-%m-%d')}{'-' + who if who else ''}.md"
        with p.open("a", encoding="utf-8") as f:
            f.write(f"\n## {title or time.strftime('%H:%M')}\n{note.strip()}\n")
        self.chunks = []
        return p
