# Wren one-line install (Windows PowerShell):
#   irm https://raw.githubusercontent.com/Nikhil-r-projects/wren/main/scripts/install.ps1 | iex
# Installs Wren with pip, then runs `wren setup`, which shows the terms once and configures everything.
$ErrorActionPreference = "Stop"
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if (-not $py) { Write-Host "Python 3.10+ is needed: winget install Python.Python.3.12"; exit 1 }
& $py.Source -m pip install --user --upgrade "git+https://github.com/Nikhil-r-projects/wren"
& $py.Source -m wren setup
