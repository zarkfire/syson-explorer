
from __future__ import annotations

import json
import uuid
from typing import Any, Iterable, Iterator, Optional
from urllib.parse import quote, urljoin

import requests


# ============================================================
# EXCEPTIONS
# ============================================================

class SysMLAPIError(Exception):
    """Erreur lors d'un appel à l'API SysML v2."""
    pass


class SysMLElementNotFound(SysMLAPIError):
    """Élément SysML introuvable."""
    pass


class SysMLAuthError(SysMLAPIError):
    """Authentification / autorisation refusée (401, 403)."""
    pass


class SysMLConflictError(SysMLAPIError):
    """Conflit lors d'une écriture (409)."""
    pass


# ============================================================
# SYSML ELEMENT
# ============================================================

class SysMLElement:

    def __init__(self, data: dict, api: "SysMLv2API"):
        self.data = data
        self.api = api
        self._relationships_cache: Optional[list[SysMLRelationship]] = None

    # IDENTITY

    @property
    def id(self):
        return self.data.get("@id") or self.data.get("elementId")

    @property
    def name(self):
        return self.data.get("name") or self.data.get("declaredName")

    @property
    def type(self):
        return self.data.get("@type")

    @property
    def qualified_name(self):
        return self.data.get("qualifiedName")

    @property
    def short_name(self):
        return self.data.get("shortName")

    def get_id(self):
        return self.id

    def get_name(self):
        return self.name

    def get_type(self):
        return self.type

    def get_qualified_name(self):
        return self.qualified_name

    def get_short_name(self):
        return self.short_name

    def get_definition(self):
        """
        Retourne les éléments référencés dans la propriété 'definition'.

        Exemple :
            ActionUsage.definition -> ActionDefinition
        """
        return self.get_related("definition")

    def get_definition_element(self):
        """
        Retourne le premier élément de définition.
        """
        definitions = self.get_definition()
        return definitions[0] if definitions else None

    def get_definition_id(self):
        """
        Retourne les IDs des définitions associées.
        """
        return self.get_reference_ids("definition")

    def get_property(self, name, default=None):
        return self.data.get(name, default)

    # BOOLEAN PROPERTIES

    def is_abstract(self):
        return bool(self.data.get("isAbstract", False))

    def is_library_element(self):
        return bool(self.data.get("isLibraryElement", False))

    def is_individual(self):
        return bool(self.data.get("isIndividual", False))

    def is_variation(self):
        return bool(self.data.get("isVariation", False))

    def is_conjugated(self):
        return bool(self.data.get("isConjugated", False))

    def is_sufficient(self):
        return bool(self.data.get("isSufficient", False))

    # REFERENCE MANAGEMENT

    def get_reference_ids(self, property_name: str) -> list[str]:

        value = self.data.get(property_name)

        if value is None:
            return []

        if isinstance(value, dict):
            value = [value]

        if not isinstance(value, list):
            return []

        return [
            item["@id"]
            for item in value
            if isinstance(item, dict) and item.get("@id")
        ]

    def resolve(self, reference: Any):

        if isinstance(reference, SysMLElement):
            return reference

        if isinstance(reference, str):
            return self.api.get_element(reference)

        if isinstance(reference, dict):
            element_id = reference.get("@id")

            if element_id:
                return self.api.get_element(element_id)

        return None

    def get_related(
        self,
        property_name: str,
        resolve: bool = True
    ):

        value = self.data.get(property_name)

        if value is None:
            return []

        if isinstance(value, dict):
            value = [value]

        if not isinstance(value, list):
            return []

        if not resolve:
            return value

        result = []

        for reference in value:
            element = self.resolve(reference)

            if element is not None:
                result.append(element)

        return result

    def get_single_related(self, property_name: str):
        result = self.get_related(property_name)
        return result[0] if result else None

    # COMMON RELATIONS

    @property
    def owner(self):
        return self.get_single_related("owner")

    @property
    def owning_namespace(self):
        return self.get_single_related("owningNamespace")

    @property
    def owning_membership(self):
        return self.get_single_related("owningMembership")

    @property
    def features(self):
        return self.get_related("feature")

    @property
    def owned_features(self):
        return self.get_related("ownedFeature")

    @property
    def members(self):
        return self.get_related("member")

    @property
    def memberships(self):
        return self.get_related("membership")

    @property
    def usages(self):
        return self.get_related("usage")

    @property
    def owned_elements(self):
        return self.get_related("ownedElement")

    @property
    def inherited_features(self):
        return self.get_related("inheritedFeature")

    @property
    def specializations(self):
        return self.get_related("ownedSpecialization")

    @property
    def documentation(self):
        return self.get_related("documentation")

    # RELATIONSHIP ENDPOINT

    @property
    def relationships(self):
        return self.get_relationships()

    def get_relationships(self, refresh=False):

        if self._relationships_cache is not None and not refresh:
            return self._relationships_cache

        return self.api.get_relationships(self.id, refresh=refresh)

    def get_relationships_by_type(self, relationship_type: str):
        return [
            relation
            for relation in self.get_relationships()
            if relation.type == relationship_type
        ]

    def get_relationships_by_types(self, *types):
        return [
            relation
            for relation in self.get_relationships()
            if relation.type in types
        ]

    def get_relationships_by_property(self, property_name: str):
        return [
            relation
            for relation in self.get_relationships()
            if property_name in relation.data
        ]

    def get_direction(self):
        return self.data.get("direction")

    def get_relationships_to(self, element_id: str):

        result = []

        for relation in self.get_relationships():
            ids = set(
                relation.get_reference_ids("relatedElement")
                + relation.get_reference_ids("source")
                + relation.get_reference_ids("target")
            )

            if element_id in ids:
                result.append(relation)

        return result

    # RELATIONSHIP SHORTCUTS

    @property
    def typings(self):
        return self.get_relationships_by_type("FeatureTyping")

    @property
    def subclassifications(self):
        return self.get_relationships_by_type("Subclassification")

    @property
    def owning_memberships(self):
        return self.get_relationships_by_type("OwningMembership")

    @property
    def feature_memberships(self):
        return self.get_relationships_by_type("FeatureMembership")

    @property
    def generalizations(self):
        return [
            relation.get_general()
            for relation in self.subclassifications
            if relation.get_general() is not None
        ]

    @property
    def typing_elements(self):
        return [
            relation.get_typed_feature()
            for relation in self.typings
            if relation.get_typed_feature() is not None
        ]

    @property
    def owned_relationships(self):
        return self.get_related("ownedRelationship")

    # GETTER SHORTCUTS

    def get_owner(self):
        return self.owner

    def get_owning_namespace(self):
        return self.owning_namespace

    def get_owning_membership(self):
        return self.owning_membership

    def get_features(self):
        return self.features

    def get_members(self):
        return self.members

    def get_usages(self):
        return self.usages

    def get_children(self):
        return self.owned_elements

    def get_typings(self):
        return self.typings

    def get_subclassifications(self):
        return self.subclassifications

    def get_owning_memberships(self):
        return self.owning_memberships

    def get_generalizations(self):
        return self.generalizations

    def get_all_relationships(self):
        return self.get_relationships()

    def get_relationships_count(self):
        return len(self.get_relationships())

    # NAVIGATION

    def get_parent(self):
        return self.owner

    def get_ancestor(self):
        return self.get_parent()

    def get_definition_type(self):
        return self.type

    # REPRESENTATION

    def to_dict(self):
        return self.data

    def print_info(self):
        print(f"Name          : {self.name}")
        print(f"Type          : {self.type}")
        print(f"ID            : {self.id}")
        print(f"QualifiedName : {self.qualified_name}")

    # ============================================================
    # HIGH LEVEL NAVIGATION
    # ============================================================

    def get_members_by_definition(self, definition_name):
        """
        Retourne les membres possédant une définition donnée.
        """
        result = []

        for member in self.members:
            definition = member.get_definition_element()

            if definition and definition.get_name() == definition_name:
                result.append(member)

        return result

    def get_relationship_targets(self, relationship_type):
        """
        Retourne directement les targets d'un type de relation.
        """
        return [
            relation.get_target()
            for relation in self.get_relationships_by_type(relationship_type)
            if relation.get_target() is not None
        ]

    def get_relationship_sources(self, relationship_type):
        """
        Retourne directement les sources d'un type de relation.
        """
        return [
            relation.get_source()
            for relation in self.get_relationships_by_type(relationship_type)
            if relation.get_source() is not None
        ]

    def get_redefined_elements(self):
        """
        Retourne les éléments redéfinis.
        """
        return self.get_relationship_targets("Redefinition")

    def get_chained_elements(self):
        """
        Retourne les éléments chaînés.
        """
        return self.get_relationship_targets("FeatureChaining")

    def get_end_features(self):
        """
        Retourne les extrémités d'un connecteur.
        """
        return self.get_relationship_targets("EndFeatureMembership")

    def get_elements_by_definition(self, relationship_type, definition_name):
        """
        Filtre les éléments associés à une relation selon leur définition.
        """
        result = []

        for element in self.get_relationship_targets(relationship_type):
            definition = element.get_definition_element()

            if definition and definition.get_name() == definition_name:
                result.append(element)

        return result

    def get_owner_chain(self, levels=1):
        """
        Remonte la chaîne des propriétaires.
        """
        result = []
        current = self

        for _ in range(levels):
            current = current.get_owner()

            if current is None:
                break

            result.append(current)

        return result

    def get_root_owner(self):
        """
        Retourne le propriétaire le plus haut.
        """
        current = self
        visited = set()

        while current is not None:
            if current.get_id() in visited:
                break

            visited.add(current.get_id())

            parent = current.get_owner()

            if parent is None:
                break

            current = parent

        return current

    # ============================================================
    # IDENTITY / EQUALITY
    # ============================================================

    def __eq__(self, other):
        if self is other:
            return True
        return (
            isinstance(other, SysMLElement)
            and self.id is not None
            and self.id == other.id
        )

    def __hash__(self):
        return hash(self.id) if self.id else id(self)

    # ============================================================
    # TYPING / SPECIALIZATION
    # ============================================================

    def get_typed_by(self):
        """Types (définitions) de cet élément, via FeatureTyping."""
        result = []

        for relation in self.get_relationships_by_type("FeatureTyping"):
            if self.id in relation.get_reference_ids("typedFeature"):
                element = relation.get_type_element()

                if element is not None:
                    result.append(element)

        return result

    def get_instances(self):
        """Features typées par cet élément (inverse de get_typed_by)."""
        result = []

        for relation in self.get_relationships_by_type("FeatureTyping"):
            if self.id in relation.get_reference_ids("type"):
                element = relation.get_typed_feature()

                if element is not None:
                    result.append(element)

        return result

    def get_supertypes(self):
        """Éléments généralisés par cet élément (Subclassification sortantes)."""
        result = []

        for relation in self.get_relationships_by_type("Subclassification"):
            if self.id in relation.get_reference_ids("specific"):
                element = relation.get_general()

                if element is not None:
                    result.append(element)

        return result

    def get_subtypes(self):
        """Éléments qui spécialisent cet élément (Subclassification entrantes)."""
        result = []

        for relation in self.get_relationships_by_type("Subclassification"):
            if self.id in relation.get_reference_ids("general"):
                element = relation.get_specific()

                if element is not None:
                    result.append(element)

        return result

    # ============================================================
    # TREE TRAVERSAL
    # ============================================================

    def walk(
        self,
        max_depth: Optional[int] = None,
        _depth: int = 0,
        _visited: Optional[set] = None
    ) -> Iterator["SysMLElement"]:
        """Parcours en profondeur des éléments possédés (ownedElement)."""
        visited = _visited if _visited is not None else set()

        if self.id in visited:
            return

        visited.add(self.id)
        yield self

        if max_depth is not None and _depth >= max_depth:
            return

        for child in self.get_children():
            yield from child.walk(max_depth, _depth + 1, visited)

    def find_descendants(
        self,
        element_type: Optional[str] = None,
        name: Optional[str] = None,
        max_depth: Optional[int] = None
    ):
        """Descendants filtrés par type et/ou nom (self exclu)."""
        return [
            element
            for element in self.walk(max_depth=max_depth)
            if element is not self
            and (element_type is None or element.type == element_type)
            and (name is None or element.name == name)
        ]

    def print_tree(self, max_depth: Optional[int] = 3):
        """Affiche l'arborescence des éléments possédés."""

        def _print(element, depth, visited):
            if element.id in visited:
                return

            visited.add(element.id)

            print(
                "  " * depth
                + f"- {element.name or '<sans nom>'} [{element.type}]"
            )

            if max_depth is not None and depth >= max_depth:
                return

            for child in element.get_children():
                _print(child, depth + 1, visited)

        _print(self, 0, set())

    def __repr__(self):
        return (
            f"SysMLElement("
            f"name={self.name!r}, "
            f"type={self.type!r}, "
            f"id={self.id!r})"
        )

