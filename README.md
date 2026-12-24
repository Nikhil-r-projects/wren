<p align="center"><img src="docs/assets/mishti-animated.svg" width="150" alt="Mishti, Wren's pixel-art cat, swishing its tail and blinking"></p>

<h1 align="center">Wren</h1>
<p align="center"><b>The hackathon co-pilot that argues with your idea before the judges do.</b><br>
Deep research → real-world reality check → novel angle → timed plan → pitch → build help with a second brain.<br>
Free · local-first · VS Code + CLI + floating mascot.</p>

---

## Why Wren exists
Most teams lose hackathons for one of two reasons. Either they build something that only works if everyone behaves perfectly, or they build something good and tell a forgettable story. Wren attacks both:

- **Research with receipts.** Papers, repos, discussions and past hackathon projects, each with a credibility score and reasons to trust it.
- **The "backstab" check.** 40 real-world constraints (people ignore rules, only 5% install your app, rewards get gamed, the network drops, DPDP law applies, an incumbent already exists), each paired with what to design instead.
- **An angle competitors miss**, a **plan that fits the clock**, and a **pitch built around one real person**, scored by a strict judge agent that sends weak plans back for another round.
- **While you build:** ask questions about your own code and get **Show me** buttons that open the file and point at the line. **Prompt Pro** turns rough ideas into professional prompts. **Review** runs CodeRabbit plus a built-in vulnerability scanner.

Read [docs/WHY-TOOLS-DIE.md](docs/WHY-TOOLS-DIE.md) for the research behind the design.

## Install — one command
It shows the terms once. Say **yes** and it sets everything up: AI brain detection, permissions, Claude Code and Cursor MCP,
the VS Code extension, your project's second brain, the team pre-push check, and Mishti at login. Nothing paid.

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/Nikhil-r-projects/wren/main/scripts/install.ps1 | iex
```
```bash
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/Nikhil-r-projects/wren/main/scripts/install.sh | sh
# or, from a clone
pip install -e . && wren setup
```
`wren uninstall` undoes it (autostart, MCP registrations, permissions). Your project files are never touched.
_(While the repo is private, the one-liners need you to be signed in to GitHub; use the clone route.)_

**VS Code:** `wren install-vscode`, or Extensions → ⋯ → *Install from VSIX* → `vscode-extension/wren.vsix`.
Rebuild the VSIX any time with `python tools/build_vsix.py` (no npm needed).

### Pick a brain (all free options work)
| Brain | How | Notes |
|---|---|---|
| **Claude Code** | install Claude Code and log in | uses your existing plan; auto-detected |
| **Ollama** | `ollama pull qwen2.5:3b` | fully local, about 2–3 GB RAM |
| **OpenAI-compatible** | `wren config set provider openai`, `wren config set base_url https://api.groq.com/openai/v1`, key in `WREN_API_KEY` | Groq, OpenRouter, Gemini, LM Studio… |
| **Anthropic API** | `provider anthropic` + key in env | |
| **Offline** | `provider offline` | rule-based. Research, reality check, plan and "where is" still work |

Keys are read from environment variables and never written to disk.

## Mishti's menu
Click the cat. A small box opens: **Open chatbot · Deep research · Pick the winning idea · Prompt Pro · Review my code ·
Team check · Open dashboard · More** — and last, **Let's play** (laser, yarn ball, toy mouse, treat, nap). Drag to throw her,
wiggle the mouse over her to pet. Same menu on the website's play page.

## Deep research that holds up
`wren research "<problem statement>"` now reads **100+ papers and 50+ other sources** before answering:
OpenAlex, Crossref, arXiv, Europe PMC, Semantic Scholar and DBLP for papers; GitHub, Hacker News, Stack Exchange,
Wikipedia, GDELT news and Devpost for practice. Duplicates across indexes are merged, **retracted papers are vetoed**,
each source gets a credibility score with reasons, and claims are pulled into an **evidence ledger** with `[S#]` ids.
The report says honestly whether the targets were met and which sources failed. Polite per-host rate limits follow each
API's 2026 rules (OpenAlex daily budget, Crossref polite pool, arXiv 1 req/3 s). A free OpenAlex key (email only) raises
the budget: `wren config set research.openalex_key <key>`.

