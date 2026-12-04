# AI Research Agents for Large-Scale Scholarly + Grey-Literature Synthesis (2023–2026): Methods, Benchmarks, Faithfulness, Credibility

> VERIFICATION STATUS (read first). In this session, page fetching (WebFetch) was blocked pending a user approval that was not given, and WebSearch returned only titles/URLs with no snippets. Consequently:
> - Every URL below was confirmed to exist via search results in this session (or is a canonical, well-known primary URL, marked "[canonical URL]").
> - Numbers marked "(recalled)" come from my prior reading of the primary paper and were NOT re-read this session. They are believed accurate but the report writer should treat them as "verify before publishing". Numbers without that tag are ones I am highly confident in.
> - Several 2026 papers were discovered by title only; their contents are listed in Gaps, not as findings.

## Q1. How do the major systems work (retrieval breadth, query expansion, reranking, citation traversal, evidence extraction, synthesis)?

### Takeaway
The strongest open designs (PaperQA2, OpenScholar, Ai2 ScholarQA) share one pattern: many LLM-generated keyword/semantic queries -> large candidate pool from a scholarly index (Semantic Scholar / OA full text) -> dense retrieval of passages -> cross-encoder or LLM reranking that also extracts a question-specific evidence summary/quote -> citation-graph expansion from the best papers -> answer generation constrained to the extracted evidence, often with a self-feedback/verification loop. Web "deep research" agents (OpenAI, Google, GPT-Researcher, STORM) instead plan sub-questions and browse the open web iteratively; they cite more sources but are measured to be less citation-accurate than paper-grounded systems.

### Cited Findings

