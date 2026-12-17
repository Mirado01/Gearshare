"""Fixtures partagées des tests du frontend (cours, séance 2, p. 6).

Les tests n'ont besoin ni du backend ni de la base. Seul le **transport** HTTP est
simulé (PLAN-SOCLE-S4, T1) : le client réel (base_url, délai, redirections) est
toujours construit par le code de production.
"""

import os

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.api_client import get_transport
from app.config import get_settings
from app.main import app

# Adresse de test distincte de celle de Compose : un nom réservé qui ne résout pas
# ([rS4, C1]). Un vrai appel réseau ne peut donc jamais aboutir.
BACKEND_URL_TEST = "http://backend-simule.test:8000"


def pytest_configure(config):
    """Avant toute collecte : l'application testée vise le backend simulé."""
    os.environ["BACKEND_URL"] = BACKEND_URL_TEST
    # FEATURE-001 (plan T8 ; revue du plan, m7) : valeur connue, indépendante du .env du poste.
    # « false » : le client de test parle en http://testserver et ne renverrait pas un cookie Secure.
    # Les tests de l'attribut Secure fixent eux-mêmes la valeur.
    os.environ["COOKIE_SECURE"] = "false"


class BackendSimule:
    """Transport simulé qui enregistre chaque requête reçue.

    Sans réponse programmée, tout appel échoue explicitement : un test qui oublie
    de simuler le backend ne peut pas passer par un vrai appel réseau ([rS4, C1]).
    """

    def __init__(self):
        self.requetes: list[httpx2.Request] = []
        self._reponse = None

    def repondre(self, fabrique):
        """fabrique(request) renvoie une httpx2.Response, ou lève une exception de httpx2."""
        self._reponse = fabrique

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requetes.append(request)
        if self._reponse is None:
            raise AssertionError("appel réseau non simulé")
        return self._reponse(request)


@pytest.fixture(autouse=True)
def cache_config_vide():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def backend_simule():
    """Installé pour chaque test : garde contre les appels non simulés."""
    simule = BackendSimule()
    app.dependency_overrides[get_transport] = lambda: httpx2.MockTransport(simule)
    yield simule
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    """Client de test de l'application frontend."""
    with TestClient(app) as c:
        yield c
