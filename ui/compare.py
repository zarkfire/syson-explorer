"""Onglet 9 : comparaison de deux elements ou de deux jeux d'identifiants (lecture seule)."""
from __future__ import annotations

import json
import re

import pandas as pd
import streamlit as st

from api.errors import SysonError
from export.exporters import to_csv
from models.index import ModelIndex
from models.relations import relation_graph
from services.compare import compare_elements, compare_sets, compare_snapshots
from storage.model_store import LocalModelStore, StoreError
from ui.analysis import element_choices, load_index
from ui.compat import show_df
from ui.state import fetch_elements, render_status


def _parse_ids(text: str) -> list[str]:
    return [i for i in re.split(r"[\s,;]+", text.strip()) if i]


def _labels(idx: ModelIndex, ids: list[str]) -> list[dict]:
    return [{"id": eid, "element": idx.label(eid)} for eid in ids]


def _render_elements(idx: ModelIndex) -> None:
    graph = relation_graph(idx)
    q = st.text_input("Filtrer les elements (nom, type ou identifiant)", key="cmp_q",
                      placeholder="Ex. sensor1, PartUsage")
    choices = element_choices(idx, q)
    if len(choices) < 2:
        st.info("Il faut au moins deux elements comparables. Affine la recherche si besoin.")
        return
    keys = list(choices)
    c1, c2 = st.columns(2, vertical_alignment="bottom")
    a = choices[c1.selectbox("Element A", keys, key="cmp_a")]
    b = choices[c2.selectbox("Element B", keys, index=1, key="cmp_b")]
    if a == b:
        st.info("Choisis deux elements differents.")
        return
    result = compare_elements(idx, graph, a, b)
    st.caption(f"{result['n_differences']} difference(s) entre « {result['a']} » et « {result['b']} » "
               "(les identifiants internes ne sont pas compares).")
    only_diff = st.checkbox("Afficher seulement les differences", key="cmp_only_diff")
    properties = [r for r in result["properties"] if not only_diff or r["statut"] != "identique"]
    relations = [r for r in result["relations"] if not only_diff or r["statut"] != "identique"]
    st.markdown("**Proprietes**")
    if properties:
        show_df(pd.DataFrame(properties))
    else:
        st.caption("Aucune difference de proprietes.")
    st.markdown("**Relations**")
    if relations:
        show_df(pd.DataFrame(relations))
    elif result["relations"]:
        st.caption("Aucune difference de relation.")
    else:
        st.caption("Aucune relation pour ces deux elements.")
    st.download_button("Telecharger la comparaison (JSON)",
                       json.dumps(result, indent=2, ensure_ascii=False, default=str).encode("utf-8"),
                       "comparaison_elements.json", "application/json", key="cmp_json")


def _render_sets(idx: ModelIndex) -> None:
    st.caption("Renseigne des identifiants SysML (@id), un par ligne ou separes par des virgules. "
               "Les identifiants absents du modele sont conserves et signales.")
    c1, c2 = st.columns(2, vertical_alignment="top")
    a_ids = _parse_ids(c1.text_area("Identifiants du jeu A", key="cmp_ids_a", height=160,
                                    placeholder="sensor1\nctrl"))
    b_ids = _parse_ids(c2.text_area("Identifiants du jeu B", key="cmp_ids_b", height=160,
                                    placeholder="ctrl\nsys"))
    if not a_ids and not b_ids:
        st.info("Renseigne au moins un identifiant dans un jeu.")
        return
    r = compare_sets(idx, a_ids, b_ids)
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Jeu A", r["n_a"])
    m2.metric("Jeu B", r["n_b"])
    m3.metric("Communs", len(r["common"]))
    m4.metric("Seulement A", len(r["only_a"]))
    m5.metric("Seulement B", len(r["only_b"]))
    for title, ids in (("Communs aux deux jeux", r["common"]), ("Seulement dans A", r["only_a"]),
                       ("Seulement dans B", r["only_b"])):
        if ids:
            st.markdown(f"**{title} ({len(ids)})**")
            show_df(pd.DataFrame(_labels(idx, ids)))
    st.markdown("**Repartition par type**")
    t1, t2 = st.columns(2)
    for col, title, counts in ((t1, "Jeu A", r["types_a"]), (t2, "Jeu B", r["types_b"])):
        with col:
            st.caption(title)
            if counts:
                show_df(pd.DataFrame(counts.items(), columns=["@type", "nombre"]))
            else:
                st.caption("Aucun element.")
    d1, d2 = st.columns(2, vertical_alignment="bottom")
    d1.download_button("Telecharger la comparaison (JSON)",
                       json.dumps(r, indent=2, ensure_ascii=False, default=str).encode("utf-8"),
                       "comparaison_jeux.json", "application/json", key="cmp_sets_json")
    if r["only_a"] or r["only_b"]:
        rows = [{"jeu": "A", **row} for row in _labels(idx, r["only_a"])]
        rows += [{"jeu": "B", **row} for row in _labels(idx, r["only_b"])]
        d2.download_button("Telecharger les ecarts (CSV)", to_csv(rows),
                           "comparaison_jeux_ecarts.csv", "text/csv", key="cmp_sets_csv")


