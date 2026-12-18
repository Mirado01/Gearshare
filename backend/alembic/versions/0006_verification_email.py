"""Vérification de l'adresse e-mail (EVOL-001, étape 1 ; AC-15).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-18

Écrite à la main, relue avant application. Concordance avec app/models : test_modele_et_migration_concordent ;
CHECK et reprise des données : tests/test_email_verifications_table.py et tests/test_migrations.py.

upgrade   : ajoute users.email_verified_at (NULL = non vérifié), marque vérifiés TOUS les comptes
            existants (décision de l'équipe du 2026-12-18), puis crée la table email_verifications
            (un code haché en cours au plus par compte). Additive : aucune donnée existante perdue.
downgrade : supprime la table puis la colonne. Perd les codes en cours et les dates de vérification ;
            un nouvel upgrade marquerait alors vérifiés tous les comptes, y compris ceux qui ne
            l'étaient pas (limite documentée dans le plan). Exécutée seulement sur la base de test et
            sur une pile de vérification isolée (CLAUDE.md, point d'arrêt n° 4).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    # Comptes antérieurs à l'évolution : considérés comme vérifiés (décision de l'équipe).
    op.execute("UPDATE users SET email_verified_at = now()")
    op.create_table(
        "email_verifications",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name=op.f("ck_email_verifications_tentatives_bornees")),
        sa.CheckConstraint("expires_at > sent_at", name=op.f("ck_email_verifications_expiration_apres_envoi")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_email_verifications_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_email_verifications")),
    )


def downgrade() -> None:
    op.drop_table("email_verifications")
    op.drop_column("users", "email_verified_at")