## Pick the winning idea
`wren decide "<topic>" "idea A; idea B; idea C" [--rubric hackathon|corporate|sih]` scores each idea against the rubric
that event type actually uses, lists **what is certain** (claims two credible sources agree on) and **what is still
uncertain**, maps assumptions by risk with a ≤2-hour test for each, runs a premortem, and names who already does it.
If an AI brain writes the summary, every `[S#]` it cites is checked against the ledger and invented ones are removed.
The research behind this: [docs/RESEARCH-WINNING.md](docs/RESEARCH-WINNING.md).

## Team mode (4–5 people, one repo that still runs)
```bash
wren team init "Citizens report potholes on a city map" --members "Asha:frontend,Ravi:backend,Meera:ml,Kiran:pitch"
```
Writes `TEAM.md`, `.github/CODEOWNERS`, `.env.example`, one API contract (`.wren-team/contract.ts`, `contract.py`,
`openapi.yaml`, mocks) with fixed conventions (snake_case JSON, ISO dates, one error shape, cursor pagination), and a
**step-by-step procedure per person** with exact file and function names (`listReports()` ↔ `list_reports()`).
It also adds a team section to `AGENTS.md`/`CLAUDE.md` and MCP tools (`team_context`, `team_feature`, `team_check`)
so **every teammate's AI agent works from the same contract**.

| Command | What it does |
|---|---|
| `wren team check` | Finds what breaks at merge: renamed endpoints, client calls not in the contract, `userId` vs `user_id`, env vars missing from `.env.example`, committed `.env`, two lockfiles, port clashes, duplicate functions across modules, edits in someone else's module, stale branches. Says **who** must fix **what**, with file:line. Runs as a pre-push hook. |
| `wren team feature "add comments on reports"` | Turns one person's idea into an additive contract change and concrete tasks for the backend/frontend/ML/pitch owners, delivered via the team feed in git. |
| `wren team join --me Ravi --agent "Copilot"` | Once after cloning: who you are, which AI agent you use, and git set up so team files never conflict. |
| `wren team board` | Who is doing what right now, who is idle, what's overdue with nobody on it, and the must-haves. |
| `wren team claim re-2` (or `"what I'm starting"`) | Say you're starting something. Pushed to main at once; refused if a teammate already claimed the same or similar work. |
| `wren team prompt` | A ready brief for **your** AI agent: your task, your folders, the contract, and what teammates are on right now. Also the `team_prompt` MCP tool. |
| `wren team assign Meera "record the restart clip"` | The lead hands out work; it lands in their tasks, board and prompt. |
| `wren team done re-2` | Marks it done in your own status file and shares it. |
| `wren team sync --me Ravi` | Pull, rebuild the generated files, then show what's new for you and your next tasks. |
| `wren team announce "…" --to backend` | Tell a role or person about a change. |
| `wren team scenarios` | The 36 scenarios Wren handles (hackathon and company). |

**Agent projects** (an AI-agent team doing a chore unattended, e.g. overnight):
```bash
wren team init "Overnight agents that fix flaky tests" --stack agents --hours 144 \
  --members "Perry:agents,Asha:integrations,Ravi:reliability,Meera:pitch" \
  --must "quality gate passing on main, 6 hours unattended with a log, pull-the-plug restart test, video under 3 min"
```
The contract becomes the `Job` the agents hand each other, a JSON-lines run log and checkpoints; every must-have gets
one owner (`"what@Name"` to choose). Every change, message and status is its own file in `.wren-team/`, so four people
pushing in the same hour don't conflict.

**One board for people and their AI agents.** Every task moves To do → In progress → In review → Done, and the
timeline in `.wren-team/activity.jsonl` shows who did what — a teammate or the agent working for them.

| Command | What it does |
|---|---|
| `wren team board` | The shared board, with who (or which agent) holds each task. |
| `wren team claim be-2 --agent "Claude Code"` | Claim a task before starting, so nobody does it twice. The owner is told. |
| `wren team post "stubs return mocks" --channel backend` | A short progress update in a channel. |
| `wren team comment be-2 "check the 404 shape"` | Comment on a task; the owner and whoever holds it are told. |
| `wren team review be-2 "all routes stubbed"` | Hand it over for review. **Agents stop here** — only a person runs `wren team done`. |
| `wren team activity` | The timeline. Also in the web panel's **Team** tab, where you can mark reviewed work done or send it back. |

