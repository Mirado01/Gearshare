"""Tests de la route de santé et du contrat OpenAPI (SOCLE-001 : AC-6 partiel, AC-8).

Écrits avant le code (TDD, cours p. 6).
"""


def test_health_retourne_200_et_statut_ok(client):
    # Given : le backend est démarré (fixture client)
    # When : on interroge la route de santé
    response = client.get("/health")
    # Then : 200, du JSON, et exactement le corps attendu (aucun champ en trop)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "ok"}


def test_openapi_documente_la_route_health(client):
    # Given : le backend est démarré
    # When : on lit le contrat OpenAPI généré
    contrat = client.get("/openapi.json").json()
    # Then : GET /health y figure, sa réponse 200 référence le schéma HealthRead,
    # et ce schéma décrit bien le champ "status"
    schema_200 = contrat["paths"]["/health"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema_200 == {"$ref": "#/components/schemas/HealthRead"}
    schema_health = contrat["components"]["schemas"]["HealthRead"]
    assert "status" in schema_health["properties"]
    assert "status" in schema_health["required"]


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
