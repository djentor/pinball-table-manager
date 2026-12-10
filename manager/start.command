#!/bin/bash
# Double-click in Finder (or run ./start.command) to start the Table Manager on this Mac.
# By default it reads and writes the YAML files in this PINBALL folder.
# To use the GitHub data repo instead (same data as the hosted app), create manager/.env with:
#   TM_BACKEND=github
#   TM_REPO=djentor/pinball-table-manager
#   GITHUB_TOKEN=<your token>
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up a small Python environment..."
  python3 -m venv .venv || { echo "Python 3 is needed. Install it from python.org"; read -r; exit 1; }
  .venv/bin/pip install -q -r requirements.txt
fi
if [ -f .env ]; then set -a; . ./.env; set +a; fi
( sleep 1; open "http://127.0.0.1:8420" ) &
exec .venv/bin/python server.py "$@"
