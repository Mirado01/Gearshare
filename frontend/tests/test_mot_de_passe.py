"""Changer son mot de passe (EVOL-006 ; AC-10 à AC-14). Le frontend ne vérifie aucune règle : il relaie l'API."""

import httpx2
import pytest
from aides_formulaires import JETON, jeton_csrf, repondre, set_cookies

NOUVEAU_JETON = "nouveau.jeton.signe"
ACTUEL, NOUVEAU = "Actuel-secret-4242", "Nouveau-secret-7777"


def _avec_session(client):
    client.cookies.set("gearshare_session", JETON)


def _soumettre(client, csrf):
    return client.post("/profil/mot-de-passe", follow_redirects=False,
                       data={"csrf": csrf, "mot_de_passe_actuel": ACTUEL, "nouveau_mot_de_passe": NOUVEAU})


def test_page_sans_session_redirige_vers_la_connexion(client, backend_simule):
    # Given aucun cookie de session (AC-10)
    reponse = client.get("/profil/mot-de-passe", follow_redirects=False)
    assert reponse.status_code == 303 and reponse.headers["location"] == "/connexion"
    assert backend_simule.requetes == []


def test_page_formulaire_avec_csrf_et_sans_cache(client, backend_simule):
    # Given une session, When la page est demandée, Then formulaire POST avec jeton CSRF, no-store (AC-10)
    _avec_session(client)
    page = client.get("/profil/mot-de-passe")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    assert 'action="/profil/mot-de-passe"' in page.text and 'autocomplete="new-password"' in page.text
    assert jeton_csrf(client, "/profil/mot-de-passe") == client.cookies["gearshare_csrf"]
    assert backend_simule.requetes == []


def test_succes_remplace_le_cookie_et_redirige(client, backend_simule):
    # Given l'API qui accepte et renvoie un nouveau jeton
    _avec_session(client)
    csrf = jeton_csrf(client, "/profil/mot-de-passe")
    backend_simule.repondre(repondre(200, {"access_token": NOUVEAU_JETON, "token_type": "bearer"}))
    # When le formulaire est soumis
    reponse = _soumettre(client, csrf)
    # Then PRG 303 vers le profil, cookie de session = NOUVEAU jeton, CSRF renouvelé (AC-11)
    assert reponse.status_code == 303 and reponse.headers["location"] == "/profil?mdp=change"
    assert NOUVEAU_JETON in set_cookies(reponse, "gearshare_session")[0] and "HttpOnly" in set_cookies(reponse, "gearshare_session")[0]
    assert set_cookies(reponse, "gearshare_csrf")
    # And l'API a reçu l'ancien jeton en en-tête et les deux mots de passe en JSON, rien dans l'URL
    requete = backend_simule.requetes[0]
    assert (requete.method, requete.url.path, requete.url.query) == ("PUT", "/users/me/password", b"")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert ACTUEL.encode() in requete.content and NOUVEAU.encode() in requete.content


@pytest.mark.parametrize(
    ("statut", "corps", "attendu_statut", "texte"),
    [
        (403, {"detail": "Mot de passe actuel incorrect"}, 400, "Le mot de passe actuel est incorrect."),
        (429, {"detail": "x"}, 429, "Patientez 15 minutes"),
        (422, {"detail": [{"loc": ["body", "new_password"], "type": "string_too_short", "msg": "x", "ctx": {"min_length": 8}}]},
         422, "Le nouveau mot de passe doit contenir au moins 8 caractères."),
        (422, {"detail": [{"loc": ["body", "new_password"], "type": "value_error", "msg": "x"}]},
         422, "Le nouveau mot de passe doit être différent de l&#39;actuel."),  # apostrophe échappée par Jinja2
        (422, {"detail": "illisible"}, 422, "Données invalides"),
    ],
    ids=["actuel_incorrect", "verrou", "trop_court", "identique", "422_sans_detail"],
)
def test_refus_de_l_api_messages_fixes_sans_mot_de_passe(client, backend_simule, statut, corps, attendu_statut, texte):
    # Given un refus de l'API, When le formulaire est soumis
    _avec_session(client)
    csrf = jeton_csrf(client, "/profil/mot-de-passe")
    backend_simule.repondre(repondre(statut, corps))
    reponse = _soumettre(client, csrf)
    # Then la page est rendue avec le message fixe et le bon statut ; aucun mot de passe réaffiché ;
    # le cookie de session n'est ni remplacé ni effacé (AC-12)
    assert reponse.status_code == attendu_statut and texte in reponse.text
    assert ACTUEL not in reponse.text and NOUVEAU not in reponse.text
    assert set_cookies(reponse, "gearshare_session") == []


def test_session_refusee_efface_le_cookie(client, backend_simule):
    # Given une API qui refuse le jeton (401 : expiré ou déjà révoqué), Then retour à la connexion, cookie effacé (AC-13)
    _avec_session(client)
    csrf = jeton_csrf(client, "/profil/mot-de-passe")
    backend_simule.repondre(repondre(401, {"detail": "Authentification requise"}))
    reponse = _soumettre(client, csrf)
    assert reponse.status_code == 303 and reponse.headers["location"] == "/connexion"
    assert 'gearshare_session=""' in set_cookies(reponse, "gearshare_session")[0] or "Max-Age=0" in set_cookies(reponse, "gearshare_session")[0]


def test_csrf_invalide_403_sans_appel_a_l_api(client, backend_simule):
    # Given un jeton anti-CSRF faux, Then 403, l'API n'est pas appelée, la session est conservée (AC-14)
    _avec_session(client)
    jeton_csrf(client, "/profil/mot-de-passe")
    reponse = _soumettre(client, "faux")
    assert reponse.status_code == 403 and backend_simule.requetes == []
    assert set_cookies(reponse, "gearshare_session") == []


def test_api_indisponible_503(client, backend_simule):
    _avec_session(client)
    csrf = jeton_csrf(client, "/profil/mot-de-passe")
    backend_simule.repondre(lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x")))
    assert _soumettre(client, csrf).status_code == 503


@pytest.mark.parametrize("valeur", ["change", "autre", "<b>x</b>"], ids=["change", "autre", "html"])
def test_profil_confirmation_seulement_pour_la_valeur_exacte(client, backend_simule, valeur):
    # Given le profil, When ?mdp=<valeur>, Then la confirmation fixe n'apparaît que pour « change » (AC-11)
    _avec_session(client)
    backend_simule.repondre(repondre(200, {"id": 7, "email": "a@exemple.org", "has_avatar": False}))
    page = client.get("/profil", params={"mdp": valeur})
    assert ("Votre mot de passe a été changé" in page.text) is (valeur == "change")
    assert "<b>x</b>" not in page.text and 'href="/profil/mot-de-passe"' in page.text
