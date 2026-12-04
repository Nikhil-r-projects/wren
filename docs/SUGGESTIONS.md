# 20 big suggestions to make Wren a competition-winner's tool

Each one comes from the research in [RESEARCH-WINNING.md](RESEARCH-WINNING.md): what judges score, why projects
die, and why team integrations break. ✅ = built in v0.4 · 🔜 = next.

## Zero-friction start
1. ✅ **One command, one question.** `wren setup` (or the one-line installer) shows the terms once; on "yes" it detects the AI brain, grants permissions, registers MCP with Claude Code and Cursor, installs the VS Code extension, indexes the project, installs the team pre-push check and starts Mishti at login. `wren uninstall` reverses it.
2. ✅ **Everything from the cat.** Click Mishti: chatbot, deep research, pick the winner, Prompt Pro, review, team check, dashboard — and *Let's play* last. No commands to remember during a hackathon.
3. 🔜 **Venue mode.** Before the event, `wren prepare "<track>"` pre-fetches research for every listed problem statement into the cache so bad venue Wi-Fi doesn't matter (the cache already serves stale results when offline).

## Research that judges trust
4. ✅ **100+ papers and 50+ other sources before any answer**, merged across six scholarly indexes, credibility-scored, retractions vetoed, with an honest coverage line when targets aren't met.
5. ✅ **Evidence ledger.** Every claim carries `[S#]` → source, year, credibility, stance (for or against).
6. ✅ **Fabricated-citation guard.** AI summaries can only cite ledger ids; invented ones are removed and reported.
7. 🔜 **Citation traversal.** Follow forward and backward citations of the 10 strongest papers (OpenAlex `referenced_works`), the step PaperQA2 and OpenScholar use to find what keyword search misses.
8. 🔜 **Contradiction finder.** Pair "for" and "against" claims on the same theme and show them side by side, so the team sees the debate before a judge raises it.

## Picking the winning idea
9. ✅ **Rubric presets** for student hackathons, corporate challenges and Smart India Hackathon (where the problem owner is the real customer).
10. ✅ **Certainties vs uncertainties.** Corroborated claims (two credible sources) are kept apart from contested or unproven ones.
11. ✅ **Assumption map + 2-hour tests.** The riskiest assumption comes first, with the cheapest test to run before coding.
12. ✅ **Premortem.** "It's demo day and we lost — why?", built from the evidence plus Wren's real-world reality rules.
13. 🔜 **One-sentence gate.** No `wren hack start` until the team agrees on a one-sentence "what it is"; it becomes the pitch opener and the README's first line.

## Teams that merge cleanly
14. ✅ **Hour-1 contract.** Owners, CODEOWNERS, an API contract with fixed conventions, shared types, mocks and `.env.example`, generated in seconds.
15. ✅ **Per-person procedures** with exact file and function names, so four people (and their four AI agents) build matching halves.
16. ✅ **Drift check at every push.** Renamed endpoints, unknown calls, casing, env vars, secrets, lockfiles, ports, duplicates, cross-module edits and stale branches — each with who must fix it.
17. ✅ **Change propagation.** `wren team feature` turns one person's idea into contract changes and tasks for every affected owner, via a feed that lives in git.
18. ✅ **Agents on the same page.** An `AGENTS.md`/`CLAUDE.md` team section plus MCP `team_context` / `team_feature`, so Claude Code, Cursor and friends read the contract before writing code.

## Finishing strong
19. 🔜 **Halfway alarm.** At 40% of the clock, Mishti asks "does the core flow run end to end?" and runs `wren team check`. Judges' notes say a demo that runs separates teams most.
20. 🔜 **After the hackathon.** Winning teams that keep going had stakeholders, skill diversity and an intention to reach users (Nolte et al.). A `wren continue` checklist: pilot partner, issues for the next 2 weeks, deploy that stays up.
