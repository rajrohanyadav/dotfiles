#!/usr/bin/env bash
# Creates (or reuses) the private venv the pptx-deck scripts run in. Idempotent.
#   ~/.claude/skills/pptx-deck/scripts/setup.sh        # prints the venv's python path last
set -euo pipefail

VENV="${PPTX_DECK_VENV:-$HOME/.cache/pptx-deck/venv}"
PKGS=(python-pptx Pillow lxml PyYAML)
PY="$VENV/bin/python"

have_pkgs() {
  [[ -x "$PY" ]] && "$PY" -I -c "import pptx, PIL, lxml, yaml" 2>/dev/null
}

if have_pkgs; then
  echo "$PY"
  exit 0
fi

mkdir -p "$(dirname "$VENV")"
if command -v uv >/dev/null 2>&1; then
  [[ -x "$PY" ]] || uv venv --quiet "$VENV"
  uv pip install --quiet --python "$PY" "${PKGS[@]}"
else
  # Prefer a real interpreter over whatever project venv is first on PATH.
  BASE="$(command -v python3)"
  for p in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    [[ -x "$p" ]] && BASE="$p" && break
  done
  [[ -x "$PY" ]] || "$BASE" -m venv "$VENV"
  "$PY" -I -m pip install --quiet --disable-pip-version-check --upgrade pip
  "$PY" -I -m pip install --quiet --disable-pip-version-check "${PKGS[@]}"
fi

have_pkgs || { echo "setup failed: packages not importable in $VENV" >&2; exit 1; }
echo "$PY"
