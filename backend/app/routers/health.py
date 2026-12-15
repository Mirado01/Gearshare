"""Router du domaine « santé » : indique que l'API répond (cours p. 5, routers par domaine)."""

from fastapi import APIRouter

from app.schemas.health import HealthRead

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthRead)
def get_health() -> HealthRead:
    """Contrôle de santé de l'API, utilisé par le healthcheck Docker."""
    return HealthRead(status="ok")
