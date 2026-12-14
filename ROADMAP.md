# Pistes d'amelioration

## Plan au 14 decembre 2026 (etat audite : v1.4.1 + 6 fichiers modifies non commites)

### Constats de l'audit
- Tests : 265 reussis, 3 echoues, 16 ignores. `mypy` : 3 erreurs. `ruff` : propre.
- **Securite (P0)** : `api/client.py::get_all` suit toujours `Link rel="next"` sans verifier l'origine ;
  un lien externe recoit l'en-tete `Authorization`. `AUDIT.md` le declarait corrige a tort.
- **Modifications en cours = regressions** : `ConnectorExtractor` accepte des types inconnus portant deux champs
  d'extremite (contraire au principe « aucune relation inventee ») ; `build_overview_dot` change le format d'etiquette
  sans mettre a jour son test ; erreurs `mypy` dans `services/diagnostics.py:176` et `ui/analysis.py:113`.
- **Bug UI** : « Voisinage d'une Part » ajoute tous les connecteurs incomplets sans Part resolue, meme hors sujet.
- **Test fragile** : `tests/test_tls.py` utilise un certificat sans `keyUsage`, refuse par OpenSSL 3 (Python 3.13).
- **Code non expose** : `services/query.py`, `compare.py`, `submodel.py`, `selection.py`, `local_store.py`
  (~456 lignes, testes) n'alimentent pas l'interface.
- **Validation reelle absente** : aucune fixture SysON reelle (`tests/fixtures/real/` vide) ; 16 tests ignores.
- **Documentation contradictoire** : `app.py` annonce 6 onglets (8 reels) ; `docs/developpement.md` cite encore
  `local_data/models/`.

### Phase 0 - Remettre la base au vert (prerequis a toute fonctionnalite)
| # | Action | Effort | Etat |
|---|---|---|---|
| 0.1 | Valider l'origine et le chemin du `Link rel="next"` dans `api/client.py::get_all` + test dedie | faible | fait |
| 0.2 | Trancher le WIP connecteurs/diagnostic/graphe : signaler les types inconnus (pas de devinette), aligner tests et doc | moyen | fait |
| 0.3 | Corriger les 2 erreurs `mypy` du WIP et l'erreur pre-existante `config/watchdog.py:25` | faible | fait |
| 0.4 | Corriger le rattachement des connecteurs incomplets dans « Voisinage d'une Part » | faible | fait |
| 0.5 | Fiabiliser le certificat de test TLS (`keyUsage`) | faible | fait |
| 0.6 | Capturer un export SysON reel anonymise (`probe_api.py`, `record_fixture.py`) et l'ajouter aux fixtures | moyen (depend de l'acces SysON) | en attente |

Etat au 14 decembre 2026 : 0.1 a 0.5 faits (271 tests passent, 16 ignores, `mypy` et `ruff` propres).
0.6 reste en attente d'un export SysON reel anonymise.

### Phase 1 - Exposer les services deja developpes (valeur immediate, risque faible)
| # | Fonctionnalite | Base existante | Effort | Etat |
|---|---|---|---|---|
| 1.1 | **Comparaison de deux elements / deux jeux** cote a cote (onglet dedie) | `services/compare.py`, `element_view.py` | faible | fait |
| 1.2 | **Comparaison de deux instantanes** d'un modele (copies locales ou local/distant) par identifiant stable + empreinte | `storage/model_store.py` (empreinte), `compare.py` | moyen | fait |
| 1.3 | **Requetes combinables enregistrees** et **jeux d'elements / annotations locales** | `query.py`, `selection.py`, `local_store.py` | moyen | fait |
| 1.4 | **Extraction de sous-modele** (export JSON rejouable, references sortantes listees) | `submodel.py` | faible | fait |

Etat au 14 decembre 2026 : Phase 1 terminee - 1.1 et 1.2 ajoutes a l'onglet 9, 1.4 a l'onglet 10, 1.3 a l'onglet 11.
Reste 0.6 en attente d'un export SysON reel anonymise avant la Phase 2.

### Phase 2 - Analyses metier (apres validation sur donnees reelles, phase 0.6)
| # | Fonctionnalite | Valeur | Effort |
|---|---|---|---|
| 2.1 | **Tracabilite Requirements <-> Parts** (satisfy, verify, derive, allocations) avec matrice et liste des relations non resolues | elevee | eleve |
| 2.2 | **Matrice d'interfaces detaillee** (N2 par type d'item ou par port) et export Excel | moyenne | moyen |
| 2.3 | **Vues Actions / Etats** (comportements, transitions) | elevee | eleve |
| 2.4 | **Analyse d'impact et reutilisation des definitions** (specialisation, heritage transitif) | elevee | eleve |

### Phase 3 - Distribution et experience utilisateur (suite de la phase 2 distribution)
| # | Fonctionnalite | Effort |
|---|---|---|
| 3.1 | Assistant de premiere configuration, page d'accueil, aide integree, diagnostic de connexion detaille | moyen |
| 3.2 | Installateur Windows `.exe` (Inno Setup, Python embarque, sans droits administrateur) | eleve |
| 3.3 | Publication automatisee et test sur Windows propre | moyen |

