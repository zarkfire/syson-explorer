# Audit fonctionnel SysML v2 — fonctionnalités futures, par ordre de priorité

**Date de l'audit** : 14 décembre 2026.
**Version examinée** : 1.4.1 + travaux non publiés (11 onglets, comparaison d'instantanés, requêtes et jeux d'éléments).
**Objet** : déterminer les fonctionnalités à implémenter ensuite, dans l'ordre, pour un outil de **lecture seule** d'un modèle SysML v2 hébergé dans SysON.
**Niveau de preuve** : lecture du code, des tests et de la documentation du dépôt ; documentation OMG et SysON 2026.11. **Aucune instance SysON réelle n'a été interrogée** : les constats sur les payloads restent à confirmer sur une instance.

## 1. Résumé exécutif

1. L'outil est déjà solide sur la **structure** : Parts, Ports, connecteurs, arborescence, relations, exports et copies locales.
2. Sa faiblesse principale n'est pas le nombre de fonctions, mais la **justesse sémantique** : les familles de relations ne sont pas séparées, et le contexte définition/usage est partiellement perdu.
3. Avant d'ajouter des analyses métier, il faut donc :
   - séparer **connexion, flux, succession, dépendance et allocation** ;
   - résoudre **typage transitif, spécialisation, sous-ensemble, redéfinition et conjugaison** ;
   - distinguer **définition** et **usage** d'un port ou d'une part.
4. Les deux analyses à plus forte valeur suivantes sont la **traçabilité des exigences** et la **matrice d'interfaces avec compatibilité des flux**.
5. Il ne faut pas promettre un **diff de commits SysON** : en 2026.11, SysON expose en pratique un seul commit par projet. Le diff d'instantanés locaux est la bonne stratégie de versionnement.
6. Il ne faut pas promettre un **export SysML v2 textuel complet** à court terme : le risque d'un texte invalide est élevé, et SysON n'exporte pas le format JSON standard OMG.

## 2. Méthode

