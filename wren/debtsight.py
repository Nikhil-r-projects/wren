"""DebtSight — technical-debt intelligence for a whole repository, free and offline.

Ported from DebtSight in Co-DNA (github.com/RohanNK86/Co-DNA_FullProject, HACK'A'WAR 2026, by the Co-DNA team):
its static metrics, security patterns, effort/cost model, prioritiser and remediation categories are kept, with
the original formulas, so scores stay comparable. What changed and why:

  * whole repo, not one pasted snippet — per-file metrics, roll-ups, worst files first
  * language-aware — Python is measured by indentation, C-like languages by braces (DebtSight was JS-only)
  * real dependency vulnerabilities from OSV.dev (free, keyless) instead of a hard-coded "simulated advisory"
    list; when OSV can't be reached the report says "not checked" instead of guessing
  * real test coverage when a coverage report exists (istanbul / coverage.py XML); otherwise the honest
    test-to-code file ratio — never an invented 40–80% "estimate"
  * cross-file duplication (6-line windows), not just repeated single lines like `}` or `return`
  * hotspots = complexity × git churn (the files that are complex AND keep changing hurt most)
  * trend vs the last scan, HTML report, SARIF for GitHub code scanning, and a CI gate (`--fail-on high`)
  * no API key needed; an AI brain (Claude Code on your plan, Ollama…) can optionally explain the top items
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import os
import re
import subprocess
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

LANG = {".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
        ".ts": "typescript", ".tsx": "typescript", ".java": "java", ".kt": "kotlin", ".go": "go", ".rs": "rust",
        ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp", ".cs": "csharp", ".php": "php",
        ".rb": "ruby", ".swift": "swift", ".dart": "dart", ".scala": "scala", ".vue": "javascript", ".svelte": "javascript"}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".next", "out", "coverage", "__pycache__", ".venv", "venv", "env",
             "vendor", "third_party", ".wren", ".wren-team", "target", ".gradle", ".idea", ".mypy_cache", ".pytest_cache",
             "site-packages", "bower_components", ".turbo", ".cache"}
TEST_RE = re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)|(\.|_)(test|spec)\.[a-z]+$|^test_[^/]*\.py$|/test_[^/]*\.py$", re.I)
MAX_BYTES = 400_000


# ---------------------------------------------------------------- shared helpers (DebtSight formulas)
def normalize_to_100(raw: float) -> int:
    """DebtSight's diminishing-returns map: 0→0, 20→~63, 40→~86 …"""
    x = max(0.0, float(raw or 0))
    return max(0, min(100, round(100 * (1 - math.exp(-x / 20)))))


def strip_strings_comments(code: str, lang: str) -> str:
    s = code
    if lang == "python":
        s = re.sub(r'("""|\'\'\')[\s\S]*?\1', " ", s)
        s = re.sub(r"#.*$", " ", s, flags=re.M)
    else:
        s = re.sub(r"/\*[\s\S]*?\*/", " ", s)
        s = re.sub(r"//.*$", " ", s, flags=re.M)
        s = re.sub(r"`(?:[^`\\]|\\.)*`", '""', s)
    s = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', s)
    s = re.sub(r"'(?:[^'\\\n]|\\.)*'", "''", s)
    return s


BRANCH = {
    "python": [r"\bif\b", r"\belif\b", r"\bfor\b", r"\bwhile\b", r"\bexcept\b", r"\band\b", r"\bor\b", r"\bcase\b"],
    "default": [r"\bif\b", r"\bfor\b", r"\bwhile\b", r"\bcase\b", r"\bcatch\b", r"&&", r"\|\|", r"\?\s*[^:;?]+:", r"\?\?"],
}


def cyclomatic(code: str, lang: str) -> int:
    pats = BRANCH["python" if lang == "python" else "default"]
    return 1 + sum(len(re.findall(p, code)) for p in pats)


