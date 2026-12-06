"""Etat de session partage : chargement du modele avec progression, rafraichissement reel, etat des donnees.

Distingue clairement les donnees servies par le cache du client de celles (re)chargees depuis SysON.
"""
from __future__ import annotations

import inspect
import time
import uuid
from datetime import datetime
from typing import Any

import streamlit as st

INDEX_PREFIX = "index:"
FETCH_PREFIX = "fetch_info:"


RUN_TOKEN = "_run_token"


def begin_run() -> None:
    """A appeler en tete de app.py : nouveau jeton a chaque execution du script (donc a chaque interaction)."""
    st.session_state[RUN_TOKEN] = uuid.uuid4().hex


def _run_id() -> str | None:
    return st.session_state.get(RUN_TOKEN)


def invalidate_indexes() -> None:
    """Oublie tous les index et informations de chargement (ex. apres rafraichissement ou nouvelle connexion)."""
    for key in [k for k in st.session_state if k.startswith((INDEX_PREFIX, FETCH_PREFIX))]:
        del st.session_state[key]


def refresh_model(client: Any) -> None:
    """Rafraichissement reel : vide le cache du client ET les index calcules en session."""
    client.clear_cache()
    invalidate_indexes()


def fetch_elements(client: Any, project_id: str) -> list[dict]:
    """Liste des elements du projet, avec indicateur de progression quand un appel reseau est necessaire."""
    key = FETCH_PREFIX + project_id
    is_loaded = getattr(client, "is_loaded", None)
    if is_loaded is not None and is_loaded(project_id):         # servi par le cache du client
        elements = client.list_elements(project_id)
        info = st.session_state.get(key) or {"ts": time.time(), "seconds": 0.0, "n": len(elements),
                                            "run_id": None}
        # "cache" seulement si les donnees datent d'une execution precedente (pas celle qui vient de les charger)
        st.session_state[key] = {**info, "from_cache": info.get("run_id") != _run_id()}
        return elements


    start = time.perf_counter()
    source = getattr(client, "source_label", "SysON")
    with st.status(f"Chargement du modele depuis {source}...", expanded=False) as status:
        kwargs: dict[str, Any] = {}
        if "on_page" in inspect.signature(client.list_elements).parameters:
            kwargs["on_page"] = lambda n: status.update(label=f"Chargement du modele... {n} element(s) recus")
        elements = client.list_elements(project_id, **kwargs)
        status.update(label=f"Modele charge : {len(elements)} element(s)", state="complete")
    st.session_state[key] = {"ts": time.time(), "seconds": time.perf_counter() - start,
                             "n": len(elements), "from_cache": False, "run_id": _run_id(), "source": source,
                             "saved_at": getattr(getattr(client, "info", None), "saved_at", None)}
    return elements


def _age(seconds: float) -> str:
    if seconds < 90:
        return "a l'instant" if seconds < 5 else f"il y a {int(seconds)} s"
    return f"il y a {int(seconds // 60)} min"


def status_text(project_id: str) -> str | None:
    info = st.session_state.get(FETCH_PREFIX + project_id)
    if not info:
        return None
    at = datetime.fromtimestamp(info["ts"]).strftime("%H:%M:%S")
    if info.get("source", "SysON") != "SysON":
        return (f"Donnees du modele : {info['n']} element(s) lus dans la {info['source']} enregistree le "
                f"{(info.get('saved_at') or '?').replace('T', ' ')[:19]} (hors-ligne, aucun appel a SysON).")
    txt = (f"Donnees du modele : {info['n']} element(s), chargees depuis SysON a {at} "
           f"({_age(time.time() - info['ts'])}, {info['seconds']:.1f} s).")
    if info.get("from_cache"):
        txt += " Affichage depuis le cache du client : utilise « Rafraichir » pour actualiser."
    return txt


def render_status(client: Any, project_id: str, key: str, button: bool = True) -> None:
    """Ligne d'etat des donnees + bouton de rafraichissement (key unique par onglet)."""
    c1, c2 = st.columns([5, 1])
    text = status_text(project_id)
    if text:
        c1.caption(text)
    offline = bool(getattr(client, "offline", False))
    if button and c2.button("Rafraichir", key=key, disabled=offline,
                            help="Hors-ligne : connecte-toi a SysON pour actualiser" if offline
                            else "Recharger le modele depuis SysON (vide les caches)"):
        refresh_model(client)
        st.rerun()
