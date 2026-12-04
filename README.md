<p align="center"><img src="docs/assets/wren-animated.svg" width="140" alt="Wren, the mascot: a small orange wren that blinks and flicks its tail"></p>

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

## Install
Requires Python 3.10+. No other dependencies.

```bash
git clone https://github.com/Nikhil-r-projects/wren
cd wren
pip install -e .            # optional extras: pip install -e ".[langgraph]"
wren init                   # choose a brain + grant permissions (asked once)
wren doctor                 # shows exactly what works and what doesn't
```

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

### The mascot has moods
| Mood | When |
|---|---|
| 🟠 idle | breathes, blinks, flicks its tail, tilts its head, and its eyes follow your cursor |
| ⚙️ working | Wren is answering or researching |
| ✨ happy | a research run finished or a hackathon milestone passed |
| ❗ alert | a nudge every minute in the final hour |
| 💤 asleep | no mouse movement for 5 minutes (wakes when you move) |

The same engine draws the desktop mascot (Tk), the website (JS twin, checked against Python by a parity test) and the animated logo (pure SVG, no JavaScript).

## How it works
```
           ┌──────────── CLI ────────────┐
VS Code ──▶│  local engine 127.0.0.1:7373 │◀── floating mascot / web panel (voice)
           └──────────────┬───────────────┘
   understand → scout → skeptic → novelty → architect → pitch → judge ─┐
                                    ▲_______ weak score, one retry ____┘
   ▲ 212 specialists (3–5 loaded per task)   ▲ 40 reality rules
   ▲ second brain: BM25 chunks + notes + graphify graph, under a token budget
```
- **Orchestration:** LangGraph `StateGraph` when installed; otherwise a built-in runner with the same API (`wren/orchestrator.py`).
- **Why 8 agents instead of 200:** 200 live agents would multiply token cost and fail on coordination. The 200+ specialists are playbooks the router injects only when relevant.
- **Token saving:** retrieval is capped by `context_budget_tokens` (default 1800). If you run [graphify](https://github.com/safishamsi/graphify) (`uv tool install graphifyy && graphify .`), Wren reads `graphify-out/` first.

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

## Honest status (v0.1)
- ✅ 38 tests pass in CI on Windows, macOS and Linux (Python 3.10 and 3.12): engine, research graph with judge loop, brain, scanner, local API, VS Code extension (against a mocked VS Code), VSIX packaging, site.
- ✅ Live-tested against GitHub search. arXiv, OpenAlex, Semantic Scholar, HN and Devpost parsers are tested with fixtures. The Devpost search endpoint is unofficial, so it's best-effort.
- ⚠️ Not yet run end to end with a real AI brain. The AI path is tested with a fake model, and a failing brain degrades to offline output. Run `wren doctor` and a first research to confirm on your machine.
- ✅ The MCP server is tested over real stdio (handshake, tools, errors).
- ✅ The desktop mascot window is opened, animated and closed for real in CI on Windows and macOS.
- ✅ The LangGraph path is verified in CI (separate job with `langgraph` installed). Without it, the built-in runner takes over.
- ⚠️ On most Linux desktops the mascot shows on a dark square (Tk can't do transparency there).

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md) and pick anything from [IDEAS.md](IDEAS.md). Adding a specialist or reality rule is a plain-text edit.

MIT © Wren contributors
