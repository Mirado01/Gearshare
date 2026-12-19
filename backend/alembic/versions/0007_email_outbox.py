"""Outbox des notifications e-mail (EVOL-002, étape 1 ; AC-3, AC-11).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-19

Écrite à la main, relue avant application. Concordance avec app/models : test_modele_et_migration_concordent ;
contraintes : tests/test_email_outbox_table.py ; aller-retour : test_migration_0007_aller_retour.

upgrade   : crée la table email_outbox (additive ; aucune donnée existante modifiée). Les réservations
            antérieures n'ont pas de notification : rien n'est rattrapé (décision de l'agent, plan).
downgrade : supprime la table. Perd les notifications en attente et l'état des envois, jamais les
            réservations. Exécutée seulement sur la base de test et sur la pile de vérification isolée.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "email_outbox",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("reservation_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "kind IN ('confirmation_emprunteur', 'confirmation_proprietaire')",
            name=op.f("ck_email_outbox_type_connu"),
        ),
        sa.CheckConstraint(
            "status IN ('en_attente', 'envoye', 'abandonne')", name=op.f("ck_email_outbox_statut_connu")
        ),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name=op.f("ck_email_outbox_essais_bornes")),
        sa.CheckConstraint(
            "(status = 'envoye') = (sent_at IS NOT NULL)", name=op.f("ck_email_outbox_date_si_envoye")
        ),
        sa.CheckConstraint(
            "status = 'en_attente' OR lease_until IS NULL", name=op.f("ck_email_outbox_bail_si_en_attente")
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id"], ["reservations.id"], name=op.f("fk_email_outbox_reservation_id_reservations")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_outbox")),
        sa.UniqueConstraint("reservation_id", "kind", name=op.f("uq_email_outbox_reservation_id")),
    )
    op.create_index(
        "ix_email_outbox_dues",
        "email_outbox",
        ["next_attempt_at"],
        postgresql_where=sa.text("status = 'en_attente'"),
    )


def downgrade() -> None:
    op.drop_index("ix_email_outbox_dues", table_name="email_outbox", postgresql_where=sa.text("status = 'en_attente'"))
    op.drop_table("email_outbox")
