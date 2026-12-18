"""Code de vérification d'adresse en cours (EVOL-001, AC-15).

Au plus une ligne par compte (clé primaire = user_id) : un renvoi REMPLACE le code. Le code n'est
jamais stocké en clair : seulement son haché argon2id (code_hash).

Invariants garantis par la base (CLAUDE.md) :
- toutes les colonnes NOT NULL ; clé étrangère vers users, supprimée avec le compte (CASCADE) ;
- 0 à 5 tentatives (CHECK) : le compteur ne peut pas dépasser la limite, même en cas de course ;
- expiration postérieure à l'envoi (CHECK).
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, SmallInteger, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

TENTATIVES_MAX = 5


class EmailVerification(Base):
    __tablename__ = "email_verifications"
    __table_args__ = (
        CheckConstraint(f"attempts BETWEEN 0 AND {TENTATIVES_MAX}", name="tentatives_bornees"),
        CheckConstraint("expires_at > sent_at", name="expiration_apres_envoi"),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
