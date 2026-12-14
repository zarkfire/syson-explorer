"""Onglet 11 : requetes combinables enregistrees, jeux d'elements et annotations locales.

Tout est stocke localement sur le poste (services/local_store.py), par projet. Rien n'est envoye a SysON.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

import pandas as pd
import streamlit as st

from config import schema
from export.exporters import to_csv
from models.index import ModelIndex
from models.relations import relation_graph
from services.local_store import DEFAULT_SET, STATUSES, LocalStore
from services.query import (NUM_FIELDS, PRESETS, REL_FIELDS, TEXT_FIELDS, Criterion, Query, ops_for,
                            run_query, validate)
from services.selection import OPERATIONS, members
from ui.analysis import element_choices, load_index
from ui.compat import show_df
from ui.state import render_status

BASE_FIELDS = TEXT_FIELDS + NUM_FIELDS + REL_FIELDS
CRITERIA_MAX = 8
NO_PRESET = "Aucune (criteres ci-dessous)"
NO_SAVED = "(aucune requete enregistree)"
NO_SET = "(aucun jeu)"
FIELD_LABELS = {
    "type": "Type (@type)",
    "name": "Nom",
    "id": "Identifiant (@id)",
    "path": "Chemin dans le modele",
    "owner": "Element proprietaire",
    "n_children": "Nombre d'elements contenus",
    "n_relations_out": "Nombre de relations sortantes",
    "n_relations_in": "Nombre de relations entrantes",
    "n_unresolved": "Nombre de references non resolues",
    "relation_out": "Relation sortante",
    "relation_in": "Relation entrante",
}
STATUS_LABELS = {"": "(aucun)", "a verifier": "A verifier", "valide": "Valide", "anomalie": "Anomalie"}
COMBINE_LABELS = {"AND": "Tous les criteres (ET)", "OR": "Au moins un critere (OU)"}


def get_local_store(project_id: str) -> LocalStore:
    return LocalStore(project_id)


def property_fields(idx: ModelIndex, limit: int = 40) -> list[str]:
    """Champs `property:<champ>` proposes : proprietes simples les plus frequentes du modele."""
    structural = (set(schema.get("child_keys")) | set(schema.get("relationship_keys"))
                  | set(schema.get("owner_keys")) | {"@id", "@type"})
    counts: Counter[str] = Counter()
    for el in idx.elements:
        for key, value in el.items():
            if key not in structural and not isinstance(value, (dict, list)):
                counts[key] += 1
    return [f"property:{key}" for key, _ in counts.most_common(limit)]


def _ops_field(field: str) -> str:
    return "name" if field.startswith("property:") else field


def _field_label(field: str) -> str:
    if field in FIELD_LABELS:
        return FIELD_LABELS[field]
    if field.startswith("property:"):
        return "Propriete : " + field.split(":", 1)[1]
    return field


def _select(container: Any, label: str, options: list[str], key: str, index: int = 0,
            format_func: Callable[[str], str] = str) -> str:
    """Selectbox dont l'etat est reinitialise si l'ancienne valeur n'existe plus."""
    if st.session_state.get(key) not in options:
        st.session_state.pop(key, None)
    return str(container.selectbox(label, options, index=index, key=key, format_func=format_func))


def _parse_tags(text: str) -> list[str]:
    return [t.strip() for t in text.split(",") if t.strip()]


def _fill_editor(q: Query) -> None:
    criteria = q.criteria[:CRITERIA_MAX]
    st.session_state["qs_preset"] = NO_PRESET
    st.session_state["qs_combine"] = q.combine
    st.session_state["qs_n"] = len(criteria)
    for i, c in enumerate(criteria):
        st.session_state[f"qs_field_{i}"] = c.field
        st.session_state[f"qs_op_{i}_{_ops_field(c.field)}"] = c.op
        st.session_state[f"qs_val_{i}"] = c.value


