# Why tools like this die — and what Wren does about each one

Research done before writing a line of code (Dec 2026).

## What the evidence says

1. **Open-source projects fail for a short list of repeated reasons.** Coelho & Valente
   ("Why Modern Open Source Projects Fail", FSE 2017) surveyed maintainers of dead
   GitHub projects and found nine reasons. The top ones: the project was *usurped by a
   competitor*, became *obsolete*, the author *lost time or interest*, it was built on
   *outdated technology*, and it had *low maintainability*.
2. **Users abandon dependencies they can't trust to stay alive.** Miller, Kästner &
   Vasilescu ("We Feel Like We're Winging It", FSE 2023) interviewed 33 developers.
   People quietly stop using tools whose maintainers vanish, and they find out too late.
3. **Hackathon-assistant tools in particular are built for one demo.** HackRadar,
   HackMentor AI, Gradient Coach, CodeLynx, Judgy and HackBuddy are all
   "AI hackathon co-pilots" built *during* a hackathon. Almost none were touched after
   judging. Their own READMEs show the pattern: a single event, a paid API key
   (GPT-4 Vision, $400 of tokens), a hosted backend that later went offline.
4. **AI tools die when they cost money nobody wants to keep paying.** Students drop
   tools the week the free credits run out.
5. **Developer tools die when they add friction.** If you have to leave the editor,
   copy-paste context, or re-explain your project every time, you stop opening the tool.

## Design rules that follow from this

| Why tools die | Wren's rule |
|---|---|
| Needs a paid API / hosted server that disappears | Runs **100 % locally**. The brain is *your* choice: Claude Code on a Pro plan, Ollama, any OpenAI-compatible key, or **offline mode**, which still works with no AI at all. |
| Built for one demo | Every feature is something you need at **every** hackathon *and* in ordinary project work (research, plan, review, prompt, "where is this?"). |
| You must re-explain your project each time | **Second brain**: project index + notes + graphify graph, fed to the model in small chunks under a token budget. |
| Leaving the editor | Lives where you already are: VS Code panel, CLI, and a floating mascot over any app. |
| Heavy dependencies rot | Engine is **Python standard library only**. LangGraph is used *if installed*, with a built-in fallback that runs the same graph. VS Code extension is plain JavaScript with no build step. |
| "Usurped by a competitor" | Plug in the best tools instead of competing with them (CodeRabbit, graphify, Claude Code, Ollama). |
| Low maintainability | Small modules, a test suite, data (playbooks, reality rules, mascots) kept separate from code so contributors can add to it without touching logic. |
| Silent abandonment | `wren doctor` tells you exactly what works and what doesn't, so nothing fails quietly. |
| Trust and safety | The engine never edits your files. It writes *proposals*; you press **Show me** and **Apply** in VS Code. Permissions are asked once in `wren init` and stored in plain JSON. |

## The hackathon-specific failure: losing to a better story

From the JetBrains "notes from the judging table" (2026): *a strong project with a
confusing demo loses to a simpler project the judges understand.* That's why Wren has
a **Judge** agent that scores your plan like a panel would and sends it back for
another round when the story is weak, plus a **Pitch** agent focused on the human
moment judges remember.
