"""Point d'entree Streamlit : `streamlit run app.py`."""
from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from api.errors import SysonError
from config.logging_setup import setup_logging
from config.settings import Settings
from models.element import Element, type_counts
from ui.analysis import render_exchanges, render_parts
from ui.compare import render_compare
from ui.compat import show_df
from ui.diagnostic import render_diagnostic
from ui.explorer import render_explorer
from ui.local_models import render_local_models, render_save_option, render_source_banner
from ui.query_sets import render_queries_sets
from ui.state import begin_run, fetch_elements, refresh_model, render_status
from ui.extraction import render_extraction
from ui.submodel import render_submodel
from ui.connection import connection_form

if get_script_run_ctx() is None:
    raise SystemExit("Cette application se lance avec :  streamlit run app.py")

setup_logging()
begin_run()
st.set_page_config(page_title="Explorateur SysML v2", layout="wide")
st.title("Explorateur SysML v2 - SysON")

render_source_banner()

(tab_conn, tab_explore, tab_parts, tab_ex, tab_extract, tab_diag, tab_explorer, tab_local, tab_compare,
 tab_sub, tab_queries) = st.tabs(
    ["1. Connexion", "2. Exploration", "3. Analyse des Parts", "4. Echanges", "5. Extraction",
     "6. Diagnostic", "7. Explorateur", "8. Modeles locaux", "9. Comparaison", "10. Sous-modele",
     "11. Requetes et jeux"])

with tab_conn:
    client = connection_form(Settings.from_env())

def render_explore():
    client = st.session_state.get("client")
    if client is None:
        st.info("Connecte-toi d'abord a une instance SysON.")
        return
    try:
        projects = client.list_projects()
        if not projects:
            st.warning("Aucun projet sur cette instance.")
            return
        labels = {f"{p.get('name') or p.get('declaredName') or '(sans nom)'}  [{p['@id']}]": p["@id"]
                  for p in projects}
        choice = st.selectbox("Projet", list(labels))
        pid = labels[choice]
        st.session_state["project_id"] = pid
        st.session_state["project_name"] = choice.split("  [")[0]
        if st.button("Rafraichir les donnees"):
            refresh_model(client)         # cache du client + index de tous les onglets d'analyse
            st.rerun()
        elements = fetch_elements(client, pid)
    except SysonError as e:
        st.error(str(e))
        return

    render_status(client, pid, "refresh_explore", button=False)   # bouton deja present ci-dessus
    render_save_option(client, pid, elements)                      # stockage local optionnel
    st.caption(f"{len(elements)} element(s) - commit unique (id = id du projet, selon la doc SysON)")
    counts = type_counts(elements)
    c1, c2 = st.columns([1, 2])
    show_df(pd.DataFrame(counts.most_common(), columns=["@type", "nombre"]), c1)
    q = c2.text_input("Recherche (nom, type ou id)")
    rows = []
    for raw in elements:
        try:
            el = Element.model_validate(raw)
            rows.append({"nom": el.label, "@type": el.type, "@id": el.id})
        except Exception:  # element sans @type/@id : on le signale au lieu de l'ignorer
            rows.append({"nom": "(element non conforme)", "@type": "?", "@id": str(raw)[:60]})
    df = pd.DataFrame(rows)
    if q:
        mask = df.apply(lambda c: c.astype(str).str.contains(q, case=False, regex=False)).any(axis=1)
        df = df[mask]
    show_df(df)
    sel = st.selectbox("Voir le JSON brut d'un element", [""] + df["@id"].tolist()[:500])
    if sel:
        st.json(next((r for r in elements if r.get("@id") == sel), {}))


with tab_explore:
    render_explore()


def _needs_project() -> tuple[Any, str] | None:
    client, pid = st.session_state.get("client"), st.session_state.get("project_id")
    if client is None or pid is None:
        st.info("Connecte-toi puis choisis un projet dans l'onglet Exploration.")
        return None
    return client, pid


with tab_parts:
    if (ctx := _needs_project()):
        render_parts(*ctx)

with tab_ex:
    if (ctx := _needs_project()):
        render_exchanges(*ctx)


with tab_extract:
    if (ctx := _needs_project()):
        render_extraction(*ctx, st.session_state.get("project_name", ""))

with tab_diag:
    if (ctx := _needs_project()):
        render_diagnostic(*ctx)

with tab_explorer:
    if (ctx := _needs_project()):
        render_explorer(*ctx)

with tab_local:
    render_local_models()

with tab_compare:
    if (ctx := _needs_project()):
        render_compare(*ctx)

with tab_sub:
    if (ctx := _needs_project()):
        render_submodel(*ctx)

with tab_queries:
    if (ctx := _needs_project()):
        render_queries_sets(*ctx)
