"""SEC-001 (AC-7 à AC-9) : en-têtes de sécurité de l'API. Routes qui n'ont pas besoin de la base."""

from app.en_tetes import CSP_API, EN_TETES_FIXES


def test_en_tetes_sur_un_401_json(client):
    # Given une route protégée sans jeton (401, aucune base touchée)
    reponse = client.get("/users/me")
    # Then les en-têtes fixes, la CSP stricte et no-store sont présents (AC-7)
    assert reponse.status_code == 401
    for nom, valeur in EN_TETES_FIXES.items():
        assert reponse.headers[nom] == valeur
    assert reponse.headers["content-security-policy"] == CSP_API
    assert reponse.headers["cache-control"] == "no-store"


def test_en_tetes_sur_un_404_et_un_422(client):
    # Given un chemin inconnu et un corps invalide, Then mêmes en-têtes (AC-7)
    assert client.get("/chemin-inconnu").headers["x-content-type-options"] == "nosniff"
    assert client.post("/auth/login", json={}).headers["x-frame-options"] == "DENY"


def test_la_documentation_interactive_reste_utilisable(client):
    # Given /docs (Swagger : script externe et en ligne), Then pas de CSP bloquante, mais nosniff (AC-8)
    reponse = client.get("/docs")
    assert reponse.status_code == 200
    assert "content-security-policy" not in reponse.headers
    assert reponse.headers["x-content-type-options"] == "nosniff"
    assert "content-security-policy" not in client.get("/redoc").headers
    assert client.get("/openapi.json").headers["content-security-policy"] == CSP_API


def test_un_en_tete_pose_par_la_route_n_est_pas_ecrase():
    # Given une route qui fixe son Cache-Control (comme les photos), Then il est conservé (AC-9)
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient

    from app.en_tetes import EnTetesSecurite

    mini = FastAPI()
    mini.add_middleware(EnTetesSecurite)

    @mini.get("/x")
    def x():
        return JSONResponse({}, headers={"Cache-Control": "private, max-age=60"})

    assert TestClient(mini).get("/x").headers["cache-control"] == "private, max-age=60"
