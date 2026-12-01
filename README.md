# Explorateur SysML v2 pour SysON

Application Streamlit en lecture seule : se connecte a l'API REST SysML v2 de SysON,
explore un modele, extrait Parts / Ports / Connecteurs et flux, les visualise et les exporte.

> **Statut de validation** : tout est teste sur un modele *synthetique*
> (`tests/fixtures/sample_model_synthetic.json`), pas sur un export reel de SysON.
> Les noms de champs (`connectorEnd`, `referencedFeature`, `chainingFeature`...) viennent du
> metamodele SysML v2. Valide-les avec `probe_api.py`, puis ajuste `extractors/connectors.py`
> et `models/index.py` si besoin.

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
| 4. Flux | entre deux Parts, voisinage d'une Part, vue d'ensemble (+ matrice N2) ; seuls les flux binaires reconnus alimentent les échanges et la matrice ; filtres ; diagramme ; export `.dot` |
| 5. Extraction | donnees au choix (+ Interfaces, Requirements, Actions, States... et n'importe quel `@type`), perimetre modele/package/Part, export CSV (zip), Excel, JSON |
| 6. Diagnostic | contenu reel du modele, references non resolues, recommandations, rapport JSON |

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
    tests/            40 tests (fixture synthetique, UI de bout en bout)

**Ajouter un extracteur** (Interfaces, Requirements, Actions, States...) : creer
`extractors/<nom>.py` avec une classe decoree `@register` (attribut `key`, methode
`extract(index) -> list[dict]`), puis ajouter sa cle dans `services/extraction.py::DATASETS`.

## Principes de fiabilite
- Aucune relation ni valeur inventee : `non renseigne` (absent du modele) et `non resolu`
  (reference introuvable) sont affiches explicitement, et comptes dans les metadonnees d'export.
- Definition et usage sont distingues (`kind`), de meme que les usages de reference (`is_reference`).
- Les Memberships et autres relations sont transparents pour la hierarchie.
- Endpoints limites a ceux documentes par SysON ; pagination : `Link rel="next"` suivi si present,
  `SYSON_PAGE_SIZE` vide par defaut.

## Logs
`logs/syson_explorer.log` (rotation 3 x 1 Mo) ; niveau via `SYSON_LOG_LEVEL` (DEBUG pour tracer chaque requete). Aucun jeton n'est journalise.

## Pistes d'evolution
Voir `ROADMAP.md` et `CHANGELOG.md`. Docker : `Dockerfile` fourni, non teste ici.

## Limites connues
- Authentification et pagination reelles de ton instance non verifiees.
- Les connecteurs a plus de 2 extremites conservent toutes leurs extremites, mais ne sont pas projetes en paire source/cible et n'alimentent pas les analyses binaires.
- Le type `FlowConnectionUsage`, `SuccessionFlowConnectionUsage` ou `ItemFlow` est utilise comme indice de classification du flux ; l'application ne valide pas toutes les contraintes sémantiques d'un modèle SysML.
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
