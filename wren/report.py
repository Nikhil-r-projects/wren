"""Render a research run into one Markdown file that also feeds the second brain."""
from __future__ import annotations

import time
from pathlib import Path

from wren.config import project_state
from wren.orchestrator import slug


def render(st: dict) -> str:
    srcs = st.get("sources", [])
    out = [f"# Wren research: {st['topic']}",
           f"_{time.strftime('%Y-%m-%d %H:%M')} · {st.get('hours')}h · team {st.get('team')} · brain: "
           f"{st.get('provider')} · engine: {st.get('engine')} · {st.get('seconds')}s_\n"]
    if st.get("scores"):
        s = st["scores"]
        out.append("## Judge scorecard\n| " + " | ".join(s) + " | avg |\n|" + "---|" * (len(s) + 1) + "\n| "
                   + " | ".join(f"{v:g}" for v in s.values()) + f" | **{st.get('score_avg')}** |")
        if st.get("loops"):
            out.append(f"_Sent back for another round {st['loops']}× before this version._\n")
    out += ["## 1. The problem, understood", st.get("understanding", ""),
            "## 2. How it breaks in the real world", st.get("skeptic", ""),
            "## 3. The angle (novelty)", st.get("novelty", ""),
            "## 4. Build plan", st.get("plan", ""),
            "## 5. Pitch", st.get("pitch", ""),
            "## 6. Judge notes", st.get("judge_notes", "")]
    g = st.get("deep")
    if g:
        from wren import deep as _deep
        out += ["## 7. Research coverage", _deep.coverage_md(g["coverage"]),
                "## 8. Evidence ledger (every claim traceable to a source)", _deep.ledger_md(g["ledger"], 30)]
        if st.get("decision"):
            out += [st["decision"]]
        out += ["## 9. Sources and why they hold up (ranked by relevance × credibility)", _deep.bibliography_md(g["sources"], 200)]
        srcs = []
    out.append("## 7. Sources and why they hold up" if not g else "")
    if srcs:
        out.append("| # | Source | Type | Credibility | Why trust it | Caveats |\n|---|---|---|---|---|---|")
        for i, s in enumerate(srcs[:25], 1):
            title = (s.get("title") or "").replace("|", "/")
            out.append(f"| {i} | [{title}]({s.get('url')}) {s.get('year') or ''} | {s['origin']} | "
                       f"{s['credibility']} ({s['tier']}) | {', '.join(s['why_trust']) or '—'} | {', '.join(s['caveats']) or '—'} |")
    elif not g:
        out.append("_No live sources (offline or web research off). Run again with internet + `wren permissions grant web_research`._")
    if st.get("source_errors"):
        out.append("\n<details><summary>Sources that failed</summary>\n\n" +
                   "\n".join(f"- {e}" for e in st["source_errors"]) + "\n</details>")
    if st.get("errors"):
        out.append("\n> ⚠️ AI brain errors: " + "; ".join(st["errors"][:3]))
    specs = st.get("specialists", []) + st.get("build_recipes", [])
    if specs:
        out.append(f"\n_Specialists consulted: {', '.join(specs)}_")
    return "\n\n".join(x for x in out if x is not None)


def save(st: dict, project=None) -> Path:
    d = project_state(project) / "research"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{time.strftime('%Y%m%d-%H%M')}-{slug(st['topic'])}.md"
    p.write_text(render(st), encoding="utf-8")
    return p
