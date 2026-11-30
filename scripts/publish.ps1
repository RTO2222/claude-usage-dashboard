# Collect the latest Claude Code usage and push it to GitHub (Windows / PowerShell).
# GitHub Pages redeploys automatically, so the Squarespace page updates within a minute or two.
#
#   .\scripts\publish.ps1                    # uses real project folder names
#   .\scripts\publish.ps1 --hide-projects    # any collect.py flags are passed through
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# Use the Python launcher if present, otherwise python.
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }

& $py scripts/collect.py @args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

git add data/usage.json
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Write-Host "No new usage since last publish."
    exit 0
}
git commit -q -m "Update usage data $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
git push -q
Write-Host "Published."
