> Documentation technique pour les contributeurs. Guide utilisateur : [README](../README.md) et dossier `docs/`.

# Explorateur SysML v2 pour SysON

Application Streamlit en lecture seule : se connecte a l'API REST SysML v2 de SysON,
explore un modele, extrait Parts / Ports / Connecteurs / echanges, les visualise et les exporte.

> **Statut de validation** : tout est teste sur un modele *synthetique*
> (`tests/fixtures/sample_model_synthetic.json`), pas sur un export reel de SysON.
> Les noms de champs (`connectorEnd`, `referencedFeature`, `chainingFeature`...) viennent du
> metamodele SysML v2. Valide-les avec `probe_api.py`, puis ajuste `extractors/connectors.py`
> et `models/index.py` si besoin.

## Stockage local optionnel (v1.3)
Par defaut rien n'est ecrit sur disque. Apres connexion, coche **« Conserver une copie locale de ce modele »**
(onglet 2) : les donnees brutes de l'API sont enregistrees dans le dossier de donnees local (un fichier SQLite
par modele, cle = instance + projet, donc aucun ecrasement possible ; dossier configurable par `SYSON_LOCAL_DIR`).
L'onglet **8** permet de les rouvrir **sans SysON** : tous
les onglets fonctionnent sur la copie, sans modification de leur logique.
- **Fiabilite** : ecriture atomique (fichier temporaire verifie puis substitution), copie precedente conservee
  (restauration en un clic), verrou contre les ecritures simultanees, refus d'une copie vide, confirmation si la nouvelle
  copie est reduite de plus de moitie (recuperation incomplete possible), controle d'integrite complet a la demande.
- **Rechargement identique** : si le contenu telecharge est identique a la copie, rien n'est reecrit ; la verification
  est seulement consignee dans l'historique.
- **Securite** : aucun jeton, mot de passe ni identifiant d'URL n'est ecrit ; supprimer une copie ne contacte jamais SysON.
- Dossier configurable : `SYSON_LOCAL_DIR`. Format versionne (schema 1, migrations prevues).
- **Comparaison** : l'onglet 9 compare deux instantanes (modele courant et/ou copies locales) par identifiant
  stable et empreinte (`services/compare.py::compare_snapshots`), en lecture seule.
- **Donnees locales utilisateur** (onglet 11) : `services/local_store.py` enregistre requetes, jeux et annotations
  dans `<dossier de donnees>/<project_id>/{queries,sets,annotations}.json` (ecriture atomique, fichier corrompu
  mis de cote en `.corrupt`) ; `services/selection.py` fournit les operations ensemblistes.
- **Pas encore implemente** : l'actualisation *differentielle* (application partielle des changements). La spec OMG
  la permet (commits immuables, `change`), mais SysON n'expose qu'un commit synthetique par projet : voir le document
  d'architecture et ROADMAP.md.

