"""Repository des réservations : accès aux données, sans règle métier (FEATURE-004).

creer() écrit dans un POINT DE SAUVEGARDE puis fait flush() (ADR-004, comme users.creer) : la
violation de la contrainte d'exclusion apparaît ici, seule l'insertion fautive est annulée, la
session reste utilisable. Seule la violation de excl_reservations_creneau devient CreneauDejaPris ;
toute autre erreur remonte telle quelle (une erreur de programmation n'est pas un conflit).
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.models.item import Item
from app.models.reservation import CONTRAINTE_CRENEAU, Reservation
from app.models.review import Review
from app.models.user import User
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


def par_id(session: Session, identifiant: int) -> Reservation | None:
    """La réservation, ou None (FEATURE-006 : avis)."""
    return session.get(Reservation, identifiant)


def periodes_non_terminees(session: Session, item_id: int, jour: date) -> list[Reservation]:
    """Réservations de l'objet dont le dernier jour n'est pas passé (end_date >= jour), par début."""
    requete = (
        select(Reservation)
        .where(Reservation.item_id == item_id, Reservation.end_date >= jour)
        .order_by(Reservation.start_date)
    )
    return list(session.scalars(requete))


# --- FEATURE-005 : historique (étape 1) ---
# Une seule requête par liste (AC-8) : jointures avec l'objet et le compte de L'AUTRE partie.
# Ordre SQL stable ; l'ordre affiché dépend du jour, il est fait par le service (revue du plan, I1).


@dataclass(frozen=True)
class LigneHistorique:
    id: int
    item_id: int
    item_title: str
    start_date: date
    end_date: date
    autre_email: str


@dataclass(frozen=True)
class LigneEmprunt(LigneHistorique):
    """Ligne d'emprunt, avec la présence d'un avis (FEATURE-006, AC-8). Les prêts n'en ont pas (m2)."""

    avis_depose: bool


def _lignes(session: Session, requete, type_ligne=LigneHistorique) -> list:
    requete = requete.order_by(Reservation.start_date.desc(), Reservation.id.desc())
    return [type_ligne(*ligne) for ligne in session.execute(requete)]


def _colonnes(autre):
    return select(
        Reservation.id, Reservation.item_id, Item.title, Reservation.start_date, Reservation.end_date, autre.email
    ).join(Item, Item.id == Reservation.item_id)


def emprunts_de(session: Session, compte_id: int) -> list[LigneEmprunt]:
    """Réservations faites PAR le compte, avec l'e-mail du propriétaire de l'objet et la présence d'un
    avis : jointure EXTERNE sur reviews (au plus une ligne par réservation, UNIQUE), toujours une requête."""
    proprietaire = aliased(User)
    requete = (
        _colonnes(proprietaire)
        .add_columns(Review.id.is_not(None))
        .join(proprietaire, proprietaire.id == Item.owner_id)
        .outerjoin(Review, Review.reservation_id == Reservation.id)
    )
    return _lignes(session, requete.where(Reservation.borrower_id == compte_id), LigneEmprunt)


def prets_de(session: Session, compte_id: int) -> list[LigneHistorique]:
    """Réservations faites SUR les objets du compte, avec l'e-mail de l'emprunteur."""
    emprunteur = aliased(User)
    requete = _colonnes(emprunteur).join(emprunteur, emprunteur.id == Reservation.borrower_id)
    return _lignes(session, requete.where(Item.owner_id == compte_id))
