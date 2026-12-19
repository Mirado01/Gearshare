"""Photo de profil d'un compte (EVOL-004 ; ADR-012). Une au plus par compte : la clé primaire est user_id.

Même forme et mêmes bornes que item_photos (app/limites_photo.py). Les octets stockés sont TOUJOURS ceux
du ré-encodage par app/images.py : pixels seuls, sans métadonnées EXIF/GPS.

Invariants garantis par la base (CLAUDE.md) :
- une photo au plus par compte (clé primaire), supprimée avec le compte (CASCADE) ;
- type parmi JPEG, PNG, WebP ; 1 à 2 097 152 octets ; 1 à 1 600 px de côté.

Aussi : User.has_avatar, EXISTS corrélé DIFFÉRÉ (revue du plan, m1) : calculé seulement quand il est lu
(UserRead), jamais par chaque lecture du compte courant ; les octets ne sont jamais chargés.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, Text, exists, select
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.limites_photo import COTE_MAX_STOCKE, TAILLE_MAX_OCTETS, TYPES_ACCEPTES
from app.models import Base
from app.models.user import User


class UserAvatar(Base):
    __tablename__ = "user_avatars"
    __table_args__ = (
        CheckConstraint(f"media_type IN {TYPES_ACCEPTES!r}".replace('"', "'"), name="type_accepte"),
        CheckConstraint(f"octet_length(content) BETWEEN 1 AND {TAILLE_MAX_OCTETS}", name="taille_bornee"),
        CheckConstraint(
            f"width BETWEEN 1 AND {COTE_MAX_STOCKE} AND height BETWEEN 1 AND {COTE_MAX_STOCKE}",
            name="dimensions_bornees",
        ),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    media_type: Mapped[str] = mapped_column(Text, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


User.has_avatar = column_property(
    exists(select(UserAvatar.user_id).where(UserAvatar.user_id == User.id).correlate_except(UserAvatar)),
    deferred=True,
)