## Nouveautes de la v1.2 (details : CHANGELOG.md)
- **Onglet 7 « Explorateur »** : trois panneaux (arbre | fiche de l'element | relations). L'arbre suit la possession
  reelle (Memberships transparents), avec icones par type, depliage, filtre par type et recherche globale. La fiche
  s'adapte au type (Part, Port, connecteur, Package) et propose proprietes, hierarchie, graphe de voisinage
  (profondeur 1 a 3, sens sortant/entrant) et JSON brut. Les relations entrantes/sortantes sont cliquables ; les
  references vers des elements absents du modele sont signalees et non cliquables ; historique retour/avancer.
- **Chemins de communication indirects** (onglet 4, vue « Chemins indirects ») : A -> X -> B jusqu'a 6 sauts. Un
  connecteur oriente (flux) n'est franchi que dans son sens ; un connecteur non oriente dans les deux sens. Un chemin
  exprime une **connectivite**, pas un flux de donnees de bout en bout.
- **Controle de coherence** (onglet 6) : gravites `erreur` (incoherence certaine des donnees : id duplique, type
  absent, possession cyclique), `avertissement` (reference vers un element absent de l'export, connecteur incomplet),
  `a verifier` (port non connecte, flux sans connexion exploitable, usage sans definition, sens de flux contraire aux
  directions de ports hors delegation, element sans nom) et `info`. Une absence licite en SysML v2 n'est jamais une
  erreur. Lecture seule ; resultat memorise, exportable en CSV, avec passerelle vers l'Explorateur.

### Modules presents dans l'interface
Tous les services alimentent l'interface : `search.py`, `compare.py` (elements, jeux, instantanes), `submodel.py`,
`navigation.py`, `element_view.py`, `models/relations.py`, ainsi que `query.py`, `selection.py` et `local_store.py`
(onglet 11 : requetes combinables, jeux d'elements, annotations locales ; jamais envoyes a SysON).

## Installation (Python 3.11+)
    python -m venv .venv
    source .venv/bin/activate          # Windows : .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env               # Windows : copy .env.example .env  puis editer l'URL

## Validation sur ton instance (a faire une fois)
1. `python probe_api.py` -> `probe_output/` (JSON brut).
2. `streamlit run app.py` -> onglet **6. Diagnostic** : types et champs reellement presents,
   references non resolues, connecteurs non reconnus.
3. Si des champs/types different des hypotheses, copier `config/schema_overrides.example.json` vers
   `config/schema_overrides.json` et l'adapter (ex. `"+connector_end_keys": ["monChamp"]`). Relancer.
4. Telecharger le rapport de diagnostic (JSON) : il suffit pour affiner les extracteurs.

## Utilisation
0. Raccourci : `run.bat` (Windows) ou `./run.sh` : installe et lance l'interface.
1. **Sonder l'API** (a faire en premier) : `python probe_api.py` -> dossier `probe_output/`
   (projets, commits, comptage des `@type`, echantillons bruts).
2. **Lancer l'interface** : `streamlit run app.py`   (pas `python app.py`).
3. **Extraction en ligne de commande** :
   `python extract_cli.py --formats csv xlsx json --datasets parts ports connectors exchanges`
   (perimetre : `--scope-kind package|part --scope-id <id>`).

## Pages
| Onglet | Contenu |
|---|---|
| 1. Connexion | URL, authentification (aucune / bearer / basic), timeout, SSL, statut |
| 2. Exploration | projet, repartition des `@type`, recherche nom/type/id, JSON brut |
| 3. Analyse des Parts | Parts (usage/definition), ports (propres et herites), connecteurs |
| 4. Echanges | entre deux Parts, voisinage d'une Part, vue d'ensemble (+ matrice N2), **chemins indirects A -> X -> B** ; filtres ; diagramme ; export `.dot` |
| 5. Extraction | donnees au choix (+ Interfaces, Requirements, Actions, States... et n'importe quel `@type`), perimetre modele/package/Part, export CSV (zip), Excel, JSON |
| 6. Diagnostic | contenu reel du modele, references non resolues, recommandations, rapport JSON, **controle de coherence a gravites** (export CSV) |
| 8. Modeles locaux | copies locales (SQLite) : liste, ouverture hors-ligne, verification d'integrite, restauration de la copie precedente, historique, suppression locale |
| 7. Explorateur | **arborescence + fiche + relations**, recherche globale, filtre par type, retour/avancer/parent, graphe de voisinage |
| 9. Comparaison | deux elements cote a cote (proprietes, relations, differences), deux jeux d'identifiants (communs / seulement A / seulement B) ou deux instantanes (modele courant / copies locales) par identifiant stable + empreinte ; export JSON / CSV |
| 10. Sous-modele | element racine + descendants, elements references par profondeur (0 a 5), JSON rechargeable, references sortantes listees et exportables |
| 11. Requetes et jeux | requetes combinables (AND/OR) executables et enregistrees localement, jeux d'identifiants et operations ensemblistes, annotations locales (statut, tags, commentaire) |

## Architecture
    app.py            point d'entree Streamlit
    api/              SysonClient (HTTP, cache, pagination Link, erreurs explicites)
    models/           ModelIndex : index des elements, resolution des references, hierarchie
    extractors/       parts, ports, connectors, packages (registre extensible : @register)
    services/         exchanges (entre Parts), extraction (perimetres + metadonnees)
    visualization/    generation DOT (Graphviz)
    export/           CSV / Excel / JSON
    ui/               composants Streamlit
    config/           parametres (.env), schema des champs (schema.py), logs
    tests/            tests (fixture synthetique, faux serveur HTTP, UI de bout en bout ; 4 tests conditionnels sur exports reels)

**Ajouter un extracteur** (Interfaces, Requirements, Actions, States...) : creer
`extractors/<nom>.py` avec une classe decoree `@register` (attribut `key`, methode
`extract(index) -> list[dict]`), puis ajouter sa cle dans `services/extraction.py::DATASETS`.

## Principes de fiabilite
- Aucune relation ni valeur inventee : `non renseigne` (absent du modele) et `non resolu`
  (reference introuvable) sont affiches explicitement, et comptes dans les metadonnees d'export.
- Definition et usage sont distingues (`kind`), de meme que les usages de reference (`is_reference`).
- Les Memberships et autres relations sont transparents pour la hierarchie.
- Endpoints limites a ceux documentes par SysON ; pagination : `Link rel="next"` suivi si present
  et seulement sur la meme origine et sous le chemin de l'API configuree, `SYSON_PAGE_SIZE` vide par defaut.
- Un type de relation inconnu n'est jamais devine : il est signale par le Diagnostic pour etre
  ajoute a `connector_types` dans `config/schema_overrides.json`.

## Sens des echanges (important)
Les colonnes `end1_*` / `end2_*` suivent l'**ordre des extremites dans le modele** ; ce n'est **pas** un
sens de communication. Un sens n'existe que pour les flux (`FlowConnectionUsage`, `ItemFlow`, `FlowUsage`) :
la colonne `sens` vaut alors `end1 -> end2 (flux : ordre des extremites)` ; pour les autres relations orientees
(`Dependency`, `SuccessionAsUsage`), `end1 -> end2 (sens defini par la relation)` ; sinon `non defini`. `end1_port_direction` /
`end2_port_direction` rappellent la direction (`in`/`out`/`inout`) des ports quand le modele la definit.
La matrice N2 compte les connexions non orientees dans les deux sens et les flux dans le sens defini.
> Migration depuis la v1.0 : les colonnes `source_*` / `target_*` des exports sont devenues `end1_*` / `end2_*`.

## Rafraichissement et cache
Le bouton **Rafraichir** (present dans chaque onglet d'analyse) vide le cache du client **et** les index
calcules : toutes les donnees sont rechargees depuis SysON. Une ligne d'etat indique l'heure du chargement
et si l'affichage vient du cache du client. Une nouvelle connexion invalide aussi les donnees precedentes.

## Resilience reseau
Les lectures sont rejouees (backoff exponentiel, `Retry-After` respecte, plafonne a 30 s) sur erreur de
connexion, timeout et HTTP 429/502/503/504 ; jamais sur 400/401/403/404/500. Le test de connexion echoue
vite (sans nouvelle tentative). Le chargement du modele utilise un delai de lecture dedie
(`SYSON_BULK_TIMEOUT`). Nombre de tentatives et delai de chargement se reglent dans l'onglet Connexion
(« Options reseau ») ou via `.env`. Une reponse non JSON (page de connexion SSO, proxy) donne un message explicite.

## Valider sur des donnees reelles
`python record_fixture.py --name mon_modele` enregistre le modele (anonymise par defaut) dans
`tests/fixtures/real/` ; `pytest` rejoue alors des invariants sur chaque export (tests/test_real_models.py).

## Developpement
    pip install -r requirements-dev.txt
    ruff check . && mypy . && pytest          # Python 3.11 et 3.12 verifies

## Logs
`logs/syson_explorer.log` (rotation 3 x 1 Mo) ; niveau via `SYSON_LOG_LEVEL` (DEBUG pour tracer chaque requete). Aucun jeton n'est journalise.

## Pistes d'evolution
Voir `ROADMAP.md` et `CHANGELOG.md`. Docker : `Dockerfile` fourni, non teste ici.

## Limites connues
- Authentification et pagination reelles de ton instance non verifiees.
- Connecteurs a plus de 2 extremites : seules les 2 premieres sont exploitees (signale dans `note`).
- Pas de nœuds cliquables dans le diagramme (limite de Streamlit) : navigation via un menu.
- Pas d'edition de modele (lecture seule par conception).

## Depannage
- `Cette application se lance avec : streamlit run app.py` : lancer via `streamlit run`.
- `HTTP 404` : endpoint absent de ta version ; consulter `/swagger-ui/index.html`.
- Beaucoup de « connecteurs non resolus » : envoyer `probe_output/` pour ajuster les extracteurs.
- Tests : `pytest`.

## Exemples fournis
`examples/sample_model.sysml` (modele a importer), `examples/api_requests.md`,
`examples/extracted_sample/` (CSV, JSON, Excel produits sur le modele synthetique).


## Distribution : outils pour les mainteneurs (v1.4)
- **Versions** : fichier `VERSION` (source unique), notes dans `CHANGELOG.md`. Publier : mettre a jour les deux, creer le tag
  `vX.Y.Z` ; le workflow `release.yml` verifie la coherence (`python scripts/release_tools.py check vX.Y.Z`), execute les tests,
  publie la Release (archive des sources + `SHA256SUMS`) ; `publish.yml` publie l'image Docker (`latest` seulement sur tag).
- **Dependances** : `requirements.txt` (execution), `requirements-dev.txt` (tests/outils), `constraints.txt` (versions exactes testees).
  Regenerer `constraints.txt` : environnement vierge, `pip install -r requirements.txt`, puis `pip freeze`.
- **Donnees utilisateur** : `config/paths.py` (jamais de chemin relatif au dossier courant pour les donnees).
- **Lancement** : `launcher.py` (serveur local, instance unique, arret propre), `serve.py` (surveillance anti-orphelin),
  `scripts/bootstrap.py` (installation reprenable), `run.bat` / `run.sh` (recherche de Python uniquement).
- **Tests de distribution** : `tests/test_launcher.py` (vrai serveur), `tests/test_bootstrap.py` (vrais `venv` et `pip`),
  `tests/test_distribution_policy.py`, `tests/test_docs.py`, `tests/test_tls.py`. Windows : job CI `windows-smoke`.
