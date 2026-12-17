"""Table des comptes (FEATURE-001, étape 1 ; AC-15).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17

Écrite à la main (pas d'autogénération), relue avant application ; sa concordance avec le modèle
app/models/user.py est vérifiée par test_modele_et_migration_concordent.

upgrade   : crée « users » (toutes colonnes NOT NULL) et l'index unique uq_users_email_lower
            sur lower(email) (unicité de l'e-mail sans casse, Q3). Créatrice : aucune donnée existante.
downgrade : supprime l'index puis la table. DESTRUCTIF : tous les comptes sont perdus.
            Testé seulement sur la base de test ; jamais appliqué à la base de travail sans
            l'accord de l'équipe (plan, § 4, point 2 ; CLAUDE.md, point d'arrêt n° 4).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_table("users")
