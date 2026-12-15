"""Schémas Pydantic de la route de santé (contrat de sortie, cours p. 5)."""

from typing import Literal

from pydantic import BaseModel


class HealthRead(BaseModel):
    """Réponse de GET /health. Élargi en S3b avec l'état de la base."""

    status: Literal["ok"]
