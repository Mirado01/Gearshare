"""Client de l'API REST du backend (PLAN-SOCLE-S4 : T1, T3, T9 ; ADR-006).

Le frontend n'obtient ses informations que par HTTP auprès du backend ; il ne lit
jamais la base (cours, séance 4, §5.1, p. 8). Seul le transport est injectable,
pour les tests (T1) : le client lui-même est toujours construit ici.
"""

from collections.abc import Iterator

import httpx2
from fastapi import Depends

from app.config import Settings, get_settings

# S4-D4 Q1 : délai d'attente de 5 secondes (par phase : connexion, lecture, écriture, pool).
DELAI_SECONDES = 5


def get_transport() -> httpx2.BaseTransport | None:
    """Transport HTTP du client ; None = transport réseau par défaut de httpx2."""
    return None


def construire_client(settings: Settings, transport: httpx2.BaseTransport | None = None) -> httpx2.Client:
    """Client synchrone (T9) vers le backend : adresse de la configuration, délai, pas de redirection."""
    return httpx2.Client(
        base_url=str(settings.backend_url),
        timeout=DELAI_SECONDES,
        follow_redirects=False,
        transport=transport,
    )


def get_api_client(transport: httpx2.BaseTransport | None = Depends(get_transport)) -> Iterator[httpx2.Client]:
    """Dépendance FastAPI : un client créé puis fermé à chaque requête (T9)."""
    with construire_client(get_settings(), transport) as client:
        yield client


def verifier_api(client: httpx2.Client) -> None:
    """Interroge GET /health du backend (sur base_url, sans concaténation [rS4, I2])."""
    client.get("/health")
