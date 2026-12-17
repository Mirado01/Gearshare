"""Tests de la route de santé et du contrat OpenAPI (SOCLE-001 : AC-6, AC-7, AC-8 ; S3b).

Écrits avant le code (TDD, cours p. 6). La base est réelle : la base de test pour AC-6, une vraie
connexion refusée pour AC-7. Rien n'est simulé de ce que l'on vérifie (cours p. 6, §3.6).
"""

import pytest
from sqlalchemy.orm import sessionmaker

from app.db import get_db, session_scope
from app.main import app


@pytest.fixture
def base_injoignable(engine_injoignable):
    """L'application reçoit des sessions vers une base qui refuse la connexion.

    get_db (la fonction référencée par SessionDep) est remplacée par une FONCTION GÉNÉRATRICE qui
    garde la vraie frontière transactionnelle (session_scope) ; seule l'adresse de la base change.
    """
    fabrique = sessionmaker(bind=engine_injoignable)

    def _session_injoignable():
        yield from session_scope(fabrique)

    app.dependency_overrides[get_db] = _session_injoignable
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_health_base_disponible_retourne_ok(client):
    # Given : le backend et la base de test sont disponibles
    # When : on interroge la route de santé
    response = client.get("/health")
    # Then : 200, du JSON, et exactement le corps attendu (AC-6)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_base_injoignable_retourne_503(client, base_injoignable):
    # Given : la base refuse la connexion (vraie tentative, port fermé)
    # When : on interroge la route de santé (TestClient relance toute exception du serveur)
    response = client.get("/health")
    # Then : 503, du JSON, exactement le corps attendu, jamais 500 (AC-7)
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "degraded", "database": "unavailable"}
    # Et aucun détail interne de l'erreur (critère complémentaire validé le 2026-12-16)
    assert "127.0.0.1" not in response.text
    assert "sonde" not in response.text


def test_openapi_documente_la_route_health(client):
    # Given : le backend est démarré
    # When : on lit le contrat OpenAPI généré
    contrat = client.get("/openapi.json").json()
    # Then : GET /health documente ses réponses 200 ET 503 avec le schéma HealthRead (AC-8),
    # et ce schéma décrit les champs obligatoires "status" et "database"
    reponses = contrat["paths"]["/health"]["get"]["responses"]
    for code in ("200", "503"):
        assert reponses[code]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/HealthRead"
        }
    schema_health = contrat["components"]["schemas"]["HealthRead"]
    assert set(schema_health["required"]) == {"status", "database"}


def test_docs_repond_200_en_html(client):
    # Test de contrat : la documentation interactive est servie.
    # Given : le backend est démarré
    # When : on ouvre /docs
    response = client.get("/docs")
    # Then : une page HTML est renvoyée
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_route_inconnue_retourne_404_json(client):
    # Test de contrat : une route absente donne 404 en JSON, jamais 500.
    # Given : le backend est démarré
    # When : on appelle une route qui n'existe pas
    response = client.get("/route-inexistante")
    # Then : 404 et un message d'erreur JSON (sans dépendre du libellé exact de Starlette)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert "detail" in response.json()


def test_health_pool_epuise_retourne_503_au_contrat(client, pool_epuise):
    # Given : toutes les connexions du pool sont occupées (vrai pool épuisé, base de test uniquement)
    # When : on interroge la route de santé
    response = client.get("/health")
    # Then : 503 avec EXACTEMENT le corps de HealthRead documenté pour le 503, jamais 500 ni le corps
    # générique {"detail": ...} du gestionnaire global (revue de la PR, complément b)
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable"}
    assert "QueuePool" not in response.text
