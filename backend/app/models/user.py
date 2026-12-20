"""Compte d'un étudiant (FEATURE-001, AC-15 ; cours, séance 4, p. 9).

Les invariants sont garantis par la base, pas seulement par Python (CLAUDE.md) :
- toutes les colonnes sont NOT NULL ; le haché est obligatoire (m7 de la revue PR S5) ;
- l'e-mail est unique SANS tenir compte de la casse (Q3) : index unique sur lower(email),
  pour que PostgreSQL compare seul, au même endroit pour l'unicité et la recherche (plan, T1) ;
- 254 caractères au plus pour l'e-mail, la limite d'email-validator (plan, T1 ; revue du plan, m14).
Le mot de passe en clair n'est jamais stocké : seulement son haché argon2 (ADR-005).
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

# Nom de l'index d'unicité : le repository le compare à diag.constraint_name (plan, T2).
INDEX_EMAIL_UNIQUE = "uq_users_email_lower"
EMAIL_LONGUEUR_MAX = 254


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("token_version >= 0", name="version_jeton_positive"),)
    # EVOL-004 : User.has_avatar, column_property différée, est définie dans app/models/user_avatar.py
    # (après les deux modèles, comme Item.has_photo).

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String(EMAIL_LONGUEUR_MAX), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    # EVOL-001 : NULL = adresse non vérifiée ; un compte non vérifié n'accède à aucune route protégée.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # EVOL-006 : numéro de version des jetons du compte. Un changement de mot de passe l'augmente : tout jeton
    # émis avec une version plus ancienne est refusé (ADR-015).
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


Index(INDEX_EMAIL_UNIQUE, func.lower(User.email), unique=True)
