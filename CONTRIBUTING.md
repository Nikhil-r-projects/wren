# Contributing to Wren

Thanks for helping. Wren stays alive by staying simple, so please follow these rules:

1. **Engine is standard-library Python.** Optional features may use optional packages, but must degrade gracefully when they're missing.
2. **Every network call can fail.** Catch it, report it, keep going.
3. **Never edit user files directly.** Write proposals.
4. **No paid service is ever required.**

## Easy first contributions
- Add a specialist to `wren/data/playbooks.txt` (`## id | category | keywords` then 2–4 `- ` lines).
- Add a real-world constraint to `wren/data/reality.txt` (`R:` behaviour, `D:` design answer).
- Add a mascot to `wren/data/mascots.json` (vector shapes in a 100×100 box).
- Pick an idea from `IDEAS.md`.

## Dev loop
```bash
python -m unittest discover tests      # must pass
python tools/build_site.py             # after changing site/_src or data
python tools/build_vsix.py             # after changing vscode-extension/
```
