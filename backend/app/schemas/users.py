"""Schémas du domaine « comptes » (FEATURE-001 ; CLAUDE.md : XxxCreate / XxxRead distincts).

Le haché n'est JAMAIS exposé : UserRead contient l'identifiant, l'e-mail et (EVOL-004) l'indicateur
has_avatar ; jamais le haché ni les octets de la photo (AC-1, AC-7).
"""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, ValidationInfo, field_validator

# Q4 (décision de l'équipe) : de 8 à 128 caractères à l'inscription, sans règle de composition.
MOT_DE_PASSE_MIN = 8
MOT_DE_PASSE_MAX = 128


def _sans_nom_affiche(valeur: object) -> object:
    """Refuse la forme « Nom <adresse> », qu'EmailStr accepterait (constaté, revue du plan, m14)."""
    if isinstance(valeur, str) and ("<" in valeur or ">" in valeur):
        raise ValueError("adresse seule attendue, sans nom")
    return valeur


# Adresse validée par email-validator (domaine en minuscules, 254 caractères au plus, domaines réservés refusés).
AdresseEmail = Annotated[EmailStr, BeforeValidator(_sans_nom_affiche)]


class UserCreate(BaseModel):
    email: AdresseEmail
    password: str = Field(min_length=MOT_DE_PASSE_MIN, max_length=MOT_DE_PASSE_MAX)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    has_avatar: bool  # EVOL-004 : présence d'une photo de profil, jamais ses octets


class PasswordChange(BaseModel):
    """EVOL-006 : changement de mot de passe. Même règle de longueur qu'à l'inscription pour le nouveau ;
    l'ancien n'a pas de minimum (comme à la connexion), seulement le maximum (hachage coûteux, F1-R5)."""

    current_password: str = Field(min_length=1, max_length=MOT_DE_PASSE_MAX)
    new_password: str = Field(min_length=MOT_DE_PASSE_MIN, max_length=MOT_DE_PASSE_MAX)

    @field_validator("new_password")
    @classmethod
    def different_de_l_actuel(cls, valeur: str, info: ValidationInfo) -> str:
        if valeur == info.data.get("current_password"):
            raise ValueError("identique à l'actuel")
        return valeur
