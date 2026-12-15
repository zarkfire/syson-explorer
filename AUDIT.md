# Audit technique et métier SysML v2 / SysON

## Périmètre et niveau de preuve

Audit du code, des fixtures, tests, scripts CLI, configuration et documentation du dépôt au 1 décembre 2026. La fixture est synthétique : aucune connexion à une instance SysON n'a été effectuée. Les constats sur la représentation REST propre à une instance doivent donc être confirmés sur son OpenAPI et ses réponses réelles.

Sources normatives et techniques consultées : [spécification OMG SysML v2.0](https://www.omg.org/spec/SysML/2.0/Language/PDF), [API et Services SysML v2](https://github.com/Systems-Modeling/SysML-v2-API-Services), [documentation/API SysON (changelog du dépôt)](https://github.com/eclipse-syson/syson/blob/main/CHANGELOG.adoc). OMG distingue le langage SysML v2, qui spécialise KerML, de la spécification API/Services. Le changelog SysON documente notamment `GET /projects/{projectId}/commits/{commitId}/elements`, les relations et les racines; les éléments REST ne sont pas un graphe navigable prêt à l'emploi et l'implémentation ne doit pas assimiler chaque lien JSON à une propriété de containment.

## Architecture observée

- `app.py` construit les onglets Streamlit, choisit un projet et expose exploration JSON/type, analyse, extraction et diagnostic.
- `api/client.py` encapsule GET, authentification Basic/Bearer, pagination par `Link`, TTL cache, projets/commits/éléments. `config/settings.py` lit `.env`; `api/errors.py` traduit les erreurs HTTP/connexion.
- `models/index.py` construit l'index par identifiant, les parents/enfants, chemins, référence et typage à partir de clés de `config/schema.py` configurables par overrides.
- `extractors/` fournit les extracteurs de Parts, Ports, Packages, Connectors, et une vue générique par type pour les autres concepts. `services/extraction.py` filtre ces lignes par portée; `services/exchanges.py` calcule voisinage et matrice N2.
- `ui/` consomme les services, `visualization/graph.py` génère du DOT, `export/exporters.py` produit CSV/ZIP/Excel/JSON. `extract_cli.py` utilise les mêmes traitements hors Streamlit. `probe_api.py` sonde et sauvegarde des réponses.
- Les tests couvrent API simulée (`responses`), extraction, exports, graphe et rendu Streamlit. Ils ne constituent pas une validation SysON réelle.

## Fonctionnement réel et constats sémantiques

### Structure, références et définitions/usages

`ModelIndex._build_parents` reconstruit une hiérarchie heuristique depuis des clés configurables; il ne représente pas les différentes catégories de relation (propriété, typage, spécialisation, référence, allocation) comme des arêtes distinctes. En particulier, `ownedRelatedElement` sur tous les Relationships pouvait transformer un classifier référencé par un `FeatureTyping` en enfant du lien puis fausser ses chemins et portées. Corrigé : cette clé n'induit la propriété que pour un type Membership. Les Memberships continuent à être transparents pour atteindre l'owner réel.

`typed_by` ne résout que des champs `type` configurés ou des relations `*Typing` accessibles dans certains conteneurs. Les spécialisations, redéfinitions, sous-ensembles, références externes/hors commit, imports et héritage transitif ne sont pas résolus comme une closure sémantique. Les résultats « typé par » ne doivent donc pas être lus comme une analyse complète des classifiers.

`PartExtractor` distingue les types `PartUsage` et `PartDefinition`, mais `is_reference` est rendu brut, et les enfants sont une liste des parts directement indexées. `PackageExtractor` vise `Package`/`LibraryPackage`; les membership/import et éléments de bibliothèques peuvent ne pas être présents dans le même commit ou dans la portée sélectionnée.

`PortExtractor` montre les `PortUsage` détenus directement et les ports directs du `PartDefinition` typé. Il ne calcule pas la spécialisation/redéfinition/conjugaison héritée transitivement; le rendu hérité réutilise l'ID du port de définition et ne crée pas un faux ID d'usage, mais l'origine devrait rester visible. Les directions et conjugaisons ne sont pas déduites quand absentes.

### Connecteurs et flux

`ConnectorExtractor` résout une extrémité via `ReferenceSubsetting.referencedFeature` et `FeatureChaining`, ou via un port/part. C'est une stratégie ciblée sur la fixture, pas un résolveur général de toutes expressions de référence KerML/SysML. Le modèle garde désormais chaque end dans `ends`; les champs `source_*`/`target_*` ne sont posés que pour exactement deux extrémités, évitant de présenter les deux premières extrémités d'un connecteur n-aire comme un échange binaire.

Avant correction, `exchanges_between`, N2, l'export `exchanges` et la page « Echanges » comptaient tout `ConnectionUsage` binaire comme un échange dirigé ou non. Or une connexion structurelle et un flux décrivent des sémantiques distinctes. Désormais seuls les types configurés dans `flow_types` et ayant exactement deux ends alimentent échanges, N2 et le graphe de flux; les connexions restent extraites et visibles dans « Analyse des Parts ». Le champ `item` demeure une valeur déclarée observée, pas la preuve autonome d'un transfert. La classification par type ne contrôle pas toutes les contraintes de modèle ni les ItemFlows représentés séparément.

### Autres concepts, API, interface et performances

Requirements, Interfaces, Actions, States, Allocations, Associations et ItemDefinitions sont aujourd'hui des extractions génériques : type, nom, chemin, owner, typage et nombre d'enfants. L'application ne reconstruit pas les relations `satisfy/derive/verify`, les membres/ends d'interface, le comportement d'action, les états/transitions, ni les relations d'allocation. Elle ne doit pas encore être présentée comme outil de traçabilité ou d'analyse comportementale.

Le client suit `Link rel=next` et n'envoie `page[size]` que si configuré, mais avant correction suivait aussi une URL absolue d'un autre hôte avec la session authentifiée. **Constat du 14 décembre 2026 : le code actuel (`api/client.py::get_all`) ne refuse toujours pas un lien hors origine/racine API ; le correctif décrit ci-dessous n'est pas présent dans le code et reste à faire.** Le cache est en mémoire et par client; le cache d'index Streamlit était distinct : le bouton actualiser effaçait le cache HTTP mais pas l'index, désormais invalidé aussi. La sélection du dernier commit (`commits[-1]`) suppose que l'ordre renvoyé est chronologique; à valider sur l'instance. Les modèles volumineux sont chargés entièrement en mémoire, avec index, extractions mémorisées et tables Streamlit : pas de chargement incrémental.

Le graphe DOT échappe guillemets et affiche les ID; l'aperçu général distingue mal les éléments homonymes, et seules les vues binaires sont projetées. La recherche d'exploration est locale au tableau chargé et le JSON brut est limité à 500 IDs affichables. Les exports sont déjà multi-formats, mais les datasets génériques n'ont qu'une forme tabulaire minimale. `probe_api.py` et `extract_cli.py` couvrent un mode opératoire utile sans serveur supplémentaire.

## Priorités proposées

| Priorité | Problème et proposition | Valeur / effort | Modules, risques et validation |
|---|---|---|---|
| P0 | Confusion connexion/flux; connecteurs n-aires tronqués. Corrigé : catégorie de flux explicite, analyses binaires réservées aux flux à deux ends, conservation de toutes les ends. | Résultats de communication moins trompeurs / moyen | `extractors/connectors.py`, `services/exchanges.py`, `services/extraction.py`, UI/graphes; risque de compatibilité des exports `exchanges`; tests synthétiques distinction structural/flow et n-aire. |
| P0 | Interprétation de `ownedRelatedElement` comme containment universel. Corrigé : uniquement Membership. | Chemins et portées plus fiables / faible | `models/index.py`; tests parent/enfant sur typing. Confirmer davantage de formes sérialisées réelles. |
| P0 | Pagination `Link` inter-origine pouvait transmettre les credentials. **Non corrigé dans le code au 14 décembre 2026** : ajouter la validation origine et chemin avant le GET suivant. | Confidentialité des jetons / faible | `api/client.py`; test d'URL externe et test Link normal. |
| P1 | Peu de preuves SysON et noms/champs configurables non qualifiés par version. Capturer des fixtures anonymisées par version et documenter version serveur/OpenAPI. | Fiabilité des extracteurs / moyen | `probe_api.py`, `tests/fixtures`, `config/schema.py`; risque de données sensibles dans les fixtures; revue d'anonymisation et tests contractuels. |
| P1 | Résolution d'extrémités limitée; interfaces/ports hérités ne couvrent que typage direct. Ajouter une couche de résolution ciblée, traçable et testée contre payloads réels, sans inférences silencieuses. | Analyse d'architecture / élevé | `models/index.py`, extracteurs, diagnostic; risque de faux liens; tests d'identifiants source, cas dangling et cycles. |
| P1 | Le bouton rafraîchir laissait un `ModelIndex` Streamlit périmé. Corrigé par invalidation projet. | Données cohérentes après rafraîchissement / faible | `app.py`; smoke test à renforcer sur rechargement d'un modèle changé. |
| P2 | Traçabilité requirement / allocation et vérification absentes. Ajouter tables de relations fondées sur les types/ends observés et une matrice source-cible. | Revue de couverture et impact système / élevé | extracteur relationnel, diagnostic, export; nécessite fixtures réelles et confirmation des champs SysON. |
| P2 | Comportements, états/transitions, interfaces et item flows ne sont que des listes de types. Construire analyses métier séparées, une fois payloads validés. | Exploitation de l'architecture comportementale / élevé | extracteurs spécialisés et vues; risque de prendre membership/ownership pour sémantique. Valider contre exemples normatifs et SysON. |
| P2 | Aucun diff de commits et matrice N2 exportable séparément. Ajouter comparaison de snapshots seulement après validation de la récupération de commits. | Revue d'évolution d'architecture / moyen | client, service diff, export; éviter de confondre changement d'ID et changement sémantique. |
| P3 | Chargement complet et UI peu adaptée aux grandes listes. Mesurer sur gros modèle réel avant d'ajouter pagination UI/cache disque. | Réactivité / effort moyen-élevé | `ui/analysis.py`, client et index; complexité de cohérence cache. Profilage avant choix. |
| P3 | Les labels d'éléments homonymes dans graphe/exploration et la recherche d'attributs sont limités. Ajouter qualification par chemin et filtres sans recharger le modèle. | Navigation / faible-moyen | UI et labels de graphe; tests de doublons. |

## Changements réalisés et validation

- `extractors/connectors.py`: conservation des ends et classification `semantic_kind`/`is_flow`; absence de projection source/cible si cardinalité différente de deux.
- `services/exchanges.py`, `services/extraction.py`, `ui/analysis.py`, `visualization/graph.py`: les analyses dites flux/échanges/N2 ne comptent que les flux binaires; les connecteurs structurels restent consultables séparément.
- `models/index.py`: containment de `ownedRelatedElement` restreint aux Memberships.
- `api/client.py`: refus des liens de pagination hors racine API.
- `app.py`: invalidation aussi de l'index métier lors du rafraîchissement.
- Fixture synthétique enrichie d'un flux binaire; tests sur sémantique, cardinalité n-aire, pagination externe et Streamlit. README et ce rapport mis à jour.
- Vérification exécutée : `.venv\\Scripts\\python.exe -m pytest -q` — **43 tests réussis**. Tests unitaires et Streamlit sont simulés; aucune instance SysON réelle n'a été testée. Pas de dépendance ajoutée.

## Suite recommandée

1. Obtenir un échantillon SysON anonymisé qui contient Connection, Flow, ItemFlow, Interface, Membership, Typing, Subsetting et références de bibliothèque; comparer chaque hypothèse aux réponses de l'instance.
2. Ajouter la provenance par relation (ID du relationship, type, champ REST observé) aux analyses et diagnostics.
3. Implémenter la traçabilité des Requirements/Allocations après validation du format; fournir la liste des relations non résolues plutôt qu'une couverture calculée à partir des seuls noms.
4. Mesurer mémoire/temps sur un gros modèle et tester la sélection de commit/cache avant d'introduire un chargement incrémental.