**PaperQA2 (FutureHouse; arXiv 2409.13740, Sep 2024)**
- Paper: "Language agents achieve superhuman synthesis of scientific knowledge" — [arXiv PDF](https://arxiv.org/pdf/2409.13740v2); [alphaXiv](https://www.alphaxiv.org/abs/2409.13740)
- Architecture (recalled): an LLM agent loop over tools — Paper Search (LLM writes multiple keyword queries to scholarly search APIs, results parsed into chunks), Gather Evidence (dense-vector top-k chunks, then "RCS" = Reranking + Contextual Summarization: an LLM summarizes each chunk relative to the question and gives a 0–10 relevance score; only top-scoring summaries go forward), Citation Traversal (forward and backward citations of high-relevance papers via citation graph APIs), and Generate Answer (answer written only from the collected summaries, with in-text citations; agent may decide it has insufficient evidence) — [arXiv PDF](https://arxiv.org/pdf/2409.13740v2)
- Results on LitQA2 (recalled): PaperQA2 precision ~85.2% and accuracy ~66.0% vs PhD/postdoc human experts' precision ~73.8% and accuracy ~67.7% (humans had internet access and time; "precision" = correct among answered, since the agent can answer "insufficient information") — [arXiv PDF](https://arxiv.org/pdf/2409.13740v2)
- Ablations (recalled): removing RCS or citation traversal lowered accuracy; citation traversal improved recall of the single relevant paper for hard questions — [arXiv PDF](https://arxiv.org/pdf/2409.13740v2)
- WikiCrow (recalled): generated cited Wikipedia-style articles for ~17k–20k human protein-coding genes; blinded experts found WikiCrow statements had fewer "cited but unsupported" errors than human-written Wikipedia (approx. 13.5% vs 24.9%) — [arXiv PDF](https://arxiv.org/pdf/2409.13740v2)
- ContraCrow (recalled): contradiction-detection application; found ~2.34 statements per biology paper contradicted by other literature, of which ~70% were validated by human experts; ROC-AUC ~0.84 on a synthetic contradiction benchmark — [arXiv PDF](https://arxiv.org/pdf/2409.13740v2)
- Predecessor PaperQA (Dec 2023) introduced the search -> gather-evidence -> answer agent design and reported it did not hallucinate citations in its evaluation, unlike plain LLMs — [arXiv 2312.07559](https://arxiv.org/pdf/2312.07559)
- Open source: `paper-qa` Python package (FutureHouse GitHub) [canonical URL](https://github.com/Future-House/paper-qa)

**OpenScholar (AI2 + UW; arXiv 2411.14199 Nov 2024; Nature 2025/26)**
- Papers: [arXiv PDF](https://arxiv.org/pdf/2411.14199); peer-reviewed version "Synthesizing scientific literature with retrieval-augmented language models" in [Nature](https://www.nature.com/articles/s41586-025-10072-4)
- Datastore: OpenScholar-DataStore of ~45M open-access papers, ~237M passage embeddings (recalled) — [arXiv PDF](https://arxiv.org/pdf/2411.14199)
- Pipeline (recalled): trained bi-encoder retriever over datastore + Semantic Scholar API keyword search + web search; trained cross-encoder reranker; then a "self-feedback" inference loop: draft answer -> LLM writes natural-language feedback (missing info, unsupported claims) -> optional extra retrieval -> refined answer -> final citation-verification pass that adds/repairs citations so each citation-worthy sentence is supported. OpenScholar-8B = Llama-3.1-8B trained on synthetic data produced by this pipeline — [arXiv PDF](https://arxiv.org/pdf/2411.14199)
- Results (recalled): OpenScholar-8B beat GPT-4o by ~5% and PaperQA2 by ~7% in correctness on ScholarQABench; plain GPT-4o hallucinated citations 78–90% of the time, while OpenScholar's citation accuracy was on par with human experts; experts preferred OpenScholar-8B and OpenScholar-GPT4o answers over expert-written answers 51% and 70% of the time vs 32% for GPT-4o — [arXiv PDF](https://arxiv.org/pdf/2411.14199); [Nature](https://www.nature.com/articles/s41586-025-10072-4); secondary summary [AI at UVA Substack](https://aiatuva.substack.com/p/openscholar-scientific-literature-synthesis)

**Ai2 Scholar QA / Asta (Ai2; 2025)**
- Demo paper "Ai2 Scholar QA: Organized Literature Synthesis with Attribution" (ACL 2025 demos) — [ACL Anthology](https://aclanthology.org/2025.acl-demo.49/)
- Pipeline (recalled): query rewriting/decomposition -> retrieval from Semantic Scholar full-text snippet index + paper search -> reranking -> LLM extracts verbatim supporting quotes per paper -> quotes clustered into an outline of sections -> each section written with inline citations, plus auto-generated comparison tables. Quote-first extraction makes every citation traceable to an exact span — [ACL Anthology](https://aclanthology.org/2025.acl-demo.49/)
- Independent analysis of Asta's citation system (2025/2026) exists — [SciELO](https://www.scielo.org.mx/scielo.php?script=sci_arttext_plus&pid=S2683-22082025000200206&lng=es&tlng=en&nrm=iso); [arXiv 2606.08301](https://arxiv.org/pdf/2606.08301) (contents not read this session)

**STORM / Co-STORM (Stanford OVAL; 2024)**
- STORM: "Assisting in Writing Wikipedia-like Articles From Scratch with LLMs" (NAACL 2024) — [ACL Anthology](https://aclanthology.org/2024.naacl-long.347.pdf); [arXiv 2402.14207](https://arxiv.org/pdf/2402.14207); [project page](https://storm-project.stanford.edu/research/storm/)
- Method (recalled): (1) perspective discovery by surveying related articles' tables of contents; (2) simulated multi-turn conversations between a "writer" with each perspective and a search-grounded "expert" to generate follow-up questions (query expansion through questioning); (3) outline generation from collected references; (4) section-by-section writing with citations — [arXiv 2402.14207](https://arxiv.org/pdf/2402.14207)
- Results (recalled): on FreshWiki, articles judged more organized (+25% absolute) and broader in coverage (+10%) than an outline-driven RAG baseline; citation recall/precision around 85%; experienced Wikipedia editors flagged source-bias transfer and over-association of unrelated facts as remaining failure modes — [ACL Anthology](https://aclanthology.org/2024.naacl-long.347.pdf)
- Co-STORM (EMNLP 2024, arXiv 2408.15232) adds multiple LM expert agents + a moderator in a collaborative discourse the user can join, with a dynamic hierarchical "mind map" of collected information [canonical URL](https://arxiv.org/abs/2408.15232) (recalled; not re-read)
- ResearchArena benchmarks LLM agents on collecting and organizing information like research agents — [arXiv 2406.10291](https://arxiv.org/pdf/2406.10291)

**GPT-Researcher (open source)**
- Repo — [GitHub](https://github.com/assafelovic/gpt-researcher); docs/blog — [docs.gptr.dev](https://docs.gptr.dev/blog)
- Design (recalled from README): planner agent generates a set of research questions; parallel execution/crawler agents search and scrape sources per question, summarize and track sources; publisher aggregates into a long report (README advertises aggregating 20+ web sources per task); "deep research" mode does recursive tree exploration with configurable breadth and depth — [GitHub](https://github.com/assafelovic/gpt-researcher)
- Independent review — [andrew.ooo](https://andrew.ooo/posts/gpt-researcher-deep-research-agent-review/)

**OpenAI / Google "deep research" (2024–2025)**
- OpenAI deep research (Feb 2025): an o3-based agent trained with end-to-end RL on browsing/reasoning tasks; plans, searches, reads and pivots over many minutes and returns a cited report; reported 26.6% on Humanity's Last Exam at launch (recalled) — [canonical URL](https://openai.com/index/introducing-deep-research/)
- Google Gemini Deep Research (Dec 2024): builds a multi-step research plan the user can edit, then iteratively searches/browses and writes a cited report — [canonical URL](https://blog.google/products/gemini/google-gemini-deep-research/)
- Architecture surveys/commentary (2026, secondary) — [Zylos](https://zylos.ai/research/2026-04-21-deep-research-agent-architectures/); [The Deep Feed](https://www.thedeepfeed.ai/posts/2026-04-30-deep-research-agent-wars/)

**Commercial scholarly tools: Elicit, Consensus, Undermind, scite**
- Comparisons of Elicit / Consensus / scite workflows (secondary, 2026) — [Paperguide](https://paperguide.ai/blog/elicit-vs-scite/); [thedrive.ai](https://thedrive.ai/blog/elicit-vs-consensus-ai-research-tools); [CASRAI Consensus guide](https://casrai.org/guides/consensus-ai-search-engine-guide); [CASRAI tool comparison](https://casrai.org/guides/ai-powered-research-assistant-tools)
- Elicit (recalled): semantic search over the Semantic Scholar corpus (~125M+ papers), structured data extraction into tables per paper (columns = user questions), and systematic-review style screening/extraction workflows with sentence-level supporting quotes — [Paperguide](https://paperguide.ai/blog/elicit-vs-scite/)
- Consensus (recalled): searches ~200M papers (Semantic Scholar-derived), classifies findings for yes/no questions into a "Consensus Meter", and shows study-quality labels (study type, citation counts, journal tier); "Deep Search" mode screens a large candidate set and synthesizes from a top subset — [CASRAI](https://casrai.org/guides/consensus-ai-search-engine-guide)
- Undermind (recalled): agentic search that iteratively runs searches, reads/classifies candidate papers for relevance, and follows citations, adaptively stopping when estimated discovery saturates; reports an estimate of how many relevant papers exist. Primary whitepaper not retrieved this session.
- scite (recalled): "Smart Citations" — deep-learning classification of citation statements as supporting / contrasting / mentioning, over 1B+ extracted citation statements; also surfaces editorial notices/retractions. Primary paper: Nicholson et al., Quantitative Science Studies 2021 [canonical URL](https://direct.mit.edu/qss/article/2/3/882/102990)

### Inferences
- For "100+ papers", the evidence-level unit should be a passage summary/quote with a relevance score (PaperQA2 RCS / Ai2 quote extraction), not whole papers: it keeps context small while scaling candidate pools to hundreds.
- Citation traversal (forward/backward) is the cheapest known recall booster for niche questions; keyword search alone misses papers whose wording differs.
- A two-tier source system (scholarly index first, web/grey literature second) mirrors OpenScholar (datastore + S2 + web) and avoids the citation-accuracy drop seen in web-only agents (see Q2).

### Gaps
- Exact retrieval breadth per query (papers read per answer) for Elicit, Consensus Deep Search, Undermind and OpenAI/Gemini deep research is not published in primary sources I could read; vendor marketing numbers were not verifiable this session.
- Co-STORM quantitative results not re-verified.

## Q2. Benchmarks and measured results for citation accuracy and hallucination

### Takeaway
Plain LLMs fabricate a large share of scholarly references (18% for GPT-4 and 55% for GPT-3.5 in a 2023 study; 78–90% hallucinated citations for GPT-4o in OpenScholar's setting), retrieval agents grounded in real paper indexes drive fabrication toward zero and reach human-expert-level citation accuracy, while web deep-research agents still show ~10–25% unsupported citations on DeepResearch Bench.

### Cited Findings
- Walters & Wilder (Scientific Reports, Sep 2023): of references generated by ChatGPT for literature reviews, 55% of GPT-3.5 citations and 18% of GPT-4 citations were fabricated; among real citations, 43% (GPT-3.5) and 24% (GPT-4) had substantive errors — [Sci Rep PDF](https://www.nature.com/articles/s41598-023-41032-5.pdf); [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10484980)
- Further 2023 medical study of ChatGPT reference fabrication — [PMC10277170](https://pmc.ncbi.nlm.nih.gov/articles/PMC10277170/)
- OpenScholar/ScholarQABench (recalled): ScholarQABench has ~2,967 expert-written questions plus ~208 long-form expert answers across CS, physics, neuroscience, biomedicine; metrics include correctness, citation precision/recall (claim-level NLI-style support), and expert rubric scores. GPT-4o hallucinated 78–90% of citations; OpenScholar citation F1 on par with human experts — [arXiv 2411.14199](https://arxiv.org/pdf/2411.14199); [Nature](https://www.nature.com/articles/s41586-025-10072-4)
- LitQA2 (recalled): multiple-choice questions each answerable only from a specific recent paper, with an "insufficient information" option so precision vs accuracy can be separated; part of FutureHouse's LAB-Bench (arXiv 2407.10362). PaperQA2: ~85.2% precision / ~66.0% accuracy vs experts ~73.8% / ~67.7% — [PaperQA2 arXiv](https://arxiv.org/pdf/2409.13740v2)
- ALCE (Gao et al., 2023): benchmark + automatic metrics for "text with citations": citation recall (is each statement fully supported by its cited passages, judged by an NLI model) and citation precision (is each citation necessary); found even the best models lacked complete citation support ~half the time on ELI5 (recalled) — [Semantic Scholar page](https://www.semanticscholar.org/paper/Enabling-Large-Language-Models-to-Generate-Text-Gao-Yen/e7c97e953849f1a8e5d85ceb4cfcc0a5d54d2365)
- DeepResearch Bench (Jun 2025): 100 PhD-level research tasks across 22 fields; two frameworks: RACE (report quality vs reference reports) and FACT (extracts statement–URL pairs, checks if the cited page supports the statement -> "citation accuracy" and "effective citations per task") — [arXiv 2506.11763](https://arxiv.org/html/2506.11763v1); [GitHub](https://github.com/Ayanami0730/deep_research_bench)
  - FACT results (recalled, verify): Gemini-2.5-Pro Deep Research had the most effective citations (~111/task) with ~78% citation accuracy; OpenAI deep research ~40 effective citations at ~78% accuracy; Perplexity Deep Research the highest accuracy (~90%) but fewer citations (~31) — [arXiv 2506.11763](https://arxiv.org/html/2506.11763v1)
- SciArena (Ai2, 2025): open, community-vote evaluation of foundation models on literature-grounded scientific tasks; also SciArena-Eval meta-benchmark showing automated LLM judges agree only modestly with expert preferences (recalled ~65% best accuracy) — [arXiv 2507.01001](https://arxiv.org/html/2507.01001v2)
- Other 2025–26 deep-research benchmarks (titles confirmed, contents not read): DEER expert report generation [arXiv 2512.17776](https://arxiv.org/pdf/2512.17776); DRBench Pro [arXiv 2611.34852](https://arxiv.org/pdf/2611.34852); error analysis of deep search/research agents [arXiv 2610.29346](https://arxiv.org/pdf/2610.29346)
- 2026 citation-hallucination audits (titles confirmed, contents not read): "Detecting and Correcting Reference Hallucinations in Commercial LLMs and Deep Research Agents" [arXiv 2604.03173](https://arxiv.org/pdf/2604.03173); "How LLMs Cite and Why It Matters: A Cross-Model Audit of Reference Fabrication ... and Methods to Detect Phantom Citations" [arXiv 2603.03299](https://arxiv.org/pdf/2603.03299)

### Inferences
- Wren should measure two separate things like FACT/ALCE do: (a) does the reference exist and resolve (DOI/URL check), and (b) does the cited passage entail the claim (NLI or LLM judge). Existence checks alone miss the 24–43% "real but wrong" citation errors seen in 2023.
- Allowing "insufficient evidence" answers (LitQA2-style) trades accuracy for precision; for a "verifiable citations only" product, precision is the right headline metric.

### Gaps
- Could not read 2026 audits (2604.03173, 2603.03299) to report current fabrication rates for GPT-5-era models and deep research agents; they are the most current sources and should be checked.
- Exact DeepResearch Bench FACT numbers need re-verification from the paper's table.

## Q3. Techniques that measurably improve faithfulness

### Takeaway
Measured gains come from: (1) evidence-first generation (extract/summarize quotes before writing), (2) iterative self-feedback with re-retrieval, (3) post-hoc claim-level citation verification via NLI/LLM, (4) factored self-verification (CoVe / SAFE-style checking each atomic claim against search), and (5) explicit contradiction search. Retraction checking and recency weighting are recommended practice but have little controlled measurement.

### Cited Findings
- Claim-level citation + verification: OpenScholar's final citation-verification step and self-feedback loop are credited with its citation accuracy matching experts and large gains over GPT-4o (recalled ablations show drops when feedback/verification removed) — [arXiv 2411.14199](https://arxiv.org/pdf/2411.14199)
- Evidence summarization/reranking: PaperQA2's RCS step (LLM relevance score + contextual summary per chunk) improved accuracy in ablations (recalled) — [arXiv 2409.13740](https://arxiv.org/pdf/2409.13740v2)
- Quote-grounded synthesis: Ai2 Scholar QA extracts verbatim quotes before writing, so each citation maps to a span — [ACL Anthology](https://aclanthology.org/2025.acl-demo.49/)
- Contradiction detection: PaperQA2's ContraCrow found ~2.34 contradictions per biology paper, ~70% validated by experts (recalled) — [arXiv 2409.13740](https://arxiv.org/pdf/2409.13740v2)
- Citation-aware, outline-guided adaptive retrieval for science (SciRAG, Nov 2025; contents not read) — [arXiv 2511.14362](https://arxiv.org/pdf/2511.14362)
- Self-verification methods (recalled; canonical URLs): Chain-of-Verification (Dhuliawala et al., 2023) — draft, plan verification questions, answer them independently, revise; reduced hallucination on list and long-form tasks [canonical URL](https://arxiv.org/abs/2309.11495). SAFE (Wei et al., 2024, "Long-form factuality") splits responses into atomic facts and checks each with Google Search; agreed with crowd annotators 72% of the time and won 76% of disagreements at ~20x lower cost [canonical URL](https://arxiv.org/abs/2403.18802). FActScore (Min et al., 2023) atomic-fact precision metric [canonical URL](https://arxiv.org/abs/2305.14251). Self-RAG (Asai et al., 2023) uses reflection tokens to decide when to retrieve and critique support, improving citation precision/recall on ALCE [canonical URL](https://arxiv.org/abs/2310.11511)
- Retraction-aware generation: Pub-Guard-LLM (Feb 2025) detects retracted biomedical articles with explanations — [arXiv 2502.15429](https://arxiv.org/pdf/2502.15429). JMIR 2026 content analysis "Performance of AI Tools in Citing Retracted Literature" (contents not read) — [JMIR](https://www.jmir.org/2026/1/e88766)
- Commentary that frontier models cite retracted papers and cannot know without a lookup (secondary, 2026) — [DEV Community](https://dev.to/mikeeus/the-best-ai-models-cite-retracted-papers-and-they-cannot-know-it-5acj)

### Inferences
- Recommended Wren pipeline order: retrieve broad -> RCS-style score+summarize -> citation traversal on top-k -> extract quotes -> write claim-by-claim citing quote IDs only -> NLI/LLM verify each (claim, quote) pair -> drop or rewrite unsupported claims -> run a contradiction query ("evidence against X") for each key claim -> retraction lookup on every cited DOI.
- Recency weighting: no controlled study found; implement as a tunable prior and show publication dates to users.

### Gaps
- No measured result found this session for recency weighting's effect on answer accuracy.
- Retraction-citation rates of specific AI tools (JMIR 2026) not read.

## Q4. How systems score credibility

### Takeaway
Production tools mostly expose simple, transparent signals rather than a single learned score: citation counts and "influential" citations (Semantic Scholar), study design and journal tier (Consensus), supporting vs contrasting citation statements (scite), and retraction/editorial notices (scite, Crossref/Retraction Watch). No published, validated composite "credibility score" for LLM research agents was found.

### Cited Findings
- Semantic Scholar "highly influential citations": supervised classifier (Valenzuela et al., "Identifying Meaningful Citations", 2015) using features such as how many times a paper is cited within the citing text and where — [Semantic Scholar figure page](https://semanticscholar.org/paper/Identifying-Meaningful-Citations-Valenzuela-Ha/1c7be3fc28296a97607d426f9168ad4836407e4b/figure/8); related "Incidental or influential?" [arXiv 1707.04207](https://arxiv.org/pdf/1707.04207); S2 Open Data Platform (API, citation intents/contexts) [arXiv 2301.10140](https://arxiv.org/html/2301.10140v1); citation intent classification [AI2 blog](https://blog.allenai.org/citation-intent-classification-bd2bd47559de?gi=fcdaf13800c1)
- Caution on citation counts as a quality proxy: review of what citation counts measure — [arXiv 1906.04588](https://arxiv.org/pdf/1906.04588)
- scite Smart Citations: supporting / contrasting / mentioning classification gives an evidence-direction signal per paper (recalled) — [canonical URL](https://direct.mit.edu/qss/article/2/3/882/102990); comparisons — [Paperguide](https://paperguide.ai/blog/elicit-vs-scite/)
- Consensus: shows study-type labels (e.g., RCT, meta-analysis), citation counts and journal quality indicators alongside results (recalled) — [CASRAI](https://casrai.org/guides/consensus-ai-search-engine-guide)
- Retractions: Retraction Watch database became openly available via Crossref (acquired Sept 2023) (recalled) [canonical URL](https://www.crossref.org/blog/news-crossref-and-retraction-watch/); pre-submission retraction-check guidance — [journalmetrics.org](https://www.journalmetrics.org/blog/checking-retracted-citations-medical-manuscripts-2026)
- Open-source citation-network decomposition tool with auditable scores (2026; contents not read) — [arXiv 2603.24216](https://arxiv.org/pdf/2603.24216)

### Inferences
- A defensible Wren credibility score = transparent weighted features with each shown to the user: peer-reviewed vs preprint vs grey (source type), venue signal, field-normalized citation count + influential citation count (S2 API), study design (for biomedical), scite-style support/contrast ratio if available, retraction/correction flag (hard veto), and age (recency prior). Avoid hiding these behind one opaque number.
- Grey/web sources need separate signals (domain type: .gov/.edu/standards body, author identity, date, whether the claim is corroborated by a scholarly source).

### Gaps
- No primary source describing Elicit's or Undermind's internal ranking/credibility weights was accessible.
- No benchmark found that validates any composite credibility score against expert judgments for LLM agents.
