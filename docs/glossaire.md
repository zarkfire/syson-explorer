# Glossaire

| Terme | Signification |
|---|---|
| **SysML v2** | Langage de modélisation des systèmes (norme OMG). |
| **SysON** | Outil open source (Eclipse) de modélisation SysML v2. |
| **API REST SysML v2** | Interface standard d'accès aux modèles ; SysON Explorer s'en sert en lecture. |
| **Projet** | Conteneur d'un modèle dans SysON. |
| **Commit** | Version immuable d'un projet dans la norme ; SysON n'en expose qu'un par projet. |
| **Élément / `@id`** | Objet du modèle ; son identifiant `@id` est stable. |
| **Package** | Dossier logique regroupant des éléments. |
| **Définition / Usage** | Une *définition* décrit un type (ex. `Moteur`) ; un *usage* en est une utilisation (ex. `moteur1`). |
| **Part** | Composant du système. |
| **Port** | Point d'interaction d'une Part ; peut avoir une direction (`in`/`out`). |
| **Connecteur** | Lien entre deux extrémités (Parts/Ports). |
| **Flux (ItemFlow)** | Connecteur dont le **sens** est défini par le modèle. |
| **Matrice N2** | Tableau Part × Part comptant les connecteurs entre elles. |
| **Copie locale** | Fichier SQLite contenant les données brutes d'un modèle, ouvrable sans SysON. |
| **TLS** | Chiffrement et vérification d'identité des connexions `https`. |
| **Autorité de certification (CA)** | Organisme (ou service informatique) qui signe les certificats. |
