"""Objet à prêter publié par un étudiant (FEATURE-002, AC-7 ; cours, séance 4, p. 8-9).

Les invariants sont garantis par la base, pas seulement par l'API (CLAUDE.md) :
- toutes les colonnes sont NOT NULL ; le propriétaire est une clé étrangère vers users ;
- titre et description contiennent au moins un caractère visible : `~ '[^[:space:]]'` refuse
  espaces, tabulations et sauts de ligne (btrim ne retire que l'espace U+0020 ; revue du plan, I1) ;
- 100 caractères au plus pour le titre (VARCHAR), 2 000 pour la description (CHECK).
Les CHECK portent un nom court : la convention de nommage de Base y ajoute « ck_items_ » (revue du plan, m2).
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Identity, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base

TITRE_LONGUEUR_MAX = 100
DESCRIPTION_LONGUEUR_MAX = 2000


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("title ~ '[^[:space:]]'", name="title_non_vide"),
        CheckConstraint("description ~ '[^[:space:]]'", name="description_non_vide"),
        CheckConstraint(f"char_length(description) <= {DESCRIPTION_LONGUEUR_MAX}", name="description_longueur"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Index : une clé étrangère n'est pas indexée automatiquement (recherche et historique à venir).
    owner_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(TITRE_LONGUEUR_MAX), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
