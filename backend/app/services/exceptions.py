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


# --- Réservations (FEATURE-004) : traduites par le router en 404, 403, 422 et 409 ---


class ObjetIntrouvable(Exception):
    """L'objet à réserver n'existe pas (AC-4)."""

    def __init__(self) -> None:
        super().__init__("objet introuvable")


class PropreObjet(Exception):
    """Le propriétaire ne réserve pas son propre objet (AC-3, D6)."""

    def __init__(self) -> None:
        super().__init__("propre objet")


class DateDansLePasse(Exception):
    """La réservation commencerait avant aujourd'hui, date de Paris (AC-5, D4)."""

    def __init__(self) -> None:
        super().__init__("date dans le passé")


class CreneauIndisponible(Exception):
    """Au moins un jour demandé est déjà réservé pour cet objet (AC-2)."""

    def __init__(self) -> None:
        super().__init__("créneau indisponible")
