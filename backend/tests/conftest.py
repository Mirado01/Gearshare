"""Fixtures partagées des tests du backend (cours, séance 2, p. 6)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    """Client HTTP de test : appelle l'application sans serveur réel.

    Le bloc ``with`` déclenche les événements de démarrage et d'arrêt de l'application.
    """
    with TestClient(app) as test_client:
        yield test_client
