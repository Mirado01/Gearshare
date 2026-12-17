"""Table des réservations (FEATURE-004, étape 1 ; AC-2, AC-8).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17

Écrite à la main, relue avant application. Concordance avec app/models/reservation.py : colonnes,
index et clés étrangères par test_modele_et_migration_concordent ; CHECK et EXCLUDE, que
compare_metadata ignore, par test_noms_des_contraintes et test_definition_de_la_contrainte_d_exclusion.

upgrade   : extension btree_gist si absente (fournie avec PostgreSQL, « trusted » : elle permet
            `item_id WITH =` dans un index GiST), puis la table « reservations », ses clés
            étrangères, son CHECK, sa contrainte d'exclusion et l'index ix_reservations_borrower_id.
            Ne modifie ni users ni items.
downgrade : supprime l'index puis la table. DESTRUCTIF : toutes les réservations sont perdues.
            L'extension est laissée : elle a pu être créée hors de cette migration, et la garder est
            sans effet ; `IF NOT EXISTS` permet de remonter ensuite. Exécutée seulement sur la base
            de test et sur un clone de vérification (CLAUDE.md, point d'arrêt n° 4).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "reservations",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("borrower_id", sa.BigInteger(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("end_date >= start_date", name=op.f("ck_reservations_periode_ordonnee")),
        postgresql.ExcludeConstraint(
            ("item_id", "="),
            (sa.text("daterange(start_date, end_date, '[]')"), "&&"),
            using="gist",
            name="excl_reservations_creneau",
        ),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], name=op.f("fk_reservations_item_id_items")),
        sa.ForeignKeyConstraint(["borrower_id"], ["users.id"], name=op.f("fk_reservations_borrower_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reservations")),
    )
    op.create_index(op.f("ix_reservations_borrower_id"), "reservations", ["borrower_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_reservations_borrower_id"), table_name="reservations")
    op.drop_table("reservations")