# ============================================================
# SYSML RELATIONSHIP
# ============================================================

class SysMLRelationship(SysMLElement):
    """
    Représentation d'une relation SysML v2.
    """

    # SOURCE / TARGET

    @property
    def source(self):
        return self.get_related("source")

    @property
    def target(self):
        return self.get_related("target")

    @property
    def related_elements(self):
        return self.get_related("relatedElement")

    def get_source(self):
        result = self.source
        return result[0] if result else None

    def get_target(self):
        result = self.target
        return result[0] if result else None

    def get_sources(self):
        return self.source

    def get_targets(self):
        return self.target

    # GENERIC RELATION PROPERTIES

    @property
    def general(self):
        return self.get_single_related("general")

    @property
    def specific(self):
        return self.get_single_related("specific")

    @property
    def owner(self):
        return self.get_single_related("owner")

    @property
    def owning_feature(self):
        return self.get_single_related("owningFeature")

    @property
    def owning_classifier(self):
        return self.get_single_related("owningClassifier")

    @property
    def owning_type(self):
        return self.get_single_related("owningType")

    # FEATURE TYPING

    def get_typed_feature(self):
        return self.get_single_related("typedFeature")

    def get_type_element(self):
        return self.get_single_related("type")

    # SUBCLASSIFICATION

    def get_general(self):
        return self.general

    def get_specific(self):
        return self.specific

    def get_subclassifier(self):
        return self.get_single_related("subclassifier")

    def get_superclassifier(self):
        return self.get_single_related("superclassifier")

    # MEMBERSHIP

    def get_member_element(self):
        return self.get_single_related("memberElement")

    def get_owned_member_element(self):
        return self.get_single_related("ownedMemberElement")

    def get_membership_namespace(self):
        return self.get_single_related("membershipOwningNamespace")

    def get_member_name(self):
        return self.data.get("memberName")

    def get_member_short_name(self):
        return self.data.get("memberShortName")

    @property
    def visibility(self):
        return self.data.get("visibility")

    # REPRESENTATION

    def print_info(self):
        print(f"Relationship : {self.type}")
        print(f"ID           : {self.id}")

        for field in ("source", "target", "relatedElement"):
            references = self.get_reference_ids(field)

            if references:
                print(f"{field:15}: {references}")

    def __repr__(self):
        return (
            f"SysMLRelationship("
            f"type={self.type!r}, "
            f"id={self.id!r})"
        )

