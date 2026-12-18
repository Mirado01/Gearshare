"""Avis laissé par l'emprunteur après un emprunt terminé (FEATURE-006, AC-10).

L'avis référence la réservation SEULEMENT (D5) : l'objet (reservations.item_id) et l'auteur
(reservations.borrower_id) s'en déduisent, sans copie qui pourrait diverger ; un avis « au nom d'un
autre » est donc impossible par construction.

Invariants garantis par la base (CLAUDE.md) :
- un seul avis par emprunt : UNIQUE sur reservation_id (y compris pour deux envois simultanés) ;
- note entière de 1 à 5 (CHECK) ;
- commentaire facultatif : NULL, ou au moins un caractère visible et 1 000 caractères au plus (CHECK,
  même expression que la description d'une annonce).
La règle « emprunt terminé » dépend du jour : elle est vérifiée par le service (fiche, limites).
Les CHECK portent un nom court : la convention de nommage de Base y ajoute « ck_reviews_ ».
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, SmallInteger, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

NOTE_MIN = 1
NOTE_MAX = 5
COMMENTAIRE_LONGUEUR_MAX = 1000
CONTRAINTE_UN_AVIS_PAR_EMPRUNT = "uq_reviews_reservation_id"


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint(f"rating BETWEEN {NOTE_MIN} AND {NOTE_MAX}", name="note_bornee"),
        CheckConstraint(
            f"comment IS NULL OR (comment ~ '[^[:space:]]' AND char_length(comment) <= {COMMENTAIRE_LONGUEUR_MAX})",
            name="commentaire_valide",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # UNIQUE crée un index, qui sert aussi la jointure de l'historique (FEATURE-006, AC-8).
    reservation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("reservations.id"), nullable=False, unique=True
    )
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
