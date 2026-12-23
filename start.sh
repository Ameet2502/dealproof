#!/bin/sh
# Mac and Linux: open a terminal in this folder and run:  sh start.sh
cd "$(dirname "$0")" || exit 1
command -v python3 >/dev/null || { echo "Install Python 3.11 or newer from python.org first."; exit 1; }
[ -d .venv ] || python3 -m venv .venv || exit 1
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || exit 1
[ -f .env ] || cp .env.example .env
echo "Open http://localhost:${PORT:-8000} in your browser. Press Ctrl+C here to stop."
exec .venv/bin/python -m dealproof
