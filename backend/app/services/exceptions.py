"""Exceptions métier des comptes (FEATURE-001). Messages fixes : aucune donnée reçue n'y figure.

Les routers les traduisent en HTTP (plan, T4) : EmailDejaUtilise → 409, IdentifiantsInvalides → 401.
"""


class EmailDejaUtilise(Exception):
    """Un compte existe déjà avec cette adresse, sans tenir compte de la casse (AC-2)."""

    def __init__(self) -> None:
        super().__init__("adresse e-mail déjà utilisée")


class IdentifiantsInvalides(Exception):
    """E-mail inconnu OU mot de passe faux : volontairement indiscernables (AC-5)."""

    def __init__(self) -> None:
        super().__init__("identifiants invalides")
