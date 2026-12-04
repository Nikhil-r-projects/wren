# How Winning Hackathon / Innovation-Competition Teams Choose and Validate Their Final Idea Under Uncertainty

Research date: 2026-12-04. Every claim has a source URL. Dates are given where the source shows them.

## Q1. Published judging rubrics of flagship events (weightings where available)

### Takeaway
Nearly every flagship rubric is a variant of five dimensions: **technical depth, originality/innovation, practicality/completeness (does it work today), usability/design, and impact or "wow"**. Explicit weights are rare. The most common pattern is **equal weighting** (e.g., Microsoft AI Agents Hackathon 2025: 5 x 20%). Impact-prize competitions (MIT Solve, XPRIZE-style) add evidence-based criteria: **theory of change backed by evidence, feasibility plan, scalability/financial viability, proximity to users, and "convincing evidence the tech has been built and works"**. Smart India Hackathon (SIH) 2025 screens ideas on novelty, complexity, clarity, feasibility, practicability, sustainability, scale of impact, UX and potential for future work. No weights are published.

### Cited Findings
**ETHGlobal (web3; flagship global series)**
- Five criteria: **Technicality** (problem complexity, solution sophistication), **Originality** (a new idea or a creative solution to an existing problem), **Practicality** (how complete and functional it is, and whether the target audience could use it *today*), **Usability (UI/UX/DX)**, and **WOW Factor** (a lasting impression). No numeric weights are published. — [ETHGlobal LFGHO event details](https://ethglobal.com/events/lfgho/info/details)
- Two rounds with the same criteria. An async Round 1 screen, then live judging. "Only the top 20% of projects advance to the live judging session." — [ETHGlobal LFGHO details](https://ethglobal.com/events/lfgho/info/details)
- Finalist slot: **7 minutes = 4-minute demo + 3-minute Q&A**. Common questions: what inspired it, which tools and why, and which challenges were solved and how. — [ETHGlobal LFGHO details](https://ethglobal.com/events/lfgho/info/details)
- Partner (sponsor) prizes are judged asynchronously and separately from the finalist track. Teams must select partner prizes correctly at submission. — [ETHGlobal LFGHO details](https://ethglobal.com/events/lfgho/info/details)

**Devfolio (major Indian hackathon platform; ETHIndia etc.)**
- Five equal criteria: **Technicality** (does it work, and does it justify the hackathon's duration), **Originality**, **Practicality**, **Aesthetics** (UI/UX), and **Wow Factor** ("a unique aspect that makes it stand out, even if it falls short on other criteria"). — [Devfolio guide: Judging](https://guide.devfolio.co/docs/guide/judging)

**Microsoft (public hackathons)**
- AI Agents Hackathon (Apr 8–30, 2025): **Innovation 20%, Impact 20%, Usability 20%, Solution Quality 20%, Category Alignment 20%**. Usability includes Human-in-the-Loop and Responsible AI. Solution Quality covers a complete, documented repo with a detailed architecture diagram. Category Alignment requires AI to be central, "rather than a minor addition". — [Microsoft AI Agents Hackathon rules](https://microsoft.github.io/AI_Agents_Hackathon/rules)
- Microsoft's internal Global Hackathon 2018 had more than 23,500 participants and more than 5,850 projects. The overall winner's prize was a chance to present to CEO Satya Nadella. Garage lead Jeff Ramos said the project fit Microsoft because it "leverages our commitment as a platform and productivity company". The article does not publish the judging criteria. — [Microsoft News, 2018](https://news.microsoft.com/features/microsoft-hackathon-2018-winning-team-think-bigger-and-believe-you-can-change-the-world/)

**Smart India Hackathon (SIH), India, Govt. of India / MoE**
- SIH 2025 idea-evaluation criteria (as relayed by a participating institute): **novelty, complexity, clarity and detail in the prescribed format, feasibility, practicability, sustainability, scale of impact, user experience, and potential for future work progression**. No weights or scale are published. — [VSSUT circular on SIH 2025](https://vssut.ac.in/images/documents/docs_1756739827.pdf)
- SIH 2025 pipeline: idea PDF plus title and description submitted on the SIH portal (deadline 30 Sep 2025), then expert evaluation, then shortlisting. **Typically 4–5 teams per problem statement** reach the Grand Finale, and the problem-statement organisation (ministry or company) makes the final decision. The offline Grand Finale was held at nodal centres in late Nov 2025. — [VSSUT circular](https://vssut.ac.in/images/documents/docs_1756739827.pdf)
- Implication: at SIH, the "client" is the problem-statement owner (a ministry, PSU or company). Teams compete against only about 4–5 others on the same statement at the finale. — [VSSUT circular](https://vssut.ac.in/images/documents/docs_1756739827.pdf)

**XPRIZE-aligned pitch rubric (XPRIZE Connect resources via UNSW)**
- Pitch elements: storytelling, an **impact statement with evidence and examples**, **"What if we don't"** (urgency or cost of inaction), **"Imagine this"** (vision), innovation and technology integration, and presentation and video quality under 5 minutes. The scale runs Inspiring 5 / Promising 4 / Developing 3 / Emerging 2. No weights. — [XPRIZE Pitch Assessment Criteria (UNSW)](https://www.unsw.edu.au/content/dam/pdfs/future-students/xprize-connect-resources/xprize-pitch-assessment-criteria.pdf)
- "Making an Impact": the top score requires that significance be "clearly shown, with clear examples or evidence". The bottom score "needs more solid reasons or proof". — [same](https://www.unsw.edu.au/content/dam/pdfs/future-students/xprize-connect-resources/xprize-pitch-assessment-criteria.pdf)

**Corporate innovation challenge (MIT Solve x Verizon Disaster Resilience Prize 2025)**
- Eight criteria. **Alignment**; **Potential for Impact** (a logical theory of change *backed by evidence*); **Feasibility** (a realistic plan, and the team has the skills); **Innovative Approach** (novel, or a novel context-appropriate use of an existing approach); **Community-Centered Design** (the team is proximate to users and designed with them); **Scalability** (could reach millions, with a viable financial plan); **Partnership Potential** (uses the sponsor's 5G/IoT/AI and fits its strategy); and **Technical Feasibility** (finalists only: "convincing evidence that the technology has been built and works as claimed"). No numeric weights. — [MIT Solve judging criteria](https://solve.mit.edu/verizon-disaster-resilience-prize-2025/judging-criteria)

**Other published weightings (smaller events, for reference)**
- One example: Technical 40%, Idea 30%, Design 20%, Wow factor 10%. — [Global Travel Hackathon evaluation criteria (GitHub)](https://github.com/Global-Travel-Hackathon/Evaluation-Criteria)

### Inferences
- A tool like Wren can safely encode a **default 5-axis rubric** (Technical / Originality / Practicality-Completeness / Usability / Impact-Wow) with equal weights. It can then let users load event-specific rubrics: an SIH 9-criteria preset, a sponsor-alignment preset for corporate events, and an evidence-heavy preset for impact prizes.
- "Practicality = usable *today*" (ETHGlobal) and "Technical Feasibility = convincing evidence it works" (Solve) both reward a **working end-to-end demo over ambition**.
- Sponsor or partner alignment is a scored criterion in corporate challenges (Verizon "Partnership Potential", Microsoft "Category Alignment"). Idea selection should check fit with the sponsor's stack and strategy.

### Gaps
- **MLH**: MLH's organizer judging-plan page (guide.mlh.com) needed a fetch approval that I could not get in this session (user away), so I couldn't verify MLH's recommended criteria. The commonly cited MLH-style set (Technology, Design, Completion, Learning) is **unverified here**. Re-fetch https://guide.mlh.com/general-information/judging-and-submissions/judging-plan to confirm.
- **SIH Grand Finale** jury scoring sheet: I found no official public weighted rubric for the finale itself. Only idea-stage criteria (above) were found. SIH FAQ PDFs on sih.gov.in failed to load.
- **Meta / Google internal hackathons**: I found no published judging rubrics (these are internal).
- **XPRIZE main prizes** (e.g., Carbon Removal) use prize-specific technical scoring in competition guidelines, which I didn't retrieve. The rubric above is an XPRIZE-aligned *pitch* rubric from an education program, not a main-prize rubric.

## Q2. What judges and repeat winners say actually wins

### Takeaway
Rubric scores compress to the middle. Winners separate on **a working end-to-end demo**, **a one-sentence identity stated first**, **narrow scope executed well**, and **honest answers about limits**. Slides, stack choice and extra polish barely move scores. For impact and corporate prizes, the differentiator shifts to **evidence**: a theory of change, user proximity, and proof the tech works.

### Cited Findings
- Judge notes from three July 2026 events (MLH x DigitalOcean "AI for Social Good", Sports World Cup Hackathon SF, Aethera Hacks on Devpost). Author: Magomed Kurbaitaev, writing from firsthand observation rather than aggregate data. — [DEV Community, "What Judges Actually Score" (2026)](https://dev.to/kurbaitaev/what-judges-actually-score-notes-from-a-year-of-hackathon-judging-3p4l)
  - Rubric categories "compress, so most teams land mid-range". The gap comes from things the rubric doesn't name.
  - **Whether the demo ran was the largest differentiator.** A live working demo beats a more ambitious slide-only project.
  - Teams that **opened by stating plainly what the product is** scored better than those opening with context or market size.
  - **A narrow project built well reads as good judgment.** A "platform" built in 36 hours does not.
  - **Naming a known weakness raised scores.** The judge asked: Who is this for, specifically? What did you build during the event? What breaks first at scale?
  - Didn't move scores: polish beyond readability, framework or stack, team size or credentials, slide decks.
  - **Memorability**: projects with a one-line identity survive panel deliberation, even over technically stronger but unfocused projects.
  - Advice: write a one-sentence identity before coding, get one end-to-end path working by the halfway mark, rehearse the first 30 seconds, record a 60-second backup video, and prepare an honest "what breaks first" answer.
- ETHGlobal finalist Q&A focuses on inspiration, tool choices and why, and the challenges solved. — [ETHGlobal LFGHO details](https://ethglobal.com/events/lfgho/info/details)
- Devfolio: "Wow Factor" can make a project stand out "even if it falls short on other criteria". — [Devfolio guide](https://guide.devfolio.co/docs/guide/judging)
- Impact prizes reward evidence. Solve scores higher for "a logical theory of change backed by evidence", for teams "designed with" the communities served, and (finalists) for "evidence of successful building and testing". — [MIT Solve criteria](https://solve.mit.edu/verizon-disaster-resilience-prize-2025/judging-criteria)
- XPRIZE-aligned pitch scoring explicitly rewards urgency ("What if we don't") and a vivid future ("Imagine this") alongside evidence-backed impact. — [XPRIZE Pitch Assessment Criteria (UNSW)](https://www.unsw.edu.au/content/dam/pdfs/future-students/xprize-connect-resources/xprize-pitch-assessment-criteria.pdf)

### Inferences
- Wren should push a **"one-sentence identity" gate** before coding starts and a **"vertical slice working by 50% of time" checkpoint**.
- Wren's pitch generator should **lead with what it is**, not market size. It should include a "known limitation / what breaks first" line and produce a backup screen recording.
- For impact or government challenges (SIH, Solve, XPRIZE), add an **evidence slot**: user quotes, a stakeholder interview, a pilot data point, or a cited stat on problem size.

### Gaps
- I found only one detailed recent judge write-up, and it is a single judge's observations. I found no systematic survey of judges' revealed preferences. Winner post-mortems from top events (e.g., ETHGlobal finalists, SIH winners) were not retrieved in this pass.

## Q3. Frameworks for deciding an idea under uncertainty, and 24–48h application

### Takeaway
Three lightweight, well-sourced tools fit a hackathon. **Assumptions Mapping** (Bland/Strategyzer) finds the riskiest "important + no evidence" assumption to test first. A **premortem** (Klein, HBR 2007) surfaces failure modes fast, since prospective hindsight improves identification of reasons by about 30%. **RICE/ICE-style scoring** compares candidate ideas. I found no sources documenting teams applying these inside 24–48h, so the adaptation below is inference.

### Cited Findings
- **Assumptions Mapping** (David J. Bland, Strategyzer, 4 Aug 2020). Write hypotheses as "We believe that…" across **Desirability** (do they want it?), **Feasibility** (can we deliver?), **Viability** (is it profitable enough?), plus **Adaptability**. Plot them on **Importance** (y: "if proven wrong, would the idea fail?") vs **Evidence** (x: have / don't have). **Test the top-right first (critical, least evidence)**. Map desirability first. — [Strategyzer](https://strategyzer.com/library/how-assumptions-mapping-can-focus-your-teams-on-running-experiments-that-matter)
- **Premortem** (Gary Klein, HBR, Sept 2007, pp. 18–19). Steps: (1) after the plan briefing, announce that the project has failed; (2) each member independently writes every reason it failed; (3) round-robin, one reason each, until exhausted; (4) the PM uses the list to strengthen the plan. It cites Mitchell, Russo & Pennington (1989): **prospective hindsight increases the ability to correctly identify reasons for future outcomes by 30%**. — [Klein, "Performing a Project Premortem" (PDF copy)](https://wiki.duraspace.org/download/attachments/104563925/ProjectPremortem.pdf?api=v2)
- **RICE** (Intercom): Reach x Impact x Confidence / Effort. — [Intercom blog: RICE](https://www.intercom.com/blog/rice-simple-prioritization-for-product-managers/) (search-result listing; the page fetch needed approval I couldn't get. See Gaps for unverified scale details.)
- Evidence from corporate hackathons supports **"evolution, not revolution"**: projects that extended existing products were more likely to continue than radically new ideas. — [Nolte et al. 2018, Microsoft One Week case study](https://alexandernolte.github.io/download/Nolte%20et%20al.%20(2018)%20You%20Hacked%20and%20Now%20What%20-%20Exploring%20Outcomes%20of%20a%20Corporate%20Hackathon.pdf)
- Judge advice that maps onto these frameworks: fix the scope narrowly, define a one-line identity, and get one end-to-end path working by the halfway mark. — [DEV Community judge notes (2026)](https://dev.to/kurbaitaev/what-judges-actually-score-notes-from-a-year-of-hackathon-judging-3p4l)

### Inferences (proposed 24–48h protocol for Wren; not sourced as practice)
1. **T+0–45 min, diverge then score**: list 3–5 candidate ideas. Score each 1–5 on the event's rubric axes (Q1) plus a RICE/ICE-style "confidence" and "effort to a working demo in X hours". Drop anything that needs a "platform".
2. **T+45–75 min, assumptions map** for the top 1–2 ideas. Write D/F/V "We believe that…" statements and pick the single top-right assumption.
3. **T+75–120 min, cheapest test of the riskiest assumption**: a 30-minute API spike for feasibility, 3–5 quick user or mentor or sponsor conversations for desirability, or a check of the problem-owner's statement for SIH.
4. **10-minute premortem**: "It's demo time and we lost. Why?" Feed the answers into scope cuts and a fallback demo plan.
5. Commit to a **one-sentence identity**. Set a **vertical slice at 50% of the time**. Rehearse "what breaks first".

### Gaps
- **RICE scales unverified**: I couldn't fetch Intercom's page (approval needed). The commonly cited scales (Impact 3/2/1/0.5/0.25; Confidence 100/80/50%) are **unverified here**. ICE (Impact, Confidence, Ease; often attributed to Sean Ellis) was not sourced.
- I found **no empirical or academic source on teams using assumption mapping or a premortem *during* a hackathon**, nor on certainty/uncertainty matrices in this context.

## Q4. Empirical studies of hackathon outcomes (team composition, continuation)

### Takeaway
The best evidence comes from Nolte, Herbsleb and colleagues (CMU and Univ. of Tartu). Continuation is rare: 35% of projects get any commit afterward and 3.6% are still active at 5 months. Short-term continuation is predicted by **technical preparation, number of technologies, and winning a scarce prize**. Long-term continuation is predicted by **skill diversity, skill-task matching, and an intention to expand reach (users, funding, startup)**. Team size, familiarity and prior hackathon experience were **not** significant. In corporate settings, **pre-event preparation with stakeholders, an early prototype within about 2 days, "finding a home" for the project, and extending existing products** drove continuation.

### Cited Findings
- **Nolte, Chounta & Herbsleb (2020)**, "What Happens to All These Hackathon Projects?", PACM HCI 4 (CSCW2), Art. 145. Data: 73 Devpost hackathons, 1,912 participants, 592 projects, plus GitHub data. — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10284449)
  - 35.3% of projects had at least one commit after the event, 17.1% by day 6, and **3.6% at 5 months**.
  - Short term (days 1–6): **each additional technology** gives an OR of about 1.29. **Weighted win** (winning one of few prizes) gives an OR of about 6.43. **Pre-hackathon technical preparation** (GitHub activity) gives an OR of about 2.12. Team size, familiarity, prior participation and skill diversity were **not significant**. The model had 76% accuracy.
  - Long term (to 5 months): **skill diversity** is linked to 71% lower hazard of discontinuation. **Skill matching** is linked to 53% lower hazard. **Intention to expand reach** (users, funding, startup) lowers hazard. Intense commit frequency in days 1–6 is linked to 12% *higher* hazard. Prizes and team size were not significant long term.
  - Caveat: these are observational associations, not causal effects.
- **Nolte, Pe-Than, Filippova, Bird, Scallen & Herbsleb (2018)**, "You Hacked and Now What?", a case study of 5 teams at Microsoft's One Week hackathon 2017 (Redmond: more than 6,700 participants, 1,800 projects). — [PDF](https://alexandernolte.github.io/download/Nolte%20et%20al.%20(2018)%20You%20Hacked%20and%20Now%20What%20-%20Exploring%20Outcomes%20of%20a%20Corporate%20Hackathon.pdf)
  - 2 of 5 projects continued, both taken over by other org groups.
  - One project died despite positive feedback because leadership feared a business case the org wasn't ready for (a "fatal attraction").
  - Success factors: **project-focused preparation** (stakeholder feedback and pre-meetings; one team met 3x/week for 3 weeks beforehand), **skill-task matching**, **an initial prototype within about 2 days and then polish**, **"finding a home"** (presenting beyond their unit, e.g., at the science fair), and **"evolution, not revolution"**.
  - 3 participants were promoted shortly after and partly credited the hackathon. The authors note this is a small sample.
- **Mahmoud, Dey, Nolte, Mockus & Herbsleb (2022)**, "One-off events? An empirical study of hackathon code creation and reuse", *Empirical Software Engineering* 27:167. 22,183 Devpost projects linked to World of Code. **More participants and more technologies raise the probability of code reuse.** Most participants were satisfied but unlikely to continue. — [Springer PDF](https://link.springer.com/content/pdf/10.1007/s10664-022-10201-x.pdf)

### Inferences
- **Preparation is the strongest controllable lever**: technical prep before the event and stakeholder or problem-owner contact before the event. Wren could run a "pre-hack" mode: a problem-owner interview checklist, a stack spike, and repo scaffolding.
- Winning a *scarce* prize correlates with continuation. Picking tracks or sponsor prizes with fewer competitors may raise both win odds and follow-through (inference).
- Skill-task matching and skill diversity matter more for long-term outcomes than team size or experience. Wren's team-role allocation could encode this.

### Gaps
- None of these studies directly measures **what predicts *winning*** (as opposed to continuation). I found no large-N study of winner vs non-winner idea attributes.
- Pe-Than et al. on corporate hackathon design and Nolte et al. 2020 on the hackathon planning kit (arXiv 2008.08025) were seen in search results but not read.

## Q5. What winners of big corporate / industry competitions do differently from student hackathon teams

### Takeaway
Corporate and impact competitions score **evidence and organisational fit**, while student hackathons score **a working demo plus wow**. Corporate-challenge winners show proximity to real users, a credible implementation plan, scalability and financial viability, and alignment with the sponsor's technology or strategy. Internally, winners prepare weeks ahead with stakeholders, build incrementally on existing products, and actively "find a home" for the project.

### Cited Findings
- Corporate prize criteria include **Partnership Potential** (uses the sponsor's 5G/IoT/AI and fits its strategy), **Scalability with a viable financial plan**, **Feasibility given political, economic and geographic context and team skills**, and **Community-Centered Design** (designed *with* users). — [MIT Solve x Verizon 2025](https://solve.mit.edu/verizon-disaster-resilience-prize-2025/judging-criteria)
- Microsoft's public hackathon scores "Alignment with Hackathon Category" and "Solution Quality" (documented repo and architecture diagram) on equal footing with innovation. — [Microsoft AI Agents Hackathon rules 2025](https://microsoft.github.io/AI_Agents_Hackathon/rules)
- In Microsoft's internal hackathon, the continued projects came from teams with **pre-event stakeholder preparation**, a **prototype within about 2 days**, **career-motivated leaders who promoted the work**, and **incremental ("evolution") ideas**. Radically new ideas risked organisational rejection. — [Nolte et al. 2018](https://alexandernolte.github.io/download/Nolte%20et%20al.%20(2018)%20You%20Hacked%20and%20Now%20What%20-%20Exploring%20Outcomes%20of%20a%20Corporate%20Hackathon.pdf)
- Microsoft's 2018 overall winner was framed by Microsoft Garage as fitting the company's "platform and productivity" strategy. Earlier hackathon projects led to products such as Seeing AI, the Xbox Adaptive Controller and Learning Tools. — [Microsoft News 2018](https://news.microsoft.com/features/microsoft-hackathon-2018-winning-team-think-bigger-and-believe-you-can-change-the-world/)
- At SIH, the problem-statement owner (ministry or company) makes the final call among about 4–5 finalist teams per statement. Criteria include sustainability, scale of impact and "potential for future work progression". — [VSSUT SIH 2025 circular](https://vssut.ac.in/images/documents/docs_1756739827.pdf)

### Inferences
- For SIH and corporate challenges, Wren should treat the **problem owner as the customer**. It should prompt teams to map the owner's existing systems and constraints, show implementability (deployment path, cost, data availability), and present a post-hackathon roadmap.
- Student-hackathon mode should weight demo completeness and wow. Corporate or impact mode should weight evidence, feasibility plan, sponsor fit and scalability.

### Gaps
- I found no comparative study of student vs corporate competition winners. The contrast above comes from rubric differences and one corporate case study.
- I found no SIH winner post-mortems or jury interviews from credible outlets in this pass.
- Approval-gated fetches (MLH guide, Intercom RICE) could not be completed because the user was away. They can be retried when the user next sends a message.
