#!/usr/bin/env bash
# Lance SysON Explorer (Linux/macOS) : installe au besoin, puis ouvre l'application. Aucune commande a saisir.
cd "$(dirname "$0")" || exit 1
PY=""
for c in python3.12 python3.11 python3.13 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo
  echo "  SysON Explorer demande Python 3.11 ou plus recent, introuvable sur cet ordinateur."
  echo "  Debian/Ubuntu : sudo apt install python3 python3-venv python3-pip   (puis relancez ce script)"
  echo "  Autres systemes : https://www.python.org/downloads/"
  exit 1
fi
"$PY" scripts/bootstrap.py "$@"
rc=$?
[ $rc -ne 0 ] && echo "  Le lancement a echoue (code $rc). Les messages ci-dessus expliquent la cause."
exit $rc
