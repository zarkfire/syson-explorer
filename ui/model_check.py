"""Section « Contrôle de cohérence » de l'onglet Diagnostic."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from export.exporters import to_csv
from models.index import ModelIndex
from services.model_check import RULES, SEVERITIES, check_model, summarize
from ui.compat import show_df
from ui.explorer import select_in_explorer

LEGEND = {"erreur": "incohérence certaine des données reçues", "avertissement": "anomalie probable, cause externe possible",
          "a verifier": "autorisé par SysML v2, à contrôler", "info": "simple constat"}


def render_model_check(idx: ModelIndex, project_id: str) -> None:
    st.divider()
    st.subheader("Contrôle de cohérence")
    findings = check_model(idx)
    counts = summarize(findings)
    cols = st.columns(len(SEVERITIES))
    for col, sev in zip(cols, SEVERITIES, strict=True):
        col.metric(sev, counts[sev], help=LEGEND[sev])
    st.caption("Lecture seule : le modèle SysON n'est jamais modifié. Une absence d'information n'est classée "
               "en erreur que si les données sont incohérentes ; sinon c'est un avertissement ou un point à vérifier.")
    if not findings:
        st.success("Aucune constatation.")
        return
    f1, f2, f3 = st.columns([2, 3, 3])
    chosen = f1.multiselect("Gravité", SEVERITIES, default=[s for s in SEVERITIES if s != "info"], key="mc_sev")
    present = sorted({f.rule for f in findings})
    rules = f2.multiselect("Règle", present, default=present, format_func=lambda r: f"{r} · {RULES[r]}", key="mc_rule")
    text = f3.text_input("Filtrer (élément, description)", key="mc_text").strip().lower()
    shown = [f for f in findings if f.severity in chosen and f.rule in rules
             and (not text or text in f"{f.element_name} {f.description}".lower())]
    st.caption(f"{len(shown)} constatation(s) affichée(s) sur {len(findings)}.")
    if shown:
        rows = [f.to_row() for f in shown]
        show_df(pd.DataFrame(rows))
        c1, c2 = st.columns([1, 3])
        c1.download_button("Exporter (CSV)", to_csv(rows), "controle_coherence.csv", "text/csv", key="mc_csv")
        targets = {f"{f.rule} · {f.element_name} [{f.element_id[:12]}]": f.element_id
                   for f in shown if f.element_id in idx.by_id}
        if targets:
            pick = c2.selectbox("Afficher dans l'Explorateur (onglet 7)", [""] + list(targets), key="mc_pick")
            if pick:
                select_in_explorer(project_id, idx, targets[pick])
                st.info("Élément sélectionné : ouvre l'onglet « 7. Explorateur ».")
