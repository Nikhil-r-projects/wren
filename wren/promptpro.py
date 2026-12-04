"""Prompt Pro: turn a rough human description into a professional prompt for any AI coding
tool, grounded in the project's second brain (exact files and lines, not guesses)."""
from __future__ import annotations

from wren import library
from wren.agents import Ctx, keywords

TEMPLATE = """## Role
You are a senior {stack} engineer working in an existing codebase during a time-boxed hackathon.

## Context
Project: {name} ({langs}). Relevant code (read these first, don't scan the whole repo):
{refs}

## Task
{task}

## Constraints
- Change as little as possible; follow the existing patterns in the files above.
- No new paid services or API keys; keep secrets server-side.
- Explain any assumption in one line instead of asking.
{extra}
## Acceptance criteria
- The demo path still runs end to end.
- {accept}
- Add or update one test (or a manual check step) proving it works.

## Output
1. A 3-line plan. 2. The minimal diff per file. 3. How to verify (commands)."""


def enhance(description: str, brain, ctx: Ctx, budget: int = 1200) -> dict:
    context, refs = brain.context(description, budget)
    summ = brain.summary()
    pbs = library.route(description, k=3)
    seen, uniq = set(), []
    for r in refs:
        if r["file"] not in seen:
            seen.add(r["file"])
            uniq.append(r)
    refs = uniq
    ref_lines = "\n".join(f"- {r['file']}:{r['line']} ({r['label']})" for r in refs[:10]) or "- (no matching files yet — run `wren index`)"
    extra = "".join(f"- {p['lines'][0].lstrip('- ')}\n" for p in pbs)
    kws = keywords(description, 4)
    base = TEMPLATE.format(
        stack="/".join(l.lstrip(".") for l in summ["languages"][:2]) or "full-stack",
        name=summ["name"], langs=", ".join(summ["languages"]) or "unknown stack",
        refs=ref_lines, task=description.strip(), extra=extra,
        accept=f"The behaviour described ({', '.join(kws)}) works for the main case and one edge case.",
    )
    if ctx.provider.offline:
        return {"prompt": base, "refs": refs, "mode": "template"}
    improved = ctx.ask(
        "Rewrite this draft into the best possible prompt for an AI coding agent. Keep the section headings, "
        "make the task specific and testable, keep file:line references, add missing edge cases, remove fluff. "
        f"Return only the prompt.\n\nRelevant code excerpts:\n{context[:4000]}\n\nDraft:\n{base}"
    )
    return {"prompt": improved or base, "refs": refs, "mode": "ai" if improved else "template"}
