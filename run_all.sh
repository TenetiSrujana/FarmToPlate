#!/bin/bash
# One command to set up and run everything:  ./run_all.sh
set -e
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
PY=.venv/bin/python

if [ "$1" != "--skip-download" ]; then
  $PY -m etl.fetch            # 1. Extract (skips vegetables already downloaded)
fi
$PY -m etl.geocode            # district locations for the farmer feature
$PY -m etl.load               # 2-3. Transform + Load into SQLite
$PY -m reports.build_excel    # Excel report
$PY -m web.export             # website data
$PY -m pytest -q              # tests

echo "Website: http://localhost:8000  (press Ctrl+C to stop)"
(sleep 1 && open http://localhost:8000 2>/dev/null || true) &
$PY -m http.server 8000 --bind 127.0.0.1 -d web
