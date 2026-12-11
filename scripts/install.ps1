$ErrorActionPreference = "Stop"

$SkillRoot = Split-Path -Parent $PSScriptRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv is required but not found in PATH. Install uv first: https://docs.astral.sh/uv/"
    exit 1
}

Write-Host "Installing kickoff-board CLI from $SkillRoot ..."
uv tool install --force "$SkillRoot"
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "Done! Run 'kickoff-board' from any project root containing a 'tickets/' directory."
