# Première utilisation

## 1. Se connecter à SysON (onglet « 1. Connexion »)
- **URL de l'instance** : l'adresse de base de SysON, sans `/api/rest` (ex. `http://serveur:8080`).
- **Authentification** : *none*, *bearer* (jeton) ou *basic* (utilisateur/mot de passe), selon votre instance.
- **Jeton et mot de passe** : saisissez-les ici ; ils ne sont **conservés qu'en mémoire pour la session** et ne sont jamais écrits
  sur le disque. N'en mettez pas dans un fichier `.env`.
- **Vérifier le certificat SSL** : laissez coché. Pour un certificat d'entreprise, voir [administration](administration.md#certificats-tls-et-proxy).
- **Options réseau** : nombre de nouvelles tentatives et délai de chargement d'un gros modèle.
- Bouton **Se connecter** : l'application interroge la liste des projets. En cas d'échec, le message explique la cause
  (serveur injoignable, certificat, authentification, adresse invalide).

## 2. Choisir un projet et charger le modèle (onglet « 2. Exploration »)
Choisissez le projet : le modèle est chargé (une indication de progression s'affiche). La ligne d'état indique quand et d'où
viennent les données (SysON ou cache). **Rafraîchir** recharge depuis SysON.

## 3. (Facultatif) Conserver une copie locale
Cochez **« Conserver une copie locale de ce modèle »** : les données brutes sont enregistrées sur votre poste. Elles pourront être
rouvertes **sans connexion** depuis l'onglet **8. Modèles locaux**. Cocher cette case n'écrit rien dans SysON.

## 4. Explorer
Passez à l'onglet **7. Explorateur** ou consultez [Utilisation](utilisation.md).
