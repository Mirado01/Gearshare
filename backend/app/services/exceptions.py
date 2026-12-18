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


class CompteNonVerifie(Exception):
    """EVOL-001 : l'adresse du compte n'est pas vérifiée ; aucune route protégée (→ 403)."""

    def __init__(self) -> None:
        super().__init__("adresse e-mail non vérifiée")


class RenvoiTropRapide(Exception):
    """EVOL-001 (AC-9) : un code a été envoyé il y a moins de 60 s (→ 429, Retry-After)."""

    def __init__(self, secondes_restantes: int) -> None:
        super().__init__("renvoi trop rapide")
        self.secondes_restantes = secondes_restantes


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


# --- Avis (FEATURE-006) : traduites par le router en 404, 403 et 409 ---


class ReservationIntrouvable(Exception):
    """La réservation visée par l'avis n'existe pas (AC-6)."""

    def __init__(self) -> None:
        super().__init__("réservation introuvable")


class PasVotreEmprunt(Exception):
    """Seul l'emprunteur de la réservation peut laisser un avis (AC-2, D1)."""

    def __init__(self) -> None:
        super().__init__("pas votre emprunt")


class EmpruntNonTermine(Exception):
    """L'emprunt n'est pas terminé : sa date de fin n'est pas passée (AC-3)."""

    def __init__(self) -> None:
        super().__init__("emprunt non terminé")


class AvisDejaDepose(Exception):
    """Un avis existe déjà pour cet emprunt (AC-4, D4)."""

    def __init__(self) -> None:
        super().__init__("avis déjà déposé")
