#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(dirname "$SCRIPT_DIR")"

if ! command -v uv >/dev/null 2>&1; then
  echo "Error: uv is required but not found in PATH. Install uv first: https://docs.astral.sh/uv/" >&2
  exit 1
fi

echo "Installing kickoff-board CLI from $SKILL_ROOT ..."
uv tool install --force "$SKILL_ROOT"

echo ""
echo "Done! Run 'kickoff-board' from any project root containing a 'tickets/' directory."
