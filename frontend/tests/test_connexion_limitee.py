"""Connexion bloquée par l'API (SEC-002 ; AC-12, AC-13). Le frontend ne compte aucun essai : il traduit
le 429 de l'API en message fixe (ADR-001, aucune règle métier côté frontend)."""

from aides_formulaires import jeton_csrf, repondre

from app.api_client import Refus, se_connecter

BLOQUE = "Trop de tentatives de connexion. Patientez 15 minutes avant de réessayer."


def test_page_429_sans_session_et_adresse_conservee(client, backend_simule):
    # Given l'API qui répond 429 à la connexion
    csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(429, {"detail": "Trop de tentatives de connexion : réessayez plus tard"}))
    # When l'étudiant soumet le formulaire
    reponse = client.post("/connexion", data={"csrf": csrf, "email": "a@exemple.org", "mot_de_passe": "Secret-42-xx"},
                          follow_redirects=False)
    # Then page 429 avec le message fixe, adresse conservée, mot de passe jamais réaffiché, aucun cookie de session (AC-12)
    assert reponse.status_code == 429
    assert BLOQUE in reponse.text and "a@exemple.org" in reponse.text
    assert "Secret-42-xx" not in reponse.text
    assert "gearshare_session" not in reponse.headers.get("set-cookie", "")


def test_client_api_traduit_le_429(backend_simule):
    # Given un 429 de l'API, Then se_connecter renvoie le refus prévu, jamais une erreur 502 (AC-13)
    import httpx2

    backend_simule.repondre(repondre(429, {"detail": "x"}))
    from app.api_client import construire_client
    from app.config import get_settings

    with construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as api:
        assert se_connecter(api, "a@exemple.org", "Secret-42-xx") is Refus.CONNEXION_BLOQUEE
