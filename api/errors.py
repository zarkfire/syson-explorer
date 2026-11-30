"""Erreurs metier de la couche API, avec messages comprehensibles."""


class SysonError(Exception):
    """Erreur de base."""


class SysonConnectionError(SysonError):
    """Serveur injoignable ou timeout."""


class SysonHttpError(SysonError):
    def __init__(self, status: int, url: str, body: str = ""):
        self.status, self.url, self.body = status, url, body
        hint = {
            401: "authentification requise ou invalide",
            403: "acces refuse",
            404: "ressource ou endpoint introuvable (verifier la version de SysON)",
        }.get(status, "erreur serveur" if status >= 500 else "requete refusee")
        super().__init__(f"HTTP {status} sur {url} : {hint}")
