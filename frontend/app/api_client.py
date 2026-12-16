"""Client de l'API REST du backend (PLAN-SOCLE-S4 : T1, T3, T9 ; ADR-006).

Le frontend n'obtient ses informations que par HTTP auprès du backend ; il ne lit
jamais la base (cours, séance 4, §5.1, p. 8). Seul le transport est injectable,
pour les tests (T1) : le client lui-même est toujours construit ici.
"""

import logging
from collections.abc import Iterator

import httpx2
from fastapi import Depends

from app.config import Settings, get_settings

# T8 : cause d'indisponibilité écrite dans les journaux du conteneur, jamais dans la page.
journal = logging.getLogger("gearshare.frontend.api")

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


class BackendIndisponible(Exception):
    """Le backend ne peut pas servir la page : le frontend affiche la page 503 (T3, AC-12)."""


def _indisponible(cause: str) -> BackendIndisponible:
    # Une ligne, sans corps de réponse ni message d'exception reçu (T8).
    journal.warning("backend indisponible : %s", cause)
    return BackendIndisponible()


def verifier_api(client: httpx2.Client) -> None:
    """Interroge GET /health du backend (sur base_url, sans concaténation [rS4, I2]).

    Seule une réponse 200 dont le corps est un objet JSON avec status == "ok" signifie
    « disponible » (S4-D4 Q2 a, S4-D3 a). Toute autre issue lève BackendIndisponible.
    Interception limitée : erreurs de l'échange HTTP (httpx2.RequestError : transport, délai,
    décodage du corps) et décodage JSON seulement ; une erreur de programmation du frontend
    n'est jamais déguisée en indisponibilité.
    """
    try:
        reponse = client.get("/health")
    except httpx2.RequestError as exc:  # réseau, délai dépassé, corps illisible (revue PR S4, I1)
        raise _indisponible(type(exc).__name__) from exc
    if reponse.status_code != 200:
        raise _indisponible(f"statut {reponse.status_code}")
    try:
        corps = reponse.json()
    except ValueError as exc:  # corps non JSON (JSONDecodeError, ou encodage invalide)
        raise _indisponible("réponse non JSON") from exc
    if not isinstance(corps, dict) or corps.get("status") != "ok":
        raise _indisponible("réponse inattendue")
