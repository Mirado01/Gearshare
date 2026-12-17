"""Réservation d'un objet sur une période de jours (FEATURE-004, AC-2 et AC-8).

Décisions de l'équipe : créneaux à la journée, jours de début et de fin INCLUS ; confirmation
immédiate (pas de statut) ; pas d'annulation.

Invariants garantis par la base (CLAUDE.md : contrainte d'exclusion pour les créneaux) :
- toutes les colonnes NOT NULL ; clés étrangères vers items et users ;
- CHECK end_date >= start_date ;
- contrainte d'exclusion GiST : deux réservations du même objet ne peuvent partager aucun jour,
  y compris pour deux transactions simultanées. `daterange(..., '[]')` inclut le jour de fin : 10-12
  et 12-14 se chevauchent (jour 12), 10-12 et 13-15 sont adjacentes et compatibles. `WITH =` sur
  item_id dans un index GiST exige l'extension btree_gist (migration 0004).
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Identity, func, literal_column
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

CONTRAINTE_CRENEAU = "excl_reservations_creneau"


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="periode_ordonnee"),
        ExcludeConstraint(
            ("item_id", "="),
            (func.daterange(literal_column("start_date"), literal_column("end_date"), literal_column("'[]'")), "&&"),
            using="gist",
            name=CONTRAINTE_CRENEAU,
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("items.id"), nullable=False)
    # Index : l'historique de l'emprunteur (FEATURE-005) lira par borrower_id. La lecture par objet
    # est servie par l'index GiST de la contrainte d'exclusion (item_id en tête).
    borrower_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
