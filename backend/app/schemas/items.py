"""Schémas du domaine « objets » (FEATURE-002 ; CLAUDE.md : XxxCreate / XxxRead distincts).

ItemCreate n'accepte QUE le titre et la description : le propriétaire vient du jeton (AC-1), et un
champ non prévu (owner_id, id...) est refusé en 422 plutôt qu'ignoré (extra="forbid", AC-2, D3).
"""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from app.models.item import DESCRIPTION_LONGUEUR_MAX, TITRE_LONGUEUR_MAX


def _sans_nul(valeur: str) -> str:
    """Refuse le caractère NUL : PostgreSQL ne peut pas le stocker, psycopg lèverait DataError,
    donc une 500 (revue du plan, C1). Message fixe, sans la saisie."""
    if "\x00" in valeur:
        raise ValueError("caractère NUL non accepté")
    return valeur


# Espaces de début et de fin retirés AVANT le contrôle de longueur (constaté par le reviewer) ; la
# longueur est comptée en points de code, comme char_length et VARCHAR(n) de PostgreSQL.
Titre = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TITRE_LONGUEUR_MAX),
    AfterValidator(_sans_nul),
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=DESCRIPTION_LONGUEUR_MAX),
    AfterValidator(_sans_nul),
]

# Mot-clé de recherche (FEATURE-003) : espaces de bord retirés AVANT la mesure, comme le titre ;
# 100 caractères au plus (longueur d'un titre) ; NUL refusé, sinon 500 (revue du plan F3, m1 et m2).
# Vide après retrait des espaces : accepté, et le service n'applique alors aucun filtre (AC-2).
MotCle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=TITRE_LONGUEUR_MAX),
    AfterValidator(_sans_nul),
]


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Titre
    description: Description


class ItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    title: str
    description: str
    created_at: datetime
    # EVOL-003 (AC-11) : présence d'une photo ; jamais ses octets (lus par GET /items/{id}/photo).
    has_photo: bool
