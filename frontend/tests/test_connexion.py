"""Page de connexion (FEATURE-001, étape 5 ; AC-11 confirmation, AC-12 ; plan T8, T9, T11, T12)."""

import pytest
from aides_formulaires import JETON, jeton_csrf, repondre, set_cookies
from fastapi.testclient import TestClient

from app.main import app

EMAIL = "a@exemple.org"
MOT_DE_PASSE = "Mot-de-passe-temoin-42"
CONFIRMATION = "Compte créé. Vous pouvez vous connecter."


def _soumettre(client, csrf, **options):
    return client.post(
        "/connexion", data={"csrf": csrf, "email": EMAIL, "mot_de_passe": MOT_DE_PASSE}, follow_redirects=False, **options
    )


def test_page_connexion_contient_un_jeton_csrf(client, backend_simule):
    page = client.get("/connexion")
    assert page.status_code == 200
    assert '<form method="post" action="/connexion">' in page.text
    assert jeton_csrf(client, "/connexion") == client.cookies["gearshare_csrf"]
    assert backend_simule.requetes == []


@pytest.mark.parametrize(
    ("requete", "affiche"),
    [("?inscrit=1", True), ("", False), ("?inscrit=0", False), ("?inscrit=<b>x</b>", False), ("?inscrit=1&inscrit=2", False)],
    ids=["inscrit_1", "sans_parametre", "autre_valeur", "valeur_html", "parametre_repete"],
)
def test_page_connexion_affiche_la_confirmation(client, requete, affiche):
    # Given / When la page de connexion, après une inscription ou non
    page = client.get("/connexion" + requete)
    # Then message fixe seulement si inscrit vaut exactement 1 (paramètre répété : FastAPI retient la
    # dernière valeur, donc pas de message) ; aucune valeur reçue n'est réaffichée (T11)
    assert page.status_code == 200
    assert (CONFIRMATION in page.text) is affiche
    assert "<b>x</b>" not in page.text and "&lt;b&gt;" not in page.text


def test_connexion_reussie_pose_le_cookie_et_redirige(client, backend_simule):
    # Given la page de connexion affichée, et l'API qui accepte les identifiants
    ancien_csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(200, {"access_token": JETON, "token_type": "bearer"}))

    # When l'étudiant soumet le formulaire
    reponse = _soumettre(client, ancien_csrf)

    # Then 303 vers /profil ; cookie de session = le jeton, HttpOnly, SameSite=Lax, Path=/, sans durée
    assert reponse.status_code == 303
    assert reponse.headers["location"] == "/profil"
    [session] = set_cookies(reponse, "gearshare_session")
    attributs = [a.strip().lower() for a in session.split(";")]
    assert attributs[0] == f"gearshare_session={JETON}"
    assert "httponly" in attributs and "samesite=lax" in attributs and "path=/" in attributs
    assert not any(a.startswith(("max-age", "expires")) for a in attributs)
    # And le jeton anti-CSRF est renouvelé (I7) : l'ancien ne vaut plus pour ce navigateur
    [csrf] = set_cookies(reponse, "gearshare_csrf")
    assert csrf.split(";")[0] != f"gearshare_csrf={ancien_csrf}"
    # And une seule requête à l'API : POST /auth/login
    assert [(r.method, r.url.path) for r in backend_simule.requetes] == [("POST", "/auth/login")]


def test_connexion_securisee_pose_un_cookie_secure(backend_simule, monkeypatch):
    # Given COOKIE_SECURE=true et un navigateur en HTTPS (un client en http ne renverrait pas
    # le cookie anti-CSRF Secure, et la connexion serait refusée en 403)
    monkeypatch.setenv("COOKIE_SECURE", "true")
    with TestClient(app, base_url="https://testserver") as client:
        csrf = jeton_csrf(client, "/connexion")
        backend_simule.repondre(repondre(200, {"access_token": JETON, "token_type": "bearer"}))
        # When la connexion réussit
        reponse = _soumettre(client, csrf)
    # Then les cookies de session et anti-CSRF portent Secure
    assert reponse.status_code == 303
    for nom in ("gearshare_session", "gearshare_csrf"):
        [ligne] = set_cookies(reponse, nom)
        assert "secure" in [a.strip().lower() for a in ligne.split(";")], nom


def test_connexion_refusee_reaffiche_avec_400(client, backend_simule):
    # Given l'API qui refuse les identifiants (401)
    csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(401, {"detail": "Adresse e-mail ou mot de passe incorrect"}))
    # When l'étudiant soumet le formulaire
    page = _soumettre(client, csrf)
    # Then 400 (pas 401 : il exigerait WWW-Authenticate), message unique d'AC-5, e-mail conservé,
    # mot de passe absent, aucun cookie de session
    assert page.status_code == 400
    assert "Adresse e-mail ou mot de passe incorrect." in page.text
    assert f'value="{EMAIL}"' in page.text
    assert MOT_DE_PASSE not in page.text
    assert set_cookies(page, "gearshare_session") == []


def test_connexion_invalide_reaffiche_avec_422(client, backend_simule):
    csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(422))
    page = _soumettre(client, csrf)
    assert page.status_code == 422
    assert "Données invalides : vérifiez les champs du formulaire." in page.text
    assert MOT_DE_PASSE not in page.text
    assert set_cookies(page, "gearshare_session") == []


def test_connexion_erreur_interne_de_l_api(client, backend_simule, caplog):
    # Given une API qui répond 500 (haché illisible, AC-6)
    csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(500, {"detail": "Erreur interne"}))
    # When l'étudiant soumet le formulaire
    page = _soumettre(client, csrf)
    # Then 502, page générique, aucun cookie posé ; ni mot de passe ni e-mail dans la page ou le journal
    assert page.status_code == 502
    assert "Une erreur est survenue" in page.text
    assert page.headers.get_list("set-cookie") == []
    for texte in (page.text, caplog.text):
        assert MOT_DE_PASSE not in texte and EMAIL not in texte


def test_page_ne_contient_jamais_le_jeton(client, backend_simule, caplog):
    # Given une connexion réussie
    csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(200, {"access_token": JETON, "token_type": "bearer"}))
    reponse = _soumettre(client, csrf)
    # Then le jeton n'est ni dans le corps, ni dans l'URL de redirection, ni dans les journaux ;
    # seulement dans le cookie de session
    assert JETON not in reponse.text
    assert JETON not in reponse.headers["location"]
    assert JETON not in caplog.text
    # And les pages suivantes ne le contiennent pas non plus
    for chemin in ("/connexion", "/inscription"):
        assert JETON not in client.get(chemin).text
