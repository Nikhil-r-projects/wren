"""Pick the winning idea under uncertainty — the way strong teams at top competitions do it.

Grounded in what judges actually score (docs/RESEARCH-WINNING.md):
  * ETHGlobal / Devfolio: technicality, originality, practicality, usability, "wow" — equal weight
  * Microsoft AI Agents Hackathon 2025: innovation, impact, usability, solution quality, category fit — 20% each
  * Smart India Hackathon: novelty, complexity, clarity, feasibility, practicability, sustainability, impact,
    UX, future potential — and the ministry/company that set the problem is the real customer
  * Corporate / impact prizes (MIT Solve, XPRIZE-style): evidence of impact, closeness to users,
    scalability plan, sponsor-tech fit, proof the tech works
  * Judges' write-ups: a demo that *runs* separates teams more than any slide; narrow-and-deep beats a
    36-hour "platform"; naming your weakness raises trust
Decision method: assumption mapping (importance × evidence → test the important-but-unproven ones first),
a premortem (imagine it already failed — Klein, HBR 2007) and a weighted rubric. Every evidence line carries a
ledger id [S#]; an AI-written summary is checked so it can't cite a source that isn't in the ledger.
"""
from __future__ import annotations

import re

from wren import deep, library

RUBRICS = {
    "hackathon": {"Technical depth": 1, "Originality": 1, "Works today (demo)": 1.4, "Usability": 1, "Impact & wow": 1},
    "corporate": {"Evidence of impact": 1.4, "Feasibility & proof it works": 1.2, "Scalability & business plan": 1.1,
                  "Sponsor / tech fit": 1, "Originality": 0.8, "Usability": 0.8},
    "sih": {"Novelty": 1, "Feasibility & practicability": 1.3, "Impact at scale": 1.2, "Problem-owner fit": 1.3,
            "Clarity & UX": 0.9, "Sustainability & future": 0.8},
}

# Assumptions almost every idea quietly makes; each maps to evidence words in the ledger.
ASSUMPTIONS = [
    ("People will actually use it (adoption)", ("adopt", "usage", "uptake", "user", "engag", "retention"), 5),
    ("The data you need exists and you can get it", ("dataset", "data", "corpus", "label", "collected"), 5),
    ("The tech is accurate enough in real conditions", ("accura", "precision", "recall", "error", "f1", "robust"), 4),
    ("Someone owns the problem and would deploy it", ("deploy", "government", "hospital", "municipal", "pilot", "policy"), 4),
    ("It works with poor connectivity / cheap phones", ("offline", "low-resource", "bandwidth", "smartphone", "rural", "low-cost"), 3),
    ("It can be paid for / sustained", ("cost", "price", "afford", "fund", "business", "revenue"), 3),
    ("Bad actors can't game it", ("fraud", "spoof", "fake", "abuse", "adversar", "attack"), 3),
]

HARD = re.compile(r"\b(hardware|drones?|robots?|satellites?|blockchain|train(ing)? (a|our) model|llm from scratch|"
                  r"5g|iot|sensor network|ar\b|vr\b|3d)\b", re.I)
BROAD = re.compile(r"\b(platform|ecosystem|all-in-one|super ?app|end-to-end|one stop|marketplace)\b", re.I)


def split_ideas(text: str) -> list[str]:
    parts = [p.strip(" -•\t") for p in re.split(r"[;\n]+|\s\|\s", text or "") if p.strip(" -•\t")]
    return parts or [text]


def _match(rows: list[dict], words: set[str], n: int = 6) -> list[dict]:
    scored = []
    for r in rows:
        w = set(deep.terms(r["claim"]))
        ov = len(w & words)
        if ov:
            scored.append((ov * r["weight"], r))
    return [r for _, r in sorted(scored, key=lambda x: -x[0])[:n]]


def assumption_map(idea: str, rows: list[dict]) -> list[dict]:
    out = []
    for name, cues, importance in ASSUMPTIONS:
        hits = [r for r in rows if any(c in r["claim"].lower() for c in cues)]
        strong = [r for r in hits if r["credibility"] >= 60]
        against = [r for r in hits if r["stance"] == "against"]
        evidence = "strong" if len(strong) >= 2 else "some" if hits else "none"
        out.append({"assumption": name, "importance": importance, "evidence": evidence,
                    "for": [r for r in hits if r["stance"] == "for"][:2], "against": against[:2],
                    "risk": importance * {"none": 3, "some": 2, "strong": 1}[evidence] + (2 if against else 0)})
    return sorted(out, key=lambda a: -a["risk"])


TESTS = {
    "People will actually use it (adoption)": "Show a clickable mock to 5 real target users in the first 2 hours; count how many would use it tomorrow.",
    "The data you need exists and you can get it": "Download the dataset now and load 100 rows. No data in 1 hour → change the idea.",
    "The tech is accurate enough in real conditions": "Run the model on 20 messy real samples (not the demo set) and write down the hit rate.",
    "Someone owns the problem and would deploy it": "Name the person/office who'd deploy it. Message one (LinkedIn, mail) or find a public statement they want it.",
    "It works with poor connectivity / cheap phones": "Throttle to 3G in DevTools and test on the cheapest phone on the team.",
    "It can be paid for / sustained": "Write who pays and how much in one line; check one comparable product's pricing.",
    "Bad actors can't game it": "Spend 15 minutes trying to cheat your own system; add the one cheapest guard.",
}


