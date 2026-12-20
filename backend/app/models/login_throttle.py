"""Compteur d'échecs de connexion par adresse (SEC-002, AC-9 ; ADR-014).

La clé est l'adresse normalisée (minuscules), qu'un compte existe ou non : un attaquant ne peut donc pas
distinguer une adresse inconnue d'une adresse connue par le comportement du verrouillage (même réponse).
Au plus une ligne par adresse (clé primaire). Invariants garantis par la base (CLAUDE.md) :
- 0 à 5 échecs (CHECK) : le compteur ne dépasse pas la limite, même en cas de course ;
- un verrou n'existe que si la limite est atteinte (CHECK).
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, SmallInteger, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

ECHECS_MAX = 5


class LoginThrottle(Base):
    __tablename__ = "login_throttle"
    __table_args__ = (
        CheckConstraint(f"failures BETWEEN 0 AND {ECHECS_MAX}", name="echecs_bornes"),
        CheckConstraint(f"locked_until IS NULL OR failures = {ECHECS_MAX}", name="verrou_si_limite_atteinte"),
    )

    email_key: Mapped[str] = mapped_column(Text, primary_key=True)
    failures: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
