"""Compteur d'échecs de connexion (SEC-002, étape 1 ; AC-9).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-20

Écrite à la main, relue avant application. Concordance avec app/models : test_modele_et_migration_concordent ;
contraintes : tests/test_login_throttle_table.py ; aller-retour : test_migration_0010_aller_retour.

upgrade   : crée la table login_throttle (additive ; aucune donnée existante modifiée).
downgrade : supprime la table : les compteurs d'échecs et les verrous en cours sont perdus (jamais les
            comptes) ; les verrous ne durent de toute façon que 15 minutes. Exécutée seulement sur la base
            de test et sur la pile de vérification isolée.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: Union[str, Sequence[str], None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "login_throttle",
        sa.Column("email_key", sa.Text(), nullable=False),
        sa.Column("failures", sa.SmallInteger(), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("failures BETWEEN 0 AND 5", name=op.f("ck_login_throttle_echecs_bornes")),
        sa.CheckConstraint(
            "locked_until IS NULL OR failures = 5", name=op.f("ck_login_throttle_verrou_si_limite_atteinte")
        ),
        sa.PrimaryKeyConstraint("email_key", name=op.f("pk_login_throttle")),
    )


def downgrade() -> None:
    op.drop_table("login_throttle")
