"""Repository des réservations : accès aux données, sans règle métier (FEATURE-004).

creer() écrit dans un POINT DE SAUVEGARDE puis fait flush() (ADR-004, comme users.creer) : la
violation de la contrainte d'exclusion apparaît ici, seule l'insertion fautive est annulée, la
session reste utilisable. Seule la violation de excl_reservations_creneau devient CreneauDejaPris ;
toute autre erreur remonte telle quelle (une erreur de programmation n'est pas un conflit).
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.reservation import CONTRAINTE_CRENEAU, Reservation
from app.repositories.exceptions import CreneauDejaPris


def _contrainte_violee(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.orig, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def creer(session: Session, item_id: int, emprunteur_id: int, debut: date, fin: date) -> Reservation:
    reservation = Reservation(item_id=item_id, borrower_id=emprunteur_id, start_date=debut, end_date=fin)
    try:
        with session.begin_nested():
            session.add(reservation)
            session.flush()
    except IntegrityError as erreur:
        if _contrainte_violee(erreur) == CONTRAINTE_CRENEAU:
            raise CreneauDejaPris() from erreur
        raise
    return reservation


def periodes_non_terminees(session: Session, item_id: int, jour: date) -> list[Reservation]:
    """Réservations de l'objet dont le dernier jour n'est pas passé (end_date >= jour), par début."""
    requete = (
        select(Reservation)
        .where(Reservation.item_id == item_id, Reservation.end_date >= jour)
        .order_by(Reservation.start_date)
    )
    return list(session.scalars(requete))
