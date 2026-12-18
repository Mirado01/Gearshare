"""Schémas de la vérification d'adresse (EVOL-001 ; CLAUDE.md : schémas distincts, extra interdit).

Le code est une chaîne de EXACTEMENT 6 chiffres ASCII : [0-9] et non \\d, qui accepterait d'autres
chiffres Unicode. Un 422 ne recopie jamais la saisie (errors.py n'expose ni input ni ctx hors bornes).
"""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.users import AdresseEmail


class EmailVerificationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: AdresseEmail
    code: str = Field(pattern=r"^[0-9]{6}$")


class VerificationCodeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: AdresseEmail


class MessageRead(BaseModel):
    detail: str
