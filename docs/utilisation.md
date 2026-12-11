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
