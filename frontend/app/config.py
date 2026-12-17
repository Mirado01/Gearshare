"""Configuration du frontend, lue dans l'environnement (cours p. 9 : 12-factor).

La configuration n'est jamais lue à l'import : get_settings() la construit au premier
appel, puis la garde en cache (comme le backend, S3a). BACKEND_URL est obligatoire :
le frontend ne devine pas l'adresse du backend (S4-D5).
"""

from functools import lru_cache

from pydantic import Field, HttpUrl, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # HttpUrl : schéma http ou https et hôte obligatoires.
    backend_url: HttpUrl = Field(alias="BACKEND_URL")
    # FEATURE-001, T8 : attribut Secure des cookies. Vrai par défaut : un oubli en production reste sûr.
    # « false » seulement sur un poste de développement en HTTP (.env.example).
    cookie_secure: bool = Field(default=True, alias="COOKIE_SECURE")

    @field_validator("backend_url")
    @classmethod
    def adresse_simple(cls, valeur: HttpUrl) -> HttpUrl:
        """Règle de l'étape 2 (PLAN-SOCLE-S4, [rS4, I2]) : une adresse de serveur, rien de plus."""
        if valeur.username or valeur.password:
            raise ValueError("identifiants interdits dans l'URL")
        # « is not None » : une requête ou un fragment vides (« ? » ou « # » final) sont aussi refusés.
        if valeur.query is not None or valeur.fragment is not None:
            raise ValueError("requête et fragment interdits dans l'URL")
        if valeur.path not in (None, "", "/"):
            raise ValueError("chemin interdit dans l'URL")
        return valeur


@lru_cache
def get_settings() -> Settings:
    return Settings()
