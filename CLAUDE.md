# Wren: map for AI agents (read this, not the whole repo)

Stdlib-only Python 3.10+. No new dependencies.

Where things are (open only what the task needs; most files are 300-700 lines, `team.py` is ~2,100):
- `wren/cli.py`: every `wren …` command, thin wrappers.
- Research and judging: `deep.py`, `scout.py`, `sources.py`, `credibility.py`, `decide.py`, `review.py`, `pitch.py`, `report.py`, `hack.py`.
- Brain and LLM: `brain.py` (notes), `llm.py`, `orchestrator.py`, `agents.py`, `promptpro.py`.
- Team mode: `team.py` (plan, claims, status, sync, publish), `team_scenarios.py`, `scaffold_link.py` (Scaffold server bridge).
- Other: `debtsight.py`, `mcp.py` (MCP server), `server.py`, `doctor.py`, `setup.py`.
- Mishti the cat: `pet.py`, `desktop_pet.py`, `mascot*.py`, `pixelcat.py`, `winapi.py`. Skip unless the task is about her.
- Skip unless asked: `site/`, `docs/`, `vscode-extension/`, `wren/data/`, `tools/`, `scripts/`.

Tests: `python3 -m pytest -q tests` (about 40 s). Find a test with `grep -n "def test_" tests/test_wren.py`; don't read the whole file.
After running tests: `git checkout -- vscode-extension/wren.vsix wren/data/wren.vsix && rm -rf .wren` (tests rebuild both files).

Commits: put `[skip ci]` in the message (no GitHub Actions minutes). No AI co-author lines.
