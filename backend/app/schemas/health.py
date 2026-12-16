"""Schémas Pydantic de la route de santé (contrat de sortie, cours p. 5)."""

from typing import Literal

from pydantic import BaseModel


class HealthRead(BaseModel):
    """Réponse de GET /health (AC-6, AC-7).

    Deux combinaisons seulement sont construites par la route : ok/ok (200) et
    degraded/unavailable (503). Le schéma accepterait d'autres mélanges : les tests
    d'égalité exacte des deux corps protègent le contrat (revue S3b, m10).
    """

    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
