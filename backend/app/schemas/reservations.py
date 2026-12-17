"""Schémas du domaine « réservations » (FEATURE-004).

ReservationCreate n'accepte que l'objet et les deux dates : l'emprunteur vient du jeton (AC-1), un
champ non prévu (borrower_id…) est refusé (extra="forbid", AC-5). La fin avant le début est refusée
ici (422), et aussi par le CHECK de la base. « Pas dans le passé » dépend du jour : c'est une règle
du service.
"""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

IdentifiantObjet = Annotated[int, Field(ge=1, le=2**63 - 1)]


class ReservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: IdentifiantObjet
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def _fin_apres_debut(self) -> "ReservationCreate":
        if self.end_date < self.start_date:
            raise ValueError("la date de fin précède la date de début")
        return self


class ReservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    borrower_id: int
    start_date: date
    end_date: date
    created_at: datetime


class PeriodeRead(BaseModel):
    """Période réservée d'un objet, sans l'identité de l'emprunteur (D7)."""

    model_config = ConfigDict(from_attributes=True)

    start_date: date
    end_date: date
