"""Table des avis (FEATURE-006, étape 1 ; AC-4, AC-5, AC-10).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-18

Écrite à la main, relue avant application. Concordance avec app/models/review.py : colonnes, clés
étrangères et unicité par test_modele_et_migration_concordent ; CHECK, que compare_metadata ignore,
par test_noms_des_contraintes et test_definition_des_check (tests/test_reviews_table.py).

upgrade   : crée la table « reviews », sa clé étrangère vers reservations, sa contrainte d'unicité
            uq_reviews_reservation_id (un avis par emprunt) et ses deux CHECK. Additive : ne modifie
            aucune table existante.
downgrade : supprime la table. DESTRUCTIF pour les avis seulement ; réservations, objets et comptes
            sont intacts. Exécutée seulement sur la base de test et sur un clone de vérification
            (CLAUDE.md, point d'arrêt n° 4).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("reservation_id", sa.BigInteger(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("ck_reviews_note_bornee")),
        sa.CheckConstraint(
            "comment IS NULL OR (comment ~ '[^[:space:]]' AND char_length(comment) <= 1000)",
            name=op.f("ck_reviews_commentaire_valide"),
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id"], ["reservations.id"], name=op.f("fk_reviews_reservation_id_reservations")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reviews")),
        sa.UniqueConstraint("reservation_id", name=op.f("uq_reviews_reservation_id")),
    )


def downgrade() -> None:
    op.drop_table("reviews")