- Lecture des modules `api/`, `models/`, `extractors/`, `services/`, `ui/`, `export/`, `storage/`, `visualization/` et des 11 onglets.
- Lecture des tests et des fixtures. La fixture est synthétique ; `tests/fixtures/real/` ne contient qu'un mode d'emploi.
- Exécution des contrôles du dépôt : **279 tests réussis, 16 ignorés**, `mypy` et `ruff` propres (à la date de l'audit).
- Lecture de la spécification OMG SysML v2, de l'API Systems Modeling et de la documentation SysON 2026.11.
- Aucun test sur une instance SysON réelle, aucun OpenAPI d'instance interrogé.

## 3. Ce qui fonctionne déjà

| Domaine | État actuel | Limite pour l'analyse |
|---|---|---|
| Structure et possession | Index par `@id`, parents/enfants, chemins, Packages | Hiérarchie reconstruite par heuristique ; Memberships transparents |
| Parts | `PartUsage` et `PartDefinition`, propriétaire, typage direct, enfants | Pas de spécialisation transitive, pas de multiplicité, pas de contexte d'usage |
| Ports | Ports directs et ports du `PartDefinition` typé | Pas d'héritage transitif, pas de redéfinition, pas de direction effective |
| Connecteurs | Extrémités par `ReferenceSubsetting` et `FeatureChaining`, N-aire signalé | Résolveur ciblé ; seules les 2 premières extrémités sont projetées |
| Échanges, N2, chemins | Vues, filtres, graphe, matrice, exports | Mélange connexions, flux, successions et dépendances |
| Explorateur | Arbre, fiche, relations entrantes/sortantes, historique, graphe | Pas de vue « où utilisé », pas de fermeture de spécialisation |
| Contrôle de cohérence | R01 à R60, quatre gravités, export CSV | Surtout intégrité des données et ports ; pas de règles SysML v2 complètes |
| Extraction et exports | CSV/ZIP, Excel, JSON, périmètres modèle/package/Part | Les jeux génériques restent des listes plates |
| Copies locales | SQLite, empreinte par élément, historique, hors-ligne | Pas de synchronisation différentielle |
| Comparaison | Deux éléments, deux jeux, deux instantanés | Diff brut par `@id` et empreinte, sans sémantique de relation |
| Requêtes et jeux | Critères AND/OR, requêtes enregistrées, annotations locales | Pas de requête sémantique (spécialisation, exigence, allocation) |
| Sous-modèle | Descendants, références à profondeur bornée, références sortantes | Pas d'export vers une notation d'échange |

## 4. Couverture du langage SysML v2

| Domaine SysML v2 | Aujourd'hui | Écart principal | Conséquence |
|---|---|---|---|
| Espaces de noms, imports, bibliothèques | Aucune résolution d'import | `MembershipImport`, `NamespaceImport`, `LibraryPackage`, `isLibraryElement` non traités | Les types de bibliothèque sont des références « non résolues » ; faux avertissements |
| Typage et spécialisation | `FeatureTyping` direct | Pas de fermeture `Subclassification`/`Specialization`, ni `Subsetting`, `Redefinition`, `Conjugation` | Ports et parts hérités invisibles ; analyses incomplètes |
| Définition et usage | `kind` usage/définition | Pas de contexte d'occurrence : un port hérité réutilise l'ID de la définition | Deux usages de la même définition peuvent être confondus |
| Connexions | `ConnectionUsage`, `InterfaceUsage`, `BindingConnectorAsUsage` | Pas de distinction fine avec les flux | N2 et chemins peuvent compter une connexion structurelle comme un échange |
| Flux | `FlowUsage`, `ItemFlow`, types hérités | `Dependency` et `SuccessionAsUsage` sont dans `flow_types` | Une dépendance ou une succession devient un « flux » |
| Successions et contrôle | `SuccessionAsUsage` traité comme flux | Pas de catégorie « contrôle » | Chemins de communication faux ; diagnostics faux |
| Dépendances | `Dependency` traité comme connecteur/flux | Pas de vue dédiée derive/refine | Bruit dans les connecteurs ; traçabilité impossible |
| Exigences | Listes `RequirementDefinition`/`RequirementUsage` | Pas de `SatisfyRequirementUsage`, vérification, dérivation, raffinement | Aucune matrice de couverture |
| Allocations | Liste générique | Pas de matrice allocation | Pas d'analyse comportement → structure |
| Comportement | Listes Actions/States | Pas de successions, transitions, gardes, effets | Pas de vue comportementale |
| Variabilité | Absente | `isVariation`, `VariantMembership` non traités | Pas de filtrage par configuration |
| Vues et viewpoints | Absents | `ViewDefinition`, `ViewUsage`, `expose`, `filter` non traités | Pas de vue SysML v2 exposée |
| Métadonnées | Absentes | `MetadataUsage`/`MetadataDefinition` non affichés | Pas de filtre par stéréotype ou statut |
| Échange | CSV, Excel, JSON | Pas de notation textuelle SysML v2 | Difficile de réutiliser le modèle dans un autre outil |

## 5. Constats qui commandent l'ordre des priorités

### 5.1 Les familles de relations ne sont pas séparées

`config/schema.py` place `Dependency` et `SuccessionAsUsage` dans `flow_types`. `services/paths.py::_usable` accepte tout connecteur dont les deux extrémités sont des Parts. `services/exchanges.py::n2_matrix` compte toutes les lignes reçues. `services/extraction.py` met dans le jeu `exchanges` tout connecteur avec deux Parts, y compris une connexion structurelle.

Conséquences :
- une dépendance entre deux Parts peut apparaître comme un flux orienté ;
- un chemin indirect peut traverser une dépendance, et une succession de contrôle si ses extrémités se résolvent en Parts ou en États ;
- le contrôle R60 peut signaler un « mauvais sens » sur une dépendance ;
- l'export `exchanges` ne correspond pas à son nom.

Ce n'est pas un détail de vocabulaire : c'est la base de toutes les analyses de communication, d'interface et d'allocation.

### 5.2 Le contexte définition/usage est partiellement perdu

`extractors/ports.py::ports_of` ajoute les ports du `PartDefinition` typé avec `owner_id` = usage. Mais `extractors/connectors.py::resolve_endpoint` retrouve le parent réel du port, qui est la définition. Deux usages de la même définition peuvent donc être attribués au même port de définition, et les chemins affichent `Définition::port` au lieu de `système.part.port`.

Or SysML v2 distingue la **définition** (le type) et l'**usage** (l'occurrence). Un port hérité n'est pas le port de la définition : c'est une occurrence dans le contexte de l'usage. Sans ce contexte, une analyse d'interface ne peut pas dire quel usage est connecté.

### 5.3 Aucune fermeture sémantique

`models/index.py::typed_by` ne lit que les champs `type` et les relations `*Typing` directement accessibles. Il ne suit pas :
- la spécialisation d'une définition vers ses supertypes ;
- la redéfinition et le sous-ensemble ;
- la conjugaison héritée ;
- les chaînes de features au-delà des cas prévus.