# ============================================================
# QUERY HELPERS
# ============================================================

def _ref(element_id: str) -> dict:
    """Référence JSON vers un élément : {"@id": ...}."""
    return {"@id": element_id}


def constraint(
    property: str,
    value: Any,
    operator: str = "=",
    inverse: bool = False
) -> dict:
    """
    Contrainte primitive pour une requête.

    operator : "=", "<", ">", "in"
    """
    return {
        "@type": "PrimitiveConstraint",
        "property": property,
        "operator": operator,
        "value": value,
        "inverse": inverse,
    }


def and_(*constraints: dict) -> dict:
    return {
        "@type": "CompositeConstraint",
        "operator": "and",
        "constraint": list(constraints),
    }


def or_(*constraints: dict) -> dict:
    return {
        "@type": "CompositeConstraint",
        "operator": "or",
        "constraint": list(constraints),
    }


# ============================================================
# SYSML V2 API CLIENT
# ============================================================

class SysMLv2API:
    """
    Client de l'API REST SysML v2 (OMG Pilot / SysON).

    Le client est lié à un projet et à un commit :

        api = SysMLv2API(url, project_id, commit_id)

    Si commit_id est omis, le head de la branche (branch_id, ou à défaut
    la branche par défaut du projet) est résolu à la première utilisation.
    Si project_id est None, seules les méthodes de niveau serveur
    (list_projects, create_project...) sont utilisables.

    Note : SysON n'implémente qu'une partie de la spécification.
    Les endpoints d'écriture (POST /commits, /projects...) dépendent de
    la version de SysON utilisée.
    """

    def __init__(
        self,
        base_url: str,
        project_id: Optional[str] = None,
        commit_id: Optional[str] = None,
        token: Optional[str] = None,
        timeout: int = 30,
        branch_id: Optional[str] = None,
        page_size: int = 100,
        verify: bool | str = True,
        follow_commits: bool = True
    ):

        self.base_url = base_url.rstrip("/")
        self.project_id = project_id
        self.branch_id = branch_id
        self._commit_id = commit_id
        self.timeout = timeout
        self.page_size = page_size
        # Après un create_commit, se placer automatiquement sur le nouveau commit
        self.follow_commits = follow_commits

        self.session = requests.Session()
        self.session.verify = verify

        self.session.headers.update({
            "Accept": "application/json",
            "Content-Type": "application/json"
        })

        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

        self.element_cache: dict[str, SysMLElement] = {}
        self.relationship_cache: dict[str, SysMLRelationship] = {}

    # ------------------------------------------------------------
    # URLS / CONTEXTE
    # ------------------------------------------------------------

    def _require_project(self) -> str:
        if not self.project_id:
            raise SysMLAPIError("Aucun project_id défini pour ce client.")
        return self.project_id

    @property
    def project_url(self) -> str:
        return f"{self.base_url}/projects/{quote(self._require_project(), safe='')}"

    @property
    def commit_id(self) -> str:
        if self._commit_id is None:
            self._commit_id = self._resolve_head_commit()
        return self._commit_id

    @property
    def endpoint(self) -> str:
        return f"{self.project_url}/commits/{quote(self.commit_id, safe='')}"

    def _resolve_head_commit(self) -> str:
        branch_id = self.branch_id

        if branch_id is None:
            project = self.get_project()
            default_branch = (project or {}).get("defaultBranch") or {}
            branch_id = default_branch.get("@id")

            if not branch_id:
                raise SysMLAPIError(
                    "Impossible de déterminer la branche par défaut du projet."
                )

        branch = self.get_branch(branch_id)
        head = (branch or {}).get("head") or {}

        if not head.get("@id"):
            raise SysMLAPIError(
                f"La branche {branch_id} n'a pas de commit (head vide)."
            )

        return head["@id"]

    def use_commit(self, commit_id: str):
        """Se place sur un commit précis (vide le cache)."""
        self._commit_id = commit_id
        self.clear_cache()
        return self

    def use_branch(self, branch_id: str):
        """Se place sur le head d'une branche (résolu à la demande)."""
        self.branch_id = branch_id
        self._commit_id = None
        self.clear_cache()
        return self

    def use_project(self, project_id: str, commit_id: Optional[str] = None):
        """Change de projet (vide le cache)."""
        self.project_id = project_id
        self.branch_id = None
        self._commit_id = commit_id
        self.clear_cache()
        return self

    # ------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------

    def _send(self, method, url, *, not_found_ok=True, **kwargs):
        """
        Envoie la requête et renvoie l'objet Response
        (None si 404 et not_found_ok).
        """
        try:
            response = self.session.request(
                method,
                url,
                timeout=self.timeout,
                **kwargs
            )
        except requests.RequestException as exc:
            raise SysMLAPIError(
                f"Erreur HTTP {method} {url}: {exc}"
            ) from exc

        status = response.status_code

        if status == 404:
            if not_found_ok:
                return None
            raise SysMLElementNotFound(f"Introuvable : {method} {url}")

        if status in (401, 403):
            raise SysMLAuthError(
                f"Accès refusé ({status}) : {method} {url}"
            )

        if status == 409:
            raise SysMLConflictError(
                f"Conflit (409) : {method} {url} - {response.text[:300]}"
            )

        if status >= 400:
            raise SysMLAPIError(
                f"Erreur HTTP {status} {method} {url}: {response.text[:500]}"
            )

        return response

    def _request(self, method, url, **kwargs):
        """Requête JSON. Renvoie None si 404 ou corps vide."""

        response = self._send(method, url, **kwargs)

        if response is None or not response.content:
            return None

        try:
            return response.json()
        except ValueError as exc:
            raise SysMLAPIError(
                f"Réponse non JSON pour {method} {url}"
            ) from exc

    def _paginate(self, url, params=None, page_size=None, limit=None):
        """
        Itère sur toutes les pages d'une collection
        (pagination par en-tête Link rel="next").
        """
        params = dict(params or {})
        params["page[size]"] = page_size or self.page_size

        next_url, next_params = url, params
        count = 0

        while next_url:
            response = self._send("GET", next_url, params=next_params)

            if response is None or not response.content:
                return

            data = response.json()

            if not isinstance(data, list):
                return

            for item in data:
                yield item
                count += 1

                if limit is not None and count >= limit:
                    return

            link = response.links.get("next", {}).get("url")
            next_url = urljoin(next_url, link) if link else None
            next_params = None  # l'URL "next" contient déjà les paramètres

    def _get_list(self, url, **kwargs):
        return list(self._paginate(url, **kwargs))

    # ------------------------------------------------------------
    # OBJECT FACTORY
    # ------------------------------------------------------------

    @staticmethod
    def _is_relationship_data(data: dict) -> bool:
        return (
            "relatedElement" in data
            or ("source" in data and "target" in data)
        )

    def _wrap_element(self, data):

        if not isinstance(data, dict):
            return None

        # Une relation est toujours enveloppée en SysMLRelationship
        if self._is_relationship_data(data):
            return self._wrap_relationship(data)

        element_id = data.get("@id") or data.get("elementId")

        if not element_id:
            return SysMLElement(data, self)

        if element_id in self.element_cache:
            element = self.element_cache[element_id]
            element.data.update(data)
            return element

        element = SysMLElement(data, self)
        self.element_cache[element_id] = element

        return element

    def _wrap_relationship(self, data):

        if not isinstance(data, dict):
            return None

        relation_id = data.get("@id") or data.get("elementId")

        if not relation_id:
            return SysMLRelationship(data, self)

        if relation_id in self.relationship_cache:
            relation = self.relationship_cache[relation_id]
            relation.data.update(data)
            return relation

        relation = SysMLRelationship(data, self)
        self.relationship_cache[relation_id] = relation

        return relation

    # ------------------------------------------------------------
    # PROJECTS
    # ------------------------------------------------------------

    def list_projects(self) -> list[dict]:
        return self._get_list(f"{self.base_url}/projects")

    def get_project(self, project_id: Optional[str] = None) -> Optional[dict]:
        pid = project_id or self._require_project()
        return self._request(
            "GET", f"{self.base_url}/projects/{quote(pid, safe='')}"
        )

    def create_project(
        self,
        name: str,
        description: Optional[str] = None
    ) -> dict:
        body = {"@type": "Project", "name": name}

        if description:
            body["description"] = description

        return self._request(
            "POST", f"{self.base_url}/projects", json=body
        )

    def update_project(
        self,
        project_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None
    ) -> Optional[dict]:
        body = self.get_project(project_id)

        if body is None:
            raise SysMLElementNotFound(f"Projet introuvable : {project_id}")

        if name is not None:
            body["name"] = name
        if description is not None:
            body["description"] = description

        return self._request(
            "PUT",
            f"{self.base_url}/projects/{quote(project_id, safe='')}",
            json=body
        )

    def delete_project(self, project_id: str) -> Optional[dict]:
        return self._request(
            "DELETE",
            f"{self.base_url}/projects/{quote(project_id, safe='')}"
        )

    def find_project_by_name(self, name: str) -> list[dict]:
        return [p for p in self.list_projects() if p.get("name") == name]

    # ------------------------------------------------------------
    # BRANCHES
    # ------------------------------------------------------------

    def list_branches(self) -> list[dict]:
        return self._get_list(f"{self.project_url}/branches")

    def get_branch(self, branch_id: str) -> Optional[dict]:
        return self._request(
            "GET", f"{self.project_url}/branches/{quote(branch_id, safe='')}"
        )

    def get_default_branch(self) -> Optional[dict]:
        project = self.get_project() or {}
        branch_id = (project.get("defaultBranch") or {}).get("@id")
        return self.get_branch(branch_id) if branch_id else None

    def create_branch(
        self,
        name: str,
        head_commit_id: Optional[str] = None
    ) -> dict:
        """Crée une branche pointant sur head_commit_id (commit courant par défaut)."""
        body = {
            "@type": "Branch",
            "name": name,
            "head": _ref(head_commit_id or self.commit_id),
        }

        return self._request(
            "POST", f"{self.project_url}/branches", json=body
        )

    def delete_branch(self, branch_id: str) -> Optional[dict]:
        return self._request(
            "DELETE",
            f"{self.project_url}/branches/{quote(branch_id, safe='')}"
        )

    # ------------------------------------------------------------
    # TAGS
    # ------------------------------------------------------------

    def list_tags(self) -> list[dict]:
        return self._get_list(f"{self.project_url}/tags")

    def get_tag(self, tag_id: str) -> Optional[dict]:
        return self._request(
            "GET", f"{self.project_url}/tags/{quote(tag_id, safe='')}"
        )

    def create_tag(
        self,
        name: str,
        tagged_commit_id: Optional[str] = None
    ) -> dict:
        body = {
            "@type": "Tag",
            "name": name,
            "taggedCommit": _ref(tagged_commit_id or self.commit_id),
        }

        return self._request(
            "POST", f"{self.project_url}/tags", json=body
        )

    def delete_tag(self, tag_id: str) -> Optional[dict]:
        return self._request(
            "DELETE", f"{self.project_url}/tags/{quote(tag_id, safe='')}"
        )

    # ------------------------------------------------------------
    # COMMITS
    # ------------------------------------------------------------

    def list_commits(self) -> list[dict]:
        return self._get_list(f"{self.project_url}/commits")

    def get_commit(self, commit_id: Optional[str] = None) -> Optional[dict]:
        cid = commit_id or self.commit_id
        return self._request(
            "GET", f"{self.project_url}/commits/{quote(cid, safe='')}"
        )

    def get_commit_changes(
        self,
        commit_id: Optional[str] = None
    ) -> list[dict]:
        """Liste les DataVersion (créations / modifications / suppressions) d'un commit."""
        cid = commit_id or self.commit_id
        return self._get_list(
            f"{self.project_url}/commits/{quote(cid, safe='')}/changes"
        )

    @staticmethod
    def change_upsert(payload: dict) -> dict:
        """Change de création / mise à jour d'un élément (payload complet)."""
        element_id = payload.get("@id") or payload.get("elementId")

        if not element_id:
            raise ValueError("Le payload doit contenir '@id'.")

        return {
            "@type": "DataVersion",
            "identity": _ref(element_id),
            "payload": payload,
        }

    @staticmethod
    def change_delete(element_id: str) -> dict:
        """Change de suppression d'un élément."""
        return {
            "@type": "DataVersion",
            "identity": _ref(element_id),
            "payload": None,
        }

    def create_commit(
        self,
        changes: list[dict],
        description: Optional[str] = None,
        branch_id: Optional[str] = None,
        previous_commit_ids: Optional[list[str]] = None
    ) -> dict:
        """
        Crée un commit à partir d'une liste de changes
        (voir change_upsert / change_delete).
        """
        body: dict[str, Any] = {"@type": "Commit", "change": list(changes)}

        if description:
            body["description"] = description

        if previous_commit_ids:
            body["previousCommit"] = [_ref(c) for c in previous_commit_ids]

        params = {}
        target_branch = branch_id or self.branch_id

        if target_branch:
            params["branchId"] = target_branch

        commit = self._request(
            "POST",
            f"{self.project_url}/commits",
            json=body,
            params=params
        )

        if commit and self.follow_commits and commit.get("@id"):
            self.use_commit(commit["@id"])

        return commit

    # ------------------------------------------------------------
    # ELEMENT WRITE API
    # ------------------------------------------------------------

    def create_element(
        self,
        element_type: str,
        name: Optional[str] = None,
        properties: Optional[dict] = None,
        description: Optional[str] = None
    ) -> Optional[SysMLElement]:
        """
        Crée un élément brut (sans le rattacher à un propriétaire).
        Pour créer un élément dans un Package ou une Definition,
        utiliser create_owned_element.
        """
        element_id = str(uuid.uuid4())

        payload = {"@id": element_id, "@type": element_type}

        if name is not None:
            payload["declaredName"] = name

        payload.update(properties or {})

        self.create_commit(
            [self.change_upsert(payload)],
            description=description or f"Create {element_type}"
        )

        return self.get_element(element_id, refresh=True)

    def create_owned_element(
        self,
        owner_id: str,
        element_type: str,
        name: Optional[str] = None,
        membership_type: Optional[str] = None,
        properties: Optional[dict] = None,
        description: Optional[str] = None
    ) -> Optional[SysMLElement]:
        """
        Crée un élément et la membership qui le rattache à owner_id,
        dans un seul commit.

        membership_type : "OwningMembership" ou "FeatureMembership".
        Par défaut : FeatureMembership si l'élément est un *Usage dont le
        propriétaire est une Definition ou un Usage, sinon OwningMembership.
        """
        if membership_type is None:
            owner = self.get_element(owner_id)
            owner_type = (owner.type if owner else None) or ""

            is_typed_owner = (
                owner_type.endswith("Definition")
                or owner_type.endswith("Usage")
            )

            membership_type = (
                "FeatureMembership"
                if element_type.endswith("Usage") and is_typed_owner
                else "OwningMembership"
            )

        element_id = str(uuid.uuid4())
        membership_id = str(uuid.uuid4())

        element = {
            "@id": element_id,
            "@type": element_type,
            "owningRelationship": _ref(membership_id),
        }

        if name is not None:
            element["declaredName"] = name

        element.update(properties or {})

        membership = {
            "@id": membership_id,
            "@type": membership_type,
            "owningRelatedElement": _ref(owner_id),
            "ownedRelatedElement": [_ref(element_id)],
        }

        self.create_commit(
            [
                self.change_upsert(element),
                self.change_upsert(membership),
            ],
            description=description or f"Create {element_type} {name or ''}".strip()
        )

        return self.get_element(element_id, refresh=True)

    def update_element(
        self,
        element_id: str,
        properties: dict,
        description: Optional[str] = None
    ) -> Optional[SysMLElement]:
        """Met à jour des propriétés d'un élément (lecture, fusion, commit)."""
        current = self.get_element(element_id, refresh=True)

        if current is None:
            raise SysMLElementNotFound(f"Élément introuvable : {element_id}")

        payload = dict(current.data)
        payload.update(properties)

        self.create_commit(
            [self.change_upsert(payload)],
            description=description or f"Update {element_id}"
        )

        return self.get_element(element_id, refresh=True)

    def rename_element(self, element_id: str, new_name: str):
        return self.update_element(
            element_id,
            {"declaredName": new_name},
            description=f"Rename {element_id}"
        )

    def delete_element(
        self,
        element_id: str,
        description: Optional[str] = None
    ) -> dict:
        return self.create_commit(
            [self.change_delete(element_id)],
            description=description or f"Delete {element_id}"
        )

    def delete_elements(
        self,
        element_ids: Iterable[str],
        description: Optional[str] = None
    ) -> dict:
        return self.create_commit(
            [self.change_delete(i) for i in element_ids],
            description=description or "Delete elements"
        )

    # ------------------------------------------------------------
    # ELEMENT READ API
    # ------------------------------------------------------------

    def get_element(self, element_id: str, refresh=False):

        if not refresh:
            if element_id in self.element_cache:
                return self.element_cache[element_id]
            if element_id in self.relationship_cache:
                return self.relationship_cache[element_id]

        url = (
            f"{self.endpoint}/elements/"
            f"{quote(element_id, safe='')}"
        )

        data = self._request("GET", url)

        if data is None:
            return None

        return self._wrap_element(data)

    def require_element(self, element_id: str, refresh=False):
        """Comme get_element, mais lève SysMLElementNotFound si absent."""
        element = self.get_element(element_id, refresh=refresh)

        if element is None:
            raise SysMLElementNotFound(f"Élément introuvable : {element_id}")

        return element

    def iter_elements(self, page_size=None, limit=None):
        """Itère sur tous les éléments du commit (pagination automatique)."""
        url = f"{self.endpoint}/elements"

        for item in self._paginate(url, page_size=page_size, limit=limit):
            element = self._wrap_element(item)

            if element is not None:
                yield element

    def get_elements(self, page_size=None, limit=None):
        """Retourne tous les éléments du commit (toutes les pages)."""
        return list(self.iter_elements(page_size=page_size, limit=limit))

    def load_all(self, page_size=None) -> int:
        """
        Charge tous les éléments dans le cache, pour que find_by_*
        porte sur tout le modèle. Retourne le nombre d'éléments chargés.
        """
        return sum(1 for _ in self.iter_elements(page_size=page_size))

    def get_roots(self):

        url = f"{self.endpoint}/roots"

        return [
            element
            for element in (
                self._wrap_element(item)
                for item in self._paginate(url)
            )
            if element is not None
        ]

    # ------------------------------------------------------------
    # RELATIONSHIP API
    # ------------------------------------------------------------

    def get_relationships(
        self,
        element_id: str,
        refresh=False,
        direction: Optional[str] = None
    ) -> list[SysMLRelationship]:
        """
        direction : None (défaut serveur), "in", "out" ou "both".
        Le cache n'est utilisé que sans direction explicite.
        """

        if direction not in (None, "in", "out", "both"):
            raise ValueError("direction doit valoir 'in', 'out' ou 'both'.")

        element = self.element_cache.get(element_id)

        if (
            direction is None
            and element is not None
            and element._relationships_cache is not None
            and not refresh
        ):
            return element._relationships_cache

        url = (
            f"{self.endpoint}/elements/"
            f"{quote(element_id, safe='')}/relationships"
        )

        params = {"direction": direction} if direction else None

        relationships = [
            relation
            for relation in (
                self._wrap_relationship(item)
                for item in self._get_list(url, params=params)
            )
            if relation is not None
        ]

        if direction is None and element is not None:
            element._relationships_cache = relationships #1569

        return relationships

    def get_incoming_relationships(self, element_id: str):
        return self.get_relationships(element_id, direction="in")

    def get_outgoing_relationships(self, element_id: str):
        return self.get_relationships(element_id, direction="out")

    def get_relationship(self, relationship_id: str):

        if relationship_id in self.relationship_cache:
            return self.relationship_cache[relationship_id]

        url = (
            f"{self.endpoint}/elements/"
            f"{quote(relationship_id, safe='')}"
        )

        data = self._request("GET", url)

        if data is None:
            return None

        return self._wrap_relationship(data)

    # ------------------------------------------------------------
    # QUERIES (côté serveur)
    # ------------------------------------------------------------

    def list_queries(self) -> list[dict]:
        return self._get_list(f"{self.project_url}/queries")

    def get_query(self, query_id: str) -> Optional[dict]:
        return self._request(
            "GET", f"{self.project_url}/queries/{quote(query_id, safe='')}"
        )

    def create_query(
        self,
        name: str,
        select: Optional[list[str]] = None,
        where: Optional[dict] = None,
        scope: Optional[list[str]] = None
    ) -> dict:
        """Enregistre une requête nommée sur le serveur."""
        body = self._build_query(select, where, scope)
        body["name"] = name

        return self._request(
            "POST", f"{self.project_url}/queries", json=body
        )

    def delete_query(self, query_id: str) -> Optional[dict]:
        return self._request(
            "DELETE",
            f"{self.project_url}/queries/{quote(query_id, safe='')}"
        )

    def run_query(self, query_id: str, commit_id: Optional[str] = None):
        """Exécute une requête enregistrée sur le commit courant."""
        url = (
            f"{self.project_url}/queries/"
            f"{quote(query_id, safe='')}/results"
        )

        return [
            self._wrap_element(item)
            for item in self._paginate(
                url, params={"commitId": commit_id or self.commit_id}
            )
        ]

    @staticmethod
    def _build_query(select, where, scope) -> dict:
        body: dict[str, Any] = {"@type": "Query"}

        if select:
            body["select"] = list(select)
        if where:
            body["where"] = where
        if scope:
            body["scope"] = [_ref(s) for s in scope]

        return body

    def query(
        self,
        where: Optional[dict] = None,
        select: Optional[list[str]] = None,
        scope: Optional[list[str]] = None,
        commit_id: Optional[str] = None
    ):
        """
        Requête ad hoc exécutée côté serveur.

        Exemple :
            api.query(where=and_(
                constraint("@type", "PartUsage"),
                constraint("name", "engine"),
            ))

        Sans 'select', retourne des SysMLElement ;
        avec 'select', retourne les dictionnaires partiels bruts.
        """
        body = self._build_query(select, where, scope)

        data = self._request(
            "POST",
            f"{self.project_url}/query-results",
            json=body,
            params={"commitId": commit_id or self.commit_id}
        )

        if not isinstance(data, list):
            return []

        if select:
            return data

        return [self._wrap_element(item) for item in data]

    def search(
        self,
        name: Optional[str] = None,
        element_type: Optional[str] = None,
        **properties
    ):
        """
        Recherche serveur par nom / type / propriétés égales.

            api.search(name="engine", element_type="PartUsage")
        """
        constraints = []

        if element_type:
            constraints.append(constraint("@type", element_type))
        if name:
            constraints.append(constraint("name", name))

        for key, value in properties.items():
            constraints.append(constraint(key, value))

        if not constraints:
            raise ValueError("Au moins un critère de recherche est requis.")

        where = constraints[0] if len(constraints) == 1 else and_(*constraints)

        return self.query(where=where)

    # ------------------------------------------------------------
    # LOCAL SEARCH (sur le cache)
    # ------------------------------------------------------------

    def find_by_id(self, element_id):
        return self.element_cache.get(element_id) or \
            self.relationship_cache.get(element_id)

    def find_by_name(self, name):

        return [
            element
            for element in self.element_cache.values()
            if element.name == name
        ]

    def find_by_qualified_name(self, qualified_name):

        return [
            element
            for element in self.element_cache.values()
            if element.qualified_name == qualified_name
        ]

    def find_by_type(self, element_type):

        return [
            element
            for element in self.element_cache.values()
            if element.type == element_type
        ]

    def find_relationships_by_type(self, relationship_type):

        return [
            relation
            for relation in self.relationship_cache.values()
            if relation.type == relationship_type
        ]

    # ------------------------------------------------------------
    # EXPORT
    # ------------------------------------------------------------

    def export_json(self, path: str, indent: int = 2) -> int:
        """
        Exporte tous les éléments du commit courant dans un fichier JSON.
        Retourne le nombre d'éléments exportés.
        """
        elements = [e.to_dict() for e in self.iter_elements()]

        with open(path, "w", encoding="utf-8") as handle:
            json.dump(elements, handle, ensure_ascii=False, indent=indent)

        return len(elements)

    # ------------------------------------------------------------
    # CACHE MANAGEMENT
    # ------------------------------------------------------------

    def clear_cache(self):

        self.element_cache.clear()
        self.relationship_cache.clear()

    def close(self):
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def __repr__(self):
        return (
            f"SysMLv2API(base_url={self.base_url!r}, "
            f"project_id={self.project_id!r}, "
            f"commit_id={self._commit_id!r})"
        )
