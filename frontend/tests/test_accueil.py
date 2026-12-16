"""Page d'accueil : état de l'API obtenu par HTTP auprès du backend (AC-11 ; PLAN-SOCLE-S4, étapes 3 et 4)."""

import httpx2

from app.api_client import DELAI_SECONDES, construire_client
from app.config import get_settings


def test_accueil_affiche_api_disponible(client, backend_simule):
    # Given un backend simulé qui répond 200 {"status": "ok", "database": "ok"}
    backend_simule.repondre(lambda request: httpx2.Response(200, json={"status": "ok", "database": "ok"}))

    # When on demande la page d'accueil
    reponse = client.get("/")

    # Then une page HTML indique que l'API est disponible
    assert reponse.status_code == 200
    assert reponse.headers["content-type"].startswith("text/html")
    assert "API disponible" in reponse.text
    # And l'information vient d'exactement un GET vers BACKEND_URL + /health (client réel)
    assert len(backend_simule.requetes) == 1
    assert backend_simule.requetes[0].method == "GET"
    assert str(backend_simule.requetes[0].url) == "http://backend-simule.test:8000/health"


def test_client_api_utilise_le_delai_retenu():
    # Given la configuration de test
    # When le code de production construit le client d'API
    with construire_client(get_settings()) as api:
        # Then le délai est celui décidé (S4-D4 Q1 : 5 secondes)
        assert DELAI_SECONDES == 5
        assert api.timeout == httpx2.Timeout(5)


def test_client_api_ne_suit_pas_les_redirections():
    # Given la configuration de test
    # When le code de production construit le client d'API
    with construire_client(get_settings()) as api:
        # Then une redirection n'est pas suivie (S4-D4 Q2 a : elle n'est pas « disponible »)
        assert api.follow_redirects is False


def test_health_frontend_reste_sain_quand_le_backend_est_arrete(client, backend_simule):
    """Test de caractérisation ([rS4, I7]) : /health existe depuis l'étape 1, vert attendu.

    La preuve forte reste la vérification réelle de l'étape 5, point 3.
    """

    # Given un backend simulé hostile : tout appel échoue comme un backend arrêté
    def injoignable(request):
        raise httpx2.ConnectError("backend arrêté", request=request)

    backend_simule.repondre(injoignable)

    # When on appelle la santé du frontend
    reponse = client.get("/health")

    # Then 200 et aucun appel au backend
    assert reponse.status_code == 200
    assert backend_simule.requetes == []
