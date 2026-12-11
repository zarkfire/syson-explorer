# Présentation

## Qu'est-ce que SysON Explorer ?
Une application web qui tourne **sur votre poste** (adresse `127.0.0.1`, jamais exposée au réseau par défaut) et lit les modèles
SysML v2 d'une instance **SysON** à travers l'**API REST SysML v2**. Elle sert à comprendre un modèle, pas à le modifier.

## Différence entre SysON et SysON Explorer
| SysON | SysON Explorer |
|---|---|
| Outil de **modélisation** SysML v2 (édition, diagrammes) | Outil d'**exploration et d'analyse** en lecture seule |
| Héberge vos projets | Lit vos projets via l'API ; ne modifie rien |
| — | Copies locales, analyses transverses, contrôles de cohérence, exports |

## Fonctionnalités
Exploration en arborescence · fiche d'un élément et navigation par relations · Parts, Ports, connecteurs · échanges entre
Parts, matrice N2, chemins indirects · contrôle de cohérence (erreurs certaines, avertissements, points à vérifier) ·
exports Excel / CSV / JSON · copies locales ouvrables sans SysON. Détail : [utilisation](utilisation.md).

## Limites
- **Pas encore validé sur une instance SysON réelle** : l'application suppose les noms de champs du métamodèle SysML v2. Un
  onglet de diagnostic et un fichier de correspondance (`config/schema_overrides.json`) permettent de les ajuster.
- SysON n'expose qu'un commit par projet : l'application ne peut pas comparer des versions du modèle ; une copie locale se
  met à jour par **rechargement complet**.
- Les chemins de communication indiquent une **connectivité**, pas un flux de données de bout en bout.
- Pas d'installateur `.exe`, d'assistant de configuration ni d'aide intégrée pour l'instant.
