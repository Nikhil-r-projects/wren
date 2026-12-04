"""The 8 agents. Each has an AI path (any provider) and an offline path, so a research run
always produces something useful even with no model and no internet."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from wren import library
from wren.credibility import rank
from wren.llm import Provider, safe_complete
from wren import sources as src_mod

STOP = set("""a an the and or of for to in on with by from at as is are be this that these those it its
into using use build make create app application system platform solution problem statement based
smart ai ml tool help people users user we our your their can will should would could about how
what why which who track domain theme reduce improve increase enhance detect prevent
manage management better solve solving way ways need needs new get gets give help helps fair easy easier safer faster getting quick quickly smarter""".split())

SYSTEM = (
    "You are Wren, a blunt but kind hackathon co-pilot. You think like a senior engineer, a "
    "field researcher and a hackathon judge at once. You never assume people behave ideally: "
    "assume partial adoption, rule-breaking, bad actors, poor connectivity, no budget. "
    "Be concrete, cite sources by their [n] number, and keep it tight."
)


@dataclass
class Ctx:
    provider: Provider
    cfg: dict
    fetch: object = None
    progress: object = None
    errors: list = field(default_factory=list)

    def say(self, stage: str, msg: str = ""):
        if callable(self.progress):
            self.progress(stage, msg)

    def ask(self, prompt: str) -> str:
        text, err = safe_complete(self.provider, prompt, SYSTEM)
        if err:
            # Circuit breaker: one failure means the brain is down (logged out, offline, rate-limited).
            # Finish the run in offline mode instead of failing every step and looping on fake scores.
            self.errors.append(err)
            from wren.llm import Offline
            self.say("brain", f"{self.provider.name} failed — continuing offline ({err[:80]})")
            self.provider = Offline()
        return text


def keywords(text: str, n: int = 6) -> list[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9\-]{2,}", text.lower())
    seen, out = set(), []
    for w in words:
        if w not in STOP and w not in seen:
            seen.add(w)
            out.append(w)
    return out[:n]


def _sources_block(ranked: list[dict], n: int = 12) -> str:
    if ranked and ranked[0].get("id", "").startswith("S"):  # deep run: cite stable ledger ids
        return "\n".join(f"[{s['id']}] ({s['origin']}, {s.get('year') or 'n.d.'}, credibility {s['credibility']}/100) "
                         f"{s['title']} — {s.get('summary', '')[:220]}" for s in ranked[:n * 2])
    lines = []
    for i, s in enumerate(ranked[:n], 1):
        lines.append(f"[{i}] ({s['origin']}, {s.get('year') or 'n.d.'}, credibility {s['credibility']}/100) "
                     f"{s['title']} — {s.get('summary', '')[:220]}")
    return "\n".join(lines) or "(no sources found)"


# ---------------- 1. Understand ----------------
def understand(st: dict, ctx: Ctx) -> dict:
    ctx.say("understand", "reading the problem statement")
    topic = st["topic"]
    kws = keywords(topic)
    queries = [topic[:120]]
    if len(kws) >= 2:
        queries.append(" ".join(kws[:4]))
    out = ""
    if not ctx.provider.offline:
        out = ctx.ask(
            f"Problem statement / track:\n{topic}\n\nHackathon length: {st['hours']}h, team of {st['team']}.\n"
            "In under 150 words: (1) who exactly suffers, (2) the core job to be done, (3) what is in and out of scope.\n"
            "Then one final line exactly like: SEARCH: query one; query two; query three  (academic + product search terms)."
        )
        m = re.search(r"SEARCH:\s*(.+)", out)
        if m:
            queries = [q.strip() for q in m.group(1).split(";") if q.strip()][:3] or queries
            out = out[: m.start()].strip()
    if not out:
        out = (f"**Keywords:** {', '.join(kws)}\n\n"
               "Fill in before building: who suffers (one real person), how often, how badly, "
               "and what they do today instead.")
    return {"understanding": out, "queries": queries, "keywords": kws}


# ---------------- 2. Scout ----------------
def scout(st: dict, ctx: Ctx) -> dict:
    if not ctx.cfg.get("permissions", {}).get("web_research"):
        ctx.say("scout", "web research is off (wren permissions grant web_research)")
        return {"sources": [], "source_errors": ["web_research permission is off"]}
    rcfg = ctx.cfg.get("research", {})
    if rcfg.get("depth", "deep") == "deep":
        from wren import deep
        deep.OPENALEX_KEY = rcfg.get("openalex_key", "")
        g = deep.gather(st["topic"], fetch=ctx.fetch, queries=deep.expand(st["topic"], extra=st.get("queries")),
                        paper_target=int(rcfg.get("paper_target", 100)), other_target=int(rcfg.get("other_target", 50)),
                        say=lambda m: ctx.say("scout", m))
        return {"sources": g["sources"], "source_errors": g["errors"], "deep": g}
    found, errs = [], []
    for q in st["queries"]:
        ctx.say("scout", f"searching: {q}")
        r, e = src_mod.search_all(q, fetch=ctx.fetch)
        found.extend(r)
        errs.extend(e)
    kws = st.get("keywords") or keywords(st["topic"])
    for extra in ([" ".join(kws[:2])] if len(kws) >= 2 else []) + kws[:1]:
        if len(found) >= 6:
            break
        ctx.say("scout", f"broadening: {extra}")
        r, e = src_mod.search_all(extra, which=["github", "arxiv", "openalex", "hackernews"], fetch=ctx.fetch)
        found.extend(r)
        errs.extend(e)
    seen, uniq = set(), []
    for s in found:
        k = (s.get("title") or "").lower()[:80]
        if k not in seen:
            seen.add(k)
            uniq.append(s)
    ranked = rank(uniq)
    ctx.say("scout", f"{len(ranked)} sources, {sum(s['tier'] == 'strong' for s in ranked)} strong")
    return {"sources": ranked, "source_errors": sorted(set(errs))}


# ---------------- 3. Skeptic (the "backstab" check) ----------------
def skeptic(st: dict, ctx: Ctx) -> dict:
    ctx.say("skeptic", "attacking the idea like the real world will")
    text = st["topic"] + " " + st.get("understanding", "")
    reals = library.relevant_realities(text)
    incumbents = [s for s in st.get("sources", []) if s["kind"] in ("repo", "hackathon-project")][:6]
    out = ""
    if not ctx.provider.offline:
        out = ctx.ask(
            f"Idea space: {st['topic']}\n\nUnderstanding:\n{st.get('understanding', '')}\n\n"
            f"Real-world constraints to apply:\n{library.render_realities(reals)}\n\n"
            f"Sources:\n{_sources_block(st.get('sources', []))}\n\n"
            "Act as the harshest realistic critic. List the 6-8 ways a typical hackathon solution here FAILS in real life "
            "(people, incentives, money, data, law, infrastructure, bad actors, incumbents). For each: why it fails → what to design instead. "
            "Then 'Already exists:' naming incumbents from the sources and their gap."
        )
    if not out:
        lines = ["**How a typical solution breaks in real life**"]
        lines += [f"- **{r['id']}** — {r['reality']}\n  → *Design for it:* {r['design']}" for r in reals]
        if incumbents:
            lines.append("\n**Already exists (name these before judges do):**")
            lines += [f"- [{s['title']}]({s['url']}) — {s.get('summary', '')[:120]} ({', '.join(s['why_trust'][:2])})"
                      for s in incumbents]
        out = "\n".join(lines)
    return {"skeptic": out, "realities": [r["id"] for r in reals]}


# ---------------- 4. Novelty ----------------
def novelty(st: dict, ctx: Ctx) -> dict:
    ctx.say("novelty", "finding an angle competitors miss")
    text = st["topic"] + " " + st.get("understanding", "")
    domain = library.route(text, k=3, categories=("domain", "track", "research"),
                           pinned=ctx.cfg.get("pinned_specialists"))
    twists = library.route(text, k=3, categories=("idea",))
    for pref in ("idea-twist-authority", "idea-twist-passive", "idea-twist-loop", "idea-twist-voice"):
        if len(twists) >= 3:
            break
        t = next(p for p in library.playbooks() if p["id"] == pref)
        if t not in twists:
            twists.append(t)
    feedback = st.get("judge_feedback", "")
    out = ""
    if not ctx.provider.offline:
        out = ctx.ask(
            f"Topic: {st['topic']}\nCritique of typical solutions:\n{st.get('skeptic', '')[:3000]}\n\n"
            f"Specialist knowledge:\n{library.render_playbooks(domain + twists)}\n\n"
            f"Sources:\n{_sources_block(st.get('sources', []), 8)}\n\n"
            + (f"Judge feedback on the previous attempt (fix this):\n{feedback}\n\n" if feedback else "")
            + f"Propose 3 distinct angles buildable in {st['hours']}h by {st['team']} people that SURVIVE the critique. "
            "For each: name, one-line pitch, the user, why it still works with low adoption or bad actors, the novelty "
            "(what nobody in the sources did), and which sources [n] make it credible. Then pick ONE and say why."
        )
    if not out:
        kw = " ".join(st.get("keywords", [])[:3]) or st["topic"][:40]
        lines = ["**Three angles that survive the critique** (offline mode — sharpen with an AI brain)"]
        for i, t in enumerate(twists[:3], 1):
            lines.append(f"{i}. **{kw} × {t['id'].replace('idea-twist-', '')}** — {t['lines'][0].lstrip('- ')}")
        lines.append("\n**Domain expert notes**")
        for d in domain:
            lines += [f"- ({d['id']}) {l.lstrip('- ')}" for l in d["lines"]]
        lines.append("\n**Pick:** the angle whose user you can actually talk to before the demo.")
        out = "\n".join(lines)
    return {"novelty": out, "specialists": [p["id"] for p in domain + twists]}


# ---------------- 4b. Decide (winning idea under uncertainty) ----------------
def candidate_ideas(novelty_text: str, topic: str) -> list[str]:
    ideas = []
    for line in novelty_text.splitlines():
        m = re.match(r"\s*(?:\d+[.)]|[-*])\s+\**([^*\n]{6,140}?)\**\s*(?:[—:-]\s*(.{0,160}))?$", line)
        if m and not line.strip().startswith(("- (", "**Pick")):
            ideas.append((m.group(1) + (" — " + m.group(2) if m.group(2) else "")).strip())
    return ideas[:4] or [topic]


def decide(st: dict, ctx: Ctx) -> dict:
    g = st.get("deep")
    if not g:
        return {}
    from wren import decide as dec
    ctx.say("decide", "scoring the angles against judging rubrics, certainties and uncertainties")
    b = dec.brief(st["topic"], candidate_ideas(st.get("novelty", ""), st["topic"]), g=g, hours=st["hours"],
                  team=st["team"], mode=ctx.cfg.get("research", {}).get("rubric", "hackathon"),
                  provider=None if ctx.provider.offline else ctx.provider)
    md = b["markdown"].split("\n", 2)[2] if b["markdown"].startswith("# ") else b["markdown"]
    md = re.sub(r"## Coverage\n.*?\n\n", "", md, count=1, flags=re.S)  # coverage is already section 7
    return {"decision": "## Decision brief — which angle to build\n" + md, "decision_pick": b["ranked"][0]["idea"],
            "decision_confidence": b["confidence"]}


# ---------------- 5. Architect ----------------
def _hour_plan(hours: int) -> list[tuple[str, str]]:
    marks = [(0.08, "Scope locked, repo + deploy skeleton live, roles split, API contract written"),
             (0.40, "Core demo path works end to end with seeded data"),
             (0.65, "Integrations, the 'magic moment', error states; FEATURE FREEZE"),
             (0.80, "Polish UI, deploy, run `wren review`, record backup demo video"),
             (0.92, "Slides, README, Devpost write-up, rehearse pitch 3×"),
             (1.00, "Submit early; rest; final rehearsal")]
    out, prev = [], 0
    for frac, task in marks:
        h = max(prev + 1, round(hours * frac)) if hours >= 6 else round(hours * frac, 1)
        out.append((f"{prev}–{h}h", task))
        prev = h
    return out


def architect(st: dict, ctx: Ctx) -> dict:
    ctx.say("architect", "turning the angle into a timed build plan")
    text = st["topic"] + " " + st.get("novelty", "")
    build = library.route(text, k=5, categories=("build",))
    team = library.route("plan schedule team split scope", k=2, categories=("team",))
    out = ""
    if not ctx.provider.offline:
        out = ctx.ask(
            f"Chosen direction:\n{st.get('novelty', '')[:3000]}\n\nBuild recipes:\n{library.render_playbooks(build + team)}\n\n"
            f"Write the plan for a {st['hours']}h hackathon, team of {st['team']}:\n"
            "1. Must / Should / Could features (demo path = Musts only)\n2. Stack (free tiers only) and why\n"
            "3. Architecture in 5 boxes with arrows\n4. Hour-by-hour timeline with owner per block\n"
            "5. Data: where it comes from, license, fallback\n6. Top 5 risks with plan B\n7. What to fake honestly for the demo."
        )
    if not out:
        lines = ["**Timeline**"] + [f"- {w}: {t}" for w, t in _hour_plan(st["hours"])]
        lines.append("\n**Build recipes picked for this idea**")
        for b in build:
            lines += [f"- ({b['id']}) {l.lstrip('- ')}" for l in b["lines"]]
        lines.append("\n**Must / Should / Could** — write 3 / 3 / 3 before writing code. Demo path = Musts only.")
        out = "\n".join(lines)
    return {"plan": out, "build_recipes": [b["id"] for b in build]}


# ---------------- 6. Pitch ----------------
def pitch(st: dict, ctx: Ctx) -> dict:
    ctx.say("pitch", "writing the story judges will remember")
    pbs = library.route("pitch story emotion demo qna judges", k=4, categories=("pitch",))
    out = ""
    if not ctx.provider.offline:
        out = ctx.ask(
            f"Project direction:\n{st.get('novelty', '')[:2000]}\nPlan summary:\n{st.get('plan', '')[:1500]}\n"
            f"Critique it must answer:\n{st.get('skeptic', '')[:1500]}\n\nPitch craft:\n{library.render_playbooks(pbs)}\n\n"
            "Write: (1) a 3-minute pitch script opening with ONE real person and moment, (2) the 60-second magic moment of the demo, "
            "(3) a 6-word tagline, (4) the 6 hardest judge questions with honest, strong answers, (5) why this matters beyond the hackathon."
        )
    if not out:
        out = (
            "**3-minute script skeleton**\n"
            "1. (0:00) *Meet [name], [place]. Last [day], [the painful moment].* — one real person, one moment.\n"
            "2. (0:30) Today they [current workaround]. It costs [time/money/risk] — cite your strongest source.\n"
            "3. (0:50) **Demo — the magic moment** in the first 60 seconds of the demo.\n"
            "4. (2:00) Why it survives real life: name 2 constraints from the critique and your design answer.\n"
            "5. (2:30) Impact metric + who pays + next step (pilot partner).\n"
            "6. (2:50) Close on [name]'s 'after' moment.\n\n"
            "**Judge questions to rehearse**\n"
            "- How is this different from the incumbents you listed?\n- What if only 5% of people use it?\n"
            "- What happens when it's wrong? - Who pays? - What data do you keep and why? - What's next after today?"
        )
    return {"pitch": out}


# ---------------- 7. Judge ----------------
RUBRIC = ["innovation", "impact", "feasibility", "technical", "real_world_survival", "story"]


def judge(st: dict, ctx: Ctx) -> dict:
    ctx.say("judge", "scoring like a panel")
    scores, notes = {}, ""
    if not ctx.provider.offline:
        notes = ctx.ask(
            f"Judge this hackathon plan strictly.\nDirection:\n{st.get('novelty', '')[:2000]}\nPlan:\n{st.get('plan', '')[:2000]}\n"
            f"Pitch:\n{st.get('pitch', '')[:1500]}\n\nScore 1-10 each on: {', '.join(RUBRIC)}. "
            "Output each as 'name: N' on its own line, then 'WEAKEST:' with the single most important fix."
        )
        for k in RUBRIC:
            m = re.search(rf"{k}\s*[:=]\s*(\d+(?:\.\d+)?)", notes, re.I)
            if m:
                scores[k] = min(10.0, float(m.group(1)))
    if not scores:  # offline heuristic: reward evidence of rigour, never pretend it's a real judge
        n_strong = sum(1 for s in st.get("sources", []) if s.get("tier") == "strong")
        scores = {"innovation": 6, "impact": 6, "feasibility": 7, "technical": 6,
                  "real_world_survival": 5 + min(3, len(st.get("realities", [])) // 3),
                  "story": 5}
        if n_strong >= 3:
            scores["impact"] += 1
        notes = ("Offline estimate (no AI judge). WEAKEST: story — find one real user and quote them; "
                 "it is the cheapest point you can win.")
    avg = round(sum(scores.values()) / len(scores), 2)
    m = re.search(r"WEAKEST:\s*(.+)", notes)
    return {"scores": scores, "score_avg": avg, "judge_notes": notes,
            "judge_feedback": m.group(1).strip() if m else notes[-400:]}


# ---------------- 8. Coach (chat while building) ----------------
def coach(question: str, context: str, project: dict, hack: dict | None, ctx: Ctx) -> str:
    pbs = library.route(question, k=3, pinned=ctx.cfg.get("pinned_specialists"))
    if ctx.provider.offline:
        if not context:
            return "I couldn't find anything in the project about that. Try `wren index` or name a file/function."
        tips = "\n".join(f"- ({p['id']}) {p['lines'][0].lstrip('- ')}" for p in pbs)
        return ("Offline mode — here's where to look:\n\n" + context[:1800] +
                (f"\n\nSpecialist tips:\n{tips}" if tips else ""))
    clock = ""
    if hack:
        clock = f"Hackathon: {hack.get('left', '?')} left, current milestone: {hack.get('milestone', '?')}.\n"
    return ctx.ask(
        f"{clock}Project: {project.get('name')} ({', '.join(project.get('languages', []))}).\n"
        f"Relevant project context (chunks):\n{context}\n\nSpecialist notes:\n{library.render_playbooks(pbs)}\n\n"
        f"Question: {question}\n\nAnswer directly. When you point at code, write it as path/to/file.ext:LINE so the user "
        "gets a 'Show me' button. If a change is needed, give a minimal diff. Say what to do next to move forward."
    ) or "The AI brain didn't answer — check `wren doctor`."
