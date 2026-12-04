#!/usr/bin/env sh
# Wren one-line install (macOS / Linux):
#   curl -fsSL https://raw.githubusercontent.com/Nikhil-r-projects/wren/main/scripts/install.sh | sh
# Installs Wren with pipx (or pip --user), then runs `wren setup`, which shows the terms once and configures everything.
set -e
REPO="git+https://github.com/Nikhil-r-projects/wren"
PY=$(command -v python3 || command -v python || true)
[ -z "$PY" ] && { echo "Python 3.10+ is needed: https://www.python.org/downloads/"; exit 1; }
if command -v pipx >/dev/null 2>&1; then pipx install --force "$REPO"
else "$PY" -m pip install --user --upgrade "$REPO"; export PATH="$HOME/.local/bin:$PATH"; fi
exec wren setup </dev/tty
