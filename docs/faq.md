# FAQ

**SysON Explorer modifie-t-il mes modèles ?** Non. Il ne fait que lire via l'API.

**Mes données sont-elles envoyées quelque part ?** Non. L'application ne contacte que votre instance SysON ; la télémétrie de Streamlit est
désactivée.

**Pourquoi faut-il Python ?** L'application est écrite en Python. Un installateur Windows autonome est à l'étude (voir la
[feuille de route](../ROADMAP.md)) ; il n'existe pas encore.

**Pourquoi garder la fenêtre noire ouverte ?** Elle fait tourner le serveur local. La fermer arrête l'application ; fermer seulement le
navigateur ne l'arrête pas.

**Puis-je l'utiliser sans connexion à SysON ?** Oui, sur une copie locale enregistrée auparavant (onglet 8).

**Peut-on l'ouvrir à plusieurs utilisateurs ?** Pas prévu : l'application n'a pas d'authentification. Voir [administration](administration.md#utilisation-sur-un-réseau).

**Où sont mes copies locales ?** [Voir ici](administration.md#où-sont-mes-données). Elles survivent aux mises à jour.

**Comment connaître ma version ?** `python launcher.py --version`.

**Comment comparer deux versions d'un modèle ?** Pas encore : SysON n'expose qu'un commit par projet et la synchronisation différentielle n'est pas implémentée.
