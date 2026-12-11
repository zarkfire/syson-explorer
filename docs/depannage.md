# Dépannage

Les logs sont dans le dossier `logs/` des [données](administration.md#où-sont-mes-données) (`syson_explorer.log`, `streamlit.log`,
`install.log`). Ils ne contiennent ni mot de passe ni jeton ; joignez-les à une demande de support.

## Installation
| Message | Cause et solution |
|---|---|
| *« demande Python 3.11 ou plus récent, introuvable »* (Windows) | Installez Python depuis python.org en cochant « Add python.exe to PATH ». Le « python » du Microsoft Store ne convient pas tant qu'il n'est pas réellement installé. |
| *« Python 3.x est trop ancien »* | Installez Python 3.11 ou plus récent (3.12 recommandé). |
| *« Espace disque insuffisant »* | Libérez au moins 1,5 Go. |
| *« Impossible de télécharger les composants »* | Internet indisponible ou filtré : vérifiez la connexion/VPN/proxy, relancez (l'installation **reprend**). Hors ligne : `run.bat --wheelhouse DOSSIER` avec un dossier de paquets préparé. |
| *« Un proxy bloque l'accès »* | Définissez `HTTPS_PROXY` (adresse fournie par votre service informatique). |
| *« Échec de sécurité TLS »* pendant l'installation | Proxy qui remplace les certificats : `PIP_CERT` = certificat racine de l'entreprise. Ne désactivez pas la vérification. |
| *« Accès refusé »* | Antivirus ou dossier protégé : dézippez dans `Documents` et relancez. |
| *« Création de l'environnement Python impossible »* (Linux) | `sudo apt install python3-venv python3-pip`. |
| Installation incomplète après une interruption | Relancez simplement `run.bat` / `run.sh`. En dernier recours : `run.bat --reinstall`. |

## Démarrage
| Symptôme | Solution |
|---|---|
| *« Le port … est utilisé par un autre programme : utilisation du port … »* | Normal : un autre port libre est choisi, l'adresse affichée est la bonne. |
| *« SysON Explorer est déjà ouvert »* | Une instance tourne : le navigateur est rouvert dessus. Pour l'arrêter : `python launcher.py --stop`. |
| *« l'application n'a pas démarré »* | Le message donne la cause probable ; consultez `streamlit.log`. Composants absents → relancez `run.bat` (réparation automatique). |
| *« Le dossier … n'est pas utilisable »* | Définissez `SYSON_HOME` vers un dossier où vous pouvez écrire. |
| Le navigateur ne s'ouvre pas | Ouvrez l'adresse affichée dans la fenêtre (ex. `http://127.0.0.1:8501`). |
| L'application s'est arrêtée en fermant la fenêtre | Normal : la fenêtre noire **est** le serveur. |

## Connexion à SysON
| Message | Cause et solution |
|---|---|
| *« Impossible de joindre … »* | Serveur arrêté, mauvaise adresse ou réseau/VPN/proxy. Testez l'URL dans un navigateur. |
| *« Timeout après … s »* | Réseau lent ou modèle volumineux : augmentez « Délai de chargement du modèle » (Options réseau). |
| *« Connexion sécurisée (TLS) refusée »* | Certificat non reconnu : voir [certificats](administration.md#certificats-tls-et-proxy). Certificat expiré : prévenez l'administrateur de SysON. Nom différent : utilisez le nom exact du certificat dans l'URL. |
| *« HTTP 401 »* / *« HTTP 403 »* | Authentification absente, invalide ou droits insuffisants : vérifiez le mode et le jeton/identifiants. |
| *« HTTP 404 »* | Adresse ou version de SysON sans cet endpoint : vérifiez l'URL (sans `/api/rest`) ; `/swagger-ui/index.html` de votre instance liste les endpoints. |
| *« Réponse non JSON … »* | Une page de connexion (SSO) ou un proxy répond à la place de SysON. |
| *« Adresse ou requête invalide »* | L'URL doit commencer par `http://` ou `https://`. |
| Beaucoup de « connecteur(s) non résolu(s) » (onglet 6) | Noms de champs différents de ceux supposés : onglet 6 puis `config/schema_overrides.json`. |

## Copies locales
| Message | Solution |
|---|---|
| *« Copie locale illisible »* ou *« Copie locale corrompue »* | Onglet 8 → *Restaurer la copie précédente*, ou rechargez le modèle depuis SysON et cochez de nouveau la copie. |
| *« créée par une version plus récente »* | Mettez l'application à jour. |
| *« Une autre opération est en cours »* | Attendez quelques secondes (une autre fenêtre enregistre cette copie). |
| *« La nouvelle copie contient … élément(s) contre … »* | Récupération possiblement incomplète : la copie existante est conservée ; confirmez seulement si la réduction est voulue. |
| Espace disque faible | Libérez de l'espace ; supprimez les copies inutiles (onglet 8). |

## Exports
Un export Excel de très gros modèle peut prendre plusieurs secondes. Si un fichier CSV s'ouvre avec des accents illisibles dans Excel,
utilisez *Données → Depuis un fichier texte* en UTF-8 (les CSV sont encodés avec marque UTF-8).

## Docker
Port occupé : `SYSON_EXPLORER_PORT=8502` dans `.env`. Santé : `docker compose ps`. Logs : `docker compose logs`. Dossier monté qui refuse
l'écriture : donnez les droits à l'utilisateur 10001.