`extractors/ports.py::extract` n'ajoute que les ports du `PartDefinition` directement typé, pas ceux de ses supertypes. Une hiérarchie `PartDefinition A :> B :> C` ne montre pas les ports de `C`.

### 5.4 Les domaines métier sont des listes

Requirements, Interfaces, Actions, States, Allocations et Associations sont extraits par `GenericExtractor` : type, nom, chemin, propriétaire, typage, nombre d'enfants. L'application ne reconstruit pas :
- `satisfy`, `verify`, `derive`, `refine` ;
- les extrémités d'une interface ;
- les successions et transitions ;
- les allocations ;
- les vues et métadonnées.

Les onglets et les exports donnent donc une **inventaire**, pas une **analyse**.

### 5.5 Les contraintes de l'API SysON changent la feuille de route

La documentation SysON 2026.11 indique :
- un seul commit et une seule branche par projet en pratique ; l'ID du commit est celui du projet ;
- la création de commits supplémentaires n'est pas fonctionnelle ;
- pas de route REST pour les bibliothèques ; les bibliothèques sont des projets en lecture seule ;
- pas de support du format JSON standard OMG pour l'import/export ;
- des routes `/branches`, `/commits/{id}/changes` existent, mais leur comportement réel n'est pas garanti (le changelog 2025.1 indiquait que `/changes` renvoyait tous les éléments, pas un vrai diff).

Il faut donc :
- garder le **diff d'instantanés locaux** comme mécanisme de versionnement ;
- ne pas construire une fonctionnalité de diff de commits qui reposerait sur une capacité absente ;
- traiter les références de bibliothèque comme **externes** si elles ne sont pas dans le payload, au lieu de les présenter comme des erreurs.

### 5.6 Documentation et base à aligner

- `AUDIT.md` dit encore que la pagination hors origine n'est pas corrigée ; `api/client.py::_is_api_url` et les tests montrent le contraire.
- `AUDIT.md` dit que seuls les flux alimentent échanges et N2 ; le code inclut aussi les connexions structurelles et les dépendances.
- Les compteurs de tests de `AUDIT.md` et `ROADMAP.md` sont anciens.
- `sysmlv2.py` est un client alternatif avec des opérations d'écriture, importé nulle part. Il ne doit pas être exposé dans une application en lecture seule.

## 6. Fonctionnalités futures, par ordre de priorité

L'ordre combine **risque sémantique**, **valeur pour l'ingénieur système**, **dépendances** et **effort**. Les efforts sont des ordres de grandeur pour un développeur qui connaît déjà le code, hors validation sur données réelles.

| Rang | Priorité | Fonctionnalité | Pourquoi maintenant | Valeur | Effort | Dépend de |
|---:|---|---|---|---|---|---|
| 1 | P0 | **Taxonomie des relations et des flux** | Des dépendances et successions sont comptées comme flux ; N2 et chemins sont faux | Élevée | Moyen | — |
| 2 | P0 | **Socle sémantique : imports, bibliothèques, spécialisation, contexte d'usage** | Ports/parts hérités invisibles ; faux « non résolu » ; usages confondus | Élevée | Élevé | 1, fixture réelle |
| 3 | P1 | **Traçabilité des exigences** | Aucune relation satisfy/verify/derive/refine ; domaines en listes | Élevée | Élevé | 1, 2 |
| 4 | P1 | **Matrice d'interfaces et compatibilité des flux** | N2 existe mais ignore direction effective, conjugaison, type d'item et N-aire | Élevée | Moyen-élevé | 1, 2 |
| 5 | P1 | **Analyse d'impact et réutilisation** | Pas de « où utilisé », ni sous-types, ni redéfinitions | Élevée | Moyen | 2 |
| 6 | P1 | **Diff sémantique d'instantanés** | Le diff actuel est brut ; pas de catégories de changement | Moyenne-élevée | Moyen | 2 (souhaitable) |
| 7 | P2 | **Validation sémantique SysML v2** | R01–R60 couvrent surtout l'intégrité et les ports | Élevée | Élevé | 1, 2 |
| 8 | P2 | **Vues comportementales Actions/États** | Listes seulement ; successions et transitions non exploitées | Élevée si modèles comportementaux | Élevé | 1, 2 |
| 9 | P2 | **Métadonnées et stéréotypes** | Aucun affichage des métadonnées SysML v2 | Moyenne | Moyen | 2 |
| 10 | P3 | **Export textuel SysML v2 ou rapport de revue** | Pas d'échange avec les outils textuels | Moyenne | Élevé | 1, 2 |
| 11 | P3 | **Vues et viewpoints SysML v2** | `ViewUsage`, `expose`, `filter` non lus | Moyenne | Élevé | 2 |
| 12 | P3 | **Variabilité et configurations** | `isVariation`/`VariantMembership` absents ; support SysON partiel | Faible-moyenne | Élevé | 2, confirmation normative |
| 13 | P3 | **Performance et gros modèles** | Chargement complet en mémoire ; tables Streamlit | Moyenne | Élevé | Mesure préalable |
| 14 | P4 | **Expérience utilisateur et distribution** | Assistant, aide, installateur | Moyenne | Moyen-élevé | Indépendant |

