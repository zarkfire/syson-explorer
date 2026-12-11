# Administration

## Où sont mes données
Tout ce qui vous appartient est rangé **hors du dossier du programme** : une mise à jour, une réinstallation ou la suppression du
programme n'y touche pas.

| Système | Dossier racine |
|---|---|
| Windows | `%LOCALAPPDATA%\SysON Explorer` (ex. `C:\Users\vous\AppData\Local\SysON Explorer`) |
| Linux | `~/.local/share/syson-explorer` (ou `$XDG_DATA_HOME/syson-explorer`) |
| macOS | `~/Library/Application Support/SysON Explorer` |
| Docker | `/data` dans le volume `syson-data` |
| Mode portable | si un fichier `portable.flag` existe à côté du programme : `portable-data/` (sauf si `SYSON_HOME` est défini) |

| Sous-dossier | Contenu |
|---|---|
| `config/` | `.env` optionnel (pré-remplissage de la connexion, sans secret) |
| `data/` | copies locales (`models/*.sqlite3`, et leur sauvegarde `.bak`) et annotations locales par projet |
| `logs/` | `syson_explorer.log` (rotation 3 × 1 Mo), `streamlit.log` (journal du serveur, borné à 5 Mo + 1 ancien), `install.log` |
| `exports/` | sorties par défaut des outils en ligne de commande (`extraction/`, `probe/`) |
| `backups/` | réservé (inutilisé pour l'instant) : les sauvegardes automatiques des copies locales restent dans `data/models` |
| `run/` | état technique du lanceur (`instance.json`) |

**Anciennes versions** : si un dossier `local_data` existe à l'endroit d'où vous lanciez l'application, son contenu est **copié**
une seule fois vers `data/` (jamais déplacé ni supprimé), uniquement si `data/` est vide.

## Sauvegarder et restaurer
Fermez l'application, puis copiez le dossier racine (ou seulement `data/`). Pour restaurer : remettez-le à sa place.
Docker : `docker run --rm -v syson-data:/data -v "$PWD":/backup alpine tar czf /backup/syson-data.tgz -C /data .`
(restauration : même commande avec `tar xzf` dans le sens inverse).
Chaque copie locale conserve en plus sa version précédente (`.bak`), restaurable depuis l'onglet « 8. Modèles locaux ».

## Configuration avancée (variables d'environnement)
Elles peuvent être définies dans l'environnement, dans un fichier `.env` (dossier du programme ou `config/`), ou dans `docker-compose.yml`.
**N'y mettez ni mot de passe ni jeton.**

| Variable | Rôle | Défaut |
|---|---|---|
| `SYSON_BASE_URL` | URL de SysON | `http://localhost:8080` |
| `SYSON_AUTH_MODE` | `none`, `bearer` ou `basic` | `none` |
| `SYSON_TIMEOUT` / `SYSON_BULK_TIMEOUT` | délai des petits appels / de lecture d'un gros chargement (s) | 15 / 120 |
| `SYSON_RETRIES` / `SYSON_BACKOFF` | nouvelles tentatives (lectures) / attente initiale (s) | 3 / 0,5 |
| `SYSON_CACHE_TTL` | validité du cache du client (s) | 300 |
| `SYSON_VERIFY_SSL` | vérification TLS — **à laisser à `true`** | `true` |
| `SYSON_PAGE_SIZE` | taille de page envoyée à l'API | vide |
| `SYSON_HOME` | dossier racine des données | voir ci-dessus |
| `SYSON_LOCAL_DIR` / `SYSON_LOG_DIR` | remplace `data/` / `logs/` | — |
| `SYSON_PORT` | port préféré du lanceur | 8501 |
| `SYSON_LOG_LEVEL` | `INFO` ou `DEBUG` | `INFO` |
| `SYSON_VENV_DIR` | emplacement de l'environnement Python (installation depuis les sources) | `<programme>/.venv` |
| `SYSON_SCHEMA_FILE` | fichier d'ajustement des champs SysML (`schema_overrides.json`) | — |

## Ligne de commande
`python launcher.py --status` (état), `--stop` (arrêt), `--version`, `--no-browser`, `--port N`.
`python extract_cli.py --help` (extraction sans interface) ; les sorties vont dans `exports/` par défaut.

## Sécurité
- **Écoute locale** : le lanceur n'écoute que sur `127.0.0.1` ; Docker ne publie le port que sur `127.0.0.1`.
- **Pas d'authentification propre** : SysON Explorer n'a pas de comptes utilisateurs. Ne l'exposez **pas** sur un réseau
  sans proxy inverse authentifié et chiffré (TLS), géré par votre service informatique.
- **Secrets** : jeton et mot de passe restent en mémoire de session ; aucun n'est écrit dans la configuration, les copies locales ou
  les logs (vérifié par des tests).
- **TLS** : la vérification des certificats n'est jamais désactivée par l'application.
- **Confidentialité** : la télémétrie de Streamlit est désactivée. L'application ne contacte que votre instance SysON.
- **Mises à jour** : aucune n'est téléchargée ni exécutée automatiquement. Les versions publiées contiennent un fichier `SHA256SUMS`.
- **Docker** : utilisateur non privilégié, `no-new-privileges`, capacités supprimées. Pour un dossier monté (bind mount) sur `/data`,
  il doit être accessible en écriture à l'utilisateur 10001.

## Certificats TLS et proxy
- **Certificat d'entreprise ou auto-signé** : demandez à votre service informatique le fichier de l'autorité de certification (`.pem`) et
  définissez `REQUESTS_CA_BUNDLE` avec son chemin (ex. `C:\certificats\ca-entreprise.pem`). Cette procédure est vérifiée par les tests
  avec une autorité privée. Ne désactivez jamais la vérification.
- **Proxy** : variables `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` ; sous Windows la bibliothèque `requests` lit aussi les paramètres proxy
  du système (comportement de la bibliothèque, non vérifié par ce projet). Pour l'*installation*, `pip` utilise les mêmes variables
  et `PIP_CERT` pour un certificat d'entreprise.

## Utilisation sur un réseau
Non prévue par défaut. Si votre organisation en a besoin : déployez derrière un proxy inverse (authentification + TLS), ne publiez
jamais directement le port, et limitez l'accès réseau de l'instance SysON concernée.