def _criteria_editor(idx: ModelIndex) -> tuple[list[Criterion], str]:
    st.session_state.setdefault("qs_n", 1)
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    combine = str(c1.radio("Combinaison des criteres", ["AND", "OR"], horizontal=True, key="qs_combine",
                           format_func=lambda v: COMBINE_LABELS.get(v, v),
                           help="ET : tous les criteres doivent etre vrais. OU : au moins un critere suffit."))
    n = int(c2.number_input("Nombre de criteres", min_value=0, max_value=CRITERIA_MAX, step=1, key="qs_n",
                            help="Chaque critere est une ligne : champ, operateur, valeur."))
    base_options = list(BASE_FIELDS) + property_fields(idx)
    criteria: list[Criterion] = []
    for i in range(n):
        current = st.session_state.get(f"qs_field_{i}")
        options = base_options if not current or current in base_options else [*base_options, current]
        c1, c2, c3 = st.columns([3, 2, 3], vertical_alignment="bottom")
        field = _select(c1, f"Champ {i + 1}", options, f"qs_field_{i}", format_func=_field_label)
        ops = ops_for(_ops_field(field))
        op = _select(c2, f"Operateur {i + 1}", list(ops), f"qs_op_{i}_{_ops_field(field)}")
        disabled = op in ("existe", "n'existe pas")
        value = str(c3.text_input(f"Valeur {i + 1}", key=f"qs_val_{i}", disabled=disabled,
                                  placeholder="Sans objet" if disabled else "Texte a comparer"))
        criteria.append(Criterion(field, op, value))
    return criteria, combine


def _scope_choice(idx: ModelIndex) -> str | None:
    c1, c2 = st.columns([1, 2], vertical_alignment="bottom")
    query = c1.text_input("Filtrer la portee (nom, type ou identifiant)", key="qs_scope_q",
                          placeholder="Laisser vide pour tout le modele")
    choices = element_choices(idx, query)
    labels = ["(tout le modele)", *choices]
    label = _select(c2, "Restreindre a un element et ses descendants", labels, "qs_scope")
    return None if label == "(tout le modele)" else choices[label]


def _saved_queries_bar(local: LocalStore) -> None:
    saved_names = sorted(local.queries)
    c1, c2, c3 = st.columns([3, 1, 1], vertical_alignment="bottom")
    saved_pick = _select(c1, "Requetes enregistrees", [NO_SAVED] + saved_names, "qs_saved")
    has_saved = saved_pick in local.queries
    if c2.button("Charger", key="qs_load", disabled=not has_saved,
                 help="Charge la requete choisie dans l'editeur ci-dessous."):
        _fill_editor(Query.from_dict(local.queries[saved_pick]))
        st.rerun()
    if c3.button("Supprimer", key="qs_delete", disabled=not has_saved,
                 help="Supprime la requete choisie. Le modele dans SysON n'est jamais touche."):
        local.delete_query(saved_pick)
        st.rerun()


def _render_queries(idx: ModelIndex, local: LocalStore) -> list[str]:
    st.markdown("### Requetes")
    st.caption("Compose des criteres (champ, operateur, valeur) combines en ET ou en OU. Les relations "
               "techniques ne sont jamais renvoyees.")
    _saved_queries_bar(local)
    preset = str(st.selectbox("Requete predefinie", [NO_PRESET, *PRESETS], key="qs_preset",
                              help="Choisis une requete prete a l'emploi ou compose tes criteres ci-dessous."))
    if preset == NO_PRESET:
        criteria, combine = _criteria_editor(idx)
        scope_id = _scope_choice(idx)
        query = Query(criteria, combine, scope_id)
    else:
        st.caption("Requete predefinie selectionnee : les criteres personnalises ne sont pas utilises.")
        query = PRESETS[preset]

    graph = relation_graph(idx)
    result_ids: list[str] = []
    valid = True
    try:
        validate(query)
        result_ids = run_query(idx, graph, query)
    except ValueError as e:
        valid = False
        st.error(f"Requete invalide : {e}")
    if valid:
        st.metric("Elements trouves", len(result_ids))
        if result_ids:
            rows = members(idx, result_ids)
            show_df(pd.DataFrame(rows))
            st.download_button("Telecharger les resultats (CSV)", to_csv(rows), "resultats_requete.csv",
                               "text/csv", key="qs_export_csv")
        else:
            st.info("Aucun element ne correspond. Essaie un critere plus large (ex. « contient ») ou retire "
                    "un critere.")
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    name = c1.text_input("Nom de la requete a enregistrer", key="qs_save_name",
                         placeholder="Ex. Usages sans typage")
    if c2.button("Enregistrer la requete", key="qs_save", type="primary"):
        if not name.strip():
            st.warning("Donne un nom a la requete.")
        elif not valid:
            st.error("Requete invalide : non enregistree.")
        else:
            local.save_query(name, query.to_dict())
            st.success(f"Requete « {name.strip()} » enregistree localement.")
    return result_ids if valid else []


