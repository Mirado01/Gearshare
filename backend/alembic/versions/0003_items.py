"""Table des objets à prêter (FEATURE-002, étape 1 ; AC-7).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17

Écrite à la main (pas d'autogénération), relue avant application. Sa concordance avec le modèle
app/models/item.py est vérifiée par test_modele_et_migration_concordent (colonnes, index, clé
étrangère) et par test_noms_des_contraintes_check (les CHECK, que compare_metadata ne compare pas).

upgrade   : crée « items » (toutes colonnes NOT NULL), sa clé étrangère vers users, ses trois CHECK
            et l'index ix_items_owner_id. Créatrice uniquement : users n'est pas modifiée.
downgrade : supprime l'index puis la table. DESTRUCTIF : toutes les annonces sont perdues.
            Testé seulement sur la base de test et sur le clone de vérification ; jamais appliqué à
            la base de travail sans l'accord de l'équipe (CLAUDE.md, point d'arrêt n° 4).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "items",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("title ~ '[^[:space:]]'", name=op.f("ck_items_title_non_vide")),
        sa.CheckConstraint("description ~ '[^[:space:]]'", name=op.f("ck_items_description_non_vide")),
        sa.CheckConstraint(
            "char_length(description) <= 2000", name=op.f("ck_items_description_longueur")
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name=op.f("fk_items_owner_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_items")),
    )
    op.create_index(op.f("ix_items_owner_id"), "items", ["owner_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_items_owner_id"), table_name="items")
    op.drop_table("items")
