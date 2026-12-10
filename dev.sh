#!/usr/bin/env bash
# Developer-client leads. No arguments = fetch + score + Excel, then opens the folder.
# With arguments, passes them through, e.g.:  ./dev.sh run --service automation ai
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then echo "Not set up yet. Run ./setup.sh first."; exit 1; fi
if [ $# -eq 0 ]; then
  .venv/bin/python -m leadgen dev run
  (open exports/dev 2>/dev/null || xdg-open exports/dev 2>/dev/null) || true
  exit
fi
exec .venv/bin/python -m leadgen dev "$@"
