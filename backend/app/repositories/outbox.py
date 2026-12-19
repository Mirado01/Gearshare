"""Repository de l'outbox des notifications : accès aux données, sans règle métier (EVOL-002 ; ADR-011).

- prendre() ne verrouille QUE la ligne d'outbox (FOR UPDATE OF email_outbox SKIP LOCKED, sans
  jointure) : jamais la réservation, l'objet ou les comptes (revue du plan, I1). Une ligne verrouillée
  par un autre processus est sautée, sans attente.
- Les écritures du résultat sont gardées par (id, attempts, status = en_attente) : un processus dont
  le bail a expiré, puis a été repris par un autre, ne touche plus la ligne (plan, T3). Elles
  renvoient vrai si la ligne a été modifiée.
- Le contenu est lu par une requête séparée, sans verrou (contexte()).
Aucun commit ici : la frontière transactionnelle reste db.session_scope.
"""

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, aliased

from app.models.email_outbox import ABANDONNE, EN_ATTENTE, ENVOYE, ESSAIS_MAX, EmailOutbox
from app.models.item import Item
from app.models.reservation import Reservation
from app.models.user import User


def ajouter(session: Session, kind: str, reservation_id: int, du: datetime) -> None:
    session.add(EmailOutbox(kind=kind, reservation_id=reservation_id, status=EN_ATTENTE, attempts=0, next_attempt_at=du))
    session.flush()


def abandonner_baux_epuises(session: Session, maintenant: datetime) -> list[int]:
    """Lignes en attente à ESSAIS_MAX essais dont le bail a expiré (processus mort pendant le dernier
    essai) : passées à `abandonne`. Renvoie leurs identifiants."""
    requete = (
        update(EmailOutbox)
        .where(
            EmailOutbox.status == EN_ATTENTE,
            EmailOutbox.attempts >= ESSAIS_MAX,
            EmailOutbox.lease_until <= maintenant,
        )
        .values(status=ABANDONNE, lease_until=None)
        .returning(EmailOutbox.id)
    )
    return list(session.scalars(requete))


def prendre(session: Session, maintenant: datetime, bail_jusqu_a: datetime) -> tuple[int, int] | None:
    """La prochaine ligne due et libre, verrouillée puis louée jusqu'à `bail_jusqu_a`, essai compté.
    Renvoie (id, numéro d'essai) ou None."""
    libre = select(EmailOutbox.id).where(
        EmailOutbox.status == EN_ATTENTE,
        EmailOutbox.attempts < ESSAIS_MAX,
        EmailOutbox.next_attempt_at <= maintenant,
        or_(EmailOutbox.lease_until.is_(None), EmailOutbox.lease_until <= maintenant),
    ).order_by(EmailOutbox.next_attempt_at, EmailOutbox.id).limit(1).with_for_update(skip_locked=True, of=EmailOutbox)
    identifiant = session.scalar(libre)
    if identifiant is None:
        return None
    essai = session.scalar(
        update(EmailOutbox)
        .where(EmailOutbox.id == identifiant)
        .values(attempts=EmailOutbox.attempts + 1, lease_until=bail_jusqu_a)
        .returning(EmailOutbox.attempts)
    )
    return identifiant, essai


def _garde(identifiant: int, essai: int):
    return update(EmailOutbox).where(
        EmailOutbox.id == identifiant, EmailOutbox.attempts == essai, EmailOutbox.status == EN_ATTENTE
    )


def marquer_envoye(session: Session, identifiant: int, essai: int, instant: datetime) -> bool:
    resultat = session.execute(_garde(identifiant, essai).values(status=ENVOYE, sent_at=instant, lease_until=None))
    return resultat.rowcount == 1


def replanifier(session: Session, identifiant: int, essai: int, prochain: datetime) -> bool:
    resultat = session.execute(_garde(identifiant, essai).values(next_attempt_at=prochain, lease_until=None))
    return resultat.rowcount == 1


def abandonner(session: Session, identifiant: int, essai: int) -> bool:
    resultat = session.execute(_garde(identifiant, essai).values(status=ABANDONNE, lease_until=None))
    return resultat.rowcount == 1


@dataclass(frozen=True)
class Contexte:
    kind: str
    item_title: str
    start_date: date
    end_date: date
    emprunteur_email: str
    proprietaire_email: str


def contexte(session: Session, identifiant: int) -> Contexte | None:
    """Données du message, en une requête, sans verrou."""
    emprunteur, proprietaire = aliased(User), aliased(User)
    requete = (
        select(
            EmailOutbox.kind, Item.title, Reservation.start_date, Reservation.end_date,
            emprunteur.email, proprietaire.email,
        )
        .join(Reservation, Reservation.id == EmailOutbox.reservation_id)
        .join(Item, Item.id == Reservation.item_id)
        .join(emprunteur, emprunteur.id == Reservation.borrower_id)
        .join(proprietaire, proprietaire.id == Item.owner_id)
        .where(EmailOutbox.id == identifiant)
    )
    ligne = session.execute(requete).one_or_none()
    return Contexte(*ligne) if ligne is not None else None
