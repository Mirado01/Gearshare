"""Configuration du backend, lue dans l'environnement (cours p. 9 : 12-factor, aucun secret en dur).

La configuration n'est JAMAIS lue à l'import (point de vigilance de notre relecture S2) :
get_settings() la construit au premier appel, puis la garde en cache.
Seules les variables d'environnement du processus sont lues : c'est Compose qui lit .env.
"""

from functools import lru_cache

from pydantic import Field, PostgresDsn, field_validator
from pydantic_settings import BaseSettings

# Seul pilote installé (ADR-004, D2) : une URL « postgresql:// » chargerait psycopg2.
SCHEMA_ATTENDU = "postgresql+psycopg"


class Settings(BaseSettings):
    database_url: PostgresDsn = Field(alias="DATABASE_URL")

    @field_validator("database_url")
    @classmethod
    def pilote_psycopg(cls, valeur: PostgresDsn) -> PostgresDsn:
        if valeur.scheme != SCHEMA_ATTENDU:
            raise ValueError(f"le schéma doit être {SCHEMA_ATTENDU}://")
        # Sans nom de base, psycopg se connecterait à la base du nom de l'utilisateur (revue PR S3a, M5).
        if not (valeur.path or "").strip("/"):
            raise ValueError("le nom de la base est absent")
        return valeur


@lru_cache
def get_settings() -> Settings:
    return Settings()
