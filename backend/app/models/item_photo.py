"""Photo d'une annonce (EVOL-003 ; ADR-012). Une au plus par annonce : la clé primaire est item_id.

Les octets stockés sont TOUJOURS ceux du ré-encodage par app/images.py (jamais le fichier reçu) :
pixels seuls, sans métadonnées EXIF/GPS.

Invariants garantis par la base (CLAUDE.md) :
- une photo au plus par annonce (clé primaire), supprimée avec l'annonce (CASCADE) ;
- type parmi JPEG, PNG, WebP ; 1 à 2 097 152 octets ; 1 à 1 600 px de côté.

Aussi : Item.has_photo, défini ici (après les deux modèles) par un EXISTS corrélé : chaque lecture
d'annonces reste une seule requête, sans charger les octets (AC-11).
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, Text, exists, select
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.models import Base
from app.models.item import Item

TYPES_ACCEPTES = ("image/jpeg", "image/png", "image/webp")
TAILLE_MAX_OCTETS = 2 * 1024 * 1024
COTE_MAX_STOCKE = 1600


class ItemPhoto(Base):
    __tablename__ = "item_photos"
    __table_args__ = (
        CheckConstraint(f"media_type IN {TYPES_ACCEPTES!r}".replace('"', "'"), name="type_accepte"),
        CheckConstraint(f"octet_length(content) BETWEEN 1 AND {TAILLE_MAX_OCTETS}", name="taille_bornee"),
        CheckConstraint(
            f"width BETWEEN 1 AND {COTE_MAX_STOCKE} AND height BETWEEN 1 AND {COTE_MAX_STOCKE}",
            name="dimensions_bornees",
        ),
    )

    item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("items.id", ondelete="CASCADE"), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    media_type: Mapped[str] = mapped_column(Text, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


Item.has_photo = column_property(
    exists(select(ItemPhoto.item_id).where(ItemPhoto.item_id == Item.id).correlate_except(ItemPhoto))
)