def _set_rows(idx: ModelIndex, local: LocalStore, ids: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row, eid in zip(members(idx, ids), ids, strict=True):
        annotation = local.annotation(eid)
        row["statut"] = annotation["status"] if annotation else ""
        row["tags"] = ", ".join(annotation["tags"]) if annotation else ""
        row["commentaire"] = annotation["comment"] if annotation else ""
        rows.append(row)
    return rows


def _render_set_selection(idx: ModelIndex, local: LocalStore, set_names: list[str]) -> None:
    c1, c2, c3 = st.columns([3, 1.4, 1.4], vertical_alignment="bottom")
    pick = _select(c1, "Jeu enregistre", [NO_SET] + set_names, "qs_set_pick")
    if pick not in local.sets:
        return
    rows = _set_rows(idx, local, local.set_ids(pick))
    show_df(pd.DataFrame(rows))
    c2.download_button("Telecharger (CSV)", to_csv(rows), "jeu_elements.csv", "text/csv", key="qs_set_csv",
                       help="Exporte le jeu selectionne avec ses annotations locales.")
    if c3.button("Supprimer le jeu", key="qs_set_delete",
                 help="Supprime le jeu sur ce poste. Aucun element n'est supprime dans SysON."):
        local.delete_set(pick)
        st.rerun()


def _render_set_operations(idx: ModelIndex, local: LocalStore, set_names: list[str]) -> None:
    st.markdown("**Operations entre deux jeux**")
    if not set_names:
        st.caption("Enregistre au moins un jeu pour utiliser les operations.")
        return
    c1, c2, c3 = st.columns(3, vertical_alignment="bottom")
    a_name = _select(c1, "Jeu A", set_names, "qs_set_a")
    b_name = _select(c2, "Jeu B", set_names, "qs_set_b")
    operation = _select(c3, "Operation", list(OPERATIONS), "qs_set_op")
    result = OPERATIONS[operation](local.set_ids(a_name), local.set_ids(b_name))
    st.caption(f"Resultat : {len(result)} element(s)")
    if result:
        show_df(pd.DataFrame(members(idx, result)))
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    op_name = c1.text_input("Nom du nouveau jeu (enregistrer le resultat)", key="qs_set_op_name",
                            placeholder="Ex. Communs")
    if c2.button("Enregistrer le resultat", key="qs_set_op_save"):
        if not op_name.strip():
            st.warning("Donne un nom au nouveau jeu.")
        else:
            local.put_set(op_name, result)
            st.success(f"Jeu « {op_name.strip()} » enregistre ({len(result)} element(s)).")


def _render_sets(idx: ModelIndex, local: LocalStore, result_ids: list[str]) -> None:
    st.markdown("### Jeux d'elements locaux")
    st.caption("Un jeu est une liste d'identifiants enregistree sur ce poste. Un identifiant absent du modele "
               "reste visible et signale.")
    set_names = sorted(local.sets)
    if set_names:
        _render_set_selection(idx, local, set_names)
    else:
        st.info("Aucun jeu enregistre. Saisis un nom ci-dessous, puis ajoute les resultats d'une requete ou "
                "cree un jeu vide.")

    st.session_state.setdefault("qs_set_name", DEFAULT_SET if not set_names else "")
    c1, c2, c3 = st.columns([3, 2, 1.5], vertical_alignment="bottom")
    set_name = c1.text_input("Nom du jeu", key="qs_set_name", placeholder="Ex. Panier").strip()
    if c2.button("Ajouter les resultats de la requete", key="qs_set_add_result", disabled=not result_ids,
                 help="Ajoute les elements trouves par la requete ci-dessus au jeu nomme a gauche."):
        if not set_name:
            st.warning("Donne un nom au jeu.")
        else:
            added = local.add_to_set(set_name, result_ids)
            st.success(f"{added} element(s) ajoute(s) au jeu « {set_name} ».")
    if c3.button("Creer un jeu vide", key="qs_set_create",
                 help="Cree un jeu vide ; tu peux ensuite y ajouter les resultats d'une requete."):
        if not set_name:
            st.warning("Donne un nom au jeu.")
        else:
            local.put_set(set_name, [])
            st.success(f"Jeu « {set_name} » cree.")

    _render_set_operations(idx, local, set_names)


def _render_annotations(idx: ModelIndex, local: LocalStore) -> None:
    st.markdown("### Annotations locales")
    st.caption("Statut, tags et commentaire par element, enregistres sur ce poste. Jamais envoyes a SysON.")
    query = st.text_input("Filtrer l'element a annoter (nom, type ou identifiant)", key="qs_ann_q",
                          placeholder="Ex. sensor1")
    choices = element_choices(idx, query)
    if not choices:
        st.caption("Aucun element ne correspond.")
        return

    def _load_annotation() -> None:
        picked = choices.get(st.session_state.get("qs_ann_elem", ""))
        annotation = (local.annotation(picked) if picked else None) or {}
        st.session_state["qs_ann_status"] = annotation.get("status", "")
        st.session_state["qs_ann_tags"] = ", ".join(annotation.get("tags", []))
        st.session_state["qs_ann_comment"] = annotation.get("comment", "")

    if st.session_state.get("qs_ann_elem") not in choices:
        st.session_state.pop("qs_ann_elem", None)
    st.session_state.setdefault("qs_ann_status", "")
    st.session_state.setdefault("qs_ann_tags", "")
    st.session_state.setdefault("qs_ann_comment", "")
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    label = c1.selectbox("Element a annoter", list(choices), key="qs_ann_elem", on_change=_load_annotation)
    eid = choices[label]
    current = local.annotation(eid)
    status = str(c2.selectbox("Statut", list(STATUSES), key="qs_ann_status",
                              format_func=lambda s: STATUS_LABELS.get(s, s)))
    if current:
        st.caption(f"Annotation actuelle : statut « {current['status'] or '-'} », tags {current['tags']}, "
                   f"commentaire « {current['comment']} ».")
    else:
        st.caption("Aucune annotation pour cet element.")
    c3, c4 = st.columns([2, 3], vertical_alignment="bottom")
    tags = c3.text_input("Tags (separes par des virgules)", key="qs_ann_tags", placeholder="Ex. urgent, a revoir")
    comment = c4.text_input("Commentaire", key="qs_ann_comment", placeholder="Ex. verifier le typage")
    c1, c2 = st.columns(2, vertical_alignment="bottom")
    if c1.button("Enregistrer l'annotation", key="qs_ann_save", type="primary"):
        local.annotate(eid, status, _parse_tags(tags), comment)
        if local.annotation(eid):
            st.success("Annotation enregistree localement.")
        else:
            st.success("Annotation vide : elle a ete supprimee.")
    if c2.button("Supprimer l'annotation", key="qs_ann_delete", disabled=current is None):
        local.remove_annotation(eid)
        st.success("Annotation supprimee.")


def render_queries_sets(client, project_id: str) -> None:
    idx = load_index(client, project_id)
    if idx is None:
        return
    render_status(client, project_id, "refresh_queries")
    local = get_local_store(project_id)
    st.caption("Requetes, jeux et annotations sont enregistres localement sur ce poste, par projet. "
               "Aucune donnee n'est envoyee a SysON.")
    result_ids = _render_queries(idx, local)
    st.divider()
    _render_sets(idx, local, result_ids)
    st.divider()
    _render_annotations(idx, local)
    with st.expander("Ou sont enregistrees mes donnees locales ?"):
        st.caption(f"Dossier du projet sur ce poste : `{local.dir}`")
        st.caption("Fichiers : `queries.json` (requetes), `sets.json` (jeux), `annotations.json` (annotations). "
                   "Ces fichiers restent sur ce poste et ne sont jamais envoyes a SysON.")
