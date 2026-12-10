#!/usr/bin/env bash
# One-time setup for macOS / Linux.  Run:  ./setup.sh   or   ./setup.sh --name "Your Name" --email you@example.org
set -e
cd "$(dirname "$0")"
echo
echo "===== Lead Scraper setup ====="
echo

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is not installed."
  if [ "$(uname)" = "Darwin" ]; then
    echo "Install it from https://www.python.org/downloads/macos/  (or: brew install python@3.12), then run ./setup.sh again."
  else
    echo "Install it with your package manager, e.g.: sudo apt install python3 python3-venv, then run ./setup.sh again."
  fi
  exit 1
fi
echo "Using: $PY"

if [ ! -x .venv/bin/python ]; then
  echo "Creating private Python environment in .venv ..."
  "$PY" -m venv .venv
fi
echo "Installing packages (1-2 minutes the first time)..."
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r requirements.txt -q

.venv/bin/python -m leadgen setup "$@"
echo
.venv/bin/python -m leadgen check || true
echo
echo "Next: ./finance.sh (finance leads) or ./dev.sh (developer-client leads)."
