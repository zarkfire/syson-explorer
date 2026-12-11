"""Point d'entree du serveur (utilise par launcher.py) : surveille le lanceur puis demarre Streamlit.

Equivalent de `streamlit run ...`, avec en plus l'arret automatique si le lanceur disparait (config/watchdog.py),
actif des le demarrage du serveur et non a la premiere connexion d'un navigateur.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config.watchdog import ensure_parent_watchdog  # noqa: E402

ensure_parent_watchdog()

from streamlit.web import cli  # noqa: E402

sys.argv = ["streamlit", *sys.argv[1:]]
raise SystemExit(cli.main())
