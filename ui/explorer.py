"""Explorateur du modele : arborescence | fiche de l'element | relations, avec historique de navigation.

Trois panneaux (arbre, fiche, relations) dans un seul onglet ; le contexte (element courant, branches
depliees, historique) est conserve en session. Toute la logique est dans services/* (testee sans Streamlit).
"""
from __future__ import annotations

from typing import Any

import streamlit as st

from models.index import ModelIndex, is_relationship
from models.relations import RelationGraph, relation_graph
from services.dependencies import neighborhood, reachable
from services.element_view import describe_element
from services.inspector import specific_info
from services.navigation import NavigationState, breadcrumb
from services.search import search
from services.tree import expand_to, tree_rows, visible_ids
from ui.analysis import load_index
from ui.compat import show_df
from ui.icons import icon
from ui.state import render_status
from visualization.graph import build_neighborhood_dot

NAV_PREFIX, EXP_PREFIX = "nav:", "expanded:"
MAX_RELATION_BUTTONS = 40
MAX_CHILD_BUTTONS = 80


def _nav(project_id: str, idx: ModelIndex) -> NavigationState:
    nav = st.session_state.setdefault(NAV_PREFIX + project_id, NavigationState())
    nav.reset_if_missing(idx)          # apres un rafraichissement, un element disparu ramene aux racines
    return nav


def _expanded(project_id: str) -> set[str]:
    return st.session_state.setdefault(EXP_PREFIX + project_id, set())


def select_in_explorer(project_id: str, idx: ModelIndex, el_id: str) -> bool:
    """Positionne l'Explorateur sur un element (depuis un autre onglet) ; False si l'element est absent."""
    if el_id not in idx.by_id:
        return False
    expand_to(idx, el_id, _expanded(project_id))
    _nav(project_id, idx).goto(el_id)
    return True


def _go(project_id: str, idx: ModelIndex, el_id: str | None) -> None:
    if el_id is not None:
        expand_to(idx, el_id, _expanded(project_id))
    _nav(project_id, idx).goto(el_id)
    st.rerun()


def _types_present(idx: ModelIndex) -> list[str]:
    if "types_present" not in idx.memo:
        idx.memo["types_present"] = sorted({str(e["@type"]) for e in idx.elements
                                            if e.get("@type") and not is_relationship(e["@type"])})
    return idx.memo["types_present"]


# ------------------------------------------------------------------ barre de navigation
def _toolbar(project_id: str, idx: ModelIndex) -> None:
    nav = _nav(project_id, idx)
    c = st.columns([1, 1, 1, 1, 7])
    if c[0].button("◀ Retour", disabled=not nav.can_back, key="xp_back"):
        nav.back()
        st.rerun()
    if c[1].button("Avancer ▶", disabled=not nav.can_forward, key="xp_fwd"):
        nav.forward()
        st.rerun()
    if c[2].button("⬆ Parent", disabled=nav.current is None, key="xp_up"):
        nav.up(idx)
        st.rerun()
    if c[3].button("⌂ Racines", disabled=nav.current is None, key="xp_root"):
        _go(project_id, idx, None)
    trail = breadcrumb(idx, nav.current)
    shown = trail[-5:]
    cols = c[4].columns(len(shown) + (1 if len(trail) > 5 else 0))
    offset = 0
    if len(trail) > 5:
        cols[0].caption("…")
        offset = 1
    for i, (el_id, label) in enumerate(shown):
        if cols[i + offset].button(label, key=f"bc:{i}:{el_id}", disabled=el_id == nav.current):
            _go(project_id, idx, el_id)


# ------------------------------------------------------------------ panneau gauche : recherche + arbre
def _left_panel(project_id: str, idx: ModelIndex) -> None:
    nav, expanded = _nav(project_id, idx), _expanded(project_id)
    q = st.text_input("Rechercher (nom, type ou identifiant)", key="xp_q")
    types = set(st.multiselect("Filtrer par type", _types_present(idx), key="xp_types",
                               format_func=lambda t: f"{icon(t)} {t}"))
    if q.strip():
        found = search(idx, q, types or None, limit=30)
        st.caption(f"{len(found)} resultat(s)" + (" (30 premiers)" if len(found) == 30 else ""))
        for eid in found:
            el = idx.by_id[eid]
            if st.button(f"{icon(el.get('@type'))} {idx.name(el) or '(sans nom)'} · {el.get('@type')}",
                         key=f"sr:{eid}"):
                _go(project_id, idx, eid)
        return
    visible = visible_ids(idx, types or None)
    rows, truncated = tree_rows(idx, expanded, visible)
    if not rows:
        st.info("Aucun element ne correspond.")
    for r in rows:
        c1, c2 = st.columns([1, 7], gap="small")
        if r.n_children and visible is None:
            if c1.button("▾" if r.expanded else "▸", key=f"tg:{r.id}", help="Deplier / replier"):
                expanded.symmetric_difference_update({r.id})
                st.rerun()
        pad = "\u00a0\u00a0\u00a0" * r.level
        if c2.button(f"{pad}{icon(r.type)} {r.name}", key=f"tr:{r.id}",
                     type="primary" if r.id == nav.current else "secondary"):
            _go(project_id, idx, r.id)
    if truncated:
        st.caption("Arbre tronque : filtrer par type ou rechercher pour affiner.")


