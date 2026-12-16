"""Fixtures partagées des tests du frontend (cours, séance 2, p. 6).

Les tests n'ont besoin ni du backend ni de la base : le backend sera simulé
au niveau du transport HTTP à partir de l'étape 3 (PLAN-SOCLE-S4, T1).
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    """Client de test de l'application frontend."""
    with TestClient(app) as c:
        yield c
