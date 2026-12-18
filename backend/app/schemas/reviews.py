"""Schémas du domaine « avis » (FEATURE-006 ; CLAUDE.md : XxxCreate / XxxRead distincts).

ReviewCreate n'accepte que la réservation, la note et le commentaire : l'auteur est le titulaire du
jeton et l'objet se déduit de la réservation (D5) ; un champ non prévu (author_id, item_id…) est
refusé en 422 (extra="forbid", AC-2, AC-5).
- note : entier JSON strict de 1 à 5 (4.0, "4" et true refusés, D11) ;
- commentaire : facultatif ; espaces de bord retirés AVANT la mesure, puis 1 à 1 000 caractères, NUL
  refusé (sinon 500) ; même règle que la description d'une annonce, et même CHECK en base
  (revue du plan, I1 et I2).
Les avis publics (AvisPublicRead) ne portent aucune identité (D3).
"""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.models.review import COMMENTAIRE_LONGUEUR_MAX, NOTE_MAX, NOTE_MIN
from app.schemas.items import _sans_nul

# Entier JSON strict : "5", 5.0 et true sont refusés en 422, pas convertis (AC-5 ; revue de la PR, I1).
IdentifiantReservation = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
Note = Annotated[int, Field(strict=True, ge=NOTE_MIN, le=NOTE_MAX)]
Commentaire = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=COMMENTAIRE_LONGUEUR_MAX),
    AfterValidator(_sans_nul),
]


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reservation_id: IdentifiantReservation
    rating: Note
    comment: Commentaire | None = None


class ReviewRead(BaseModel):
    """Avis créé : rattaché à la réservation et à son objet (AC-1)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    reservation_id: int
    item_id: int
    rating: int
    comment: str | None
    created_at: datetime


class AvisPublicRead(BaseModel):
    """Avis tel qu'il est montré sur l'annonce : ni auteur, ni réservation (D3)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    rating: int
    comment: str | None
    created_at: datetime


class AvisObjetRead(BaseModel):
    """Avis d'un objet : nombre, moyenne au dixième (None sans avis) et liste (AC-7)."""

    model_config = ConfigDict(from_attributes=True)

    count: int = Field(validation_alias="nombre")
    average: float | None = Field(validation_alias="moyenne")
    reviews: list[AvisPublicRead] = Field(validation_alias="avis")
