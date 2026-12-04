# Wren — design

## Intent
A hackathon co-pilot you keep using. You give it a problem statement or a track. It
researches what already exists (papers, repos, discussions), attacks the idea the way
the real world will (people who don't follow rules, users who drop off, bad actors,
no money, bad connectivity), finds a credible and novel angle, and turns it into a
timed build plan and an emotional pitch. While you build, it knows your project
through a second brain and answers from inside VS Code, the terminal, or a small
mascot floating on your screen.

## Goals
- One place for the whole hackathon: research → plan → build help → review → pitch.
- Works with no money: Claude Code on Pro, Ollama, BYO key, or fully offline.
- Doesn't burn tokens: retrieval in small chunks under a budget, plus graphify when present.
- Answers point at real code: every `file:line` becomes a **Show me** button.
- Never edits your code without your click.

## Non-goals (v1)
- Hosted accounts or a cloud server. The customizer on the website exports a config file instead.
- Generating 3D models with paid services. Mascots are vector characters drawn from one JSON file.
- Real phone calls or auto-messaging.

## Anti-goals (failure even if it "works")
- An agent swarm that eats your Pro limit in one research run.
- Idealistic plans that assume everyone will use the app correctly.
- Sources cited without saying why they deserve trust.

## Approaches considered
1. **Python engine + thin clients** (chosen). Standard-library engine with a local
   HTTP API on 127.0.0.1. The CLI, VS Code extension and mascot are thin clients.
   One brain, three faces. Easy to install and easy to keep alive.
2. TypeScript everything (LangGraph.js in the extension). Rejected: the mascot and CLI
   would need a separate runtime, and the extension would need a build pipeline and
   node_modules that rot.
3. Electron desktop app. Rejected: about 150 MB, heavy RAM on a 16 GB laptop, and it
   duplicates VS Code.

## "200 agents" → 8 agents + 200 specialists
Two hundred live agents would cost about 200× the tokens and fail on coordination.
Instead there are **8 agents** in a LangGraph-style graph:

`understand → scout → skeptic → novelty → architect → pitch → judge → (loop once if weak) → report`

They draw on a library of **200 specialist playbooks** (domain experts, build
recipes, pitch and judging patterns). For each task the router loads only the top
3–5 playbooks into the prompt.

## Components
| Part | File(s) |
|---|---|
| LLM providers (claude-code, ollama, openai-compatible, anthropic, offline) | `wren/llm.py` |
| Free research sources (arXiv, OpenAlex, Semantic Scholar, GitHub, HN, Devpost) | `wren/sources.py` |
| Credibility scoring ("why this holds up in real life") | `wren/credibility.py` |
| Real-world constraint library (the "backstab" check) | `wren/data/reality.txt`, `wren/reality.py` |
| Specialist playbooks | `wren/data/playbooks.txt`, `wren/playbooks.py` |
| Second brain + chunked context + graphify | `wren/brain.py` |
| Agents + orchestration | `wren/agents.py`, `wren/orchestrator.py` |
| Prompt Pro (professional prompt builder) | `wren/promptpro.py` |
| Review (CodeRabbit CLI or built-in scanner) | `wren/review.py` |
| Hackathon clock | `wren/hack.py` |
| Local API + web panel with mic | `wren/server.py` |
| CLI | `wren/cli.py` |
| Floating mascot | `wren/mascot.py`, `wren/mascot_model.py`, `wren/data/mascots.json` |
| VS Code extension | `vscode-extension/` |
| Product site + customizer | `site/` |

## Permissions
`wren init` asks once and stores the answers in `~/.wren/config.json`:
read project files · send small chunks to your chosen AI · web research · run
CodeRabbit · write proposals to `.wren/` · microphone (browser panel only).
The engine refuses anything not granted.

## Left to the builder / future
Accounts and sync, a marketplace for playbooks, a team mode. See `IDEAS.md`.
