"""Service des avis (FEATURE-006). Règles métier, sans HTTP ni SQL.

Ordre des contrôles de deposer() : réservation existante (404) → le titulaire du jeton en est
l'emprunteur (403) → emprunt terminé au jour de Paris (409) → insertion, dont le doublon est tranché
par la contrainte UNIQUE de la base (409). Aucune lecture préalable « avis existant ? » : la base
décide seule, y compris pour deux envois simultanés (revue du plan, m8).

L'auteur n'est jamais fourni par le client : c'est l'emprunteur de la réservation (D5).
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from app.repositories import SessionBD
from app.repositories import items as depot_objets
from app.repositories import reservations as depot_reservations
from app.repositories import reviews as depot
from app.repositories.exceptions import AvisDejaPris
from app.services.exceptions import (
    AvisDejaDepose,
    EmpruntNonTermine,
    ObjetIntrouvable,
    PasVotreEmprunt,
    ReservationIntrouvable,
)
from app.services.reservations import statut


@dataclass(frozen=True)
class AvisDepose:
    """Avis créé, avec l'objet de la réservation déjà lue (revue du plan, m3)."""

    id: int
    reservation_id: int
    item_id: int
    rating: int
    comment: str | None
    created_at: datetime


def deposer(
    session: SessionBD, auteur_id: int, reservation_id: int, note: int, commentaire: str | None, jour: date
) -> AvisDepose:
    reservation = depot_reservations.par_id(session, reservation_id)
    if reservation is None:
        raise ReservationIntrouvable()
    if reservation.borrower_id != auteur_id:
        raise PasVotreEmprunt()
    if statut(reservation.start_date, reservation.end_date, jour) != "terminee":
        raise EmpruntNonTermine()
    try:
        avis = depot.creer(session, reservation.id, note, commentaire)
    except AvisDejaPris as erreur:
        raise AvisDejaDepose() from erreur
    return AvisDepose(avis.id, reservation.id, reservation.item_id, avis.rating, avis.comment, avis.created_at)


def moyenne(notes: list[int]) -> float | None:
    """Moyenne au dixième, la moitié vers le haut (4, 4, 4, 5 → 4.3) ; None sans note (revue du plan, I8)."""
    if not notes:
        return None
    exacte = Decimal(sum(notes)) / Decimal(len(notes))
    return float(exacte.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class AvisObjet:
    nombre: int
    moyenne: float | None
    avis: list[depot.LigneAvis]


def avis_de_l_objet(session: SessionBD, item_id: int) -> AvisObjet:
    """Avis de l'objet, anonymes (D3) ; ObjetIntrouvable si l'objet n'existe pas (AC-7)."""
    if depot_objets.par_id(session, item_id) is None:
        raise ObjetIntrouvable()
    lignes = depot.de_l_objet(session, item_id)
    return AvisObjet(len(lignes), moyenne([l.rating for l in lignes]), lignes)
