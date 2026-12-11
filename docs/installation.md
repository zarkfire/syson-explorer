# Installation, mise à jour, désinstallation

## Prérequis
| | Windows | Linux / macOS | Docker |
|---|---|---|---|
| À installer | Python 3.11 à 3.13 | Python 3.11 à 3.13 (+ `python3-venv` sous Debian/Ubuntu) | Docker Desktop / Docker Engine + Compose ≥ 2.24 |
| Disque | ~1,5 Go libres pendant l'installation (~500 Mo après) | idem | ~600 Mo pour l'image |
| Internet | au premier lancement et à chaque changement de version | idem | pour récupérer l'image |
| Droits administrateur | **non** | **non** | selon Docker |

## Windows
1. Installez Python depuis <https://www.python.org/downloads/> en **cochant « Add python.exe to PATH »**.
2. Téléchargez l'archive de la [dernière version](../../../releases/latest) et dézippez-la dans un dossier **où vous pouvez écrire** (pas
   `C:\Program Files`) : par exemple `Documents\SysON-Explorer`.
3. Double-cliquez sur **`run.bat`**. Au premier lancement : vérification de Python, création d'un environnement dédié
   (`.venv`, vos autres installations Python ne sont pas modifiées), installation des composants, puis ouverture du navigateur.
4. **Gardez la fenêtre ouverte** pendant l'utilisation.

L'installation peut être interrompue (coupure, fenêtre fermée) : relancez `run.bat`, elle **reprend** là où elle s'est arrêtée.
Les erreurs s'affichent en français avec la solution (Python absent ou trop ancien, Internet indisponible, proxy, disque plein…).

Vérifier l'intégrité du téléchargement : les versions publient un fichier `SHA256SUMS`. Dans une invite de commandes :
`certutil -hashfile syson-explorer-X.Y.Z-source.zip SHA256` doit afficher la valeur du fichier `SHA256SUMS`.

## Linux / macOS
Décompressez l'archive, puis `./run.sh` (ou double-clic selon votre environnement). Mêmes étapes et mêmes messages.
Pour installer sans lancer : `./run.sh --no-launch`.

## Docker
```
docker compose up -d
```
puis <http://localhost:8501>. Le fichier `docker-compose.yml` est fourni.
- **Port** : publié sur `127.0.0.1` uniquement (accessible depuis cette machine seulement).
- **Adresse de SysON** : variable `SYSON_BASE_URL` (fichier `.env` optionnel ou environnement). Depuis un conteneur,
  `localhost` désigne le conteneur : pour un SysON installé sur la même machine, utilisez `http://host.docker.internal:8080`.
- **Données** : volume `syson-data` (copies locales, configuration, logs). Elles survivent à `docker compose down`, aux
  mises à jour et à la recréation du conteneur. **N'utilisez pas `docker compose down -v`** : il supprime les données.
- **Réseau d'entreprise** : proxy → variables `HTTPS_PROXY` / `NO_PROXY` ; certificat d'entreprise → montez le fichier `.pem`
  et définissez `REQUESTS_CA_BUNDLE` (voir [administration](administration.md#certificats-tls-et-proxy)).

> Le fichier `docker-compose.yml` et l'image ne sont pas testés sur un poste de développement dans ce dépôt : la
> construction, la santé du conteneur et la persistance du volume sont vérifiées par la CI (job « Image Docker »).

## Mise à jour (sans perte de données)
Vos données sont **hors du dossier du programme** : mettre à jour ne les touche pas.
- **Windows/Linux** : téléchargez la nouvelle version, dézippez-la dans un nouveau dossier (gardez l'ancien le temps de
  vérifier), lancez son `run.bat` : les composants sont mis à jour automatiquement si nécessaire. Consultez
  [CHANGELOG.md](../CHANGELOG.md) avant. *Conseil* : copiez le dossier de données avant (voir [administration](administration.md)).
- **Docker** : `docker compose pull` puis `docker compose up -d`.

**Revenir à la version précédente** : Windows/Linux : relancez le `run.bat` de l'ancien dossier. Docker : fixez la version
(`SYSON_EXPLORER_VERSION=1.3.0` dans `.env`) puis `docker compose up -d`. Si une version a modifié le format des copies locales,
une version plus ancienne le signale (« créée par une version plus récente ») sans rien abîmer.

L'application n'effectue **aucune mise à jour automatique** ni ne télécharge de code : consultez la page des versions.

## Désinstallation
- **Windows/Linux** : supprimez le dossier du programme. **Vos données restent** dans leur dossier (voir
  [administration](administration.md#où-sont-mes-données)) ; supprimez-le aussi pour tout effacer.
- **Docker** : `docker compose down` (garde les données) ; `docker compose down -v` pour tout supprimer, y compris les données.
