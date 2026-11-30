# Pistes d'amelioration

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
