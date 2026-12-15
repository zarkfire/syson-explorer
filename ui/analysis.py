"""Onglets Streamlit : analyse des Parts et echanges entre Parts (tableaux, etape 3)."""
from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

from api.errors import SysonError
import extractors.connectors
import extractors.parts
import extractors.ports  # noqa: F401
from extractors.base import cached_rows
from models.index import ModelIndex, is_relationship
from ui.compat import show_df
from ui.paths import render_paths
from ui.state import INDEX_PREFIX, fetch_elements, render_status
from visualization.graph import build_exchange_dot, build_overview_dot, connector_style_map
from services.exchanges import connectors_of_part, exchanges_between, n2_matrix

log = logging.getLogger("syson.ui")

CONN_COLS = ["name", "@type", "end1_part_name", "end1_port_name", "end2_part_name", "end2_port_name",
             "sens", "item", "directed", "id", "end1_note", "end2_note", "note"]


def load_index(client, project_id: str) -> ModelIndex | None:
    key = INDEX_PREFIX + project_id
    if key not in st.session_state:
        try:
            st.session_state[key] = ModelIndex(fetch_elements(client, project_id))
        except SysonError as e:
            log.warning("Chargement du modele impossible : %s", e)
            st.error(str(e))
            return None
        except Exception as e:  # erreur inattendue : message clair + trace dans logs/
            log.exception("Erreur inattendue pendant le chargement du modele")
            st.error(f"Erreur inattendue ({type(e).__name__}). Details dans logs/syson_explorer.log.")
            return None
    return st.session_state[key]


def _df(rows: list[dict], cols: list[str] | None = None) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if cols and not df.empty:
        df = df[[c for c in cols if c in df.columns]]
    return df


def element_choices(idx: ModelIndex, query: str = "", limit: int = 300) -> dict[str, str]:
    """Elements selectionnables (hors relations techniques), filtres par recherche : libelle -> id."""
    q = query.strip().lower()
    pairs: list[tuple[str, str]] = []
    for el in idx.elements:
        eid = el.get("@id")
        kind = str(el.get("@type", "?"))
        if not eid or is_relationship(kind):
            continue
        label = f"{idx.path(eid)}  ({kind})"
        if q and q not in f"{label} {eid}".lower():
            continue
        pairs.append((label, eid))
    pairs.sort(key=lambda p: p[0].lower())
    return {f"{label}  [{eid}]": eid for label, eid in pairs[:limit]}


def render_parts(client, project_id: str) -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_parts")
    parts = cached_rows(idx, "parts")
    if not parts:
        st.warning("Aucune PartUsage/PartDefinition trouvee. Verifie les @type avec probe_api.py.")
        return
    only_usage = st.checkbox("Afficher uniquement les usages (PartUsage)", False)
    shown = [p for p in parts if not only_usage or p["kind"] == "usage"]
    show_df(_df(shown, ["name", "kind", "typed_by", "owner_name", "path", "children",
                             "is_reference", "id"]))
    labels = {f"{p['path']}  ({p['kind']})": p["id"] for p in shown}
    if not labels:
        return
    sel = labels[st.selectbox("Part a analyser", list(labels))]
    st.markdown("**Ports**")
    ports = [p for p in cached_rows(idx, "ports") if p["owner_id"] == sel]
    if ports:
        show_df(_df(ports, ["name", "direction", "conjugated", "port_type", "origin", "id"]))
    else:
        st.caption("Aucun port.")
    st.markdown("**Connecteurs**")
    inc = st.checkbox("Inclure les sous-parts", False, key="inc_sub_conn")
    conns = connectors_of_part(idx, sel, inc)
    if conns:
        show_df(_df(conns, CONN_COLS))
    else:
        st.caption("Aucun connecteur.")
    with st.expander("JSON brut de la Part"):
        st.json(idx.by_id[sel])