def score_idea(idea: str, g: dict, rows: list[dict], hours: int, team: int, mode: str) -> dict:
    words = set(deep.terms(idea)) | set(deep.terms(g.get("topic", "")))
    ev = _match(rows, words)
    rivals = [s for s in g.get("others", []) if s["kind"] in ("repo", "hackathon-project")
              and len(set(deep.terms(s["title"] + " " + (s.get("summary") or ""))) & set(deep.terms(idea))) >= 2][:5]
    for_n = sum(r["stance"] == "for" for r in ev)
    against_n = sum(r["stance"] == "against" for r in ev)
    hard = bool(HARD.search(idea))
    broad = bool(BROAD.search(idea))
    big_rival = any((s.get("signals") or {}).get("stars", 0) > 1000 for s in rivals)
    feas = 8 - (2 if hard else 0) - (2 if broad else 0) - (1 if hours < 30 and team < 4 else 0)
    orig = 8 - min(4, len(rivals)) - (1 if big_rival else 0)
    evid = min(9, 3 + for_n + (1 if any(r["quantitative"] for r in ev) else 0)) - min(2, against_n)
    use = 7 - (1 if broad else 0)
    wow = 6 + (1 if any(k in idea.lower() for k in ("live", "real-time", "voice", "camera", "map", "agent")) else 0)
    sponsor = 6 + (1 if re.search(r"\b(govt|government|ministry|municipal|hospital|bank|farmer|police)\b", idea, re.I) else 0)
    base = {"Technical depth": 7 - (1 if broad else 0) + (1 if hard else 0), "Originality": orig, "Works today (demo)": feas,
            "Usability": use, "Impact & wow": round((wow + evid) / 2), "Evidence of impact": evid,
            "Feasibility & proof it works": feas, "Scalability & business plan": 6 - (1 if hard else 0),
            "Sponsor / tech fit": sponsor, "Novelty": orig, "Feasibility & practicability": feas,
            "Impact at scale": evid, "Problem-owner fit": sponsor, "Clarity & UX": use,
            "Sustainability & future": 6}
    rub = RUBRICS[mode]
    scores = {k: max(1, min(10, base[k])) for k in rub}
    total = round(sum(scores[k] * w for k, w in rub.items()) / sum(rub.values()), 2)
    flags = []
    if broad:
        flags.append("Sounds like a 'platform' — judges reward one narrow flow that works end to end.")
    if hard:
        flags.append("Hardware/model-training risk — have a simulated fallback for the demo.")
    if big_rival:
        flags.append("A popular open-source project already does this — your angle must be what it ignores.")
    return {"idea": idea, "scores": scores, "total": total, "evidence": ev, "rivals": rivals, "flags": flags,
            "assumptions": assumption_map(idea, rows)}


def corroborated(rows: list[dict], min_shared: int = 3) -> list[dict]:
    """Claims that at least one *other* credible source backs up (≥3 shared content words, different source)."""
    cred = [r for r in rows if r["credibility"] >= 55 and r["stance"] == "for"]
    out = []
    for r in cred:
        w = set(deep.terms(r["claim"]))
        backers = {o["source"] for o in cred if o["source"] != r["source"] and len(w & set(deep.terms(o["claim"]))) >= min_shared}
        if backers:
            out.append({**r, "backers": sorted(backers)[:3]})
    return out


def confidence(ranked: list[dict], cov: dict) -> tuple[str, str]:
    if not ranked:
        return "low", "no ideas"
    margin = ranked[0]["total"] - (ranked[1]["total"] if len(ranked) > 1 else 0)
    ev = len(ranked[0]["evidence"])
    met = cov.get("papers_met") and cov.get("other_met")
    if met and ev >= 4 and margin >= 0.6:
        return "high", f"targets met, {ev} supporting claims, clear margin ({margin:.1f})"
    if ev >= 2 and margin >= 0.3:
        return "medium", f"{ev} supporting claims, margin {margin:.1f}" + ("" if met else "; coverage target not met")
    return "low", f"thin evidence ({ev} claims) or ideas too close (margin {margin:.1f}) — run the riskiest-assumption tests"


def verify_citations(text: str, known: set[str]) -> tuple[str, list[str]]:
    """Remove [S#] references that don't exist in the ledger (fabricated-citation guard)."""
    bad = sorted({m for m in re.findall(r"\[(S\d+)\]", text) if m not in known})
    for b in bad:
        text = text.replace(f"[{b}]", "[citation removed: not in ledger]")
    return text, bad


