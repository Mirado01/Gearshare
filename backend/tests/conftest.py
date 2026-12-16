"""Fixtures partagées des tests du backend (cours, séance 2, p. 6 ; séance 4, p. 9)."""

import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.db_guard import UnsafeTestDatabase, ensure_test_database_url


def pytest_configure(config):
    """Avant toute collecte : la suite ne vise que la base de test (AC-10).

    1. TEST_DATABASE_URL est obligatoire et passe par le garde-fou.
    2. DATABASE_URL est remplacée par cette URL dans le processus pytest : l'application
       testée (configuration lue paresseusement) vise donc la base de test par son chemin normal.
    En cas de refus, la suite s'arrête avant le premier test.
    """
    test_url = os.environ.get("TEST_DATABASE_URL")
    if not test_url:
        pytest.exit(
            "Base de test refusée : TEST_DATABASE_URL est absente (voir doc/runbook.md).",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )
    try:
        url = ensure_test_database_url(test_url, os.environ.get("DATABASE_URL"))
    except UnsafeTestDatabase as erreur:
        pytest.exit(f"Base de test refusée : {erreur}", returncode=pytest.ExitCode.USAGE_ERROR)
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)


@pytest.fixture
def client():
    """Client HTTP de test : appelle l'application sans serveur réel.

    Le bloc ``with`` déclenche les événements de démarrage et d'arrêt de l'application.
    """
    with TestClient(app) as test_client:
        yield test_client
