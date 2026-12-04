# Wren — Hackathon Co-pilot for VS Code

Research a problem statement, stress-test it against how people actually behave, get a timed build plan and a pitch, then build with a co-pilot that knows your project.

- **Research**: papers (arXiv, OpenAlex, Semantic Scholar), repos, Hacker News and past Devpost projects, each with a credibility score and reasons to trust it.
- **Reality check**: 40 real-world constraints (partial adoption, rule-breaking, bad actors, connectivity, law) applied to your idea.
- **Ask**: answers grounded in your code, with **Show me** buttons that open the file and point an arrow at the line.
- **Prompt Pro**: turns a rough idea into a professional prompt with exact file references.
- **Review**: CodeRabbit CLI (if installed) plus a built-in vulnerability scanner.
- **Hackathon clock** in the status bar.

Needs the Wren engine (Python 3.10+): clone the repo, `pip install -e .`, `wren init`. The extension starts the engine for you.
