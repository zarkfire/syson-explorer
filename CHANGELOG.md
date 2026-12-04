# Changelog
## 1.2
### Ajoute
- Onglet **7. Explorateur** (arbre / fiche / relations, recherche, filtre par type, historique, graphe de voisinage).
- Vue **Chemins indirects** (onglet 4) : `services/paths.py`, graphe des chemins, Parts connectees et joignables.
- **Controle de coherence** (onglet 6) : `services/model_check.py` (regles R01 a R60, 4 gravites), export CSV.
- `services/tree.py`, `services/dependencies.py`, `services/inspector.py`, `ui/icons.py`.
### Corrige
- Registre des extracteurs : `cached_rows` echouait si les modules n'avaient pas ete importes dans un certain ordre.
- Tri des racines de l'arbre (elements nommes d'abord) pour qu'un grand modele n'occulte pas les packages.
### Note
- Des modules arrives hors de ce lot (`query`, `compare`, `submodel`, `selection`, `local_store`, ...) sont conserves
  mais non exposes ; la tolerance de complexite `C901` de `ruff` est limitee a `query.py` et `relations.py`.
## 1.1  (premier lot de la feuille de route : fiabilisation)
**Corrige**
- **Python 3.11** : `visualization/graph.py` contenait une f-string avec `\n`, invalide en 3.11 (l'application
  ne demarrait pas) ; corrige et verifie sous 3.11 et 3.12.
- **Rafraichissement** : le bouton ne vidait que le cache du client ; les index des onglets 3 a 6 restaient
  obsoletes. Il recharge maintenant tout ; une nouvelle connexion invalide aussi les donnees precedentes.
- **Sens des echanges** : plus de sens suggere pour les connexions non orientees (`orientation` = `non oriente`).
**Modifie (changement de schema des exports)**
- Colonnes `source_*` / `target_*` -> `end1_*` / `end2_*` ; ajout de `sens`, `end1_port_direction`, `end2_port_direction`.
- Matrice N2 et vue d'ensemble : connexions non orientees comptees dans les deux sens, fleche uniquement pour les flux.
**Ajoute**
- Resilience reseau : nouvelles tentatives + backoff, `Retry-After`, delai de lecture dedie au chargement,
  delai de connexion court, message clair pour une reponse non JSON ; reglages `SYSON_RETRIES`, `SYSON_BACKOFF`,
  `SYSON_BULK_TIMEOUT`, `SYSON_CACHE_TTL`.
- Indicateur de progression du chargement, ligne d'etat des donnees (heure, serveur ou cache).
- `record_fixture.py` + `tests/test_real_models.py` : rejouer des exports reels (anonymisables).
- `ruff` et `mypy` propres (config dans `pyproject.toml`, `requirements-dev.txt`) ; tests de la sonde et du CLI
  contre un faux serveur HTTP (77 tests) ; le CLI affiche des erreurs claires.
## 1.0
- Onglet Diagnostic (champs reels par type, references non resolues, recommandations).
- Schema de champs configurable (`config/schema_overrides.json`), sans modifier le code.
- Extraction generique par @type (Interfaces, Requirements, Actions, States, Allocations, ...) et types libres.
- Matrice N2 dans la vue d'ensemble des echanges ; cache des extractions ; logs fichier tournant.
- Noms de fichiers/feuilles surs (Windows/Excel) ; tests UI de bout en bout (40 tests).
## 0.5  Exports CSV/Excel/JSON, perimetres modele/package/Part.
## 0.4  Diagrammes d'echanges (Graphviz), filtres, navigation.
## 0.3  Extracteurs Parts/Ports/Connecteurs, echanges entre Parts.
## 0.2  Client API, connexion, exploration, probe_api.py.