# ------------------------------------------------------------------ panneau central : fiche
def _roots_overview(project_id: str, idx: ModelIndex) -> None:
    st.subheader("Modele")
    counts: dict[str, int] = {}
    for e in idx.elements:
        t = str(e.get("@type", "?"))
        if not is_relationship(t):
            counts[t] = counts.get(t, 0) + 1
    st.caption(f"{sum(counts.values())} element(s) hors relations techniques. "
               "Choisis un element dans l'arbre ou la recherche.")
    show_df(_df_counts(counts))
    st.markdown("**Racines**")
    for el in idx.roots()[:30]:
        if st.button(f"{icon(el.get('@type'))} {idx.name(el) or '(sans nom)'} · {el.get('@type')}",
                     key=f"rt:{el['@id']}"):
            _go(project_id, idx, el["@id"])


def _df_counts(counts: dict[str, int]):
    import pandas as pd
    pairs = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    return pd.DataFrame(pairs, columns=["@type", "nombre"])


def _child_buttons(project_id: str, idx: ModelIndex, el_id: str) -> None:
    kids = sorted(idx.children(el_id), key=lambda k: ((idx.name(k) or "~").lower(), str(k.get("@type"))))
    if not kids:
        st.caption("Aucun element contenu.")
    for k in kids[:MAX_CHILD_BUTTONS]:
        if st.button(f"{icon(k.get('@type'))} {idx.name(k) or '(sans nom)'} · {k.get('@type')}",
                     key=f"ch:{el_id}:{k['@id']}"):
            _go(project_id, idx, k["@id"])
    if len(kids) > MAX_CHILD_BUTTONS:
        st.caption(f"… et {len(kids) - MAX_CHILD_BUTTONS} autre(s).")


def _graph_tab(project_id: str, idx: ModelIndex, graph: RelationGraph, el_id: str) -> None:
    c1, c2, c3 = st.columns(3)
    depth = c1.slider("Profondeur", 1, 3, 1, key="xp_depth")
    mode = c2.radio("Sens", ["Les deux", "Depend de (sortant)", "Dependants (entrant)"], key="xp_dir")
    hierarchy = c3.checkbox("Inclure la hierarchie", False, key="xp_hier")
    direction = {"Les deux": "both", "Depend de (sortant)": "out", "Dependants (entrant)": "in"}[mode]
    kinds = ("relation", "reference") + (("structure",) if hierarchy else ())
    edges, nodes, truncated = neighborhood(graph, el_id, depth, direction, kinds)
    if len(nodes) <= 1:
        st.info("Aucune relation resolue dans ce perimetre.")
        return
    st.graphviz_chart(build_neighborhood_dot(idx, el_id, edges, nodes))
    st.caption("Trait plein = relation SysML (typage, specialisation...) ; pointille = reference technique ; "
               "Ces dependances sont des liens du modele, pas des flux de donnees.")
    if truncated:
        st.warning("Voisinage tronque (40 elements) : reduire la profondeur.")
    dist = reachable(graph, el_id, direction if direction != "both" else "out", depth, kinds) \
        if direction != "both" else {}
    others = sorted((n for n in nodes if n != el_id), key=lambda n: idx.label(n).lower())
    pick = st.selectbox("Aller a un element du graphe", [""] + others, key="xp_pick",
                        format_func=lambda n: idx.label(n) if n else "—")
    if pick and st.button("Ouvrir", key="xp_open_pick"):
        _go(project_id, idx, pick)
    if dist:
        st.caption(f"{len(dist)} element(s) atteignable(s) en {depth} relation(s) ou moins.")