AI agents get the same moves over MCP (`team_board`, `team_claim`, `team_post`, `team_comment`, `team_review`,
`team_activity`), and `AGENTS.md` tells them to claim first and finish at review. Idea credit: ProBu
("your team and AI, on the same page").

## Groups — a leader, admins and invite links

Every Wren team is a **group**, for a hackathon or an ongoing project (with an optional deadline the clock counts
down in days). It works like a WhatsApp group:

| Who | Can |
|---|---|
| **Leader** (whoever created it) | everything below, plus dismiss admins, remove admins, hand leadership to someone else |
| **Admin** | add people, share or reset the invite link, approve join requests, remove members, make admins, change rules |
| **Member** | claim and review tasks, chat, read docs, and whatever the rules below allow |

Rules the admins set: who can edit group info, add members, post in #general (only admins = announcements),
create tasks, and use Ask Wren; and whether new people need approval. When the leader leaves, they pick a new
leader, or the longest-standing admin takes over (then the longest-standing member). Removed or departed
members' keys stop working at once and their in-progress tasks go back to To do.

```bash
wren group create "JalSentinel" --me Nikhil                 # or create it in the app
wren group create "RAS club app" --me Nikhil --kind project --deadline 2027-03-15
wren group info | invite [--reset] | add Kushal | admin Malay | unadmin Malay | leader Malay | remove Meer | leave
wren group rules send_general=admins approve_joins=on
```

Each teammate joins from the invite link on their own phone or laptop and gets **their own key**, so the server
knows who is asking and enforces the rules. The laptop running Wren keeps its master key; it never goes into a
link. Names, ranks and rules live in `.wren-team/group.json` (commit it); keys and the invite code stay in
`~/.wren/groups/` on the leader's laptop.

## The Wren app — laptop and phone

```bash
wren app                # opens on this laptop
wren app --lan          # phones on the same Wi-Fi join with the group's invite link (QR code in Group info)
wren app --tunnel       # https link for phones anywhere, installable like an app (needs free cloudflared)
```

One page for the whole team, with the hackathon clock as a tape measure across the top:

- **Today**: your next task with one-tap Claim / Send for review, what's waiting on you, who's on what.
- **Board**: To do → In progress → In review → Done. Drag on the laptop, swipe on the phone. Agents can send
  work for review; only a person marks it done.
- **Chat**: channels per role (#general, #backend, …). Agent progress notes land here too.
- **Docs**: TEAM.md, everyone's task list, the feed and `docs/` — read-only, nothing else in the repo is exposed.
- **Canvas**: the project as cards and connections, drawn by Wren itself (no one drags boxes around).
  **Contract** (opens first): every endpoint in the team's API contract, in the column that says where it stands:
  planned, being built (an open task mentions it), built (an agent's commit declared it) or clash (a reported
  conflict names it, or two people declared it). Each card says who owns it, who calls it and which tasks touch it.
  **Team**: people, the folders they own, and whose code they rely on. **Code**: each person's files and what they
  declare; an arrow means a file uses a teammate's endpoint, function, type or table (found in commits by the agent
  hook). **Work**: tasks by status. Pan, zoom, pinch, drag cards (kept per device), click a card for its
  connections, search, full screen, copy as Mermaid, download as SVG. No AI call, so it's free and the same for everyone.
- **Group**: members and ranks, invite QR, join requests, rules, edit info, leave or hand over leadership.
- **Ask Wren**: questions about your code; on the laptop, answers open the file in VS Code.
- **Mishti** (laptop only): sits on the tape at "now", walks along as time passes, purrs when a task is done,
  sits up when something needs review, naps when the team goes quiet. Click to pet her.

**Profiles and workspaces (online app).** One person, many groups. The first time you create or join a group you
get a profile automatically; every group you join after that is added to it. The switcher at the top of the
sidebar (or **Switch** on a phone) lists each group with what's waiting for you there. Your profile (name, status,
bio, skills, GitHub, colour) is what teammates see in every group, never which other groups you're in. To open all
your groups on another device, **Profile → Get a sign-in code** and enter it there.

Install it: Chrome/Edge menu, then **Install app** on the laptop; **Add to Home screen** on Android; Safari, Share, then
**Add to Home Screen** on iPhone. Without a running engine the app opens a demo team, so anyone can try it.

