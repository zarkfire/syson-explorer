"""Stockage local optionnel : option de sauvegarde, gestion des copies, bascule hors-ligne / SysON.

Le stockage reste totalement optionnel : sans action de l'utilisateur, rien n'est ecrit sur disque.
Aucune operation ici ne modifie ni ne supprime quoi que ce soit dans SysON.
"""
from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from api.errors import SysonError
from storage.local_client import LocalSourceClient
from storage.model_store import LocalModelInfo, LocalModelStore, StoreError, SuspiciousShrinkError
from ui.compat import show_df
from ui.state import FETCH_PREFIX, invalidate_indexes

SEMANTICS_HELP = {
    "synthetic": ("SysON expose ici un commit synthetique (son identifiant est celui du projet). "
                  "L'identifiant de commit ne permet donc pas de savoir si le modele a change : une "
                  "actualisation devra comparer les elements un a un."),
    "commit-chain": ("Le serveur expose de vrais commits (norme OMG : commits immuables, chaine `previousCommit`). "
                     "Cette information pourra servir a la synchronisation apres verification sur ton serveur."),
    "unknown": "Information de version indisponible : l'actualisation devra comparer les elements.",
}


def get_store() -> LocalModelStore:
    return LocalModelStore()


def _fmt(ts: str | None) -> str:
    return ts.replace("T", " ")[:19] if ts else "-"


def _mb(size: int) -> str:
    return f"{size / 1e6:.1f} Mo" if size >= 1e5 else f"{size / 1e3:.0f} ko"


def _base_url(client: Any) -> str:
    return getattr(getattr(client, "settings", None), "base_url", None) or "unknown://syson"


def _last_commit(client: Any, project_id: str) -> dict | None:
    try:
        commits = client.list_commits(project_id)
    except (SysonError, AttributeError):
        return None
    return commits[-1] if commits else None


# ------------------------------------------------------------------ bascule de source
def open_local(key: str) -> None:
    """Ouvre une copie locale comme source de donnees : toutes les pages fonctionnent sans SysON."""
    client = LocalSourceClient(get_store(), key)
    current = st.session_state.get("client")
    if current is not None and not getattr(current, "offline", False):
        st.session_state["remote_client"] = current       # conserve la connexion pour pouvoir y revenir
    st.session_state["client"] = client
    st.session_state.pop("project_id", None)
    invalidate_indexes()


def use_remote() -> None:
    remote = st.session_state.pop("remote_client", None)
    if remote is not None:
        st.session_state["client"] = remote
        st.session_state.pop("project_id", None)
        invalidate_indexes()


def render_source_banner() -> None:
    client = st.session_state.get("client")
    if client is None or not getattr(client, "offline", False):
        return
    info: LocalModelInfo = client.info
    c1, c2 = st.columns([6, 1])
    c1.info(f"Source : **copie locale** « {info.project_name or info.project_id} » enregistree le "
            f"{_fmt(info.saved_at)} — aucune connexion a SysON.")
    if st.session_state.get("remote_client") is not None:
        if c2.button("Revenir a SysON", key="back_remote"):
            use_remote()
            st.rerun()
    else:
        c2.caption("Connecte-toi (onglet 1) pour utiliser SysON.")


# ------------------------------------------------------------------ option « conserver une copie locale »
def _safe_find(store: LocalModelStore, url: str, project_id: str) -> LocalModelInfo | None:
    try:
        return store.find(url, project_id)
    except StoreError:
        return None


def _save(store: LocalModelStore, client: Any, project_id: str, elements: list[dict], force: bool) -> bool:
    name = st.session_state.get("project_name")
    try:
        info = store.save(_base_url(client), project_id, elements, project_name=name,
                          commit=_last_commit(client, project_id), note="chargement depuis SysON", force=force)
    except SuspiciousShrinkError as e:
        st.warning(f"{e} Rien n'a ete remplace.")
        return st.button("Remplacer quand meme la copie locale", key=f"force_save:{project_id}")
    except StoreError as e:
        st.error(f"Copie locale non enregistree : {e}")
        return False
    fetch = st.session_state[FETCH_PREFIX + project_id]
    fetch["saved_for"] = fetch["ts"]                     # cette recuperation est traitee : pas de nouvelle ecriture
    fetch["saved"] = info.last_synced_at or info.saved_at
    fetch["outcome"] = info.outcome
    return True


