# 500 ideas to make Wren great

Roadmap and contribution menu. ✅ = already in v0.1. Pick one, open an issue, ship a PR.

## A. Research engine (1–25)
1. ✅ Free sources with no keys: arXiv, OpenAlex, Semantic Scholar, GitHub, Hacker News, Devpost.
2. ✅ Credibility score with plain-language reasons and caveats per source.
3. Citation trail: follow the top paper's references and citing papers one hop.
4. Fetch and summarise the actual PDF sections (method, dataset, limitations), not just abstracts.
5. Patents search (Google Patents / Lens.org) to spot prior art judges might know.
6. data.gov.in dataset finder for Indian problem statements.
7. Kaggle dataset search with license and size filters.
8. Government scheme lookup (myScheme) to find what the state already offers.
9. News search for the last 90 days so the "current situation" section is current.
10. Reddit and community-forum pain-point mining (free JSON endpoints) with quote extraction.
11. YouTube transcript mining for field interviews (via free transcript endpoints).
12. Product Hunt / app store scan to list commercial incumbents.
13. Startup database check (Crunchbase-free alternatives) for funded competitors.
14. Detect duplicate sources across databases (DOI and title fuzzy match).
15. Recency weighting tunable per domain (AI favours last 12 months, civic favours older evidence).
16. "Evidence table": claim → source → strength, exported for the pitch deck.
17. Contradiction finder: flag sources that disagree with each other.
18. Statistic extractor that pulls numbers with units and source for impact slides.
19. Offline research packs: pre-download sources for a known theme before a venue with bad Wi-Fi.
20. Language-aware search (Hindi, Kannada queries) for local news and government docs.
21. A "why this source matters IRL" line generated per source for the pitch.
22. Rate-limit-aware scheduler so free APIs never ban you mid-hackathon.
23. Cache sharing between team members via a git-committed `.wren/cache`.
24. Research diff: re-run later and show what changed since the last run.
25. Source quality feedback: thumbs up/down that tunes future credibility weights.

## B. Reality check / Skeptic (26–50)
26. ✅ 40 real-world constraints with "design for it" answers.
27. ✅ Always checks partial adoption, incumbents and judge attention.
28. Region packs: India-urban, India-rural, Africa, SE Asia, US campus.
29. Persona simulator: argue as a farmer, a traffic constable, an elderly user, a scammer.
30. Red-team mode: "how would a bad actor abuse this?" with mitigations.
31. Adoption curve estimator: rough uptake with and without enforcement or incentives.
32. Cost-to-serve calculator per user per month (hosting, SMS, AI calls).
33. Regulation radar: name the exact law sections touched (DPDP, IT Act, RBI, CDSCO).
34. Accessibility audit of the idea (blind, deaf, low literacy) before building.
35. "Pre-mortem": it's 6 months later and the project failed; list why.
36. Stakeholder map: who gains, who loses, who blocks.
37. Incentive analysis: why would each actor actually do the thing?
38. Data availability check: does the needed data exist, at what freshness?
39. Infrastructure check: power, connectivity and device assumptions spelled out.
40. Ethics checklist auto-filled from the idea.
41. Scale-break test: what breaks at 10×, 100×, 1000× users.
42. Trust check: why would a user trust this on day one?
43. Behaviour-change realism score with sources.
44. "Who already tried this?" from failed-startup post-mortems.
45. Seasonality check (monsoon, exams, harvest) for timing-dependent ideas.
46. Gender and caste bias check for any scoring or matching feature.
47. Environmental cost check for hardware-heavy ideas.
48. Maintenance-after-hackathon check: who owns it next month?
49. Community-contributed constraints with upvotes.
50. Skeptic intensity slider: gentle mentor ↔ brutal VC.