def functions(code: str, lang: str, raw: str) -> list[dict]:
    """[{name, start, end, params}] — Python by indentation, others by brace matching (DebtSight's approach)."""
    out = []
    lines = raw.split("\n")
    if lang == "python":
        for i, line in enumerate(lines):
            m = re.match(r"^(\s*)(?:async\s+)?def\s+(\w+)\s*\(([^)]*)", line)
            if not m:
                continue
            ind = len(m.group(1))
            end = i
            for j in range(i + 1, len(lines)):
                lj = lines[j]
                if lj.strip() and not lj.strip().startswith("#") and len(lj) - len(lj.lstrip()) <= ind:
                    break
                if lj.strip():
                    end = j
            params = [p for p in (x.strip() for x in m.group(3).split(",")) if p and p not in ("self", "cls")
                      and not p.startswith("*")]
            out.append({"name": m.group(2), "start": i + 1, "end": end + 1, "params": len(params)})
        return out
    sig = re.compile(r"(?:\bfunction\b\s*([\w$]*)\s*\(([^)]*)\)|([\w$]+)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*=>|"
                     r"^\s*(?:public|private|protected|static|async|func|fn|override|\s)*\s*([\w$]+)\s*\(([^)]*)\)\s*(?:[:\w<>\[\], ?|]*)?\s*\{)",
                     re.M)
    starts = [0]
    for ln in code.split("\n"):
        starts.append(starts[-1] + len(ln) + 1)

    def line_of(pos):
        lo, hi = 0, len(starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if starts[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    for m in sig.finditer(code):
        name = m.group(1) or m.group(3) or m.group(5) or "(anonymous)"
        if name in ("if", "for", "while", "switch", "catch", "return", "function", "else", "do"):
            continue
        params = m.group(2) or m.group(4) or m.group(6) or ""
        b = code.find("{", m.end() - 1)
        if b < 0 or b - m.end() > 40:
            continue
        depth = 0
        for k in range(b, len(code)):
            ch = code[k]
            depth += ch == "{"
            depth -= ch == "}"
            if depth == 0:
                out.append({"name": name, "start": line_of(m.start()), "end": line_of(k),
                            "params": len([p for p in params.split(",") if p.strip()])})
                break
    return out


def nesting(code: str, lang: str, raw: str) -> tuple[int, int]:
    """Max control-flow nesting depth and the line where it happens."""
    if lang == "python":
        best, at, stack = 0, 0, []
        for i, line in enumerate(raw.split("\n"), 1):
            if not line.strip() or line.strip().startswith("#"):
                continue
            ind = len(line) - len(line.lstrip())
            while stack and stack[-1] >= ind:
                stack.pop()
            if re.match(r"\s*(if|elif|else|for|while|try|except|with|match|case)\b.*:\s*(#.*)?$", line):
                stack.append(ind)
                if len(stack) > best:
                    best, at = len(stack), i
        return best, at
    best, at, depth, line = 0, 0, 0, 1
    ctrl = []
    toks = re.finditer(r"\b(if|for|while|switch|try|catch|else)\b|[{}\n]", code)
    pending = False
    for t in toks:
        s = t.group(0)
        if s == "\n":
            line += 1
        elif s == "{":
            ctrl.append(pending)
            pending = False
            depth = sum(ctrl)
            if depth > best:
                best, at = depth, line
        elif s == "}":
            if ctrl:
                ctrl.pop()
        else:
            pending = True
    return best, at


# ---------------------------------------------------------------- per-file analysis
def analyze_file(rel: str, raw: str) -> dict:
    lang = LANG.get(Path(rel).suffix.lower(), "other")
    raw = raw.replace("\r\n", "\n")
    code = strip_strings_comments(raw, lang)
    loc = sum(1 for ln in code.split("\n") if ln.strip())
    fns = functions(code if lang != "python" else raw, lang, raw)
    cc = cyclomatic(code, lang)
    depth, depth_line = nesting(code, lang, raw)
    raw_score = cc * 2 + depth * 3 + len(fns)                      # DebtSight complexity_raw_score
    density = raw_score / max(1, loc / 40)                          # per ~40 lines, so big files aren't punished for size alone
    issues = []

    def add(kind, sev, line, details, category="code_quality"):
        issues.append({"type": kind, "severity": sev, "file": rel, "line": line, "details": details, "category": category})

    total_lines = raw.count("\n") + 1
    for f in fns:
        n = f["end"] - f["start"] + 1
        if n >= 0.85 * total_lines and f["name"] in ("(anonymous)", "main"):
            continue  # module wrapper / IIFE: that's the file, not a function to split
        if n > 50:
            add("long_function", "medium" if n < 120 else "high", f["start"],
                f"`{f['name']}` is {n} lines (>50). Split it into smaller functions.")
        if f["params"] > 4:
            add("too_many_parameters", "low", f["start"],
                f"`{f['name']}` takes {f['params']} parameters (>4). Use an options object / dataclass.")
    if depth > 3:
        add("deep_nesting", "high" if depth > 5 else "medium", depth_line,
            f"Control flow nested {depth} levels deep (>3). Use guard clauses / early returns / extracted functions.")
    if loc > 500:
        add("large_file", "medium", 1, f"{loc} lines of code in one file. Split by responsibility.", "architecture")
    for m in re.finditer(r"\b(TODO|FIXME|HACK|XXX)\b[:\s]*(.{0,80})", raw):
        add("todo_marker", "low", raw.count("\n", 0, m.start()) + 1, f"{m.group(1)}: {m.group(2).strip()}")
        if sum(1 for i in issues if i["type"] == "todo_marker") >= 5:
            break
    for m in re.finditer(r"\b(feature[_-]?flag|flag[_-]?[A-Za-z0-9_$]+|FEATURE_[A-Z0-9_]+)\b\s*[:=]\s*(true|false|True|False)\b", raw):
        add("hardcoded_feature_flag", "low", raw.count("\n", 0, m.start()) + 1,
            "Feature flag hard-coded on/off — remove it once rolled out.")
    issues += security_issues(rel, raw, lang)
    return {"file": rel, "lang": lang, "loc": loc, "functions": len(fns), "cyclomatic": cc, "nesting": depth,
            "complexity_score": normalize_to_100(density), "issues": issues, "test": bool(TEST_RE.search(rel))}


# ---------------------------------------------------------------- security (DebtSight patterns + Python sinks)
def redact(v: str) -> str:
    return "***" if len(v) <= 8 else f"{v[:3]}***{v[-3:]}"


SECRET_PATTERNS = [
    (re.compile(r"\b(password|passwd|pwd|token|api[_-]?key|secret|client[_-]?secret)\b\s*[:=]\s*[\"']([^\"'\s]{6,})[\"']", re.I), "hardcoded_secret"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{30,}\b"), "google_api_key"),
    (re.compile(r"\b(sk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,})\b"), "llm_api_key"),
    (re.compile(r"\b(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"), "github_token"),
    (re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "aws_access_key"),
    (re.compile(r"\beyJ[A-Za-z0-9\-_]{8,}\.[A-Za-z0-9\-_]{8,}\.[A-Za-z0-9\-_]{8,}\b"), "jwt"),
    (re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"), "private_key"),
]
PLACEHOLDER = re.compile(r"(example|changeme|your[_-]|xxx|dummy|placeholder|test|<|\$\{|\{\{|process\.env|os\.environ)", re.I)
PY, JS = {"python"}, {"javascript", "typescript"}
SINKS = [  # (regex, kind, severity, why, languages or None=all, search raw text?)
    (r"(?<![.\w])eval\s*\(", "unsafe_eval", "high", "eval() runs strings as code — remote code execution if input reaches it.", PY | JS | {"php", "ruby"}, False),  # wren:ignore — detection pattern, not a call
    (r"\bnew\s+Function\s*\(", "unsafe_dynamic_code", "high", "new Function() builds code at runtime — avoid.", JS, False),
    (r"(?<![.\w])exec\s*\(", "unsafe_exec", "high", "exec() runs strings as code.", PY, False),  # wren:ignore — detection pattern, not a call
    (r"\bpickle\.loads?\s*\(", "unsafe_deserialization", "high", "pickle.load on untrusted data executes code. Use JSON.", PY, False),
    (r"\byaml\.load\s*\((?![^)]*Loader\s*=\s*yaml\.(Safe|CSafe)Loader)", "unsafe_yaml", "medium", "yaml.load without SafeLoader can build arbitrary objects.", PY, False),
    (r"subprocess\.\w+\([^)]*shell\s*=\s*True", "shell_injection_risk", "high", "shell=True with built strings allows command injection.", PY, False),  # wren:ignore — detection pattern, not a call
    (r"\bos\.system\s*\(", "shell_injection_risk", "medium", "os.system runs a shell; prefer subprocess with a list.", PY, False),
    (r"\bchild_process\.exec\s*\(|\bexecSync\s*\(`", "shell_injection_risk", "medium", "exec() with a built string runs a shell — use execFile with args.", JS, False),  # wren:ignore — detection pattern, not a call
    (r"\bverify\s*=\s*False\b", "tls_verification_disabled", "high", "TLS verification disabled — enables man-in-the-middle attacks.", PY, False),  # wren:ignore — detection pattern, not a call
    (r"\brejectUnauthorized\s*:\s*false\b|process\.env\.NODE_TLS_REJECT_UNAUTHORIZED\s*=", "tls_verification_disabled",  # wren:ignore — detection pattern, not a call
     "high", "TLS verification disabled — enables man-in-the-middle attacks.", JS, False),
    (r"dangerouslySetInnerHTML|\.innerHTML\s*=(?!\s*[\"'`]{2})", "xss_risk", "medium", "Raw HTML injection — escape or sanitise user content.", JS, False),
    (r"(?i)\b(select|insert|update|delete)\b[^;\n]{0,120}[\"']\s*(\+|%)\s*\w|f[\"'][^\"'\n]*\b(select|insert into|update|delete from)\b[^\"'\n]*\{",
     "sql_injection_risk", "high", "SQL built by string concatenation/formatting — use parameterised queries.", None, True),
    (r"[\"'`]http://(?!localhost|127\.0\.0\.1|0\.0\.0\.0|www\.w3\.org|schemas\.|example\.|[^\"'`\s]*(/schemas/|/DTDs?/|xmlns))", "insecure_http", "low", "Plain http:// URL — use https.", None, True),
    (r"\bMath\.random\(\)[^\n]{0,40}(token|secret|password|otp|key)", "weak_randomness", "medium", "Math.random is not cryptographic — use crypto.randomUUID / getRandomValues.", JS, False),
]


def security_issues(rel: str, raw: str, lang: str) -> list[dict]:
    out = []
    is_test = bool(TEST_RE.search(rel))
    for rx, kind in SECRET_PATTERNS:
        for m in rx.finditer(raw):
            val = m.group(m.lastindex or 0)
            if PLACEHOLDER.search(m.group(0)) or is_test:
                continue
            out.append({"type": "hardcoded_secret", "severity": "high", "file": rel, "line": raw.count("\n", 0, m.start()) + 1,
                        "details": f"Hard-coded {kind.replace('_', ' ')} ({redact(val)}). Move to env/secret store and rotate it.",
                        "category": "security"})
            if len(out) >= 10:
                return out
    code = strip_strings_comments(raw, lang) if lang != "other" else raw
    for pat, kind, sev, why, langs, use_raw in SINKS:
        if langs is not None and lang not in langs:
            continue
        src = raw if use_raw else code
        m = re.search(pat, src)
        if m and not is_test:
            out.append({"type": kind, "severity": sev, "file": rel, "line": src.count("\n", 0, m.start()) + 1,
                        "details": why, "category": "security"})
    return out


def security_score(issues: list[dict], vulns: list[dict]) -> int:
    """DebtSight computeSecurityScore: start at 100, subtract per finding by severity."""
    s = 100
    for v in vulns:
        s -= {"critical": 25, "high": 20, "medium": 12}.get(v.get("severity", "medium"), 6)
    for r in issues:
        if r["category"] == "security":
            s -= {"high": 18, "medium": 10}.get(r["severity"], 5)
    return max(0, min(100, round(s)))


# ---------------------------------------------------------------- duplication across files
TRIVIAL = re.compile(r"^[\s{}()\[\];,]*$|^(return|break|continue|pass|end|else|try|finally|\}\s*else\s*\{)[;:]?$|^(import|from|#include|using|package)\b")


def duplication(files: dict[str, str], window: int = 6) -> dict:
    total, seen, dup_lines = 0, {}, set()
    pairs = Counter()
    for rel, raw in files.items():
        lines = [(i + 1, re.sub(r"\s+", " ", ln.strip())) for i, ln in enumerate(raw.split("\n"))]
        lines = [(n, t) for n, t in lines if t and not TRIVIAL.match(t) and not t.startswith(("//", "#", "*"))]
        total += len(lines)
        for k in range(len(lines) - window + 1):
            chunk = "\n".join(t for _, t in lines[k:k + window])
            if len(chunk) < 120:
                continue
            h = hashlib.md5(chunk.encode()).hexdigest()
            if h in seen:
                orel, oline = seen[h]
                if (orel, oline) != (rel, lines[k][0]):
                    for n, _ in lines[k:k + window]:
                        dup_lines.add((rel, n))
                    pairs[((orel, oline), (rel, lines[k][0]))] += 1
            else:
                seen[h] = (rel, lines[k][0])
    merged = []
    for (a, b), n in pairs.most_common(400):
        if not any(a[0] == x["a"][0] and b[0] == x["b"][0] and abs(a[1] - x["a"][1]) < 40 for x in merged):
            merged.append({"a": a, "b": b, "windows": n})
    pct = round(100 * len(dup_lines) / total) if total else 0
    return {"percentage": pct, "duplicated_lines": len(dup_lines), "blocks": merged[:15]}


# ---------------------------------------------------------------- dependencies (+ real OSV advisories)
def _clean_version(v: str) -> str | None:
    m = re.search(r"(\d+(?:\.\d+){0,3}(?:[-.][0-9A-Za-z.]+)?)", v or "")
    return m.group(1) if m else None


def dependencies(root: Path) -> list[dict]:
    deps = []
    for pj in [p for p in root.rglob("package.json") if not (set(p.relative_to(root).parts) & SKIP_DIRS)][:10]:
        try:
            d = json.loads(pj.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for sec, dev in (("dependencies", False), ("devDependencies", True)):
            for name, ver in (d.get(sec) or {}).items():
                deps.append({"ecosystem": "npm", "name": name, "spec": str(ver), "version": _clean_version(str(ver)),
                             "dev": dev, "manifest": pj.relative_to(root).as_posix(),
                             "pinned": bool(re.match(r"^\d", str(ver)))})
    for rq in [p for p in root.rglob("requirements*.txt") if not (set(p.relative_to(root).parts) & SKIP_DIRS)][:10]:
        for line in rq.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.split("#")[0].strip()
            m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(==|>=|~=|<=|>|<)?\s*([0-9][^;,\s]*)?", line)
            if m and not line.startswith("-"):
                deps.append({"ecosystem": "PyPI", "name": m.group(1), "spec": (m.group(3) or "") + (m.group(4) or ""),
                             "version": m.group(4), "dev": "dev" in rq.name, "manifest": rq.relative_to(root).as_posix(),
                             "pinned": m.group(3) == "=="})
    py = root / "pyproject.toml"
    if py.exists():
        txt = py.read_text(encoding="utf-8", errors="replace")
        block = re.search(r"^dependencies\s*=\s*\[(.*?)\]", txt, re.S | re.M)
        for item in re.findall(r"[\"']([^\"']+)[\"']", block.group(1) if block else ""):
            m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(==|>=|~=)?\s*([0-9][^;,\s]*)?", item)
            if m:
                deps.append({"ecosystem": "PyPI", "name": m.group(1), "spec": (m.group(2) or "") + (m.group(3) or ""),
                             "version": m.group(3), "dev": False, "manifest": "pyproject.toml", "pinned": m.group(2) == "=="})
    return deps


def _post_json(url: str, body: dict, timeout: float = 20):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "wren-debtsight"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def osv_check(deps: list[dict], post=_post_json) -> dict:
    """OSV.dev batch query (free, no key). Returns {"checked": bool, "vulnerable": [...], "error": str|None}."""
    q = [d for d in deps if d.get("version")]
    if not q:
        return {"checked": True, "vulnerable": [], "error": None}
    vulnerable = []
    try:
        for i in range(0, len(q), 900):
            chunk = q[i:i + 900]
            res = post("https://api.osv.dev/v1/querybatch", {"queries": [
                {"package": {"name": d["name"], "ecosystem": d["ecosystem"]}, "version": d["version"]} for d in chunk]})
            for d, r in zip(chunk, res.get("results", [])):
                ids = [v["id"] for v in (r.get("vulns") or [])]
                if ids:
                    sev = "high" if any(x.startswith(("GHSA", "CVE")) for x in ids) and len(ids) >= 2 else "medium"
                    vulnerable.append({**d, "advisories": ids[:8], "severity": sev,
                                       "url": f"https://osv.dev/vulnerability/{ids[0]}"})
        return {"checked": True, "vulnerable": vulnerable, "error": None}
    except Exception as e:  # noqa: BLE001 — offline / blocked: say so, never guess
        return {"checked": False, "vulnerable": [], "error": str(e)[:120]}


# ---------------------------------------------------------------- tests & coverage (measured, never invented)
def coverage(root: Path, files: list[dict]) -> dict:
    tests = [f for f in files if f["test"]]
    code = [f for f in files if not f["test"]]
    out = {"test_files": len(tests), "code_files": len(code),
           "test_ratio": round(len(tests) / max(1, len(code)), 2), "measured": None, "source": None}
    for p in (root / "coverage" / "coverage-summary.json", root / "coverage-summary.json"):
        if p.exists():
            try:
                out["measured"] = round(float(json.loads(p.read_text())["total"]["lines"]["pct"]), 1)
                out["source"] = p.relative_to(root).as_posix()
                return out
            except (KeyError, ValueError, json.JSONDecodeError):
                pass
    for p in (root / "coverage.xml", root / "coverage" / "cobertura-coverage.xml"):
        if p.exists():
            m = re.search(r'line-rate="([0-9.]+)"', p.read_text(errors="replace")[:4000])
            if m:
                out["measured"] = round(float(m.group(1)) * 100, 1)
                out["source"] = p.relative_to(root).as_posix()
                return out
    return out


# ---------------------------------------------------------------- churn → hotspots
def churn(root: Path, months: int = 6) -> Counter:
    try:
        r = subprocess.run(["git", "log", f"--since={months}.months", "--name-only", "--format="], cwd=root,
                           capture_output=True, text=True, timeout=30)
        return Counter(x.strip() for x in r.stdout.splitlines() if x.strip())
    except (OSError, subprocess.SubprocessError):
        return Counter()


# ---------------------------------------------------------------- effort, cost, priority (DebtSight model)
EFFORT = {"high": 8, "medium": 4, "low": 2}
CATEGORY_OF = {"security": "security", "architecture": "architecture", "dependency": "dependency_risk",
               "testing": "testing"}


def priority_score(i: dict, hot: float) -> float:
    sev = {"high": 3, "medium": 2}.get(i["severity"], 1)
    impact = 4 if i["category"] == "security" else 3 if i["type"] in ("deep_nesting", "long_function") else 1
    effort = 3 if i["type"] in ("deep_nesting", "large_file") else 2 if i["type"] in ("long_function", "duplication") else 1
    return sev * 10 + impact * 3 - effort * 2 + hot * 12


def grade(score: int) -> str:
    return "A" if score < 20 else "B" if score < 35 else "C" if score < 50 else "D" if score < 70 else "F"


# ---------------------------------------------------------------- orchestration
def ignore_patterns(root: Path) -> list[str]:
    """`.debtsightignore`: one glob per line (e.g. `site/assets/*`, `**/generated/*`); # comments allowed."""
    p = root / ".debtsightignore"
    if not p.exists():
        return []
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def iter_files(root: Path):
    import fnmatch
    pats = ignore_patterns(root)
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith("."))  # same order on every OS
        for fn in sorted(fns):
            p = Path(dp) / fn
            rel = p.relative_to(root).as_posix()
            if pats and any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, g.rstrip("/") + "/*") for g in pats):
                continue
            if p.suffix.lower() in LANG and not fn.endswith((".min.js", ".bundle.js", ".d.ts")):
                try:
                    if p.stat().st_size <= MAX_BYTES:
                        yield p
                except OSError:
                    continue


def scan(root, check_vulns: bool = True, hourly_rate: float = 50.0, currency: str = "USD", post=_post_json,
         history: bool = True) -> dict:
    root = Path(root).resolve()
    t0 = time.time()
    texts, files = {}, []
    for p in iter_files(root):
        rel = p.relative_to(root).as_posix()
        try:
            raw = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if raw.count("\n") < 2 and len(raw) > 5000:  # minified
            continue
        texts[rel] = raw
        files.append(analyze_file(rel, raw))
    dup = duplication({f["file"]: texts[f["file"]] for f in files if not f["test"]})
    deps = dependencies(root)
    osv = osv_check(deps, post) if check_vulns else {"checked": False, "vulnerable": [], "error": "skipped (--no-vulns)"}
    cov = coverage(root, files)
    ch = churn(root)
    issues = [i for f in files for i in f["issues"]]
    for b in dup["blocks"]:
        issues.append({"type": "duplication", "severity": "medium" if b["windows"] > 3 else "low", "file": b["b"][0],
                       "line": b["b"][1], "category": "code_quality",
                       "details": f"Same code as {b['a'][0]}:{b['a'][1]} (~{b['windows'] + 5} lines). Extract a shared function."})
    for d in deps:
        if not d["pinned"] and d["ecosystem"] == "npm" and d["spec"] in ("*", "latest", ""):
            issues.append({"type": "unpinned_dependency", "severity": "medium", "file": d["manifest"], "line": 1,
                           "category": "dependency", "details": f"{d['name']} is unpinned ({d['spec'] or 'no version'})."})
    for v in osv["vulnerable"]:
        issues.append({"type": "vulnerable_dependency", "severity": v["severity"], "file": v["manifest"], "line": 1,
                       "category": "dependency", "url": v["url"],
                       "details": f"{v['name']} {v['version']} has known advisories: {', '.join(v['advisories'][:4])}. Upgrade it."})
    code_files = [f for f in files if not f["test"]]
    if code_files and cov["test_files"] == 0:
        issues.append({"type": "no_tests", "severity": "high", "file": ".", "line": 1, "category": "testing",
                       "details": "No test files found. Add tests for the core flow before the demo."})
    elif cov["measured"] is not None and cov["measured"] < 40:
        issues.append({"type": "low_coverage", "severity": "medium", "file": cov["source"], "line": 1, "category": "testing",
                       "details": f"Measured line coverage is {cov['measured']}%."})
    # hotspots: complexity × churn, both normalised
    max_ch = max([ch.get(f["file"], 0) for f in code_files] or [0]) or 1
    hot = {}
    for f in code_files:
        c = ch.get(f["file"], 0)
        hot[f["file"]] = round((f["complexity_score"] / 100) * (c / max_ch), 3) if c else 0.0
    hotspots = sorted(({"file": k, "hotspot": v, "commits": ch.get(k, 0),
                        "complexity": next(f["complexity_score"] for f in code_files if f["file"] == k)}
                       for k, v in hot.items() if v > 0), key=lambda x: -x["hotspot"])[:10]
    for i in issues:
        i["hotspot"] = hot.get(i["file"], 0.0)
        i["priority_score"] = round(priority_score(i, i["hotspot"]), 1)
        i["effort_hours"] = EFFORT.get(i["severity"], 2) if i["type"] not in ("todo_marker", "insecure_http") else 0.5
        i["category"] = CATEGORY_OF.get(i["category"], "code_quality")
    issues.sort(key=lambda i: -i["priority_score"])
    for n, i in enumerate(issues, 1):
        i["id"] = f"D{n}"
        i["priority"] = "high" if i["severity"] == "high" else "medium" if i["severity"] == "medium" else "low"
    loc_total = sum(f["loc"] for f in code_files) or 1
    complexity = round(sum(f["complexity_score"] * f["loc"] for f in code_files) / loc_total) if code_files else 0
    sec = security_score(issues, osv["vulnerable"])
    test_pen = 100 if cov["test_files"] == 0 else (100 - cov["measured"]) if cov["measured"] is not None else \
        max(0, 100 - cov["test_ratio"] * 150)
    debt = round(0.40 * complexity + 0.20 * min(100, dup["percentage"] * 3) + 0.25 * (100 - sec) + 0.15 * test_pen)
    effort = round(sum(i["effort_hours"] for i in issues), 1)
    by_cat = Counter(i["category"] for i in issues)
    by_sev = Counter(i["severity"] for i in issues)
    report = {
        "tool": "DebtSight (Wren)", "root": str(root), "scanned_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "seconds": round(time.time() - t0, 2),
        "summary": {"debt_score": debt, "grade": grade(debt), "complexity_score": complexity,
                    "duplication_percentage": dup["percentage"], "security_score": sec,
                    "risk_level": "HIGH" if sec < 50 else "MEDIUM" if sec <= 80 else "LOW",
                    "files": len(files), "code_files": len(code_files), "loc": sum(f["loc"] for f in files),
                    "issues": len(issues), "by_severity": dict(by_sev), "by_category": dict(by_cat),
                    "effort_hours": effort, "estimated_cost": round(effort * hourly_rate), "currency": currency,
                    "hourly_rate": hourly_rate},
        "tests": cov, "duplication": dup, "dependencies": {"count": len(deps), "osv": osv,
                                                           "unpinned": sum(1 for d in deps if not d["pinned"])},
        "hotspots": hotspots, "issues": issues,
        "worst_files": sorted(({k: f[k] for k in ("file", "loc", "complexity_score", "cyclomatic", "nesting", "functions")}
                               for f in code_files), key=lambda f: -f["complexity_score"])[:10],
    }
    if history:
        report["trend"] = record(root, report)
    return report


def record(root: Path, report: dict) -> dict | None:
    p = root / ".wren" / "debt" / "history.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        hist = json.loads(p.read_text()) if p.exists() else []
    except json.JSONDecodeError:
        hist = []
    s = report["summary"]
    prev = hist[-1] if hist else None
    hist.append({"at": report["scanned_at"], "debt_score": s["debt_score"], "issues": s["issues"],
                 "security_score": s["security_score"], "duplication": s["duplication_percentage"]})
    p.write_text(json.dumps(hist[-60:], indent=1))
    if not prev:
        return None
    return {"since": prev["at"], "debt_score": s["debt_score"] - prev["debt_score"], "issues": s["issues"] - prev["issues"],
            "security_score": s["security_score"] - prev["security_score"]}


# ---------------------------------------------------------------- outputs
SEV_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡"}


def markdown(r: dict, top: int = 25) -> str:
    s = r["summary"]
    cur = "₹" if s["currency"] == "INR" else "$" if s["currency"] == "USD" else s["currency"] + " "
    t = r.get("trend")
    trend = (f" · {'▲' if t['debt_score'] > 0 else '▼' if t['debt_score'] < 0 else '='} {abs(t['debt_score'])} since last scan"
             if t else "")
    o = r["dependencies"]["osv"]
    cov = r["tests"]
    cov_txt = (f"{cov['measured']}% measured ({cov['source']})" if cov["measured"] is not None
               else f"no coverage report · {cov['test_files']} test files for {cov['code_files']} code files")
    lines = [f"# DebtSight — grade {s['grade']} · debt {s['debt_score']}/100{trend}", "",
             f"{s['code_files']} code files · {s['loc']:,} lines · scanned in {s['seconds'] if 'seconds' in s else r['seconds']}s", "",
             "| | |", "|---|---|",
             f"| Complexity | {s['complexity_score']}/100 |",
             f"| Duplication | {s['duplication_percentage']}% of lines in repeated blocks |",
             f"| Security | {s['security_score']}/100 ({s['risk_level']} risk) |",
             f"| Tests | {cov_txt} |",
             f"| Dependencies | {r['dependencies']['count']} · " + (f"{len(o['vulnerable'])} with known advisories (OSV.dev)"
                                                                    if o["checked"] else f"advisories not checked ({o['error']})") + " |",
             f"| Fix effort | ~{s['effort_hours']} h ≈ {cur}{s['estimated_cost']:,} at {cur}{s['hourly_rate']:g}/h |", ""]
    if r["hotspots"]:
        lines += ["## Hotspots (complex AND changing often — fix these first)"]
        lines += [f"- `{h['file']}` — complexity {h['complexity']}, {h['commits']} commits in 6 months" for h in r["hotspots"][:6]]
        lines.append("")
    lines += [f"## Top {min(top, len(r['issues']))} items (prioritised)"]
    for i in r["issues"][:top]:
        lines.append(f"- {SEV_ICON[i['severity']]} **{i['id']}** `{i['file']}:{i['line']}` — {i['details']}"
                     + (f" ({i['url']})" if i.get("url") else ""))
    if r["duplication"]["blocks"]:
        lines += ["", "## Duplicate blocks"] + [f"- `{b['a'][0]}:{b['a'][1]}` ≈ `{b['b'][0]}:{b['b'][1]}`"
                                               for b in r["duplication"]["blocks"][:6]]
    lines += ["", "_DebtSight in Wren — ported from Co-DNA's DebtSight. Advisories: OSV.dev. Scores are heuristics; "
              "file:line evidence is exact._"]
    return "\n".join(lines)


def sarif(r: dict) -> dict:
    lvl = {"high": "error", "medium": "warning", "low": "note"}
    return {"version": "2.1.0", "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "runs": [{"tool": {"driver": {"name": "DebtSight (Wren)", "informationUri": "https://github.com/Nikhil-r-projects/wren",
                                          "rules": [{"id": t} for t in sorted({i["type"] for i in r["issues"]})]}},
                      "results": [{"ruleId": i["type"], "level": lvl[i["severity"]], "message": {"text": i["details"]},
                                   "locations": [{"physicalLocation": {"artifactLocation": {"uri": i["file"]},
                                                                        "region": {"startLine": max(1, int(i["line"] or 1))}}}]}
                                  for i in r["issues"] if i["file"] not in (".", None)]}]}


