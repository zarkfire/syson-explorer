"""Mode « Chemins indirects » de l'onglet Echanges : A -> X -> B, Parts voisines, Parts joignables."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from extractors.base import cached_rows
from models.index import ModelIndex
from services.paths import DEFAULT_MAX_HOPS, communicating_parts, find_paths, reachable_parts
from ui.compat import show_df
from visualization.graph import build_paths_dot

CAVEAT = ("Un chemin indique une **connectivité** : il n'implique pas qu'une donnée circule de bout en bout "
          "(le comportement interne des Parts intermédiaires n'est pas connu). Seules les connexions orientées "
          "(flux) imposent un sens ; les connexions non orientées sont traversées dans les deux sens. "
          "Les délégations vers des sous-Parts ne sont pas suivies.")


def render_paths(idx: ModelIndex, labels: dict[str, str]) -> None:
    rows = cached_rows(idx, "connectors")
    names = {pid: path for path, pid in labels.items()}
    c1, c2, c3 = st.columns([3, 3, 2])
    a = labels[c1.selectbox("Part A", list(labels), key="pa_a")]
    b = labels[c2.selectbox("Part B", list(labels), index=min(1, len(labels) - 1), key="pa_b")]
    hops = c3.slider("Sauts maximum", 1, 6, DEFAULT_MAX_HOPS, key="pa_hops")
    st.caption(CAVEAT)
    if a == b:
        st.info("Choisis deux Parts différentes.")
    else:
        paths, truncated = find_paths(rows, a, b, max_hops=hops)
        if not paths:
            st.info(f"Aucun chemin de {hops} saut(s) maximum entre ces deux Parts "
                    "(dans le sens autorisé par les connexions orientées).")
        else:
            st.success(f"{len(paths)} chemin(s)" + (" — liste tronquée à 50" if truncated else ""))
            show_df(pd.DataFrame([{
                "chemin": p.describe(), "sauts": p.length,
                "sens défini sur tous les sauts": "oui" if p.all_directed else "non",
                "connecteurs": "; ".join(h.connector_name for h in p.hops)} for p in paths]))
            st.graphviz_chart(build_paths_dot(paths, a, b))
    with st.expander("Parts connectées à la Part A"):
        direct = communicating_parts(rows, a)
        if direct:
            show_df(pd.DataFrame(direct)[["part", "nb", "connecteurs", "oriente"]])
        else:
            st.caption("Aucune connexion résolue pour cette Part.")
    with st.expander("Parts joignables depuis la Part A"):
        reach = reachable_parts(rows, a, hops)
        if reach:
            show_df(pd.DataFrame(sorted(((names.get(p, p), d) for p, d in reach.items()), key=lambda t: (t[1], t[0])),
                                 columns=["Part", "sauts minimum"]))
        else:
            st.caption("Aucune Part joignable.")
