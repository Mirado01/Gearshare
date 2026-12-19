"""Notification e-mail à envoyer, et son état (EVOL-002 ; ADR-011, outbox transactionnelle).

Une ligne est écrite dans la MÊME transaction que l'événement (la réservation) : pas de réservation
sans notification prévue. Elle ne contient qu'une référence (type, réservation) : le destinataire et
le texte sont déduits à l'envoi, aucune donnée personnelle n'est recopiée ici.

Bail (« lease ») : `lease_until` est posé, et validé, avant l'envoi SMTP ; tant qu'il n'a pas expiré,
aucun autre processus ne reprend la ligne. `attempts`, incrémenté à chaque prise, sert de garde :
un processus dont le bail a expiré ne peut plus écrire son résultat (plan, T2 et T3).

Invariants garantis par la base (CLAUDE.md) :
- type et statut parmi des valeurs connues ; 0 à 5 essais ;
- `sent_at` renseigné si et seulement si le statut est `envoye` ; bail seulement `en_attente` ;
- une seule notification d'un type donné par réservation (UNIQUE, anti-doublon).
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, Index, SmallInteger, Text, UniqueConstraint,
    func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

CONFIRMATION_EMPRUNTEUR = "confirmation_emprunteur"
CONFIRMATION_PROPRIETAIRE = "confirmation_proprietaire"
EN_ATTENTE, ENVOYE, ABANDONNE = "en_attente", "envoye", "abandonne"
ESSAIS_MAX = 5


class EmailOutbox(Base):
    __tablename__ = "email_outbox"
    __table_args__ = (
        CheckConstraint(f"kind IN ('{CONFIRMATION_EMPRUNTEUR}', '{CONFIRMATION_PROPRIETAIRE}')", name="type_connu"),
        CheckConstraint(f"status IN ('{EN_ATTENTE}', '{ENVOYE}', '{ABANDONNE}')", name="statut_connu"),
        CheckConstraint(f"attempts BETWEEN 0 AND {ESSAIS_MAX}", name="essais_bornes"),
        CheckConstraint(f"(status = '{ENVOYE}') = (sent_at IS NOT NULL)", name="date_si_envoye"),
        CheckConstraint(f"status = '{EN_ATTENTE}' OR lease_until IS NULL", name="bail_si_en_attente"),
        # reservation_id en tête : sert aussi d'index à la clé étrangère.
        UniqueConstraint("reservation_id", "kind"),
        # Recherche du travail dû : seules les lignes en attente sont indexées.
        Index("ix_email_outbox_dues", "next_attempt_at", postgresql_where=text(f"status = '{EN_ATTENTE}'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    reservation_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("reservations.id"), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
