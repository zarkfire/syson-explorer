"""Onglet Diagnostic : ce que le modele contient reellement + ce qui n'a pas pu etre resolu."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from services.diagnostics import diagnose
from ui.analysis import load_index
from ui.compat import show_df
from ui.model_check import render_model_check
from ui.state import render_status

ICON = {"ok": st.success, "info": st.info, "warning": st.warning, "error": st.error}


def render_diagnostic(client, project_id: str) -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_diagnostic")
    samples = st.checkbox("Inclure des echantillons bruts et les extremites non resolues "
                          "dans le rapport (contient des donnees de ton modele)", False)
    rep = diagnose(idx, include_samples=samples)
    st.caption(f"{rep['n_elements']} element(s) analyse(s)")
    for f in rep["findings"]:
        ICON[f["level"]](f["message"])
    if rep["n_elements"] == 0:
        return
    c1, c2 = st.columns([1, 2])
    with c1:
        st.markdown("**Types presents**")
        show_df(pd.DataFrame(rep["type_counts"].items(), columns=["@type", "nombre"]))
    with c2:
        st.markdown("**Champs observes par type**")
        t = st.selectbox("Type", list(rep["type_counts"]))
        show_df(pd.DataFrame(rep["keys_by_type"][t].items(), columns=["champ", "occurrences"]))
    if rep["dangling_references"]:
        with st.expander("References non resolues (cible absente du modele)"):
            show_df(pd.DataFrame(rep["dangling_references"]))
    st.download_button("Telecharger le rapport de diagnostic (JSON)",
                       json.dumps(rep, indent=2, ensure_ascii=False, default=str).encode("utf-8"),
                       "diagnostic_syson.json", "application/json")
    st.caption("Ce rapport permet d'ajuster `config/schema_overrides.json` (voir README) sans modifier le code.")
    render_model_check(idx, project_id)
