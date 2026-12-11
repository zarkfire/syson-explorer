# Pistes d'amelioration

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
