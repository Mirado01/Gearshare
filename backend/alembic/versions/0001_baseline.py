"""Migration de départ, vide : point de référence du schéma (S3a).

Revision ID: 0001
Revises:
Create Date: 2026-12-16

Aucune table : la première table (users) arrivera avec FEATURE-001 (ADR-002).
Retour arrière : rien à défaire.
"""

from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
