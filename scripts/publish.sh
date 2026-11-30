#!/usr/bin/env bash
# Collect the latest Claude Code usage and push it to GitHub.
# GitHub Pages redeploys automatically, so the Squarespace embed updates within a minute or two.
#
#   ./scripts/publish.sh                    # uses real project folder names
#   ./scripts/publish.sh --hide-projects    # any collect.py flags are passed through
set -euo pipefail
cd "$(dirname "$0")/.."

python3 scripts/collect.py "$@"

git add data/usage.json
if git diff --cached --quiet; then
  echo "No new usage since last publish."
  exit 0
fi
git commit -q -m "Update usage data $(date '+%Y-%m-%d %H:%M')"
git push -q
echo "Published."
