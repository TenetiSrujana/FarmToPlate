#!/bin/bash
# Download today's prices on this computer, rebuild everything and publish the website.
# (data.gov.in refuses most connections from GitHub's servers, so the download runs here.)
#   ./update_and_publish.sh
# Runs every morning by itself if the daily schedule is installed (see README).
set -e
cd "$(dirname "$0")"
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
# When run by the schedule, Terminal settings are not loaded, so read the key from ~/.zshrc
if [ -z "$DATA_GOV_API_KEY" ] && [ -f "$HOME/.zshrc" ]; then
  DATA_GOV_API_KEY=$(grep -E '^export DATA_GOV_API_KEY=' "$HOME/.zshrc" | tail -1 | sed -E 's/^export DATA_GOV_API_KEY=["'"'"']?([^"'"'"']*)["'"'"']?.*/\1/')
  export DATA_GOV_API_KEY
fi
export FETCH_ATTEMPTS="${FETCH_ATTEMPTS:-8}"
echo "=== $(date) ==="

# 1. Start from the latest version on GitHub, keeping any downloaded price files not yet published
git rebase --abort 2>/dev/null || true
git merge --abort 2>/dev/null || true
KEEP=$(mktemp -d)
cp data/raw/today_*.csv "$KEEP"/ 2>/dev/null || true
git fetch -q origin
git checkout -q -B main origin/main
cp -n "$KEEP"/today_*.csv data/raw/ 2>/dev/null || true
rm -rf "$KEEP" data/raw/*.partial.csv

# 2. Download today's prices (if the government site is down, publish what we have)
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
$PY -m etl.fetch --today || echo "Download failed today. Publishing the data already saved."

# 3. Rebuild and test
$PY -m etl.load
$PY -m reports.build_excel
$PY -m web.export
$PY -m pytest -q

# 4. Publish
git add data/raw reports/FarmToPlate_Report.xlsx web/data/site.json
git diff --cached --quiet && { echo "Nothing new to publish."; exit 0; }
git commit -q -m "Daily price update $(date +%F)"
git push -q origin main
echo "Published. The website updates in about 2 minutes."
