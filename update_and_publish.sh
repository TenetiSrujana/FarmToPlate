#!/bin/bash
# Refresh the website with today's prices from this computer, then publish it.
# (data.gov.in usually blocks GitHub's servers, so the fresh download runs here.)
#   ./update_and_publish.sh
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
# When run by the daily schedule, Terminal settings are not loaded, so read the key from ~/.zshrc
if [ -z "$DATA_GOV_API_KEY" ] && [ -f "$HOME/.zshrc" ]; then
  DATA_GOV_API_KEY=$(grep -E '^export DATA_GOV_API_KEY=' "$HOME/.zshrc" | tail -1 | sed -E 's/^export DATA_GOV_API_KEY=["'"'"']?([^"'"'"']*)["'"'"']?.*/\1/')
  export DATA_GOV_API_KEY
fi
echo "=== $(date) ==="
git pull -q --rebase || true   # get any changes pushed from another copy
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
$PY -m etl.fetch --today
$PY -m etl.load
$PY -m reports.build_excel
$PY -m web.export
$PY -m pytest -q
git add data/raw reports/FarmToPlate_Report.xlsx web/data/site.json
git diff --cached --quiet && { echo "No new prices today."; exit 0; }
git commit -q -m "Daily price update $(date +%F)"
git push -q
echo "Published. The website updates in about 2 minutes."
