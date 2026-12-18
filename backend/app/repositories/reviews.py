"""Repository des avis : accès aux données, sans règle métier (FEATURE-006).

creer() écrit dans un POINT DE SAUVEGARDE puis fait flush() (ADR-004, comme reservations.creer) :
seule la violation de uq_reviews_reservation_id devient AvisDejaPris ; toute autre erreur (CHECK…)
remonte telle quelle, car ce n'est pas un doublon (revue du plan, m8).
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.reservation import Reservation
from app.models.review import CONTRAINTE_UN_AVIS_PAR_EMPRUNT, Review
from app.repositories.exceptions import AvisDejaPris


def creer(session: Session, reservation_id: int, note: int, commentaire: str | None) -> Review:
    avis = Review(reservation_id=reservation_id, rating=note, comment=commentaire)
    try:
        with session.begin_nested():
            session.add(avis)
            session.flush()
    except IntegrityError as erreur:
        diagnostic = getattr(erreur.orig, "diag", None)
        if getattr(diagnostic, "constraint_name", None) == CONTRAINTE_UN_AVIS_PAR_EMPRUNT:
            raise AvisDejaPris() from erreur
        raise
    # created_at vient de la base (server_default) : lu ici, pas par chargement paresseux plus tard.
    session.refresh(avis, ["created_at"])
    return avis


@dataclass(frozen=True)
class LigneAvis:
    id: int
    rating: int
    comment: str | None
    created_at: datetime


def de_l_objet(session: Session, item_id: int) -> list[LigneAvis]:
    """Avis des réservations de l'objet, du plus récent au plus ancien : UNE requête (AC-7)."""
    requete = (
        select(Review.id, Review.rating, Review.comment, Review.created_at)
        .join(Reservation, Reservation.id == Review.reservation_id)
        .where(Reservation.item_id == item_id)
        .order_by(Review.created_at.desc(), Review.id.desc())
    )
    return [LigneAvis(*ligne) for ligne in session.execute(requete)]
