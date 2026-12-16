"""Page d'accueil : état de l'API obtenu par HTTP auprès du backend (AC-11 ; PLAN-SOCLE-S4, étapes 3 et 4)."""

import logging

import httpx2
import pytest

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


# --- Étape 4 : backend indisponible → page 503 lisible (AC-12 ; S4-D3 a, S4-D4 Q2 a) ---

PHRASE_503 = "service momentanément indisponible"
SENTINELLE = "SENTINELLE-CORPS-BACKEND"


def _verifier_page_503(reponse):
    """Assertions communes des tests 503 ([rS4, m6])."""
    assert reponse.status_code == 503
    assert reponse.headers["content-type"].startswith("text/html")
    assert PHRASE_503 in reponse.text
    assert "Traceback" not in reponse.text


def _injoignable(request):
    raise httpx2.ConnectError(f"connexion refusée {SENTINELLE}", request=request)


def test_accueil_backend_injoignable_affiche_page_503(client, backend_simule):
    # Given un backend injoignable
    backend_simule.repondre(_injoignable)
    # When on demande la page d'accueil
    reponse = client.get("/")
    # Then page 503 lisible
    _verifier_page_503(reponse)


def test_accueil_backend_en_erreur_500_affiche_page_503(client, backend_simule):
    # Given un backend en erreur
    backend_simule.repondre(lambda request: httpx2.Response(500, text="erreur interne"))
    # When / Then
    _verifier_page_503(client.get("/"))


def test_accueil_delai_depasse_affiche_page_503(client, backend_simule):
    # Given un backend qui ne répond pas dans le délai
    def trop_lent(request):
        raise httpx2.ReadTimeout("délai dépassé", request=request)

    backend_simule.repondre(trop_lent)
    # When / Then
    _verifier_page_503(client.get("/"))


def test_accueil_backend_503_affiche_page_503(client, backend_simule):
    # Given un backend dont la base est indisponible (S4-D3 a)
    backend_simule.repondre(
        lambda request: httpx2.Response(503, json={"status": "degraded", "database": "unavailable"})
    )
    # When / Then le frontend répond lui aussi par la page 503
    _verifier_page_503(client.get("/"))


@pytest.mark.parametrize(
    "fabrique",
    [
        lambda request: httpx2.Response(404, json={"detail": "Not Found"}),
        lambda request: httpx2.Response(307, headers={"location": "http://ailleurs.test/health"}),
        lambda request: httpx2.Response(200, text="pas du JSON"),
        lambda request: httpx2.Response(200, json={}),
        lambda request: httpx2.Response(200, json=[]),
        lambda request: httpx2.Response(200, json={"status": "degraded"}),
        # Corps compressé invalide : httpx2.DecodingError, qui n'est pas une TransportError (revue PR S4, I1)
        lambda request: httpx2.Response(200, headers={"content-encoding": "gzip"}, content=b"pas du gzip"),
    ],
    ids=[
        "statut_404",
        "redirection_307",
        "corps_non_json",
        "objet_vide",
        "json_non_objet",
        "status_autre_que_ok",
        "corps_compresse_invalide",
    ],
)
def test_accueil_reponse_inattendue_affiche_page_503(client, backend_simule, fabrique):
    # Given une réponse du backend qui n'est pas exactement « 200, objet JSON, status ok » (S4-D4 Q2 a)
    backend_simule.repondre(fabrique)
    # When / Then page 503, jamais une 500
    _verifier_page_503(client.get("/"))
    # And une redirection n'est pas suivie : un seul appel
    assert len(backend_simule.requetes) == 1


@pytest.mark.parametrize(
    "fabrique",
    [_injoignable, lambda request: httpx2.Response(500, text=SENTINELLE)],
    ids=["exception_reseau", "corps_d_erreur"],
)
def test_page_503_ne_montre_aucun_detail_interne(client, backend_simule, fabrique):
    # Given une indisponibilité dont la cause contient un texte témoin
    backend_simule.repondre(fabrique)
    # When on demande la page d'accueil
    reponse = client.get("/")
    # Then aucune information interne n'apparaît dans la page
    _verifier_page_503(reponse)
    for interdit in ("backend-simule.test", SENTINELLE, "ConnectError", "BackendIndisponible", "500"):
        assert interdit not in reponse.text


@pytest.mark.parametrize(
    ("fabrique", "attendu"),
    [
        (_injoignable, "backend indisponible : ConnectError"),
        (lambda request: httpx2.Response(500, text=SENTINELLE), "backend indisponible : statut 500"),
        # Les deux autres causes (revue PR S4, m6), avec le texte témoin dans le corps reçu
        (lambda request: httpx2.Response(200, text=f"pas du JSON {SENTINELLE}"), "backend indisponible : réponse non JSON"),
        (
            lambda request: httpx2.Response(200, json={"status": "degraded", "detail": SENTINELLE}),
            "backend indisponible : réponse inattendue",
        ),
    ],
    ids=["exception_reseau", "statut_http", "reponse_non_json", "reponse_inattendue"],
)
def test_indisponibilite_journalisee_sans_corps(client, backend_simule, caplog, fabrique, attendu):
    # Given une indisponibilité du backend
    backend_simule.repondre(fabrique)
    # When on demande la page d'accueil
    with caplog.at_level(logging.WARNING, logger="gearshare.frontend.api"):
        client.get("/")
    # Then la cause est journalisée côté serveur (T8), sans le corps ni le message reçus
    messages = [r.getMessage() for r in caplog.records if r.name == "gearshare.frontend.api"]
    assert messages == [attendu]
    assert all(r.levelno == logging.WARNING for r in caplog.records if r.name == "gearshare.frontend.api")
    assert SENTINELLE not in caplog.text
