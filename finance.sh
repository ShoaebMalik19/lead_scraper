#!/usr/bin/env bash
# Finance leads (IB / VC / PE). No arguments = full weekly refresh, then opens the Excel folder.
# With arguments, passes them through, e.g.:  ./finance.sh refresh --region middle_east --type vc
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then echo "Not set up yet. Run ./setup.sh first."; exit 1; fi
if [ $# -eq 0 ]; then
  echo "Running the full finance refresh. It takes about 15-40 minutes."
  .venv/bin/python -m leadgen finance refresh
  (open exports/finance 2>/dev/null || xdg-open exports/finance 2>/dev/null) || true
  exit
fi
exec .venv/bin/python -m leadgen finance "$@"
