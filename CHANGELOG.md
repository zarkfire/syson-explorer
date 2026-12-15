# Changelog
## 1.4.2
### Ajoute
- **Onglet 9. Comparaison** : deux elements cote a cote (proprietes, relations, differences), deux jeux
  d'identifiants (communs, seulement A, seulement B) ou deux instantanes d'un modele (modele courant et/ou
  copies locales : ajoutes, supprimes, modifies avec champs modifies, inchanges) par identifiant stable et
  empreinte ; exports JSON et CSV (`services/compare.py`).
- **Onglet 10. Sous-modele** : element racine + descendants, elements references par profondeur (0 a 5),
  JSON rechargeable, references sortantes listees et exportables (`services/submodel.py`).
- **Onglet 11. Requetes et jeux** : requetes combinables (AND/OR, portee, predefinis) executees, enregistrees,
  rechargees et supprimees ; jeux d'identifiants et operations ensemblistes ; annotations locales (statut,
  tags, commentaire). Donnees stockees uniquement sur le poste, jamais envoyees a SysON
  (`services/query.py`, `selection.py`, `local_store.py`).
### Modifie
- **Interface des onglets 9 a 11** : lignes de champs et de boutons alignees en bas (`vertical_alignment`),
  sous-modele decoupe en trois etapes encadrees, libelles et aides plus clairs, textes d'exemple, case
  « Afficher seulement les differences », messages quand un resultat est vide et panneau indiquant le dossier
  des donnees locales.
- Documentation : `README.md`, `docs/utilisation.md`, `docs/developpement.md` et `ROADMAP.md` (Phase 1 terminee).
### Corrige
- Pagination : un `Link rel="next"` hors de l'origine ou du chemin de l'API est refuse.
- Types de connecteurs inconnus : signales par le Diagnostic, jamais devines.
- Voisinage d'une Part : seuls les connecteurs incomplets lies a la Part sont ajoutes.
- `mypy` : 3 erreurs corrigees ; certificat TLS de test fiabilise.
## 1.4.0 (en preparation)
### Distribution et installation (phase 2)
- **Donnees separees du programme** : configuration, copies locales, logs, exports et sauvegardes sont stockes dans un
  dossier utilisateur (Windows : `%LOCALAPPDATA%\SysON Explorer`, Linux : `~/.local/share/syson-explorer`, Docker :
  `/data`), jamais dans le dossier du programme ; une mise a jour ou une reinstallation n'y touche pas. Les donnees
  d'une ancienne version (`./local_data`) sont **copiees** une fois, jamais supprimees.
- **Lanceur** (`launcher.py`) : serveur limite a `127.0.0.1`, port occupe contourne, instance unique, arret propre,
  aucun processus orphelin meme si le lanceur est tue.
- **Installation reprenable** (`scripts/bootstrap.py`, `run.bat`, `run.sh`) : verification de Python et de l'espace
  disque, environnement virtuel dedie, installation reprise apres interruption, messages d'erreur avec solution.
- **Reproductibilite** : `requirements.txt` ne contient plus que l'execution ; versions exactes dans `constraints.txt`.
- **Docker** : volume `/data` (les copies locales n'etaient pas conservees a la recreation du conteneur), port publie sur
  `127.0.0.1` uniquement, `.env` optionnel, image sans donnees locales ni dependances de test, version selectionnable.
- **Securite** : telemetrie Streamlit desactivee, `.streamlit/config.toml`, `.idea/` retire du suivi Git.
- **CI** : tests Linux/Windows, demarrage reel sous Windows, test Docker (sante et persistance), publication `latest`
  seulement sur tag apres tests, verification tag/VERSION/CHANGELOG, Dependabot.
## 1.3
### Ajoute
- **Stockage local optionnel SQLite** (`storage/model_store.py`) : un fichier par modele, donnees brutes conservees,
  empreinte de contenu par element (detection de changement, jamais identifiant), historique des enregistrements,
  schema versionne, ecriture atomique, sauvegarde precedente, verrou, controle d'integrite, aucun secret stocke.
- **Source locale** (`storage/local_client.py`) : meme interface que `SysonClient`, sans reseau ; toutes les pages
  fonctionnent hors-ligne sans modification de leur logique.
- Onglet **8. Modeles locaux**, case « Conserver une copie locale », bandeau d'origine des donnees, retour a SysON.
- Contenu identique detecte : aucune reecriture, verification consignee.
### Modifie
- Etat des donnees (`ui/state.py`) : distingue SysON et copie locale ; « Rafraichir » desactive hors-ligne.
### Pas encore implemente
- Comparaison local/distant et synchronisation differentielle (architecture proposee, a valider).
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
  (compare et submodel sont exposes depuis les onglets 9 et 10) ; la tolerance de complexite `C901` de `ruff` est
  limitee a `query.py` et `relations.py`.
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