### 6.1 Rang 1 — Taxonomie des relations et des flux (P0)

**Problème.** Une seule liste `connector_types` et une seule liste `flow_types` mélangent :
- connexion structurelle (`ConnectionUsage`, `InterfaceUsage`, `BindingConnectorAsUsage`, `Connector`) ;
- flux (`FlowUsage`, `SuccessionFlowUsage` à confirmer, anciens noms conservés) ;
- succession de contrôle (`SuccessionAsUsage`, `Succession`) ;
- dépendance (`Dependency`, `client`/`supplier`) ;
- allocation (`AllocationUsage`).

**Proposition.**
- Définir une famille explicite par relation, avec un champ `family` : `connection`, `flow`, `control`, `dependency`, `allocation`.
- Séparer les extracteurs et les vues : « Connexions », « Flux », « Contrôle », « Dépendances », « Allocations ».
- Réserver la matrice N2 et les chemins aux connexions et flux, avec une option explicite pour inclure le contrôle.
- Ajouter la provenance : ID de la relation, type, champ JSON utilisé.
- Mettre à jour les exports et les couleurs de graphe par famille.

**Critères d'acceptation.**
- Un modèle contenant une `Dependency` entre deux Parts, une `SuccessionAsUsage` entre deux Actions et un `FlowUsage` entre deux Ports donne : 1 flux, 0 dépendance et 0 succession dans la vue « Flux » ; 1 dépendance dans la vue « Dépendances » ; 0 traversée de dépendance dans les chemins.
- La matrice N2 sépare les connexions des flux, ou affiche deux matrices.
- Le contrôle R60 ne s'applique qu'aux flux, jamais aux dépendances ni aux successions.
- Chaque ligne de relation affiche sa provenance.
- Tests unitaires et test Streamlit sur ce modèle mixte.

**Modules.** `config/schema.py`, `extractors/connectors.py` (à scinder), `services/exchanges.py`, `services/paths.py`, `services/model_check.py`, `services/extraction.py`, `ui/analysis.py`, `visualization/graph.py`, `export/exporters.py`.
**Risque.** Changement de schéma des exports ; prévoir une note de migration.
**Effort.** Moyen.

### 6.2 Rang 2 — Socle sémantique (P0)

Trois travaux liés, à livrer ensemble.

**2a. Fermeture de typage et de spécialisation.**
- Suivre `FeatureTyping`, puis `Subclassification`/`Specialization` des définitions.
- Suivre `Subsetting`, `Redefinition`, `Conjugation`.
- Calculer les features effectives d'un usage : ports, parts, attributs, directions.
- Détecter les cycles et les références non résolues ; exposer la chaîne de preuve.
- Compléter le payload global par l'endpoint `/elements/{id}/relationships` pour les relations qui n'y figurent pas, avec cache et pagination.

**2b. Imports, bibliothèques et références externes.**
- Lire `MembershipImport`, `NamespaceImport`, `Expose` et les `LibraryPackage`.
- Utiliser `isLibraryElement` ou les paquets de bibliothèque connus (`ScalarValues`, `ISQ`, `SI`, `Parts`, `Ports`, `Flows`, `Interfaces`, `Requirements`, `Actions`, `States`, `Allocations`, `Views`).
- Classer une cible absente en `externe` (bibliothèque) ou `manquante` (référence cassée), avec une liste séparée.
- Ne jamais compter une référence externe comme une erreur de modèle.
- Si l'API ne donne pas accès à la bibliothèque, proposer une politique explicite : « ignorer », « importer un projet bibliothèque », « vérifier plus tard ».

