"""Page 5 : extraction avec perimetre et exports CSV / Excel / JSON."""
from __future__ import annotations

import streamlit as st

from export.exporters import safe_name, to_csv, to_csv_zip, to_excel, to_frame, to_json
from extractors.packages import PackageExtractor
from extractors.parts import PartExtractor
from models.index import is_relationship
from services.extraction import Scope, available_datasets, extract_scope
from ui.analysis import load_index
from ui.compat import show_df
from ui.state import render_status

LABELS = {"parts": "Parts", "ports": "Ports", "connectors": "Connecteurs",
          "exchanges": "Echanges (extremite 1 / extremite 2)", "packages": "Packages",
          "interfaces": "Interfaces", "item_definitions": "Item Definitions",
          "requirements": "Requirements", "actions": "Actions", "states": "States",
          "allocations": "Allocations", "associations": "Associations"}


def label(key: str) -> str:
    return LABELS.get(key, key[5:] + " (type libre)" if key.startswith("type:") else key)


def render_extraction(client, project_id: str, project_name: str = "") -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_extraction")
    chosen = st.multiselect("Donnees a extraire", available_datasets(),
                            default=["parts", "ports", "connectors"], format_func=label)
    present = sorted({str(e["@type"]) for e in idx.elements
                      if e.get("@type") and not is_relationship(e["@type"])})
    extra = st.multiselect("Autres types presents dans le modele (extraction generique)",
                           [f"type:{t}" for t in present], format_func=label)
    chosen = chosen + extra
    kind = st.radio("Perimetre", ["Modele complet", "Package", "Part"], horizontal=True)
    scope = Scope()
    if kind == "Package":
        pk = {p["path"]: p["id"] for p in PackageExtractor().extract(idx)}
        if not pk:
            st.warning("Aucun package trouve dans ce modele.")
            return
        scope = Scope("package", pk[st.selectbox("Package", list(pk))])
    elif kind == "Part":
        pt = {f"{p['path']} ({p['kind']})": p["id"] for p in PartExtractor().extract(idx)}
        if not pt:
            st.warning("Aucune Part trouvee.")
            return
        scope = Scope("part", pt[st.selectbox("Part", list(pt))])
    if scope.kind != "model":
        scope.include_descendants = st.checkbox("Inclure les elements contenus (descendants)", True)
    if not chosen:
        st.info("Selectionne au moins un type de donnees.")
        return

    payload = extract_scope(idx, chosen, scope, project_id, project_name)
    meta = payload["metadata"]
    st.caption(f"Perimetre : {meta['scope']}  |  " + "  |  ".join(f"{k}: {v}" for k, v in meta["counts"].items()))
    if meta["unresolved_connectors"]:
        st.warning(f"{meta['unresolved_connectors']} connecteur(s) avec extremite(s) non resolue(s) "
                   "(signalees dans les colonnes *_note).")
    tabs = st.tabs([label(k).split(" (")[0] for k in payload["data"]])
    for tab, rows in zip(tabs, payload["data"].values(), strict=True):
        with tab:
            if rows:
                show_df(to_frame(rows))
            else:
                st.caption("Aucune donnee dans ce perimetre.")

    st.divider()
    stem = safe_name(f"syson_{(project_name or project_id)[:24]}").replace(" ", "_")
    c1, c2, c3 = st.columns(3)
    data = payload["data"]
    if len(data) == 1:
        (only, rows), = data.items()
        c1.download_button("Telecharger CSV", to_csv(rows), f"{stem}_{safe_name(only)}.csv", "text/csv")
    else:
        c1.download_button("Telecharger CSV (zip)", to_csv_zip(data), f"{stem}_csv.zip", "application/zip")
    c2.download_button("Telecharger Excel", to_excel(payload), f"{stem}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c3.download_button("Telecharger JSON", to_json(payload), f"{stem}.json", "application/json")
