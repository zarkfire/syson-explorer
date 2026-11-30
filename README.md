# Explorateur SysML v2 pour SysON

Etape 4 : connexion + exploration + extraction (Parts, Ports, Connectors, echanges) + diagrammes.

**Statut de validation** : les extracteurs sont testes sur un modele *synthetique*
(`tests/fixtures/sample_model_synthetic.json`), pas encore sur un export reel de SysON.
Les noms de champs (chainingFeature, referencedFeature, connectorEnd...) viennent du
metamodele SysML v2 : a valider avec `probe_output/` puis ajuster dans `extractors/`.

## Installation
    python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env    # adapter l'URL de SysON

## 1. Sonder l'API (a faire en premier)
    python probe_api.py
Genere `probe_output/` (projets, commits, comptage des @type, echantillons bruts).
C'est ce dossier qui permet de valider les champs des Ports/Connectors a l'etape 3.

## 2. Lancer l'interface
    streamlit run app.py

## Extraction en ligne de commande
    python extract_cli.py            # ecrit extract_output/parts.csv, ports.csv, connectors.csv

Onglets : 3 = Parts (ports, connecteurs), 4 = echanges. L'onglet 4 propose trois vues
(entre deux Parts, voisinage d'une Part, vue d'ensemble), des filtres (type, nom), un diagramme
Part > Port > Connecteur > Port > Part, l'export .dot et la navigation vers les proprietes.
Le rendu utilise st.graphviz_chart : aucun binaire Graphviz a installer.
Les extremites non resolues sont signalees (colonnes *_note), jamais devinees.

## Lancer l'interface : toujours `streamlit run app.py` (pas `python app.py`).

## Tests
    pytest

## Endpoints utilises (documentation SysON, cookbook)
GET /api/rest/projects ; /projects/{pid}/commits ; /projects/{pid}/commits/{cid}/elements ;
/projects/{pid}/commits/{cid}/elements/{eid}. Swagger de ton instance : /swagger-ui/index.html.

## Points a verifier sur ton instance
Authentification, pagination (Link rel=next suivi si present ; `SYSON_PAGE_SIZE` vide par defaut),
presence de /roots.
