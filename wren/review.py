"""Vulnerability & code review. Runs the CodeRabbit CLI when installed (free plan: CLI reviews
with hourly limits; free for open-source), and always runs Wren's built-in scanner too."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from wren.brain import iter_files

RULES = [
    ("critical", "secret", "AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),  # wren:ignore
    ("critical", "secret", "Private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),  # wren:ignore
    ("critical", "secret", "GitHub token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),  # wren:ignore
    ("critical", "secret", "OpenAI / Anthropic key", re.compile(r"sk-(?:ant-)?[A-Za-z0-9_\-]{20,}")),  # wren:ignore
    ("critical", "secret", "Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),  # wren:ignore
    ("critical", "secret", "Slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),  # wren:ignore
    ("high", "secret", "Hard-coded password/secret",
     re.compile(r"""(?i)\b(password|passwd|secret|api_?key|token)\b\s*[:=]\s*['"][^'"\s]{6,}['"]""")),
    ("high", "injection", "SQL built with string formatting",
     re.compile(r"""(?i)(execute|query|raw)\s*\(\s*(f['"]|['"][^'"]*['"]\s*[%+]|.*\.format\()""")),
    ("high", "injection", "Shell command with shell=True", re.compile(r"shell\s*=\s*True")),  # wren:ignore
    ("high", "injection", "eval/exec on dynamic input", re.compile(r"(?<![\w.])(eval|exec)\s*\((?!\s*['\"])")),  # wren:ignore
    ("high", "injection", "os.system call", re.compile(r"os\.system\(")),  # wren:ignore
    ("medium", "xss", "innerHTML / dangerouslySetInnerHTML", re.compile(r"\.innerHTML\s*=|dangerouslySetInnerHTML")),  # wren:ignore
    ("medium", "xss", "document.write", re.compile(r"document\.write\(")),  # wren:ignore
    ("high", "crypto", "TLS verification disabled", re.compile(r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED")),  # wren:ignore
    ("medium", "crypto", "Weak hash for passwords (md5/sha1)", re.compile(r"(?i)(md5|sha1)\s*\(.*pass")),  # wren:ignore
    ("medium", "config", "Debug mode on", re.compile(r"(?i)\bdebug\s*=\s*True\b|app\.run\(.*debug\s*=\s*True")),  # wren:ignore
    ("medium", "config", "CORS allows any origin", re.compile(r"""Access-Control-Allow-Origin['"]?\s*[:,]\s*['"]\*|origins?\s*=\s*['"]\*['"]|cors\(\)""")),  # wren:ignore
    ("medium", "deserialization", "Unsafe pickle/yaml load", re.compile(r"pickle\.loads?\(|yaml\.load\((?![^)]*SafeLoader)")),  # wren:ignore
    ("low", "transport", "Plain http:// URL to a non-local host", re.compile(r"http://(?!localhost|www\.w3\.org|127\.0\.0\.1|0\.0\.0\.0|\[::1\])[a-z0-9.-]+\.[a-z]{2,}")),  # wren:ignore
]
SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def builtin_scan(root: Path, max_findings: int = 200) -> list[dict]:
    out = []
    env = root / ".env"
    gi = root / ".gitignore"
    if env.exists() and (not gi.exists() or ".env" not in gi.read_text(errors="ignore")):
        out.append({"severity": "critical", "category": "secret", "title": ".env exists but is not in .gitignore",
                    "file": ".gitignore", "line": 1, "source": "wren"})
    for p in iter_files(root):
        rel = p.relative_to(root).as_posix()
        if rel.startswith(("tests/", "test/")) or "/fixtures/" in rel or rel.endswith(".md"):
            continue
        try:
            lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            if "wren:ignore" in line or len(line) > 2000:
                continue
            for sev, cat, title, rx in RULES:
                if rx.search(line):
                    out.append({"severity": sev, "category": cat, "title": title, "file": rel, "line": i,
                                "snippet": line.strip()[:160], "source": "wren"})
                    break
        if len(out) >= max_findings:
            break
    return sorted(out, key=lambda f: (SEV_ORDER[f["severity"]], f["file"], f["line"]))


_LOC = re.compile(r"([\w./\\-]+\.[A-Za-z0-9]{1,6}):(\d+)")


def coderabbit_available() -> bool:
    return shutil.which("coderabbit") is not None or shutil.which("cr") is not None


def run_coderabbit(root: Path, timeout: int = 900) -> dict:
    exe = shutil.which("coderabbit") or shutil.which("cr")
    if not exe:
        return {"ran": False, "reason": "CodeRabbit CLI not installed. Install (free): "
                "curl -fsSL https://cli.coderabbit.ai/install.sh | sh  (Windows: irm https://cli.coderabbit.ai/install.ps1 | iex), "
                "then `coderabbit auth login`."}
    try:
        r = subprocess.run([exe, "review", "--plain"], cwd=root, capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ran": False, "reason": f"CodeRabbit failed to run: {e}"}
    text = (r.stdout or "") + ("\n" + r.stderr if r.returncode else "")
    findings = []
    for m in _LOC.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        findings.append({"severity": "review", "category": "coderabbit", "file": m.group(1).replace("\\", "/"),
                         "line": int(m.group(2)), "title": text[line_start:line_end if line_end > 0 else None].strip()[:200],
                         "source": "coderabbit"})
    limited = "rate limit" in text.lower()
    return {"ran": r.returncode == 0, "output": text[-20000:], "findings": findings[:200],
            "reason": "CodeRabbit hourly rate limit reached on the free plan — try again later." if limited else ""}


def review(root: Path, use_coderabbit: bool) -> dict:
    res = {"builtin": builtin_scan(root)}
    res["coderabbit"] = run_coderabbit(root) if use_coderabbit else {
        "ran": False, "reason": "run_coderabbit permission is off (wren permissions grant run_coderabbit)"}
    sev = {}
    for f in res["builtin"]:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    res["summary"] = sev
    return res


def render(res: dict) -> str:
    lines = ["# Wren review", ""]
    cr = res["coderabbit"]
    lines.append(f"**CodeRabbit:** {'ran' if cr.get('ran') else 'not run'}" + (f" — {cr.get('reason')}" if cr.get("reason") else ""))
    if cr.get("output"):
        lines += ["", "<details><summary>CodeRabbit output</summary>", "", "```", cr["output"][-6000:], "```", "</details>"]
    lines += ["", f"**Built-in scanner:** {sum(res['summary'].values())} findings {res['summary']}", ""]
    for f in res["builtin"]:
        lines.append(f"- [{f['severity'].upper()}] {f['title']} — {f['file']}:{f['line']}")
    return "\n".join(lines)
