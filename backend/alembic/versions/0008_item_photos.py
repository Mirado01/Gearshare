"""Photo d'une annonce (EVOL-003, étape 1 ; AC-12).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-19

Écrite à la main, relue avant application. Concordance avec app/models : test_modele_et_migration_concordent ;
contraintes : tests/test_item_photos_table.py ; aller-retour : test_migration_0008_aller_retour.

upgrade   : crée la table item_photos (additive ; aucune donnée existante modifiée).
downgrade : supprime la table : TOUTES LES PHOTOS SONT PERDUES (jamais les annonces). Exécutée
            seulement sur la base de test et sur la pile de vérification isolée.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "item_photos",
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "media_type IN ('image/jpeg', 'image/png', 'image/webp')", name=op.f("ck_item_photos_type_accepte")
        ),
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 2097152", name=op.f("ck_item_photos_taille_bornee")
        ),
        sa.CheckConstraint(
            "width BETWEEN 1 AND 1600 AND height BETWEEN 1 AND 1600", name=op.f("ck_item_photos_dimensions_bornees")
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_item_photos_item_id_items"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("item_id", name=op.f("pk_item_photos")),
    )


def downgrade() -> None:
    op.drop_table("item_photos")