def _center_panel(project_id: str, idx: ModelIndex, graph: RelationGraph) -> None:
    nav = _nav(project_id, idx)
    if nav.current is None:
        _roots_overview(project_id, idx)
        return
    d = describe_element(idx, graph, nav.current, technical=bool(st.session_state.get("xp_tech")))
    if d is None:
        st.warning("Element introuvable.")
        return
    el = idx.by_id[nav.current]
    st.subheader(f"{icon(d['type'])} {d['name']}")
    st.caption(f"{d['type']} · id `{d['id']}`")
    t_gen, t_prop, t_hier, t_graph, t_tech = st.tabs(["Général", "Propriétés", "Hiérarchie", "Graphe", "Technique"])
    with t_gen:
        info = specific_info(idx, el)
        if info:
            show_df(_df_rows(info))
        c1, c2, c3 = st.columns(3)
        c1.metric("Contenu", d["n_children"])
        c2.metric("Relations sortantes", sum(1 for r in d["outgoing"] if r["nature"] != "structure"))
        c3.metric("Relations entrantes", sum(1 for r in d["incoming"] if r["nature"] != "structure"))
        if d["n_unresolved"]:
            st.warning(f"{d['n_unresolved']} reference(s) vers des elements absents du modele "
                       "(peut-etre des elements de bibliotheque non inclus dans l'export).")
        if d["owner"] and st.button(f"Proprietaire : {icon(d['owner']['type'])} {d['owner']['name']}",
                                    key="xp_owner"):
            _go(project_id, idx, d["owner"]["id"])
        st.caption(f"Chemin : {d['path']}")
    with t_prop:
        if d["properties"]:
            show_df(_df_rows(d["properties"]))
        else:
            st.caption("Aucune propriete scalaire.")
    with t_hier:
        _child_buttons(project_id, idx, nav.current)
    with t_graph:
        _graph_tab(project_id, idx, graph, nav.current)
    with t_tech:
        st.code(d["id"], language=None)
        st.json(d["raw"])


def _df_rows(rows: list[dict[str, Any]]):
    import pandas as pd
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ panneau droit : relations
def _relation_buttons(project_id: str, idx: ModelIndex, rows: list[dict], direction: str) -> None:
    for i, r in enumerate(rows[:MAX_RELATION_BUTTONS]):
        tag = "" if r["nature"] == "relation" else " (réf.)" if r["nature"] == "reference" else " (tech.)"
        label = f"{r['sens']} {r['relation']}{tag} · {icon(r['@type'])} {r['element']}"
        if r["resolu"]:
            if st.button(label, key=f"rl:{direction}:{i}:{r['id']}"):
                _go(project_id, idx, r["id"])
        else:
            st.button("⚠ " + label + " (non résolu)", key=f"rl:{direction}:{i}:{r['id']}", disabled=True)
    if len(rows) > MAX_RELATION_BUTTONS:
        with st.expander(f"{len(rows) - MAX_RELATION_BUTTONS} autre(s)"):
            show_df(_df_rows(rows[MAX_RELATION_BUTTONS:]))


def _relations_panel(project_id: str, idx: ModelIndex, graph: RelationGraph) -> None:
    nav = _nav(project_id, idx)
    st.markdown("**Relations**")
    st.checkbox("Inclure les éléments-relations techniques", key="xp_tech",
                help="Membership, FeatureTyping... : en general replies sur l'element qui les possede.")
    if nav.current is None:
        st.caption("Selectionne un element pour voir ses relations.")
        return
    d = describe_element(idx, graph, nav.current, technical=bool(st.session_state.get("xp_tech")))
    if d is None:
        return
    out = [r for r in d["outgoing"] if r["nature"] != "structure"]
    inc = [r for r in d["incoming"] if r["nature"] != "structure"]
    st.caption("relation = relation SysML repliée (typage, spécialisation…) · (réf.) = champ technique · "
               "la hiérarchie est dans l'onglet « Hiérarchie ».")
    st.markdown(f"Sortantes ({len(out)})")
    _relation_buttons(project_id, idx, out, "out") if out else st.caption("Aucune.")
    st.markdown(f"Entrantes ({len(inc)}) — *utilisations dans le modèle*")
    _relation_buttons(project_id, idx, inc, "in") if inc else st.caption("Aucune.")


# ------------------------------------------------------------------ point d'entree
def render_explorer(client: Any, project_id: str) -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_explorer")
    graph = relation_graph(idx)
    _toolbar(project_id, idx)
    left, center, right = st.columns([1.15, 2.1, 1.4], gap="medium")
    with left:
        _left_panel(project_id, idx)
    with center:
        _center_panel(project_id, idx, graph)
    with right:
        _relations_panel(project_id, idx, graph)
