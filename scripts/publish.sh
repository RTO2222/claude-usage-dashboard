#!/usr/bin/env bash
# Collect the latest Claude Code usage and push it to GitHub (macOS / Linux).
# GitHub Pages redeploys automatically, so the Squarespace page updates within a minute or two.
# Each computer publishes its own file under data/machines/, and the dashboard adds them together.
#
#   ./scripts/publish.sh --machine Laptop --hide-projects
# Any collect.py flags are passed through. Without --machine, the computer's hostname is used.
set -euo pipefail
cd "$(dirname "$0")/.."

# Get the other computer's latest data first so our push isn't rejected.
git pull -q --rebase

python3 scripts/collect.py "$@"

# The old single-computer file is replaced by data/machines/.
[ -f data/usage.json ] && git rm -q data/usage.json

git add data/machines data/machines.json
if git diff --cached --quiet; then
  echo "No new usage since last publish."
  exit 0
fi
git commit -q -m "Update usage data $(date '+%Y-%m-%d %H:%M')"
# If the other computer pushed at the same moment, catch up and retry once.
git push -q || { git pull -q --rebase && git push -q; }
echo "Published."