Safety: the page's files are public, but every API call needs a key: the laptop's master key, or a member's
personal key that only reaches the team and group endpoints (never review, proposals or VS Code). `--lan` only
answers on your Wi-Fi address; unknown hosts get 403. Docs serves only the listed markdown.
Plain `http` on Wi-Fi is fine at a hackathon table; use `--tunnel` for https.

## DebtSight — technical debt, whole repo
`wren debt` (or Mishti → Tech-debt scan) scans every file: complexity, nesting and long functions per language,
copy-paste across files, risky calls (eval/exec, pickle, SQL built from strings, TLS off, hard-coded keys — redacted),
**real dependency advisories from OSV.dev** (free, no key), tests and **measured** coverage when a report exists, and
hotspots (complex files that keep changing in git). Each item has `file:line`, severity and fix effort; the report
also comes as HTML, JSON and SARIF (GitHub code scanning). `wren debt --fail-on high` is a CI gate;
`.debtsightignore` skips generated folders; `--explain` asks your AI brain what to fix first.
Ported from **DebtSight in [Co-DNA](https://github.com/RohanNK86/Co-DNA_FullProject)** — same scoring formulas,
plus whole-repo scanning, real advisories instead of simulated ones, and honest coverage.

## Scaffold — the always-on team server
[Scaffold](https://github.com/Nikhil-r-projects/wren_close_team_connector-scaffold-) gives every teammate's AI agent
the team's live tasks, decisions and API contracts over MCP, and reports real diffs back. Wren's team mode works
from git alone; connect the two when your team runs a Scaffold engine:
```bash
wren team connect --engine https://<engine> --project <scaffold project id>   # writes .scaffold/project.json
wren team push      # contracts, conventions decision and per-person tasks → Scaffold (idempotent)
wren team pull      # next action, conflicts, who is doing what
```
Token: `SCAFFOLD_TOKEN` (a PAT from the Scaffold dashboard) or the one `scaffold init` stored. `wren team feature`
pushes its contract change to Scaffold automatically when connected.

## Use it
```bash
wren research "Reduce traffic signal violations in Bengaluru" --hours 24 --team 4
wren hack start 24                       # hackathon clock: CLI, status bar, mascot
wren ask where is the login handled      # answers with file:line → Show me
wren find renderLeaderboard              # instant symbol lookup, no AI needed
wren prompt add a leaderboard of top reporters --copy
wren review                              # CodeRabbit (if installed) + built-in scanner
wren remember "judges here care about offline mode"
wren mascot                              # floating bird / owl / cat
wren specialists pitch                   # browse the 212 specialist playbooks
wren reality farmers app                 # real-world constraints for a topic
```
Reports land in `.wren/research/` and become part of the project's second brain.

### Use Wren inside Claude Code, Cursor or any MCP agent
```bash
claude mcp add wren -- wren mcp        # Claude Code (works on a Pro plan)
```
Your agent gets 9 tools: `wren_context` (token-light project chunks with file:line), `wren_find`, `wren_research`,
`wren_reality`, `wren_specialists`, `wren_prompt`, `wren_review`, `wren_hack_status` and `wren_remember`. Inside an
agent, the agent is the brain, so these tools never call another model: no recursion and no extra cost.

### Mishti, your desktop cat
```bash
wren mascot              # Mishti appears on your taskbar (wren mascot --vector for the older vector mascot)
```
An original pixel-art cat (generated by `wren/pixelcat.py` from a small rig, MIT like everything else):

- walks along the taskbar, sits, grooms, stretches, meows and naps
- **hops onto the top of the window you're using** (Windows) and falls off when you move or close it
- **drag it by the scruff and throw it**; it dangles, flies and lands
- **pet it** by wiggling the mouse over it, and hearts float up
- right-click → **Play**: laser pointer, yarn ball or toy mouse (drag and throw the toys). Mishti chases them, leaps up onto windows after them and jumps down again. Also Treat, Nap, Size (2–6×), Hide
- **double-click** opens Wren chat (ask, research, Prompt Pro, review, voice)
- **reacts to Wren**: types on a laptop while Wren researches, cheers finished research, nudges you every minute in the final hour, and naps when you step away

Try it in the browser first: `site/play.html` (the same brain, ported to JavaScript and tested against the Python one).

### More hackathon tools
```bash
wren test -- npm test           # run your tests: Mishti cheers a pass and sulks at a failure
wren mood happy                 # make Mishti react from any script or git hook
wren pitch --minutes 3          # rehearse section by section; Mishti gets alert in the last 15 s
wren scout healthcare           # open Devpost hackathons ranked for your skills
wren scout --weekly             # how to run it every Monday (saved into the second brain)
```

## Permissions and safety
`wren init` asks once. Change them any time with `wren permissions grant|revoke <name>`.

| Permission | What it allows |
|---|---|
| `read_project` | index files in the open project (skips `node_modules`, `.env`, build folders, anything in `.wrenignore`) |
| `send_to_ai` | send small relevant chunks to the brain you chose |
| `web_research` | query free public sources |
| `run_coderabbit` | run the CodeRabbit CLI on review |
| `write_proposals` | write suggested edits to `.wren/proposals/`; **never your files directly** |
| `microphone` | voice in the web panel (the browser asks too) |

The local API listens on 127.0.0.1 only and needs the token in `~/.wren/token`. Edits always go through a VS Code diff and your **Apply** click.

## CodeRabbit
Install the CLI (`curl -fsSL https://cli.coderabbit.ai/install.sh | sh`, Windows: `irm https://cli.coderabbit.ai/install.ps1 | iex`), run `coderabbit auth login`, then `wren permissions grant run_coderabbit`. The free plan allows CLI reviews with hourly limits and is free for open-source repos. When the limit hits, Wren tells you and still runs its own scanner.

## Customize
Open `site/customize.html` (or the hosted site). Choose a character, colour, size (48–160 px), corner, brain and pinned specialists, export `wren.config.json`, then run `wren config import wren.config.json`.

## Project layout
```
wren/            engine (stdlib only): agents, orchestrator, brain, sources, review, server, CLI, mascot
wren/data/       playbooks.txt (212) · reality.txt (40) · mascots.json · hud.html
vscode-extension/ plain-JS extension (no build step) + prebuilt wren.vsix
site/            product page + customizer (built by tools/build_site.py)
docs/            DESIGN.md · WHY-TOOLS-DIE.md
IDEAS.md         500 ideas / roadmap
tests/           python -m unittest discover tests
```

## Honest status (v0.4)
- ✅ 119 Python tests + extension/pet smoke tests. Deep research, decide and team mode are tested against a fake internet
  covering every API, and team mode against a real git repo with planted integration breaks.
- ⚠️ From the build sandbox only GitHub was reachable live; the other APIs were checked against their 2026 docs and live
  calls made from a browser. Semantic Scholar's anonymous pool often returns 429 — Wren skips it after one failure.
- ⚠️ Team check uses pattern matching (FastAPI/Flask/Express/Next.js routes, fetch/axios calls). It will miss routes built
  dynamically; treat it as a strong net, not a proof.
- ⚠️ `wren decide` scores are heuristics grounded in published rubrics, not a trained predictor of winning — no study of
  what predicts winning exists. Use it to find the riskiest assumption fast.

### Earlier status (v0.1–0.3)
- ✅ 38 tests pass in CI on Windows, macOS and Linux (Python 3.10 and 3.12): engine, research graph with judge loop, brain, scanner, local API, VS Code extension (against a mocked VS Code), VSIX packaging, site.
- ✅ Live-tested against GitHub search. arXiv, OpenAlex, Semantic Scholar, HN and Devpost parsers are tested with fixtures. The Devpost search endpoint is unofficial, so it's best-effort.
- ⚠️ Not yet run end to end with a real AI brain. The AI path is tested with a fake model, and a failing brain degrades to offline output. Run `wren doctor` and a first research to confirm on your machine.
- ✅ The MCP server is tested over real stdio (handshake, tools, errors).
- ✅ Mishti's real desktop window is opened, dragged, thrown, played with and closed in CI on Windows and macOS. Its brain is tested in Python and JavaScript.
- ✅ The LangGraph path is verified in CI (separate job with `langgraph` installed). Without it, the built-in runner takes over.
- ⚠️ Perching on the active window is Windows-only for now. On macOS and Linux, Mishti stays on the taskbar line, and most Linux desktops show it on a dark square (Tk can't do transparency there).
- ⚠️ `wren scout` uses Devpost's public JSON (unofficial, best-effort). It's tested with fixtures.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md) and pick anything from [IDEAS.md](IDEAS.md). Adding a specialist or reality rule is a plain-text edit.

MIT © Wren contributors