**2c. Contexte définition/usage.**
- Représenter une occurrence de port par le couple (usage de part, port de définition), pas par le seul ID du port.
- Afficher les chemins d'occurrence (`système.part.port`) en plus du chemin de définition.
- Ne pas fusionner deux usages de la même définition.
- Conserver l'origine d'un port hérité : définition, supertype, redéfinition.

**Critères d'acceptation.**
- Une hiérarchie `PartDefinition A :> B :> C` avec un port dans `C` montre le port hérité sur un usage de `A`, avec son origine.
- Un port conjugué inverse sa direction effective.
- Un port redéfini apparaît une fois, avec la définition d'origine et la redéfinition.
- Une référence de bibliothèque est classée `externe`, pas `erreur`.
- Deux usages de la même définition avec un connecteur sur l'un n'apparaissent pas connectés sur l'autre.
- Chaque lien déduit affiche sa chaîne de preuve ; aucune relation n'est inventée.
- Tests sur une fixture réelle anonymisée.

**Modules.** `models/index.py`, `models/relations.py`, `extractors/ports.py`, `extractors/parts.py`, `extractors/connectors.py`, `services/model_check.py`, `services/diagnostics.py`, `ui/analysis.py`.
**Risque.** Faux héritage par confusion membership/possession ; performance de la fermeture ; bibliothèques non exposées.
**Effort.** Élevé.

### 6.3 Rang 3 — Traçabilité des exigences (P1)

**Problème.** `requirements` ne contient que `RequirementDefinition` et `RequirementUsage`. `SatisfyRequirementUsage` n'est pas inclus. Les relations de vérification, dérivation et raffinement ne sont pas reconstruites.

**Proposition.**
- Extraire les exigences et leurs relations observées :
  - `SatisfyRequirementUsage` (satisfaction) ;
  - `RequirementVerificationMembership` ou relation observée (vérification) ;
  - `Dependency` (raffinement) et la dérivation observée (`Derivation`/`RequirementDerivation` selon le modèle) ;
  - `AllocationUsage` (allocation).
- Construire une table : exigence, texte, type, propriétaire, élément satisfaisant/vérifiant, relation source, statut de résolution.
- Matrice exigence × part/action, avec compteurs explicites : relations observées, non résolues, absentes.
- Vues : exigences non satisfaites, non vérifiées, orphelines, relations non résolues.
- Filtres par exigence, part, type de relation ; export Excel/CSV.

**Critères d'acceptation.**
- Aucune relation n'est déduite d'un nom ou d'un texte : seules les relations présentes sont comptées.
- Une relation non résolue est listée, jamais ignorée.
- Aucun pourcentage de couverture n'est affiché si le dénominateur est incomplet ; afficher « non calculable » avec la raison.
- Le type de relation et l'ID de la relation sont visibles.
- Tests sur un modèle avec satisfy, verify, derive, refine et une cible manquante.

**Modules.** Nouvel extracteur `extractors/requirements.py`, service `services/traceability.py`, UI dédiée, exports.
**Risque.** Support SysON partiel (satisfy documenté, verify non confirmé) ; champs à valider.
**Effort.** Élevé.

### 6.4 Rang 4 — Matrice d'interfaces et compatibilité des flux (P1)

**Problème.** La matrice N2 existe, mais elle compte des connecteurs, pas des interfaces. Elle ignore :
- la direction effective (propre, conjuguée, héritée, redéfinie) ;
- le type d'item transporté et sa compatibilité avec le port ;
- les extrémités N-aires au-delà des deux premières ;
- les extrémités d'`InterfaceUsage`.

**Proposition.**
- Calculer la direction effective d'un port : direction déclarée, conjugaison, redéfinition, héritage.
- Extraire le type d'item d'un flux (`payloadType`, `itemType`, `flowItemType`) et vérifier la compatibilité par spécialisation.
- Afficher toutes les extrémités d'un connecteur N-aire ; ne plus tronquer.
- Proposer une matrice N2 par Part, par Port, ou par type d'item.
- Signaler les incompatibilités avec une raison : direction, type, extrémité non résolue, conjugaison.
- Exporter la matrice et les incompatibilités en Excel.

**Critères d'acceptation.**
- Un flux `out` vers `in` n'est pas signalé ; un flux `in` vers `in` l'est.
- Un port conjugué est traité avec sa direction effective, sans faux positif.
- Un item d'un sous-type est accepté là où le supertype est attendu ; un type non lié est signalé.
- Un connecteur à 3 extrémités affiche les 3 extrémités et n'est pas présenté comme un échange binaire.
- La matrice N2 par port et par item est exportable.
- Tests sur un modèle avec ports conjugués, héritage et item spécialisé.

