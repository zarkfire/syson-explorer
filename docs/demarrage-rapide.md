# Démarrage rapide

**1. Installer** — Windows : installez [Python 3.11+](https://www.python.org/downloads/) (cochez « Add python.exe to PATH »),
dézippez SysON Explorer dans un dossier où vous pouvez écrire (par exemple `Documents`), puis double-cliquez sur **`run.bat`**.
Linux : `./run.sh`. Docker : `docker compose up -d`, puis <http://localhost:8501>.

**2. Patienter au premier lancement** — les composants s'installent seuls (1 à 3 min, Internet requis). Le navigateur s'ouvre.
Ne fermez pas la fenêtre noire : la fermer arrête l'application.

**3. Se connecter** — onglet **1. Connexion** : URL de SysON (ex. `http://serveur:8080`), authentification si besoin, *Se connecter*.

**4. Charger un modèle** — onglet **2. Exploration** : choisissez un projet. Cochez *Conserver une copie locale* pour le rouvrir plus tard sans SysON.

**5. Explorer** — onglet **7. Explorateur** (arbre, fiche, relations) ; **4. Échanges** pour les connexions entre Parts ;
**6. Diagnostic** pour contrôler la cohérence ; **5. Extraction** pour exporter en Excel/CSV/JSON.

**Arrêter** — fermez la fenêtre noire (ou Ctrl+C). **Relancer** — `run.bat` : si l'application est déjà ouverte, le navigateur
est simplement rouvert dessus.

Un problème ? [Dépannage](depannage.md).
