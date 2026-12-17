"""Schémas de la connexion (FEATURE-001, O3 b : POST /auth/login en JSON)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.users import MOT_DE_PASSE_MAX, AdresseEmail


class LoginRequest(BaseModel):
    email: AdresseEmail
    # Pas de minimum de 8 : c'est une règle d'inscription. Le maximum évite un hachage coûteux (F1-R5).
    password: str = Field(min_length=1, max_length=MOT_DE_PASSE_MAX)


class TokenRead(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