**Modules.** `extractors/connectors.py`, `extractors/ports.py`, `services/exchanges.py`, `ui/analysis.py`, `export/exporters.py`, `visualization/graph.py`.
**Risque.** Sémantique du sens des flux ; payloads incomplets ; types de bibliothèque.
**Effort.** Moyen-élevé.

### 6.5 Rang 5 — Analyse d'impact et réutilisation (P1)

**Problème.** L'explorateur montre les relations entrantes et sortantes, mais pas :
- tous les usages d'une définition ;
- tous les sous-types d'une définition ;
- les redéfinitions et sous-ensembles ;
- l'impact d'un changement de définition.

**Proposition.**
- Vue « Où utilisé » : usages, sous-types, redéfinitions, allocations, exigences liées.
- Profondeur réglable, avec liste des éléments non résolus.
- Compteurs par catégorie et export.
- Mise en évidence du chemin de dépendance depuis l'élément modifié.

**Critères d'acceptation.**
- Une définition avec deux usages et un sous-type montre trois éléments, sans doublon.
- La profondeur transitive est calculée sans cycle infini.
- Les relations non résolues sont listées séparément.
- Export CSV/JSON.

**Modules.** `services/dependencies.py`, `models/relations.py`, nouvelle vue UI, exports.
**Effort.** Moyen.

### 6.6 Rang 6 — Diff sémantique d'instantanés (P1/P2)

**Problème.** `compare_snapshots` compare par `@id` et empreinte, avec ajout/suppression/modification. Il ne dit pas :
- si le type a changé ;
- si l'élément a été renommé ou déplacé ;
- quelles relations ont été ajoutées ou supprimées ;
- quels ports ou connecteurs ont changé.

**Proposition.**
- Ajouter des catégories : type, nom, propriétaire, relations sortantes/entrantes, ports, connecteurs.
- Détecter un renommage ou un déplacement par `@id` stable, jamais par nom.
- Résumer l'impact : éléments touchés, relations ajoutées/supprimées, analyses à revoir.
- Exporter le diff en Excel/JSON.
- Ne pas dépendre d'un diff de commits SysON.

**Critères d'acceptation.**
- Un renommage sans changement d'`@id` apparaît comme « renommé », pas comme ajout/suppression.
- Un déplacement apparaît comme « déplacé ».
- Une relation ajoutée est listée avec sa source et sa cible.
- Aucun faux « modifié » dû à l'ordre des clés JSON.
- Tests sur deux instantanés locaux.

**Modules.** `services/compare.py`, `ui/compare.py`, `storage/model_store.py`.
**Effort.** Moyen.

### 6.7 Rang 7 — Validation sémantique SysML v2 (P2)

**Problème.** R01–R60 couvrent l'intégrité des données, les références absentes, les connecteurs incomplets, les ports non connectés et le sens des flux. Ils ne couvrent pas les règles de bonne formation SysML v2.

**Proposition.**
- Séparer les règles en trois profils :
  - **intégrité** (R01–R03, R10) ;
  - **bonne formation** (types, directions, extrémités, redéfinitions, conjugaison) ;
  - **règles de projet** (exigence non satisfaite, port non connecté, convention de nommage).
- Chaque constat porte un identifiant de règle, l'élément, la relation source et le champ observé.
- Les références de bibliothèque ne sont jamais des erreurs.
- Rendre les règles activables et la gravité configurable.

**Critères d'acceptation.**
- Un modèle valide ne produit aucune erreur de bonne formation.
- Une connexion entre un port et un élément non-port produit une erreur localisée.
- Une référence de bibliothèque est classée externe, pas erreur.
- Chaque règle a un test et une description.

**Modules.** `services/model_check.py`, `config/schema.py`, UI Diagnostic.
**Effort.** Élevé.

### 6.8 Rang 8 — Vues comportementales (P2)

**Problème.** Actions et States sont des listes. Les successions, transitions, gardes et effets ne sont pas exploités.

**Proposition.**
- Arbre des actions, avec paramètres, successions, flux de contrôle et allocation aux Parts.
- Graphe des états et transitions : déclencheur, garde, effet.
- Liste des transitions non résolues.
- Export et filtre par portée.
- Ne pas confondre succession de contrôle et flux d'item.

