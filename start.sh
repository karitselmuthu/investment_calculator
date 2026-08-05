#!/usr/bin/env bash
#
# start.sh — launch the Investment Calculator Streamlit app.
#
# Usage:
#   ./start.sh                # run on the default port (8501)
#   ./start.sh 8080           # run on a specific port
#   PORT=8080 ./start.sh      # same, via env var
#   NO_OLLAMA=1 ./start.sh    # skip auto-starting the local LLM
#
set -euo pipefail

# Always operate from the project root (the dir this script lives in).
cd "$(dirname "$0")"

VENV="./.venv"
PY="$VENV/bin/python"
PORT="${1:-${PORT:-8501}}"

# 1. Ensure the virtual environment exists (create + install if missing).
if [[ ! -x "$PY" ]]; then
  echo "==> No virtual environment found; creating one in $VENV ..."
  python3 -m venv "$VENV"
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -r requirements.txt
  echo "==> Environment ready."
fi

# 2. Optionally start the local LLM (Ollama) that powers the AI features.
#    Fully optional — the calculators work without it.
if [[ -z "${NO_OLLAMA:-}" ]] && command -v ollama >/dev/null 2>&1; then
  if ! curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
    echo "==> Starting Ollama in the background (AI features) ..."
    ollama serve >/dev/null 2>&1 &
  fi
fi

# 3. Launch the app.
echo "==> Starting Investment Calculator on http://localhost:$PORT"
exec "$PY" -m streamlit run app.py --server.port "$PORT"