def _snapshot_sources(client, project_id: str) -> dict[str, tuple[str, str | None]]:
    """Sources comparables : modele courant (source active) et copies locales enregistrees."""
    try:
        count = len(fetch_elements(client, project_id))
    except Exception:
        count = 0
    sources: dict[str, tuple[str, str | None]] = {f"Modele courant ({count} elements)": ("current", None)}
    try:
        models = LocalModelStore().list_models()
    except StoreError as e:
        st.warning(f"Copies locales indisponibles : {e}")
        models = []
    for info in models:
        if info.error:
            continue
        when = info.saved_at.replace("T", " ")[:19]
        label = (f"Copie locale : {info.project_name or info.project_id} "
                 f"({info.element_count} elements, {when}, {info.key})")
        sources[label] = ("local", info.key)
    return sources


def _load_snapshot(client, project_id: str, source: tuple[str, str | None]) -> list[dict]:
    kind, key = source
    if kind == "current":
        return fetch_elements(client, project_id)
    assert key is not None
    return LocalModelStore().load_elements(key)


def _render_snapshots(client, project_id: str) -> None:
    st.caption("Compare deux instantanes d'un modele (modele courant et/ou copies locales) par identifiant "
               "stable (@id) et empreinte du contenu de chaque element. Lecture seule.")
    sources = _snapshot_sources(client, project_id)
    labels = list(sources)
    if len(labels) < 2:
        st.info("Une seule source est disponible. Enregistre une copie locale (onglet 2, case « Conserver une "
                "copie locale ») puis reviens ici pour comparer deux instantanes.")
        return
    c1, c2 = st.columns(2, vertical_alignment="bottom")
    a_label = c1.selectbox("Instantane A (avant)", labels, key="cmp_snap_a")
    b_label = c2.selectbox("Instantane B (apres)", labels, index=1, key="cmp_snap_b")
    if a_label == b_label:
        st.info("Choisis deux sources differentes pour A et B.")
        return
    try:
        a = _load_snapshot(client, project_id, sources[a_label])
        b = _load_snapshot(client, project_id, sources[b_label])
    except (StoreError, SysonError) as e:
        st.error(f"Comparaison impossible : {e}")
        return
    result = compare_snapshots(a, b)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Ajoutes", result["added"], help="Elements presents dans B mais absents de A.")
    m2.metric("Supprimes", result["deleted"], help="Elements presents dans A mais absents de B.")
    m3.metric("Modifies", result["modified"], help="Meme identifiant, contenu different entre A et B.")
    m4.metric("Inchanges", result["unchanged"], help="Meme identifiant et meme contenu.")
    if result["ignored_a"] or result["ignored_b"]:
        st.warning(f"Elements ignores (sans @id valide ou @id duplique) : "
                   f"A = {result['ignored_a']}, B = {result['ignored_b']}.")
    if not result["changes"]:
        st.success("Aucun changement : les deux instantanes ont le meme contenu.")
        return
    st.caption("Seuls les elements ajoutes, supprimes ou modifies sont listes ci-dessous.")
    show_df(pd.DataFrame(result["changes"]))
    d1, d2 = st.columns(2, vertical_alignment="bottom")
    d1.download_button("Telecharger les changements (CSV)", to_csv(result["changes"]),
                       "comparaison_instantanes.csv", "text/csv", key="cmp_snap_csv")
    d2.download_button("Telecharger la comparaison (JSON)",
                       json.dumps(result, indent=2, ensure_ascii=False, default=str).encode("utf-8"),
                       "comparaison_instantanes.json", "application/json", key="cmp_snap_json")


def render_compare(client, project_id: str) -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_compare")
    mode = st.radio("Mode de comparaison", ["Deux éléments", "Deux jeux d'identifiants", "Deux instantanés"],
                    horizontal=True, key="cmp_mode",
                    help="Deux elements : fiche et proprietes cote a cote. Deux jeux d'identifiants : listes "
                         "d'identifiants. Deux instantanes : modele courant et copies locales.")
    if mode == "Deux éléments":
        _render_elements(idx)
    elif mode == "Deux jeux d'identifiants":
        _render_sets(idx)
    else:
        _render_snapshots(client, project_id)