**Critères d'acceptation.**
- Une action avec deux successions affiche les deux, dans l'ordre du modèle.
- Une transition avec garde et effet affiche ces champs, ou « non renseigné ».
- Un état sans transition est signalé comme tel, sans être une erreur.
- Tests sur un modèle Actions/States synthétique.

**Modules.** Nouveaux extracteurs, services et vues ; `visualization/graph.py`.
**Effort.** Élevé.

### 6.9 Rang 9 — Métadonnées et stéréotypes (P2)

**Problème.** Les métadonnées SysML v2 (`MetadataUsage`, `MetadataDefinition`, annotations `@`) ne sont pas affichées. Les propriétés personnalisées ne sont pas filtrables.

**Proposition.**
- Afficher les métadonnées d'un élément, avec leur définition.
- Filtrer et exporter par métadonnée (statut, criticité, propriétaire).
- Ne pas confondre métadonnée et propriété structurelle.

**Critères d'acceptation.**
- Une métadonnée de statut apparaît dans la fiche et dans un filtre.
- Une métadonnée non résolue est signalée.
- Export CSV des éléments et de leurs métadonnées.

**Effort.** Moyen.

### 6.10 Rang 10 — Export textuel ou rapport de revue (P3)

**Problème.** Les exports sont tabulaires ou JSON. Un ingénieur qui veut relire ou échanger le modèle dans la notation textuelle SysML v2 n'a pas d'export.

**Proposition.**
- Option A : export textuel SysML v2 d'un sous-modèle, avec liste explicite des concepts non exportés. Valider la syntaxe sur des exemples normatifs.
- Option B : rapport de revue HTML/Excel qui rassemble structure, interfaces, exigences, allocations et constats.
- Ne pas annoncer un export « complet » tant que la couverture n'est pas mesurée.

**Critères d'acceptation.**
- Le fichier produit est analysable par un outil SysML v2, ou les limites sont listées.
- Aucun identifiant interne n'est présenté comme un nom SysML valide.
- Tests sur un sous-modèle avec packages, parts, ports et exigences.

**Effort.** Élevé.

### 6.11 Rang 11 — Vues et viewpoints (P3)

**Problème.** `ViewDefinition`, `ViewUsage`, `expose` et `filter` ne sont pas lus. Les vues SysML v2 du modèle ne sont pas accessibles.

**Proposition.**
- Lister les `ViewUsage` et leur `ViewDefinition`.
- Afficher les éléments exposés et appliquer les filtres connus.
- Ne pas rendre les diagrammes : afficher les éléments et leurs relations.
- Signaler les filtres non interprétés.

**Effort.** Élevé.

### 6.12 Rang 12 — Variabilité et configurations (P3)

**Problème.** `isVariation`, `VariantMembership` et les usages variants ne sont pas traités. Le support SysON et les noms exacts doivent être confirmés.

**Proposition.**
- Identifier les points de variation et les variantes.
- Filtrer les vues par configuration sélectionnée.
- Ne pas inventer de sémantique si le modèle ne contient pas les marqueurs.

**Effort.** Élevé.

### 6.13 Rang 13 — Performance et gros modèles (P3)

**Problème.** Chargement complet en mémoire, index, extractions mémorisées, tables Streamlit. Aucune mesure sur un gros modèle réel.

**Proposition.**
- Mesurer d'abord : nombre d'éléments, temps de chargement, mémoire, temps des analyses.
- Ensuite seulement : cache disque, chargement incrémental, virtualisation des tables.
- Ne pas ajouter de complexité de cache avant la mesure.

**Effort.** Élevé.

### 6.14 Rang 14 — Expérience utilisateur et distribution (P4)

Assistant de première configuration, page d'accueil, aide intégrée, diagnostic de connexion, installateur Windows. Cette piste est indépendante des données et peut avancer en parallèle, mais elle ne corrige pas la sémantique.

## 7. Gains rapides, avant les gros chantiers

