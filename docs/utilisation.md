# Utilisation des fonctionnalités

| Onglet | À quoi il sert |
|---|---|
| **1. Connexion** | Paramètres de l'accès à SysON et test de connexion. |
| **2. Exploration** | Choix du projet, répartition des types d'éléments, recherche (nom, type, identifiant), JSON brut d'un élément. |
| **3. Analyse des Parts** | Parts (usages et définitions), leurs ports (propres et hérités de la définition) et leurs connecteurs. |
| **4. Échanges** | Connexions entre Parts : *entre deux Parts*, *voisinage d'une Part*, *vue d'ensemble* (avec matrice N2), *chemins indirects* A → X → B. Filtres, diagramme, export `.dot`. |
| **5. Extraction** | Choix des données (Parts, ports, connecteurs, échanges, packages, interfaces, exigences… ou n'importe quel type) et du périmètre (modèle, package, Part) ; export **CSV** (zip), **Excel**, **JSON**. |
| **6. Diagnostic** | Contenu réel du modèle et références non résolues ; **contrôle de cohérence** par gravité, exportable en CSV. |
| **7. Explorateur** | Arborescence, recherche globale, filtre par type, fiche de l'élément, relations entrantes et sortantes cliquables, historique (retour/avancer/parent), graphe de voisinage. |
| **8. Modèles locaux** | Copies locales : ouvrir hors-ligne, vérifier l'intégrité, restaurer la copie précédente, historique, supprimer la copie locale. |
| **9. Comparaison** | Deux éléments côte à côte (propriétés et relations, différences), deux jeux d'identifiants (communs, seulement A, seulement B) ou deux instantanés (modèle courant et/ou copies locales : ajoutés, supprimés, modifiés, inchangés) ; export JSON / CSV. |
| **10. Sous-modèle** | Élément racine + éléments contenus, éléments référencés par profondeur (0 à 5) ; JSON rechargeable et liste des références sortantes. |
| **11. Requêtes et jeux** | Requêtes combinables (AND/OR) exécutées et enregistrées localement, jeux d'identifiants, opérations entre jeux, annotations locales (statut, tags, commentaire). |

## À savoir pour interpréter les résultats
- **Sens d'un échange** : il n'est affiché que pour un **flux** (sens défini par le modèle). Une connexion ordinaire n'a pas de sens :
  les colonnes `end1`/`end2` donnent seulement l'ordre des extrémités.
- **Chemins indirects** : un chemin signifie « reliées par des connexions », pas « une donnée circule de bout en bout ».
- **Gravités du contrôle de cohérence** : *erreur* = incohérence certaine des données reçues ; *avertissement* = anomalie probable, une
  cause externe est possible (ex. un élément de bibliothèque absent de l'export) ; *à vérifier* = situation permise par SysML v2
  (ex. port non connecté) ; *info* = constat. Rien n'est modifié dans le modèle.
- **Valeurs « non renseigne » / « non resolu »** : l'information est absente du modèle ou introuvable ; elle n'est jamais devinée.

## Copies locales (onglet 8)
- **Ouvrir hors-ligne** : toutes les pages fonctionnent sur la copie, sans SysON. Un bandeau l'indique ; *Revenir à SysON* rétablit
  la connexion (si vous étiez connecté).
- **Vérifier l'intégrité** : contrôle complet des empreintes ; à lancer en cas de doute.
- **Restaurer la copie précédente** : revient à la copie d'avant le dernier remplacement.
- **Supprimer** : confirmation obligatoire ; supprime seulement les fichiers locaux, **jamais** le modèle dans SysON.
- Un rechargement strictement identique ne réécrit rien. Un rechargement très réduit (moins de la moitié) est refusé sans
  confirmation : il peut s'agir d'une récupération incomplète.

## Comparaison d'instantanés (onglet 9)
- Choisissez deux sources : le modèle courant (source active) et/ou une copie locale enregistrée.
- La comparaison se fait par **identifiant stable** (`@id`) puis par **empreinte** du contenu de chaque élément :
  ajoutés, supprimés, modifiés (avec les champs modifiés) et inchangés.
- Les éléments sans identifiant exploitable ou à identifiant dupliqué sont comptés comme ignorés et signalés.

## Requêtes, jeux et annotations locales (onglet 11)
- Tout est enregistré **sur ce poste**, dans un dossier par projet : rien n'est envoyé à SysON.
- Une requête combine des critères (champ, opérateur, valeur) en ET ou en OU, avec une portée facultative
  (un élément et ses descendants). Requêtes prédéfinies disponibles ; les requêtes peuvent être enregistrées,
  rechargées et supprimées.
- Un jeu est une liste d'identifiants ; les identifiants absents du modèle restent visibles. Les résultats d'une
  requête peuvent être ajoutés à un jeu ; quatre opérations combinent deux jeux (union, intersection, différence,
  différence symétrique) et le résultat peut être enregistré comme nouveau jeu.
- Une annotation associe à un élément un statut (`a verifier`, `valide`, `anomalie`), des tags et un commentaire.
