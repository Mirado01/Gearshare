"""Exceptions neutres des repositories : elles ne dépendent ni de SQLAlchemy ni de HTTP.

Le repository traduit une erreur de base précise en l'une d'elles ; le service peut alors la
traiter sans connaître SQL (FEATURE-001, plan T2 ; revue du plan, I2).
"""


class EmailDejaPris(Exception):
    """L'index d'unicité de l'e-mail (sans casse) a refusé l'écriture."""

    def __init__(self) -> None:
        super().__init__("adresse e-mail déjà enregistrée")


class CreneauDejaPris(Exception):
    """La contrainte d'exclusion des réservations a refusé l'écriture : jour commun (FEATURE-004)."""

    def __init__(self) -> None:
        super().__init__("créneau déjà réservé")


class AvisDejaPris(Exception):
    """La contrainte d'unicité des avis a refusé l'écriture : un avis existe pour cet emprunt (FEATURE-006)."""

    def __init__(self) -> None:
        super().__init__("avis déjà déposé")