def render_exchanges(client, project_id: str) -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_exchanges")
    parts = [p for p in cached_rows(idx, "parts") if p["kind"] == "usage"]
    if len(parts) < 2:
        st.info("Il faut au moins deux PartUsage.")
        return
    labels = {p["path"]: p["id"] for p in parts}
    ports_by_id = {p["id"]: p for p in cached_rows(idx, "ports")}

    mode = st.radio("Vue", ["Entre deux Parts", "Voisinage d'une Part", "Vue d'ensemble", "Chemins indirects"],
                    horizontal=True)
    if mode == "Chemins indirects":
        render_paths(idx, labels)
        return
    inc = st.checkbox("Inclure les sous-parts", True, key="ex_inc")
    show_incomplete = st.checkbox("Afficher aussi les liens avec extrémités non rattachées", True,
                                  key="ex_incomplete")
    all_connectors = cached_rows(idx, "connectors")
    incomplete = [r for r in all_connectors if not (r.get("end1_resolved") and r.get("end2_resolved"))]

    def endpoint_in(pid: str | None, target: str) -> bool:
        if pid is None:
            return False
        return idx.is_within(pid, target) if inc else pid == target

    if mode == "Entre deux Parts":
        c1, c2 = st.columns(2)
        a = labels[c1.selectbox("Part A", list(labels), key="ex_a")]
        b = labels[c2.selectbox("Part B", list(labels), index=1, key="ex_b")]
        rows = exchanges_between(idx, a, b, inc)
        if show_incomplete:
            partial = [r for r in incomplete
                       if any(endpoint_in(r.get(f"end{side}_part_id"), target)
                              for side in ("end1", "end2") for target in (a, b))]
            rows.extend({**r, "orientation": "extrémité non rattachée"} for r in partial)
    elif mode == "Voisinage d'une Part":
        a = labels[st.selectbox("Part", list(labels), key="ex_n")]
        rows = connectors_of_part(idx, a, inc)
        if show_incomplete:
            rows.extend(r for r in incomplete
                        if any(endpoint_in(r.get(f"end{side}_part_id"), a)
                               for side in ("end1", "end2")))
    else:
        rows = all_connectors if show_incomplete else [
            r for r in all_connectors if r.get("end1_resolved") and r.get("end2_resolved")]

    # Filtres
    f1, f2 = st.columns(2)
    kinds = sorted({r["@type"] for r in rows})
    chosen = f1.multiselect("Type de connecteur", kinds, default=kinds)
    q = f2.text_input("Filtrer par nom de connecteur ou de port", key="ex_q").strip().lower()
    rows = [r for r in rows if r["@type"] in chosen and (not q or q in " ".join(
        str(r.get(k) or "") for k in ("name", "end1_port_name", "end2_port_name",
                                       "end1_part_name", "end2_part_name")).lower())]

    if not rows:
        st.info("Aucun echange pour cette selection.")
    else:
        show_df(_df(rows, ["orientation"] + CONN_COLS if mode == "Entre deux Parts" else CONN_COLS))
        styles = connector_style_map(str(r.get("@type", "?")) for r in rows)
        legend = " · ".join(f"{kind}: {style['shape']}, {style['color']}"
                            for kind, style in styles.items())
        o1, o2, o3 = st.columns(3)
        as_node = o1.selectbox("Présentation", ["Connecteur en noeud", "Lien direct"]) == "Connecteur en noeud"
        rankdir = o2.selectbox("Disposition", ["LR", "TB"],
                               format_func=lambda value: "Gauche à droite" if value == "LR" else "Haut en bas")
        label_options = ["Type + nombre", "Type", "Aucune"] if mode == "Vue d'ensemble" \
            else ["Nom + type", "Nom", "Type", "Aucune"]
        label_mode = o3.selectbox("Étiquettes", label_options)
        if mode == "Vue d'ensemble":
            st.graphviz_chart(build_overview_dot(rows, rankdir, label_mode))
            st.caption("Type : couleur — " + legend)
            n2 = n2_matrix(rows)
            if not n2.empty:
                st.markdown("**Matrice N2** (valeur = nb de connecteurs ; flux : sens defini ; connexions non orientees : comptees dans les deux sens)")
                st.dataframe(n2)
        else:
            dot, registry = build_exchange_dot(rows, ports_by_id, as_node, rankdir, label_mode)
            st.graphviz_chart(dot)
            o3.download_button("Telecharger le .dot", dot, "echanges.dot", "text/plain")
            st.caption("Trait plein avec fleche = relation orientee (flux, succession ou dependance) ; "
                       "sans fleche = connexion non orientee ; pointilles rouges = extremite non resolue ; "
                       "[in]/[out] = direction du port si definie, ~ = port conjugue.")
            st.caption("Type : forme et couleur — " + legend)
            with st.expander("Naviguer vers les proprietes d'un element du diagramme"):
                names = {f"{idx.name(idx.by_id.get(eid)) or '?'}  ({idx.by_id.get(eid, {}).get('@type')})  "
                         f"[{eid}]": eid for eid in dict.fromkeys(registry.values())}
                pick = st.selectbox("Element", list(names), key="ex_pick")
                st.json(idx.by_id.get(names[pick], {}))

    all_c = cached_rows(idx, "connectors")
    unresolved = [r for r in all_c if not (r.get("end1_resolved") and r.get("end2_resolved"))]
    if unresolved:
        with st.expander(f"{len(unresolved)} connecteur(s) non resolu(s) entierement"):
            show_df(_df(unresolved, CONN_COLS))