| Gain | Action | Effort | Effet |
|---|---|---|---|
| Stopper les faux flux | Retirer `Dependency` et `SuccessionAsUsage` de `flow_types` ; créer des listes `dependency_types` et `control_types` | Faible | Supprime les faux échanges et faux chemins immédiatement |
| Voir les satisfy | Extraire `SatisfyRequirementUsage` comme relation de satisfaction, pas comme exigence | Faible | Les satisfactions cessent d'être invisibles, sans polluer la liste des exigences |
| Réduire le bruit des bibliothèques | Classer une cible absente en `externe` si elle vient d'un import ou d'un paquet de bibliothèque | Moyen | Diagnostic utilisable sur un vrai modèle |
| Exporter la N2 | Bouton Excel pour la matrice N2 | Faible | Livrable de revue immédiat |
| Sélection de version robuste | Lire le `head` de la branche par défaut au lieu de `commits[-1]` | Faible | Évite une hypothèse d'ordre non garantie |
| Corriger la documentation | Mettre à jour `AUDIT.md` (pagination, échanges, nombre de tests) et `ROADMAP.md` (compteurs) | Faible | Évite de fausses promesses |
| Provenance minimale | Ajouter l'ID de relation et le champ source aux lignes de connecteurs | Moyen | Chaque lien devient vérifiable |

## 8. Séquence proposée

| Lot | Contenu | Critère de sortie |
|---|---|---|
| **v1.5 — socle sémantique** | Rangs 1 et 2, plus les gains rapides | Un modèle réel avec héritage, conjugaison, import et dépendances donne des résultats justes et traçables |
| **v1.6 — traçabilité et interfaces** | Rangs 3 et 4 | Matrice exigences et matrice interfaces exportables, sans relation inventée |
| **v1.7 — impact et revue** | Rangs 5 et 6 | Où utilisé, sous-types, redéfinitions, diff d'instantanés lisible |
| **v2.0 — domaines** | Rangs 7 à 10 | Validation, comportement, métadonnées, export/rapport |
| **v2.x — plateforme** | Rangs 11 à 14 | Vues, variabilité, performance, distribution |

Le rang 7 (validation) peut être livré par lots dans les versions précédentes : chaque nouvelle analyse doit avoir ses règles et ses tests.

## 9. Ce qu'il ne faut pas faire maintenant

- **Diff de commits SysON** : un seul commit en pratique ; `/changes` n'est pas un diff fiable. Garder les instantanés locaux.
- **Export SysML v2 textuel complet** : risque d'un texte invalide ; commencer par un sous-ensemble explicite ou un rapport de revue.
- **Opérations d'écriture** : l'outil est en lecture seule. `sysmlv2.py` contient des créations/suppressions et n'est importé nulle part ; ne pas l'exposer.
- **Pourcentage de couverture des exigences** calculé sur des noms ou des textes : uniquement sur des relations observées.
- **Variabilité** avant confirmation des noms et du support SysON.
- **Optimisation prématurée** des gros modèles sans mesure.
- **Promesse de conformité SysML v2** : l'outil ne valide pas la totalité de la spécification.

## 10. Données nécessaires pour valider les rangs 1 à 4

Un export SysON anonymisé contenant :
- une hiérarchie de `PartDefinition` sur au moins deux niveaux ;
- un port hérité, un port redéfini, un port conjugué ;
- une `ConnectionUsage` structurelle et un `FlowUsage` entre ports ;
- un `Dependency` entre deux Parts et une `SuccessionAsUsage` entre deux Actions ;
- un connecteur à trois extrémités ;
- un `InterfaceUsage` avec ses extrémités ;
- une exigence avec `SatisfyRequirementUsage` et, si disponible, une vérification et une dérivation ;
- une allocation ;
- une action, un état et une transition ;
- un import de bibliothèque (`ISQ`, `SI`, `Parts`, etc.) et une référence externe ;
- au moins une référence cassée volontaire.

Sans ce jeu, les rangs 1 et 2 resteront des hypothèses de format.

## Sources

- Spécification OMG SysML v2.0 : <https://www.omg.org/spec/SysML/2.0/Language/PDF>
- OMG Systems Modeling API 1.0 : <https://www.omg.org/spec/SystemsModelingAPI/1.0/PDF>
- SysON 2026.11, détails de l'API : <https://doc.mbse-syson.org/syson/v2026.11.0/developer-guide/api/api-details.html>
- SysON 2026.11, cookbook API : <https://doc.mbse-syson.org/syson/v2026.11.0/developer-guide/api/api-cookbook.html>
- SysON 2026.11, FAQ (versionnement) : <https://doc.mbse-syson.org/syson/v2026.11.0/user-manual/faq/faq.html>
- SysON, OpenAPI REST : <https://github.com/eclipse-syson/syson/blob/v2026.11.0/doc/content/modules/developer-guide/assets/attachments/sirius-web-openapi.json>
- Bibliothèques SysML v2 : <https://github.com/Systems-Modeling/SysML-v2-Release/tree/master/sysml.library>
