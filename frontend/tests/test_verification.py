"""Pages de la vérification d'adresse (EVOL-001, étape 7 ; AC-17 à AC-21).

Seul le transport vers l'API est simulé. Le frontend relaie : il ne juge ni le code ni l'adresse.
"""

import json

import pytest
from markupsafe import escape
from aides_formulaires import CHAMP_CSRF, jeton_csrf, repondre, set_cookies

EMAIL = "nouveau@exemple.org"
MDP = "Mot-de-passe-temoin-42"
COOKIE_ADRESSE = "gearshare_verif_email"
NON_VERIFIE = {"detail": "Adresse e-mail non vérifiée"}


def _verifier(client, csrf, email=EMAIL, code="042917"):
    return client.post("/verification", data={"csrf": csrf, "email": email, "code": code}, follow_redirects=False)


def _renvoyer(client, csrf, email=EMAIL):
    return client.post("/verification/renvoi", data={"csrf": csrf, "email": email}, follow_redirects=False)


# --- AC-17 : après l'inscription ---


def test_inscription_redirige_vers_la_verification_avec_cookie(client, backend_simule):
    csrf = jeton_csrf(client, "/inscription")
    backend_simule.repondre(repondre(201, {"id": 1, "email": EMAIL}))
    reponse = client.post("/inscription", data={"csrf": csrf, "email": EMAIL, "mot_de_passe": MDP}, follow_redirects=False)
    # Then 303 vers /verification, SANS l'adresse dans l'URL ; adresse dans un cookie HttpOnly de 30 min
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/verification")
    [cookie] = set_cookies(reponse, COOKIE_ADRESSE)
    assert "httponly" in cookie.lower() and "max-age=1800" in cookie.lower() and "samesite=lax" in cookie.lower()
    assert "gearshare_session" not in reponse.headers.get("set-cookie", "")


def test_page_verification_preremplie(client, backend_simule):
    client.cookies.set(COOKIE_ADRESSE, EMAIL)
    page = client.get("/verification")
    assert page.status_code == 200
    assert f'value="{EMAIL}"' in page.text
    assert "Saisissez le code de vérification reçu par e-mail" in page.text
    assert '<form method="post" action="/verification">' in page.text
    assert '<form method="post" action="/verification/renvoi">' in page.text
    assert backend_simule.requetes == []


# --- AC-18 : vérification ---


def test_verification_reussie_redirige_vers_la_connexion(client, backend_simule):
    client.cookies.set(COOKIE_ADRESSE, EMAIL)
    csrf = jeton_csrf(client, "/verification")
    backend_simule.repondre(lambda r: __import__("httpx2").Response(204))
    reponse = _verifier(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion?verifie=1")
    requete = backend_simule.requetes[-1]
    assert (requete.url.path, json.loads(requete.content)) == ("/email-verifications", {"email": EMAIL, "code": "042917"})
    # Le cookie de préremplissage est effacé (revue du plan, m6)
    [efface] = set_cookies(reponse, COOKIE_ADRESSE)
    assert "max-age=0" in efface.lower()
    assert "Adresse vérifiée : vous pouvez vous connecter." in client.get("/connexion?verifie=1").text


@pytest.mark.parametrize(
    ("statut", "corps", "message"),
    [(400, {"detail": "Code incorrect"}, "Code incorrect : vérifiez-le et réessayez."),
     (400, {"detail": "Trop de tentatives : demandez un nouveau code"}, "Trop de tentatives : demandez un nouveau code."),
     (400, {"detail": "Code expiré : demandez un nouveau code"}, "Ce code a expiré : demandez un nouveau code."),
     (400, {"detail": "inconnu"}, "Code refusé : vérifiez-le ou demandez un nouveau code."),
     (409, {"detail": "Adresse e-mail déjà vérifiée"}, "Cette adresse est déjà vérifiée : vous pouvez vous connecter."),
     (422, {"detail": [{"loc": ["body", "code"], "type": "string_pattern_mismatch", "msg": "x"}]}, "Le code doit contenir 6 chiffres."),
     (422, {"detail": [{"loc": ["body", "email"], "type": "value_error", "msg": "x"}]}, "L'adresse e-mail n'est pas valide.")],
    ids=["incorrect", "trop_de_tentatives", "expire", "autre_400", "deja_verifiee", "422_code", "422_adresse"],
)
def test_verification_refus_messages(client, backend_simule, statut, corps, message):
    csrf = jeton_csrf(client, "/verification")
    backend_simule.repondre(repondre(statut, corps))
    page = _verifier(client, csrf)
    assert page.status_code == statut
    assert str(escape(message)) in page.text
    assert f'value="{EMAIL}"' in page.text  # adresse conservée


def test_code_jamais_reaffiche(client, backend_simule):
    csrf = jeton_csrf(client, "/verification")
    backend_simule.repondre(repondre(400, {"detail": "Code incorrect"}))
    page = _verifier(client, csrf, code="918273")
    assert "918273" not in page.text


# --- AC-18 : renvoi ---


@pytest.mark.parametrize(
    ("statut", "corps", "attendu"),
    [(202, {"detail": "ok"}, (303, "Si un compte non vérifié correspond à cette adresse, un nouveau code a été envoyé.")),
     (429, {"detail": "Patientez avant de demander un nouveau code"}, (429, "Patientez une minute avant de demander un nouveau code.")),
     (503, {"detail": "Envoi du code impossible, réessayez plus tard"}, (503, "L'envoi du code a échoué : réessayez dans quelques instants."))],
    ids=["202", "429", "503_envoi"],
)
def test_renvoi_messages(client, backend_simule, statut, corps, attendu):
    csrf = jeton_csrf(client, "/verification")
    backend_simule.repondre(repondre(statut, corps))
    reponse = _renvoyer(client, csrf)
    assert backend_simule.requetes[-1].url.path == "/verification-codes"
    statut_attendu, message = attendu
    assert reponse.status_code == statut_attendu
    if statut_attendu == 303:
        assert reponse.headers["location"] == "/verification?renvoye=1"
        reponse = client.get("/verification?renvoye=1")
    assert str(escape(message)) in reponse.text


def test_renvoi_503_de_la_base_page_indisponible(client, backend_simule):
    csrf = jeton_csrf(client, "/verification")
    backend_simule.repondre(repondre(503, {"detail": "Service indisponible"}))
    assert _renvoyer(client, csrf).status_code == 503
    assert str(escape("L'envoi du code a échoué")) not in _renvoyer(client, csrf).text


# --- AC-19 : connexion d'un compte non vérifié ---


def test_connexion_non_verifie_redirige_sans_session(client, backend_simule):
    csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(403, NON_VERIFIE))
    reponse = client.post("/connexion", data={"csrf": csrf, "email": EMAIL, "mot_de_passe": MDP}, follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/verification?non_verifie=1")
    assert set_cookies(reponse, "gearshare_session") == []
    [cookie] = set_cookies(reponse, COOKIE_ADRESSE)
    assert "httponly" in cookie.lower()
    page = client.get("/verification?non_verifie=1")
    assert str(escape("Votre adresse n'est pas encore vérifiée.")) in page.text and f'value="{EMAIL}"' in page.text


# --- AC-21 : CSRF ---


@pytest.mark.parametrize("chemin", ["/verification", "/verification/renvoi"])
def test_csrf_verification_et_renvoi(client, backend_simule, chemin):
    reponse = client.post(chemin, data={"csrf": "faux", "email": EMAIL, "code": "123456"}, follow_redirects=False)
    assert reponse.status_code == 403
    assert backend_simule.requetes == []