## C. Novelty & ideation (51–75)
51. ✅ Twist library (authority-side, passive data, close the loop, voice-first, and more).
52. Cross-domain analogy engine: "what would an airline / epidemiologist do here?"
53. Combinatorial brainstorm: domain × twist × technology grid with feasibility scores.
54. Novelty score versus found repos and Devpost projects (embedding distance).
55. "Unfair advantage" finder from the team's own skills and contacts.
56. Sponsor-API fit: suggest how to use each sponsor's tech meaningfully.
57. Track matcher: rank tracks by your idea's fit and competition density.
58. Wildcard mode: one deliberately crazy idea per run.
59. "Steal like an artist": the best part of 3 incumbents combined plus your twist.
60. Problem-statement decoder for long government PS documents (SIH style).
61. Idea journal across hackathons, resurfacing old ideas that fit a new theme.
62. Team-vote mode: each member ranks angles and Wren tallies.
63. Constraint-first ideation: start from "must work offline on a ₹5k phone".
64. User-quote first: paste interview notes and generate angles from real pain.
65. Trend radar: what's rising on HN, arXiv and GitHub in this domain this month.
66. Impact-first ranking: lives or rupees affected per angle.
67. Demo-ability score: how wow can the 60-second demo be?
68. "Boring but winning" mode for judges who reward practicality.
69. Social-impact framing generator mapped to SDG targets.
70. Name and tagline generator with domain/handle availability.
71. Moonshot extension: the 5-year vision slide.
72. Anti-idea list: ideas judges are tired of (another chatbot, another to-do app).
73. Hardware-or-not advisor for the idea.
74. Two-sided-market cold-start fixer suggestions.
75. Idea "remix" from previous winning projects at the same hackathon series.

## D. Planning & hackathon clock (76–100)
76. ✅ Hour-by-hour plan scaled to hackathon length.
77. ✅ Hackathon clock in CLI, VS Code status bar and mascot.
78. Per-person task board generated from the plan (GitHub Issues export).
79. Milestone reminders via desktop notification and mascot animation.
80. Scope-cut advisor when behind schedule: what to fake, what to drop.
81. Sleep-shift planner for 24–36h events.
82. Dependency graph of tasks with critical path.
83. "Integration checkpoints" every 2 hours with a checklist.
84. Deploy-early reminder at 10% of time.
85. Feature-freeze enforcement: warn on new feature branches after the freeze.
86. Time-tracking from git commits versus plan.
87. Risk register with plan B per risk, re-checked at each milestone.
88. Stack recommender that respects what the team already knows.
89. Boilerplate generator for the chosen stack (auth, DB, deploy) in minutes.
90. API contract generator (OpenAPI) for frontend/backend split.
91. Seed-data generator with local names and places.
92. Demo-mode flag scaffolding.
93. Submission checklist per platform (Devpost, Devfolio, Unstop).
94. Calendar export of the plan (.ics).
95. Online-hackathon mode with time zones for distributed teams.
96. Post-hackathon plan: next 7 days to turn it into a portfolio piece.
97. Multi-day event support with sleep and check-in windows.
98. Mentor-booking reminders with questions prepared.
99. Pace graph: planned vs actual progress.
100. "Panic button": a 15-minute recovery plan when everything breaks.

## E. Pitch & demo (101–125)
101. ✅ 3-minute story skeleton around one real person.
102. ✅ Judge Q&A prep.
103. Slide deck generator (Markdown → reveal.js / PPTX) from the report.
104. Demo script with exact clicks and seeded data.
105. Rehearsal timer with per-section pacing feedback.
106. Speech coach: record the pitch, get filler-word and pace feedback (local Whisper).
107. Demo video storyboard plus captions file.
108. Devpost write-up generator from the report and git log.
109. README generator with a GIF placeholder and quick start.
110. Architecture diagram generator (Mermaid) from the code graph.
111. Impact-number checker: every number needs a source.
112. Emotional hook suggestions from interview quotes.
113. Pitch tone presets: investor, government, NGO, technical.
114. Multilingual pitch versions (Hindi, Kannada) for local juries.
115. "Explain like a judge has 30 seconds" summary.
116. Backup plan cards if the live demo fails.
117. Q&A drill mode: Wren fires random tough questions.
118. Team intro slide from member skills.
119. Sponsor-slide generator per sponsor track.
120. Poster generator for expo-style judging.
121. Social post drafts announcing the project after the event.
122. LinkedIn write-up template that credits teammates.
123. Pitch scoring against the event's actual rubric (paste rubric).
124. Story consistency check between README, deck and video.
125. Accessibility check of slides (contrast, font size).

## F. Judge simulation (126–150)
126. ✅ Six-criteria strict panel with one improvement loop.
127. Custom rubric import (paste the event rubric).
128. Multiple judge personas (technical, business, social, sponsor) with separate scores.
129. Score trajectory across the hackathon (track improvement).
130. "What would make this a 10?" per criterion.
131. Comparison against past winners of the same event.
132. Blind review mode: judge only sees the demo script.
133. Technical depth probe: asks how the hardest part works.
134. Feasibility audit from the repo state.
135. Live repo judging: reads code and tests like real technical judges.
136. Calibrate the judge from real results (log wins and losses).
137. Bias reminder: don't over-reward flashy demos.
138. Judge Q&A transcript simulation.
139. Score uncertainty band.
140. Category-prize targeting advice.
141. "Judge fatigue" simulation: what's remembered after 40 pitches?
142. Peer-review mode for teams at the same event (opt-in).
143. Weakness heatmap across criteria.
144. Auto-generate the improvement task list from the judge's notes.
145. Re-judge after each milestone automatically.
146. Explain-the-score transparency panel.
147. Organiser mode: help hackathon organisers judge fairly.
148. Export the judge report for mentors.
149. Adversarial judge that tries to find dealbreakers.
150. Gamified XP for raising scores.

