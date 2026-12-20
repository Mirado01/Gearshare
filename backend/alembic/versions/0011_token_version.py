"""Version des jetons d'un compte (EVOL-006, étape 1 ; AC-9).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-20

Écrite à la main, relue avant application. Concordance avec app/models : test_modele_et_migration_concordent ;
contraintes : tests/test_users_table.py ; aller-retour : test_migration_0011_aller_retour.

upgrade   : ajoute users.token_version (entier NOT NULL, défaut 0, CHECK >= 0). Les comptes existants
            reçoivent 0 : leurs jetons déjà émis (sans claim « tv ») restent valables jusqu'à leur expiration.
downgrade : supprime la colonne. Aucune donnée de compte n'est perdue, mais un changement de mot de passe ne
            révoque plus les jetons (la route n'existe plus non plus à ce niveau du code). Exécutée seulement
            sur la base de test et sur la pile de vérification isolée.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: Union[str, Sequence[str], None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False))
    op.create_check_constraint(op.f("ck_users_version_jeton_positive"), "users", "token_version >= 0")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_version_jeton_positive"), "users", type_="check")
    op.drop_column("users", "token_version")