### Phase 4 - Performance et navigation
| # | Fonctionnalite | Effort |
|---|---|---|
| 4.1 | Synchronisation differentielle atomique local/distant (apres 1.2 et validation des commits SysON) | eleve |
| 4.2 | Chargement incremental / cache disque pour tres gros modeles (profiler d'abord) | eleve |
| 4.3 | Navigation par pages (reruns rapides), historique retour/avance etendu, recherche sur tous les attributs | moyen |
| 4.4 | Noeuds cliquables dans les diagrammes, hierarchie imbriquee et zoom sur sous-systeme | moyen |

### Ordre recommande
Phase 0 complete, puis 1.1 et 1.4 (rapides), puis 0.6 des que l'acces SysON est disponible, puis Phase 2.
La Phase 3 peut avancer en parallele (independante des donnees).


## Distribution et installation (en cours)
| Phase | Contenu | Etat |
|---|---|---|
| 1. Audit et strategie | diagnostic, comparaison des modes de distribution, essais PyInstaller | fait |
| 2. Simplification | donnees separees du programme, lanceur, installation reprenable, Docker corrige, depot assaini, CI | fait (v1.4.0, non publiee) |
| 3. Experience utilisateur | assistant de premiere configuration, page d'accueil, diagnostic de connexion detaille, aide integree | a faire |
| 4. Distribution Windows | installateur `.exe` autonome (Python embarque, sans droits administrateur, desinstallation protegeant les donnees) | a faire, **strategie a valider** |
| 5-6. Documentation et publication | captures d'ecran, guides complets, releases automatisees et testees sur Windows propre | partiel (guides faits, publication a tester) |

**Strategie recommandee pour Windows** : un installateur (Inno Setup) embarquant un Python relocalisable et les dependances
deja installees, construit et teste par la CI sur un Windows propre. PyInstaller reste une alternative : un essai sous Linux
montre qu'il fonctionne avec Streamlit (320 Mo) mais exige de declarer a la main les imports de `app.py`, et le controle
de sante affiche « ok » meme quand ces imports manquent.


## Etat apres la v1.3
Fait : stockage local SQLite optionnel, reouverture hors-ligne, gestion des copies, integrite, historique.
Suivant (architecture proposee, a valider) : comparaison local/distant par identifiant stable + empreinte,
synchronisation differentielle atomique, invalidation selective des analyses impactees, utilisation des commits
OMG (`previousCommit`, `change`) **uniquement apres verification sur ta version de SysON**.

## Etat apres la v1.2
Fait : Explorateur (arbre, fiche, relations, historique, graphe), chemins indirects, controle de coherence a gravites.
Prochaines etapes proposees : traçabilite des exigences (champs `satisfy`/`verify` a confirmer sur tes donnees),
comparaison d'instantanes (SysON n'a pas de versionnement), rapports Excel/PDF, vues Actions/States,
navigation par pages (reruns plus rapides), analyse d'impact et de reutilisation des definitions.

## Etat apres la v1.1
Fait : 1.2 rafraichissement reel, 1.3 sens des echanges, 1.4 resilience reseau, 1.6 hygiene (ruff/mypy, tests CLI),
2.2 progression et etat du cache, outillage de 1.1 (`record_fixture.py`).
**En attente de tes donnees reelles** : 1.1 (validation), 1.5 (contexte definition/usage et heritage).
Suite prevue (a valider) : 2.1 reruns rapides (exports a la demande), 2.3 arborescence + fiche element,
3.1 model checker, 3.2/3.3 connectivite et chemins indirects.

## Statut (v1.1)
Fait : 1.2 rafraichissement reel, 1.3 sens honnete, 1.4 resilience reseau, 1.6 hygiene + tests CLI, 2.2 progression
et etat du cache, outillage de 1.1 (`record_fixture.py`). **A faire pour clore 1.1** : fournir un export reel.
Non commence : 1.5 (contexte definition/usage), 2.1 (rerun rapide), 2.3 a 2.7, priorites 3 et 4.

Classees par valeur / effort estimes. Rien ici n'est implemente sauf mention contraire.

## Priorite : validation sur donnees reelles
1. Rejouer `probe_api.py` + onglet Diagnostic sur ton instance, ajuster `config/schema_overrides.json`.
2. Remplacer `tests/fixtures/sample_model_synthetic.json` par un export reel (anonymise) et ajouter ses tests.

## Fonctionnel
- **Comparaison de deux versions** d'un modele (diff Parts/Ports/Connecteurs) pour la revue d'architecture.
- **Matrice d'interfaces detaillee** (N2 par type d'item ou par port) ; export de la matrice N2 en Excel.
- **Tracabilite** Requirements <-> Parts (allocations, satisfy) quand ces relations sont presentes.
- Connecteurs a plus de 2 extremites (pour l'instant : 2 premieres, signale).
- Hierarchie imbriquee dans les diagrammes (Parts dans Parts) et zoom/focus sur un sous-systeme.
- Recherche transversale sur tous les attributs, historique de navigation (retour arriere).

## Technique
- Repli sur l'export textuel `.sysml` (endpoint hors REST documente) si le REST est trop lacunaire.
- Noeuds cliquables dans le diagramme (composant Streamlit custom ou streamlit-agraph).
- Chargement incremental / cache disque pour tres gros modeles ; authentification OIDC/SSO si necessaire.
- Integration continue (pytest + ruff) ; image Docker validee.
- Support de plusieurs versions de SysON via des profils de schema (`config/schemas/<version>.json`).
