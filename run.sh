#!/usr/bin/env bash
# Lance l'explorateur SysML v2 (Linux/macOS). Cree le venv et installe les dependances au 1er lancement.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  . .venv/bin/activate
  pip install -r requirements.txt
else
  . .venv/bin/activate
fi
[ -f .env ] || cp .env.example .env
exec streamlit run app.py
