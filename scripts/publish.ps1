# Collect the latest Claude Code usage and push it to GitHub (Windows / PowerShell).
# GitHub Pages redeploys automatically, so the Squarespace page updates within a minute or two.
# Each computer publishes its own file under data/machines/, and the dashboard adds them together.
#
#   .\scripts\publish.ps1 --machine PC --hide-projects
#   .\scripts\publish.ps1 --machine Laptop --hide-projects
# Any collect.py flags are passed through. Without --machine, the computer's hostname is used.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# Get the other computer's latest data first so our push isn't rejected.
git pull -q --rebase
if ($LASTEXITCODE -ne 0) { Write-Host "git pull failed - fix the repo, then try again."; exit 1 }

# Use the Python launcher if present, otherwise python.
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
& $py scripts/collect.py @args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# The old single-computer file is replaced by data/machines/.
if (Test-Path data/usage.json) { git rm -q data/usage.json }

git add data/machines data/machines.json
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Write-Host "No new usage since last publish."
    exit 0
}
git commit -q -m "Update usage data $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
git push -q
if ($LASTEXITCODE -ne 0) {
    # The other computer pushed at the same moment: catch up and retry once.
    git pull -q --rebase
    git push -q
    if ($LASTEXITCODE -ne 0) { Write-Host "Push failed."; exit 1 }
}
Write-Host "Published."
