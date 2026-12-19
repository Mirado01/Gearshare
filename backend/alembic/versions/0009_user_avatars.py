"""Photo de profil d'un compte (EVOL-004, étape 1 ; AC-8).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-19

Écrite à la main, relue avant application. Copie de la forme de 0008 (item_photos). Concordance avec
app/models : test_modele_et_migration_concordent ; contraintes : tests/test_user_avatars_table.py ;
aller-retour : test_migration_0009_aller_retour.

upgrade   : crée la table user_avatars (additive ; aucune donnée existante modifiée).
downgrade : supprime la table : TOUTES LES PHOTOS DE PROFIL SONT PERDUES (jamais les comptes).
            Exécutée seulement sur la base de test et sur la pile de vérification isolée.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_avatars",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "media_type IN ('image/jpeg', 'image/png', 'image/webp')", name=op.f("ck_user_avatars_type_accepte")
        ),
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 2097152", name=op.f("ck_user_avatars_taille_bornee")
        ),
        sa.CheckConstraint(
            "width BETWEEN 1 AND 1600 AND height BETWEEN 1 AND 1600", name=op.f("ck_user_avatars_dimensions_bornees")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_avatars_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_avatars")),
    )


def downgrade() -> None:
    op.drop_table("user_avatars")
