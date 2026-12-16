"""Santé du frontend : GET /health ne dit que « le frontend est vivant » (PLAN-SOCLE-S4, étape 1)."""


def test_health_frontend_repond_200_json(client):
    # Given le frontend démarré
    # When on appelle sa route de santé
    reponse = client.get("/health")
    # Then 200, JSON, corps exact
    assert reponse.status_code == 200
    assert reponse.headers["content-type"] == "application/json"
    assert reponse.json() == {"status": "ok"}


def test_route_inconnue_retourne_404(client):
    """Test de caractérisation (T5) : comportement par défaut de FastAPI, vert attendu dès l'écriture."""
    # Given le frontend démarré
    # When on appelle une route qui n'existe pas
    reponse = client.get("/route-inexistante")
    # Then 404 JSON par défaut de FastAPI
    assert reponse.status_code == 404
    assert reponse.headers["content-type"] == "application/json"
    assert reponse.json() == {"detail": "Not Found"}