def render_save_option(client: Any, project_id: str, elements: list[dict]) -> None:
    """Case « Conserver une copie locale » ; enregistre une fois par chargement depuis SysON."""
    if getattr(client, "offline", False):
        return
    store = get_store()
    existing = _safe_find(store, _base_url(client), project_id)
    keep = st.checkbox("Conserver une copie locale de ce modele", key=f"keep_local:{project_id}",
                       help="Enregistre les donnees brutes de l'API dans un fichier SQLite local pour les rouvrir "
                            "sans SysON. Optionnel ; ne modifie jamais SysON.")
    if existing:
        st.caption(f"Copie locale existante : {existing.element_count} element(s), enregistree le "
                   f"{_fmt(existing.saved_at)}." + (" Elle sera remplacee par ce chargement." if keep
                                                    else " Ouvrable hors-ligne (onglet 8)."))
    info = st.session_state.get(FETCH_PREFIX + project_id)
    if not keep or info is None:
        return
    force = st.session_state.pop(f"force_save:{project_id}", False)
    if info.get("saved_for") != info["ts"] and not _save(store, client, project_id, elements, bool(force)):
        return
    fetch = st.session_state[FETCH_PREFIX + project_id]
    if fetch.get("saved"):
        verb = "deja identique, verifiee" if fetch.get("outcome") == "unchanged" else "enregistree"
        st.success(f"Copie locale a jour ({verb} le {_fmt(fetch['saved'])}).")


# ------------------------------------------------------------------ onglet « Modeles locaux »
def _row(i: LocalModelInfo) -> dict:
    return {"modele": i.project_name or i.project_id, "projet": i.project_id, "instance": i.source_url,
            "enregistre le": _fmt(i.saved_at), "derniere synchro": _fmt(i.last_synced_at),
            "commit distant connu": (i.commit_id or "-")[:12], "elements": i.element_count,
            "taille": _mb(i.size_bytes),
            "etat": "ILLISIBLE" if i.error else "copie locale (non comparee a SysON)" +
                    (" + sauvegarde precedente" if i.has_backup else "")}


def _history(store: LocalModelStore, key: str) -> None:
    rows = store.history(key)
    if not rows:
        st.caption("Aucun historique.")
        return
    df = pd.DataFrame(rows).rename(columns={"at": "date", "kind": "type", "result": "resultat"})
    for col in ("id", "commit_before", "commit_after"):
        if col in df.columns and col != "id":
            df[col] = df[col].astype(str).str[:12]
    show_df(df.drop(columns=["id"]))
    st.caption("Les compteurs ajoutes / modifies / supprimes seront renseignes par la synchronisation differentielle "
               "(vide = non calcule).")


def _actions(store: LocalModelStore, info: LocalModelInfo) -> None:
    c1, c2, c3 = st.columns(3)
    if c1.button("Ouvrir hors-ligne", key="lm_open", type="primary"):
        open_local(info.key)
        st.rerun()
    if c2.button("Verifier l'integrite", key="lm_verify"):
        problems = store.verify(info.key)
        st.success("Copie saine : empreintes, comptage et integrite SQLite verifies.") if not problems \
            else st.error("Problemes detectes : " + " ; ".join(problems[:5]))
    if info.has_backup and c3.button("Restaurer la copie precedente", key="lm_restore"):
        try:
            r = store.restore_backup(info.key)
            st.success(f"Copie precedente restauree ({r.element_count} elements).")
        except StoreError as e:
            st.error(str(e))


def _delete(store: LocalModelStore, info: LocalModelInfo) -> None:
    with st.expander("Supprimer la copie locale"):
        st.caption("Supprime uniquement les fichiers locaux de cette copie. Le modele dans SysON n'est jamais touche.")
        sure = st.checkbox("Je confirme la suppression de cette copie locale", key=f"lm_sure:{info.key}")
        if st.button("Supprimer", key="lm_delete", disabled=not sure):
            active = st.session_state.get("client")
            if getattr(active, "offline", False) and getattr(active, "key", None) == info.key:
                use_remote()
                if getattr(st.session_state.get("client"), "offline", False):
                    st.session_state.pop("client", None)
            store.delete(info.key)
            st.rerun()


def render_local_models() -> None:
    store = get_store()
    models = store.list_models()
    st.caption(f"Dossier de stockage : `{store.root}` · {len(models)} copie(s) locale(s). "
               "Le stockage est optionnel : rien n'est enregistre sans ta demande.")
    if not models:
        st.info("Aucune copie locale. Connecte-toi, ouvre un projet (onglet 2) et coche "
                "« Conserver une copie locale de ce modele ».")
        return
    show_df(pd.DataFrame([_row(m) for m in models]))
    by_label = {f"{m.project_name or m.project_id} · {_fmt(m.saved_at)} · {m.key}": m for m in models}
    info = by_label[st.selectbox("Copie", list(by_label), key="lm_pick")]
    if info.error:
        st.error(f"Fichier illisible : {info.error}")
    else:
        _actions(store, info)
        st.caption(SEMANTICS_HELP.get(info.version_semantics, SEMANTICS_HELP["unknown"]))
        with st.expander("Historique des enregistrements"):
            _history(store, info.key)
    _delete(store, info)
