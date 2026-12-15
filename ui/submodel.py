"""Onglet 10 : extraction d'un sous-modele en JSON rechargeable + references sortantes listees."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from export.exporters import safe_name, to_csv
from models.index import ModelIndex
from services.submodel import SubModel, extract_submodel
from ui.analysis import element_choices, load_index
from ui.compat import show_df
from ui.state import render_status


def _rows_by_role(idx: ModelIndex, sm: SubModel) -> list[dict]:
    roots, refs = set(sm.roots), set(sm.referenced_ids)
    return [{"id": eid, "element": idx.label(eid),
             "role": "racine" if eid in roots else "reference" if eid in refs else "inclus"}
            for eid in sm.element_ids]


def render_submodel(client, project_id: str) -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_submodel")
    st.caption("Extrait un element et ses elements contenus au format brut de l'API. Le fichier JSON est "
               "rechargeable comme jeu de donnees ou fixture. Les references qui sortent du sous-modele "
               "sont listees, jamais ignorees.")

    with st.container(border=True):
        st.markdown("**1. Choisir l'element racine**")
        q = st.text_input("Filtrer les elements (nom, type ou identifiant)", key="sm_q",
                          placeholder="Ex. sensor1, PartUsage")
        choices = element_choices(idx, q)
        if not choices:
            st.info("Aucun element ne correspond a ce filtre. Efface le filtre pour voir tous les elements.")
            return
        root_id = choices[st.selectbox("Element racine", list(choices), key="sm_root")]

    with st.container(border=True):
        st.markdown("**2. Regler le perimetre**")
        c1, c2 = st.columns(2, vertical_alignment="bottom")
        include_descendants = c1.checkbox("Inclure les elements contenus (descendants)", True, key="sm_desc")
        depth = c2.slider("Elements references a ajouter (profondeur)", 0, 5, 0, key="sm_depth",
                          help="0 = aucun element reference n'est ajoute ; les references sortantes restent listees.")
        sm = extract_submodel(idx, [root_id], include_descendants=include_descendants, referenced_depth=depth)
        if sm.missing_roots:
            st.warning("Racine(s) absente(s) du modele : " + ", ".join(sm.missing_roots))

    m1, m2, m3 = st.columns(3)
    m1.metric("Elements inclus", len(sm.element_ids))
    m2.metric("Ajoutes pour referencement", len(sm.referenced_ids))
    m3.metric("References sortantes", len(sm.external_refs))

    elements = sm.elements(idx)
    name = idx.name(idx.by_id.get(root_id)) or root_id
    stem = "sous_modele_" + safe_name(name).replace(" ", "_")
    with st.container(border=True):
        st.markdown("**3. Telecharger**")
        d1, d2, d3 = st.columns(3, vertical_alignment="bottom")
        d1.download_button("Sous-modele (JSON)",
                           json.dumps(elements, indent=2, ensure_ascii=False, default=str).encode("utf-8"),
                           f"{stem}.json", "application/json", key="sm_json",
                           help="Fichier complet, rechargeable comme jeu de donnees ou fixture.")
        d2.download_button("References sortantes (CSV)", to_csv(sm.external_refs),
                           f"{stem}_references.csv", "text/csv", key="sm_ext_csv",
                           help="References vers des elements hors du sous-modele, jamais ignorees.")
        d3.download_button("Elements inclus (CSV)", to_csv(_rows_by_role(idx, sm)),
                           f"{stem}_elements.csv", "text/csv", key="sm_elem_csv",
                           help="Liste des elements inclus avec leur role : racine, inclus ou reference.")

    st.markdown(f"**References sortantes ({len(sm.external_refs)})**")
    if sm.external_refs:
        show_df(pd.DataFrame(sm.external_refs))
    else:
        st.caption("Aucune reference sortante : le sous-modele est ferme.")
    with st.expander(f"Elements inclus ({len(elements)})"):
        show_df(pd.DataFrame(_rows_by_role(idx, sm)))
