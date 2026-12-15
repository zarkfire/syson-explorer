# SysON Explorer

Application web **locale** pour explorer et analyser des modèles **SysML v2** hébergés dans **SysON**
(via son API REST) : arborescence du modèle, Parts, Ports, connecteurs, échanges, chemins de communication,
contrôle de cohérence, comparaison (dont instantanés), extraction de sous-modèle, requêtes et annotations locales,
exports Excel/CSV/JSON, et copies locales utilisables **sans connexion à SysON**.

> **Lecture seule.** SysON Explorer ne modifie jamais votre modèle dans SysON.
> **État de validation.** L'application est testée sur des modèles synthétiques et des serveurs simulés, **pas encore
> sur une instance SysON réelle** : voir [limites connues](#limites-connues).

## Démarrage rapide

| Votre cas | Procédure |
|---|---|
| **Windows** | 1. Installez [Python 3.11 ou plus récent](https://www.python.org/downloads/) (cochez « Add python.exe to PATH »). 2. Téléchargez la [dernière version](../../releases/latest) et dézippez-la. 3. Double-cliquez sur **`run.bat`**. |
| **Linux / macOS** | Téléchargez et décompressez la [dernière version](../../releases/latest), puis exécutez **`./run.sh`**. |
| **Docker** | `docker compose up -d` puis ouvrez <http://localhost:8501> ([détails](docs/installation.md#docker)). |

Au **premier lancement**, les composants sont installés automatiquement (1 à 3 minutes, connexion Internet
nécessaire). Le navigateur s'ouvre ensuite sur l'application. **Gardez la fenêtre noire ouverte** pendant
l'utilisation : la fermer arrête l'application. L'installation n'a pas besoin des droits administrateur et ne modifie
pas votre installation Python.

Ensuite : onglet **1. Connexion** → saisissez l'URL de SysON → **2. Exploration** → choisissez un projet.
Guide complet : [première utilisation](docs/premiere-utilisation.md).

## Documentation

| | |
|---|---|
| [Démarrage rapide (1 page)](docs/demarrage-rapide.md) | [Présentation et limites](docs/presentation.md) |
| [Installation, mise à jour, désinstallation](docs/installation.md) | [Première utilisation](docs/premiere-utilisation.md) |
| [Utilisation des fonctionnalités](docs/utilisation.md) | [Dépannage](docs/depannage.md) |
| [Administration et sécurité](docs/administration.md) | [FAQ](docs/faq.md) · [Glossaire](docs/glossaire.md) |
| [Documentation technique (contributeurs)](docs/developpement.md) | [Notes de version](CHANGELOG.md) · [Feuille de route](ROADMAP.md) · [Audit fonctionnel et priorités](AUDIT-FONCTIONNALITES.md) |

## Vos données

Configuration, copies locales, logs et exports sont rangés **hors du dossier du programme** (Windows :
`%LOCALAPPDATA%\SysON Explorer`). Mettre à jour, réinstaller ou supprimer le programme **ne touche pas** à vos données.
Voir [Administration](docs/administration.md#où-sont-mes-données).

## Limites connues

- Pas encore validé sur une instance SysON réelle (champs de l'API déduits de la spécification SysML v2).
- Pas encore d'installateur `.exe` : sous Windows, Python 3.11+ est requis (voir la [stratégie de distribution](ROADMAP.md)).
- Pas d'assistant de première configuration ni d'aide intégrée : la configuration se fait dans l'onglet 1.
- Pas de mise à jour automatique : consultez la page des [versions](../../releases).
- La synchronisation différentielle des copies locales n'est pas implémentée (rechargement complet).

## Support

Ouvrez un [ticket](../../issues) en joignant la version (`python launcher.py --version`) et le fichier
`syson_explorer.log` du dossier des logs (jamais de mot de passe ni de jeton dedans).
