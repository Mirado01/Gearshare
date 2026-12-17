"""Service des réservations (FEATURE-004). Règles métier, sans HTTP ni SQL.

Ordre des contrôles de reserver() : objet existant (404) → pas son propre objet (403) → pas dans le
passé (422) → insertion, dont le conflit de créneau est tranché par la base (409). La fin avant le
début est refusée plus tôt par le schéma, et aussi par un CHECK en base.

« Aujourd'hui » est la date de Paris (D4) ; il est passé en paramètre (la couche HTTP l'obtient par
une dépendance que les tests fixent : revue du plan, I1).
"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.models.reservation import Reservation
from app.repositories import SessionBD
from app.repositories import items as depot_objets
from app.repositories import reservations as depot
from app.repositories.exceptions import CreneauDejaPris
from app.services.exceptions import CreneauIndisponible, DateDansLePasse, ObjetIntrouvable, PropreObjet

PARIS = ZoneInfo("Europe/Paris")


def aujourd_hui(instant: datetime | None = None) -> date:
    """Date du jour à Paris pour l'instant donné (maintenant par défaut)."""
    return (instant or datetime.now(UTC)).astimezone(PARIS).date()


def reserver(
    session: SessionBD, emprunteur_id: int, item_id: int, debut: date, fin: date, jour: date
) -> Reservation:
    objet = depot_objets.par_id(session, item_id)
    if objet is None:
        raise ObjetIntrouvable()
    if objet.owner_id == emprunteur_id:
        raise PropreObjet()
    if debut < jour:
        raise DateDansLePasse()
    try:
        return depot.creer(session, item_id, emprunteur_id, debut, fin)
    except CreneauDejaPris as erreur:
        raise CreneauIndisponible() from erreur


def periodes(session: SessionBD, item_id: int, jour: date) -> list[Reservation]:
    """Réservations non terminées de l'objet (AC-7) ; ObjetIntrouvable si l'objet n'existe pas."""
    if depot_objets.par_id(session, item_id) is None:
        raise ObjetIntrouvable()
    return depot.periodes_non_terminees(session, item_id, jour)
