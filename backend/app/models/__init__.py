"""Modèles SQLAlchemy (cours, séance 4, p. 9). Aucun modèle avant FEATURE-001 (ADR-002).

Base porte la MetaData lue par Alembic (target_metadata). Sa convention de nommage donne
à chaque contrainte un nom déterministe : une migration peut alors la supprimer par son nom
dans downgrade().
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

CONVENTION_DE_NOMMAGE = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=CONVENTION_DE_NOMMAGE)


# Modèles enregistrés dans Base.metadata (lu par Alembic et par la remise à zéro des tests).
# Import placé après Base : user.py importe Base depuis ce module.
from app.models.user import User  # noqa: E402
from app.models.item import Item  # noqa: E402
from app.models.reservation import Reservation  # noqa: E402
from app.models.review import Review  # noqa: E402
from app.models.email_verification import EmailVerification  # noqa: E402
from app.models.email_outbox import EmailOutbox  # noqa: E402
from app.models.item_photo import ItemPhoto  # noqa: E402
from app.models.user_avatar import UserAvatar  # noqa: E402
from app.models.login_throttle import LoginThrottle  # noqa: E402

__all__ = [
    "Base", "EmailOutbox", "EmailVerification", "Item", "ItemPhoto", "LoginThrottle", "Reservation", "Review", "User",
    "UserAvatar",
]
