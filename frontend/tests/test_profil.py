"""Page de profil protégée (FEATURE-001, étape 6 ; AC-13, AC-16 ; plan T8, T12).

La validité de la session est décidée par l'API (GET /users/me) : le frontend ne décode pas le jeton.
"""

import re

import httpx2
import pytest
from aides_formulaires import CHAMP_CSRF, JETON, repondre, set_cookies

PROFIL = {"id": 7, "email": "a@exemple.org", "has_avatar": False}


def _avec_session(client, jeton=JETON):
    client.cookies.set("gearshare_session", jeton)


def test_profil_sans_cookie_redirige_vers_la_connexion(client, backend_simule):
    # Given un navigateur sans cookie de session
    # When il demande la page de profil
    reponse = client.get("/profil", follow_redirects=False)
    # Then 303 vers la connexion, sans appel à l'API ni cookie supprimé (il n'y en a pas)
    assert reponse.status_code == 303
    assert reponse.headers["location"] == "/connexion"
    assert backend_simule.requetes == []
    assert set_cookies(reponse, "gearshare_session") == []


@pytest.mark.parametrize(
    ("jeton", "appel_api"),
    [(JETON, True), ("pas un jeton", False)],
    ids=["refuse_par_l_api", "cookie_mal_forme"],
)
def test_profil_jeton_refuse_efface_le_cookie_et_redirige(client, backend_simule, jeton, appel_api):
    # Given un cookie de session que l'API refuse (401 : expiré, altéré, compte supprimé), ou qui n'a
    # pas la forme d'un jeton (jamais envoyé à l'API)
    _avec_session(client, jeton)
    backend_simule.repondre(repondre(401, {"detail": "Authentification requise"}))
    # When la page de profil est demandée
    reponse = client.get("/profil", follow_redirects=False)
    # Then 303 vers la connexion et le cookie est supprimé : même nom, Path=/, expiration immédiate
    assert reponse.status_code == 303
    assert reponse.headers["location"] == "/connexion"
    [efface] = set_cookies(reponse, "gearshare_session")
    attributs = [a.strip().lower() for a in efface.split(";")]
    assert attributs[0] in ("gearshare_session=", 'gearshare_session=""')
    assert "max-age=0" in attributs and "path=/" in attributs and "httponly" in attributs
    assert (len(backend_simule.requetes) == 1) is appel_api


def test_profil_affiche_l_email(client, backend_simule):
    # Given un navigateur avec un cookie de session que l'API accepte
    _avec_session(client)
    backend_simule.repondre(repondre(200, PROFIL))

    # When il demande la page de profil
    page = client.get("/profil")

    # Then 200, GET /users/me avec Authorization: Bearer <cookie>, l'identifiant et l'e-mail
    assert page.status_code == 200
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path) == ("GET", "/users/me")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert "a@exemple.org" in page.text
    assert re.search(r"Identifiant\s*:?\s*</dt>\s*<dd>7</dd>", page.text)
    # And un formulaire POST de déconnexion avec le jeton anti-CSRF du navigateur
    assert '<form method="post" action="/deconnexion">' in page.text
    assert CHAMP_CSRF.search(page.text).group(1) == client.cookies["gearshare_csrf"]
    # And ni le jeton d'accès dans la page, ni mise en cache (données personnelles, bouton Précédent)
    assert JETON not in page.text
    assert page.headers["cache-control"] == "no-store"


def test_profil_n_affiche_que_l_identifiant_et_l_email(client, backend_simule):
    # Given une API qui renverrait un champ en trop (contrat élargi ou erreur)
    _avec_session(client)
    backend_simule.repondre(repondre(200, {**PROFIL, "password_hash": "$argon2id$secret-temoin"}))
    # When / Then seuls l'identifiant et l'e-mail sont affichés
    page = client.get("/profil")
    assert page.status_code == 200
    assert "argon2" not in page.text and "secret-temoin" not in page.text


@pytest.mark.parametrize(
    "panne",
    [repondre(503), lambda requete: (_ for _ in ()).throw(httpx2.ConnectError("refus"))],
    ids=["api_503", "reseau"],
)
def test_profil_backend_indisponible_renvoie_503(client, backend_simule, panne):
    # Given une session et une API indisponible (AC-16)
    _avec_session(client)
    backend_simule.repondre(panne)
    # When / Then page 503 de S4 ; le cookie de session est CONSERVÉ (la session n'est pas en cause)
    reponse = client.get("/profil", follow_redirects=False)
    assert reponse.status_code == 503
    assert set_cookies(reponse, "gearshare_session") == []


def test_profil_reponse_inattendue_renvoie_502(client, backend_simule):
    _avec_session(client)
    backend_simule.repondre(repondre(500))
    reponse = client.get("/profil", follow_redirects=False)
    assert reponse.status_code == 502
    assert set_cookies(reponse, "gearshare_session") == []
