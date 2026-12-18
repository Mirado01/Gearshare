"""Schémas du domaine « réservations » (FEATURE-004).

ReservationCreate n'accepte que l'objet et les deux dates : l'emprunteur vient du jeton (AC-1), un
champ non prévu (borrower_id…) est refusé (extra="forbid", AC-5). La fin avant le début est refusée
ici (422), et aussi par le CHECK de la base. « Pas dans le passé » dépend du jour : c'est une règle
du service.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

IdentifiantObjet = Annotated[int, Field(ge=1, le=2**63 - 1)]


class ReservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: IdentifiantObjet
    start_date: date
    end_date: date

    # Seul validateur du modèle entier : le frontend reconnaît « fin avant début » à loc ["body"] et au
    # type value_error (pages_materiel.py ; test_reserver_fin_avant_debut_seule_erreur_du_modele_entier).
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


# --- FEATURE-005 : historique ---
# Statut calculé par le service (D2) ; e-mail de l'AUTRE partie seulement (D3) ; aucun identifiant
# de compte exposé (AC-4).

StatutReservation = Literal["a_venir", "en_cours", "terminee"]


class _EntreeHistorique(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    item_title: str
    start_date: date
    end_date: date
    status: StatutReservation = Field(validation_alias="statut")


class EmpruntRead(_EntreeHistorique):
    """Une réservation faite par le compte courant, avec l'e-mail du propriétaire de l'objet."""

    owner_email: str = Field(validation_alias="autre_email")
    # FEATURE-006 (AC-8) : calculés par le service ; le frontend les affiche sans juger les dates.
    has_review: bool
    can_review: bool


class PretRead(_EntreeHistorique):
    """Une réservation faite sur un objet du compte courant, avec l'e-mail de l'emprunteur."""

    borrower_email: str = Field(validation_alias="autre_email")