## G. Second brain & memory (151–175)
151. ✅ BM25 project index with incremental rebuild.
152. ✅ Notes, research reports and external vaults (Basic Memory, Jarvis) included.
153. ✅ graphify graph and report read when present.
154. Optional local embeddings (Ollama nomic-embed) for hybrid search.
155. Git-history awareness: "why was this changed?" from commits.
156. Decision log: record architectural decisions automatically from chats.
157. Team-shared brain via the repo (`.wren/notes` committed).
158. Cross-project memory: lessons from past hackathons resurface.
159. Auto-summaries per folder for faster orientation.
160. Stale-note detection when code changes.
161. Obsidian vault export of research and notes.
162. Personal skills profile (what you're good at) for planning.
163. Bookmark code locations with a name ("auth flow").
164. Session wrap-up command summarising what was done today.
165. Watch mode: re-index on file save.
166. Ignore rules UI for big generated folders.
167. Memory privacy levels (never send folder X to AI).
168. Question history with answers you rated helpful.
169. "Explain this repo to a new teammate" tour.
170. Import Claude/ChatGPT export conversations as notes (local only).
171. Web clipper (browser bookmarklet) into the brain.
172. Image/whiteboard photo notes with OCR.
173. Meeting-note capture from team calls (local Whisper).
174. Brain health dashboard (coverage, staleness).
175. Forgetting: delete notes by topic on request.

## H. Token efficiency (176–200)
176. ✅ Context budget per request.
177. ✅ Only 3–5 specialists loaded per task.
178. Prompt caching hints for providers that support it.
179. Small model for routing, big model for planning (auto-escalation).
180. Response cache keyed by prompt hash.
181. Summarise long sources once, reuse the summary.
182. Diff-only context for code questions about recent changes.
183. Token usage meter per command in the status bar.
184. Daily budget with warnings (protect your Pro limit).
185. Graph-first answers: try graphify neighbourhood before chunks.
186. Compression of code chunks (strip comments and blank lines) when budget is tight.
187. "Cheap mode" toggle for the last hours of a long event.
188. Batch agent prompts where possible.
189. Early-exit when the judge already scores high.
190. Reuse research across team members via cache.
191. Local model fallback when the cloud limit hits.
192. Symbol-only context for "where is X" questions (no LLM call).
193. Answer templates for common questions (deploy, env, git).
194. Token estimate before running a big research job.
195. Per-agent token accounting in the report.
196. Configurable max sources per agent.
197. Stream responses to cut perceived latency.
198. Deduplicate overlapping chunks before sending.
199. Learn which chunks are actually used and down-rank the rest.
200. Offline mode that still answers "where is" and "what's next" questions.

## I. VS Code extension (201–225)
201. ✅ Side panel with Ask, Research, Prompt Pro and Review.
202. ✅ "Show me" arrow plus highlight plus inline note.
203. ✅ Proposals as diffs with Apply / Discard.
204. ✅ Status bar clock.
205. CodeLens "Ask Wren" above functions.
206. Hover explanations for symbols from the brain.
207. Inline "next step" ghost text at milestones.
208. Problems-panel integration for review findings.
209. Quick fix actions for scanner findings.
210. Multi-step "tour": Wren walks you through a flow file by file.
211. Webview research report with collapsible sections.
212. Drag-and-drop files into chat as context.
213. Keyboard shortcut to ask about the selection.
214. Terminal error capture: "explain this error" button.
215. Test failure explainer from the test output.
216. Git commit message suggestions from the diff.
217. Branch-per-feature helper tied to the plan.
218. Live Share-friendly mode for team sessions.
219. Notebook (.ipynb) support.
220. Settings UI for permissions inside VS Code.
221. Marketplace and Open VSX publishing.
222. Cursor / Windsurf / VSCodium compatibility testing.
223. Walkthrough (Getting Started) contribution for new users.
224. Mascot inside the editor as an optional webview overlay.
225. Telemetry-free usage stats shown only to the user.

## J. CLI (226–250)
226. ✅ init, doctor, research, ask, prompt, review, hack, find, remember, specialists, reality, serve, mascot.
227. Rich TUI mode with panels (curses, no deps).
228. Shell completions (bash, zsh, PowerShell).
229. `wren watch` for live re-index and milestone pings.
230. ✅ `wren pitch` to print the pitch script with a timer.
231. `wren deck` to generate slides.
232. `wren submit` checklist.
233. ✅ `wren scout` to list upcoming hackathons matching your interests.
234. `wren team` to manage members and roles.
235. JSON output flag for scripting.
236. Pipe support: `cat PS.pdf | wren research -`.
237. PDF problem-statement ingestion.
238. `wren explain <file>` summaries.
239. `wren todo` from TODO comments plus plan.
240. `wren standup` from git activity.
241. CI mode: `wren review --strict` in GitHub Actions.
242. pre-commit hook installer for the scanner.
243. pipx / uv tool install packaging and PyPI release.
244. Homebrew and winget manifests.
245. `wren upgrade` self-update check.
246. Config profiles (college hackathon vs startup weekend).
247. `wren export` everything for a teammate.
248. `wren clean` cache and index.
249. Colour-blind-safe CLI output.
250. Localised CLI messages.

## K. Mascot (251–275)
_v0.3: Mishti the pixel desktop cat (walk, perch on the active window, drag/throw, pet, laser/yarn/mouse play, test reactions)._
251. ✅ Three characters from one vector file; colour, size and corner customisable.
252. ✅ Drag anywhere, idle bob and blink, "thinking" dots while working.
253. ✅ Chat bubble with Ask, Research, Prompt Pro, Review and Voice.
254. ✅ Walks along the bottom of the screen when idle.
255. ✅ Sits on the active window's title bar.
256. ✅ Mood states tied to the clock (calm → focused → urgent).
257. ✅ Celebrates finished research, passed milestones and passing tests (`wren test`); sulks when tests fail.
258. ✅ Sleeps after 5 idle minutes and wakes when the mouse moves.
259. Points an arrow toward VS Code when a "Show me" fires.
260. Seasonal outfits (community-made vector packs).
261. Accessory shop of free, open vector packs.
262. User-drawn mascots via a simple SVG import.
263. Optional 3D mascot via an open-source image-to-3D model (TripoSR / Hunyuan3D on a free Kaggle GPU) exported to glTF.
264. Lottie animation support.
265. Click-through mode so it never blocks clicks.
266. Multi-monitor awareness.
267. Do-not-disturb during screen sharing or presentations.
268. Speech bubble tips at milestones (one line, dismissable).
269. Pomodoro mode.
270. Mascot reacts to CI status.
271. Team mascots: each member's mascot on a shared status page.
272. Haptic/sound cues (optional, off by default).
273. Electron/Tauri version for Linux transparency.
274. Mobile companion (PWA) showing the clock and alerts.
275. Mascot name and personality customisation (kept respectful and non-dependent).

## L. Voice & multimodal (276–300)
276. ✅ Browser voice input in the web panel.
277. Offline voice via whisper.cpp.
278. Spoken answers via Piper TTS (free, local).
279. Push-to-talk global hotkey.
280. Hindi/Kannada voice queries.
281. Screenshot question: "what's wrong on my screen?" with a vision model.
282. Whiteboard photo → plan.
283. Problem-statement PDF → structured brief.
284. Voice notes saved to the brain.
285. Wake word (opt-in, local only).
286. Read the pitch aloud for rehearsal.
287. Live captions while presenting (local).
288. Voice commands: "start clock", "show me login".
289. Dictate a prompt for Prompt Pro.
290. Meeting mode: summarise a team huddle.
291. Sign-language-friendly visual mode.
292. Image search for UI inspiration (free sources).
293. Diagram from voice description.
294. Audio feedback on pitch pace.
295. Multimodal research (figures from papers).
296. OCR of handwritten notes.
297. Video demo frame analysis for polish tips.
298. Accent-robust speech settings.
299. Noise-robust venue mode.
300. Privacy indicator whenever the mic is on.

## M. Code review & security (301–325)
301. ✅ CodeRabbit CLI integration with graceful fallback.
302. ✅ Built-in scanner (secrets, injection, XSS, TLS, CORS, debug, unsafe deserialisation).
303. Dependency audit (pip-audit / npm audit) when available.
304. Git-history secret scan.
305. SARIF export for GitHub code scanning.
306. Auto-fix proposals for common findings.
307. Security score badge for the README.
308. OWASP Top 10 checklist per web project.
309. Supabase/Firebase rules checker.
310. Exposed-key detector in frontend bundles.
311. Rate-limit and auth middleware suggestions.
312. PentAGI hand-off for deep testing of your own deployed app.
313. License compliance check of dependencies.
314. Docker image scan (Trivy, if installed).
315. Infrastructure-as-code checks.
316. PII detector in logs and seed data.
317. Prompt-injection checks for LLM features.
318. Threat model generator for the architecture.
319. Review only changed files for speed.
320. Review summary in plain English for non-security teammates.
321. Fix-verification re-scan.
322. False-positive feedback learning.
323. Severity tuning per project.
324. Pre-deploy gate in the hackathon plan.
325. Security slide for the pitch.

## N. Team collaboration (326–350)
326. Shared research reports via the repo.
327. Role-aware answers (frontend vs backend member).
328. Team chat bridge (Discord/Telegram bot, free).
329. Handoff notes between sleep shifts.
330. Merge-conflict explainer.
331. "Who's working on what" board from branches.
332. Pair-programming prompts for stuck teammates.
333. Team skill matrix for task assignment.
334. Shared hackathon clock across machines.
335. Vote on angles and features.
336. Mentor-mode read-only link to the report.
337. Integration-checkpoint reminders to everyone.
338. Team retrospective after the event.
339. Onboarding a late-joining teammate in 5 minutes.
340. Shared prompt library.
341. Code ownership map.
342. Async updates digest.
343. Decision voting log.
344. Conflict-free notes (CRDT) for live editing.
345. Remote team presence on the mascot.
346. Team morale check-ins (lightweight, optional).
347. Shared specialist pins per team.
348. Team-level token budget.
349. Export team report for college credit.
350. Cross-team mentoring at the same event (opt-in).

## O. Integrations (351–375)
351. ✅ Claude Code, Ollama, OpenAI-compatible and Anthropic brains.
352. ✅ graphify and CodeRabbit.
353. ✅ MCP server so Claude Code/Cursor can call Wren's research and brain.
354. Jarvis integration (shared vault and Telegram notifications).
355. Basic Memory two-way sync.
356. GitHub Issues/Projects export of the plan.
357. Notion export of the report (when connected).
358. Google Docs export.
359. Devpost/Devfolio submission helpers.
360. Figma link reading for design reviews.
361. Vercel/Netlify deploy status in the status bar.
362. Supabase/PocketBase schema reading.
363. Postman/OpenAPI import for API questions.
364. Jupyter integration for ML hackathons.
365. Arduino/PlatformIO awareness for hardware hackathons.
366. Unity/Godot project awareness for game jams.
367. Telegram bot front-end for phone access.
368. WhatsApp share of the pitch summary (manual share link).
369. Calendar integration for milestones (.ics first).
370. Slack/Discord webhooks for team pings.
371. Zotero export of sources.
372. BibTeX export for academic hackathons.
373. Hugging Face model and dataset search.
374. Replit/Codespaces support.
375. JetBrains plugin (thin client to the same engine).

## P. Website, customizer & accounts (376–400)
376. ✅ Product page with search, dark mode, FAQ, copy buttons and more.
377. ✅ Customizer for mascot, size, colour, corner, brain and pins, exported as config.
378. Optional accounts (GitHub OAuth) with config sync via a free backend.
379. Public gallery of hackathon reports (opt-in).
380. Specialist browser with full playbooks.
381. Reality-rule browser with community votes.
382. Interactive demo (pre-recorded research run) on the homepage.
383. Docs site with guides per track.
384. Changelog page.
385. Showcase of projects built with Wren and their results.
386. Blog: post-mortems of real hackathons.
387. Mascot pack gallery.
388. Localised site (Hindi, Kannada).
389. Accessibility statement.
390. Privacy page explaining local-first design.
391. Download page with OS detection.
392. Video walkthrough.
393. Contributor wall.
394. Status page for free API sources.
395. Hackathon calendar page fed by the scout.
396. Embeddable badge "Planned with Wren".
397. Customizer share links (config in URL hash).
398. PWA install of the website.
399. Live research demo using offline mode in the browser (Pyodide).
400. Sponsor/partner page for colleges.

## Q. Open-source community & growth (401–425)
401. MIT license, CONTRIBUTING.md, CODE_OF_CONDUCT.md.
402. Good-first-issues from this list.
403. Specialist and reality-rule contribution templates.
404. Plugin API for new sources and agents.
405. Theme packs for the panel.
406. College ambassador program.
407. Hackathon organiser partnerships (free tool for participants).
408. Monthly community call.
409. Discord server.
410. Translation community.
411. Leaderboard of contributors by specialist adds.
412. Release notes with GIFs.
413. Reproducible benchmarks (research quality, token use).
414. Public roadmap board.
415. Security policy and disclosure process.
416. Governance doc as maintainers grow.
417. Sponsorship via GitHub Sponsors (optional, never paywalls features).
418. Student hackathon "Wren cup".
419. Case studies with real teams.
420. Academic paper on reality-checked ideation.
421. Workshop kit for college clubs.
422. Starter templates repo.
423. Integration with MLH/Devfolio community programs.
424. YouTube tutorials series.
425. Instagram hook-video series showing real research runs.

## R. Stickiness — why people keep using it (426–450)
426. ✅ Works offline and free, so it never stops working.
427. ✅ Useful outside hackathons (ask, prompt, review, find).
428. Weekly hackathon scout digest tailored to your skills.
429. Portfolio builder from every project Wren touched.
430. Skill growth tracker (what you learned per project).
431. "Win log": record results to calibrate advice.
432. Streaks for shipping, not for app opens (no dark patterns).
433. Lesson cards after each event.
434. Resume bullet generator from real contributions.
435. Interview prep from your own projects (Rederive-style quizzes).
436. College project mode (reports, viva prep).
437. Startup mode after a hackathon win.
438. Fast startup time (< 1 s CLI).
439. Zero-config defaults that just work.
440. Graceful degradation everywhere (no hard failures).
441. Migration-safe config and index versions.
442. Clear upgrade notes.
443. Backup and export of everything.
444. Respectful notifications only.
445. Personal best scores per hackathon type.
446. Shareable report links teams want to send.
447. Templates that save hours on boring parts.
448. Community answers to common errors.
449. Year-in-review of your hackathons.
450. Always-honest output: users trust tools that admit limits.

## S. Specialist library & data (451–475)
451. ✅ 212 specialists across domains, builds, research, pitch, judging, team, tracks and twists.
452. ✅ 40 real-world constraints.
453. Specialist versioning and changelog.
454. Region-specific specialists (Karnataka civic, Kerala disaster, etc.).
455. Specialist quality ratings from users.
456. Auto-suggest new specialists from repeated questions.
457. Specialist tests: expected routing for sample topics.
458. Sponsor-provided specialists (clearly labelled).
459. University-course specialists (VLSI, embedded, ML).
460. Hardware bill-of-materials specialists with price ranges.
461. Dataset-card specialists (what each open dataset is good for).
462. Regulation specialists with citations.
463. Domain glossary for non-experts.
464. Failure-story specialists from post-mortems.
465. Judge-persona specialists by event type.
466. Pitch-pattern specialists by audience.
467. Accessibility specialists by disability.
468. Language specialists (Indic NLP tips).
469. Specialist search by embedding.
470. Import specialists from Markdown repos.
471. Specialist conflict detection.
472. Per-event specialist packs (SIH, MLH, ETHIndia).
473. Specialist analytics: which ones changed outcomes.
474. Offline-first data updates via git pull.
475. JSON schema for specialists and reality rules.

## T. Quality, reliability & privacy (476–500)
476. ✅ Test suite covering engine, server, extension and site sync.
477. ✅ Permission system with 403 guidance.
478. ✅ Local-only API bound to 127.0.0.1 with a token.
479. LangGraph path covered in CI with the optional dependency installed.
480. Windows/macOS/Linux CI matrix.
481. Fuzz tests for parsers.
482. Golden-file tests for reports.
483. Load test of the local server.
484. Crash reporter that writes local logs only.
485. Structured logs with redaction of secrets.
486. Config schema validation with helpful errors.
487. Index corruption recovery.
488. Timeouts and retries everywhere network is involved.
489. Provider health checks with automatic fallback.
490. Signed releases and checksums.
491. SBOM for each release.
492. Reproducible builds of the VSIX.
493. Accessibility testing of the panel and site.
494. Performance budget (index 10k files < 10 s).
495. Memory budget for low-RAM laptops.
496. Data-retention settings for notes and caches.
497. "Panic delete" of all Wren data for a project.
498. Clear docs for what leaves the machine, per provider.
499. Third-party security review before 1.0.
500. A public promise: core features stay free and local, forever.
