"""Router du domaine « santé » : indique si l'API et sa base répondent (cours p. 5, routers par domaine).

Exception aux couches, limitée à cette route (S3b-D2, validée) : le router appelle directement le
repository, sans service, car un contrôle de santé ne contient aucune règle métier.
"""

from fastapi import APIRouter, Response, status

from app.db import SessionDep
from app.repositories.health import database_is_reachable
from app.schemas.health import HealthRead

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthRead,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthRead,
            "description": "Base de données indisponible",
        }
    },
)
def get_health(session: SessionDep, response: Response) -> HealthRead:
    """Contrôle de santé de l'API et de sa base, utilisé par le healthcheck Docker.

    Base injoignable : 503 (S3b-D1), jamais 500 ; le corps est fixe, sans détail de l'erreur.
    """
    if database_is_reachable(session):
        return HealthRead(status="ok", database="ok")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthRead(status="degraded", database="unavailable")