def html_report(r: dict) -> str:
    s = r["summary"]
    e = html.escape
    color = {"A": "#2fbf71", "B": "#8bc34a", "C": "#f2a541", "D": "#ef6c35", "F": "#e5484d"}[s["grade"]]
    rows = "".join(f"<tr class='{i['severity']}'><td>{e(i['id'])}</td><td>{e(i['severity'])}</td><td>{e(i['category'])}</td>"
                   f"<td><code>{e(i['file'])}:{i['line']}</code></td><td>{e(i['details'])}</td></tr>" for i in r["issues"][:300])
    hs = "".join(f"<li><code>{e(h['file'])}</code> — complexity {h['complexity']}, {h['commits']} commits</li>" for h in r["hotspots"][:8])
    cats = "".join(f"<div class='bar'><span>{e(k.replace('_', ' '))}</span><i style='width:{min(100, v * 4)}%'></i><b>{v}</b></div>"
                   for k, v in sorted(s["by_category"].items(), key=lambda x: -x[1]))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DebtSight — grade {s['grade']}</title><style>
:root{{color-scheme:dark;--bg:#0f1115;--card:#171a21;--line:#262b36;--mute:#9aa3b2;--acc:#f2a541}}
body{{margin:0;font:15px/1.5 system-ui,Segoe UI,sans-serif;background:var(--bg);color:#e8eaf0}}main{{max-width:1100px;margin:auto;padding:28px 18px}}
h1{{margin:0 0 4px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:18px 0}}
.k{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}}.k b{{font-size:28px;display:block}}.k span{{color:var(--mute);font-size:13px}}
.grade{{width:84px;height:84px;border-radius:22px;display:grid;place-items:center;font:800 46px system-ui;background:{color};color:#111;float:right}}
table{{width:100%;border-collapse:collapse;font-size:13.5px}}td{{padding:7px 8px;border-top:1px solid var(--line);vertical-align:top}}
tr.high td:nth-child(2){{color:#ff6b6b}}tr.medium td:nth-child(2){{color:var(--acc)}}tr.low td:nth-child(2){{color:#c7c96b}}
code{{color:#9fd3ff}}.bar{{display:grid;grid-template-columns:140px 1fr 40px;gap:8px;align-items:center;margin:6px 0}}
.bar i{{display:block;height:10px;border-radius:6px;background:var(--acc)}}.mute{{color:var(--mute)}}input{{width:100%;padding:9px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:inherit;margin:10px 0}}
</style><main><div class="grade" aria-label="grade {s['grade']}">{s['grade']}</div>
<h1>DebtSight report</h1><p class="mute">{e(r['root'])} · {e(r['scanned_at'])} · {s['code_files']} code files · {s['loc']:,} lines</p>
<div class="grid"><div class="k"><b>{s['debt_score']}</b><span>debt score /100</span></div><div class="k"><b>{s['complexity_score']}</b><span>complexity</span></div>
<div class="k"><b>{s['duplication_percentage']}%</b><span>duplication</span></div><div class="k"><b>{s['security_score']}</b><span>security /100</span></div>
<div class="k"><b>{s['effort_hours']}h</b><span>≈ {s['currency']} {s['estimated_cost']:,}</span></div><div class="k"><b>{s['issues']}</b><span>items</span></div></div>
<h2>By category</h2>{cats}<h2>Hotspots</h2><ul>{hs or '<li class=mute>No git history yet.</li>'}</ul>
<h2>Prioritised items</h2><input id="q" placeholder="Filter by file, type or text…" aria-label="Filter items">
<table><tbody id="t">{rows}</tbody></table><p class="mute">DebtSight in Wren — ported from Co-DNA's DebtSight. Advisories from OSV.dev.</p></main>
<script>q.oninput=()=>{{const v=q.value.toLowerCase();for(const tr of t.rows)tr.style.display=tr.textContent.toLowerCase().includes(v)?'':'none'}}</script></html>"""


def write_outputs(root, r: dict) -> dict:
    d = Path(root) / ".wren" / "debt"
    d.mkdir(parents=True, exist_ok=True)
    paths = {"markdown": d / "report.md", "json": d / "report.json", "html": d / "report.html", "sarif": d / "debtsight.sarif"}
    paths["markdown"].write_text(markdown(r), encoding="utf-8")
    paths["json"].write_text(json.dumps(r, indent=1), encoding="utf-8")
    paths["html"].write_text(html_report(r), encoding="utf-8")
    paths["sarif"].write_text(json.dumps(sarif(r), indent=1), encoding="utf-8")
    return {k: str(v) for k, v in paths.items()}


def gate(r: dict, fail_on: str | None) -> bool:
    """True = pass. fail_on: 'high' fails on any high item, 'medium' on medium or high."""
    if not fail_on:
        return True
    bad = {"high": ("high",), "medium": ("high", "medium")}.get(fail_on, ())
    return not any(i["severity"] in bad for i in r["issues"])