def brief(topic: str, ideas: list[str] | str, g: dict | None = None, hours: int = 24, team: int = 4,
          mode: str = "hackathon", fetch=None, provider=None, say=lambda *_: None) -> dict:
    ideas = split_ideas(ideas) if isinstance(ideas, str) else ideas
    g = g or deep.gather(topic + " " + " ".join(ideas[:3]), fetch=fetch, say=say)
    rows = g["ledger"]
    ranked = sorted((score_idea(i, g, rows, hours, team, mode) for i in ideas), key=lambda r: -r["total"])
    conf, why = confidence(ranked, g["coverage"])
    reals = library.relevant_realities(topic + " " + " ".join(ideas))[:4]
    certain = corroborated(rows)[:6]
    uncertain = [r for r in rows if r["stance"] == "against"][:5]
    md = render(topic, ranked, g, conf, why, certain, uncertain, reals, mode)
    summary, removed = "", []
    if provider is not None and not getattr(provider, "offline", True):
        from wren.llm import safe_complete
        led = "\n".join(f"[{r['source']}] ({r['credibility']}/100) {r['claim']}" for r in rows[:40])
        txt, err = safe_complete(provider, (
            f"Topic: {topic}\nCandidate ideas ranked by rubric: " + "; ".join(f"{r['idea']} ({r['total']})" for r in ranked)
            + f"\n\nEvidence ledger (cite ONLY these ids):\n{led}\n\nIn under 180 words: which idea to build and why, "
            "the single riskiest assumption, and the first 2-hour test. Cite claims as [S#]. Say 'unknown' instead of guessing."),
            "You are a hackathon judge who only states what the evidence supports.")
        if txt and not err:
            summary, removed = verify_citations(txt, {r["source"] for r in rows})
            md = md.replace("<!--AI-->", "## Judge's call (AI, citation-checked)\n" + summary
                            + (f"\n\n_Removed {len(removed)} citation(s) the model invented: {', '.join(removed)}_" if removed else ""))
    return {"ranked": ranked, "confidence": conf, "confidence_why": why, "markdown": md.replace("<!--AI-->", ""),
            "coverage": g["coverage"], "removed_citations": removed}


def _cite(r: dict) -> str:
    return f"[{r['source']}]({r['url']}) _{r['origin']} {r['year'] or ''}, cred {r['credibility']}_"


def render(topic, ranked, g, conf, why, certain, uncertain, reals, mode) -> str:
    rub = list(RUBRICS[mode])
    w = ranked[0] if ranked else None
    out = [f"# Winning-idea brief: {topic}", f"_Rubric: {mode} · confidence **{conf}** ({why})_", "",
           "## Coverage", deep.coverage_md(g["coverage"]), ""]
    if w:
        out += [f"## Recommendation: **{w['idea']}**  (score {w['total']}/10)", ""]
        out += [f"- {f}" for f in w["flags"]] or ["- No red flags from the rubric."]
        out += ["", "<!--AI-->", ""]
    out += ["## Scorecard", "| Idea | " + " | ".join(rub) + " | **Total** |", "|---|" + "---|" * (len(rub) + 1)]
    for r in ranked:
        out.append(f"| {r['idea'][:60]} | " + " | ".join(str(r['scores'][k]) for k in rub) + f" | **{r['total']}** |")
    out += ["", "## What is certain (2+ credible sources agree)"]
    out += [f"- {r['claim']} {_cite(r)} · also backed by {', '.join(r['backers'])}" for r in certain] or ["- Nothing reaches that bar yet — treat everything as a hypothesis."]
    out += ["", "## What is still uncertain or contested"]
    out += [f"- {r['claim']} {_cite(r)}" for r in uncertain] or ["- No contrary evidence found (that can also mean it wasn't searched)."]
    if w:
        out += ["", "## Assumption map — test the risky ones first",
                "| Assumption | Importance | Evidence | Risk | First test (≤2h) |", "|---|---|---|---|---|"]
        for a in w["assumptions"]:
            out.append(f"| {a['assumption']} | {a['importance']}/5 | {a['evidence']} | {a['risk']} | {TESTS[a['assumption']]} |")
        out += ["", "## Premortem — it's demo day and this idea lost. Why?"]
        pm = [f"- {a['assumption']} turned out false" + (f" — sources already warn: {_cite(a['against'][0])}" if a["against"] else "")
              for a in w["assumptions"][:3]]
        pm += [f"- Reality check **{x['id']}**: {x['reality']} → {x['design']}" for x in reals[:3]]
        out += pm
        if w["rivals"]:
            out += ["", "## Who already does this"] + [f"- [{s['title']}]({s['url']}) — {', '.join(s['why_trust'][:2])}" for s in w["rivals"]]
        out += ["", "## Evidence behind the recommendation"] + ([f"- {r['claim']} {_cite(r)}" for r in w["evidence"]]
                                                            or ["- (no direct evidence matched this idea's words)"])
    out += ["", "## How winners present it", "- Open with one sentence of what it is, not market size.",
            "- Make the live demo the centre; have a recorded fallback.", "- Name your biggest weakness and how you'd test it.",
            "- One-line identity judges can repeat in deliberation."]
    return "\n".join(out)
