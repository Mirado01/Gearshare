"""Déconnexion (FEATURE-001, étape 6 ; AC-10, AC-14 ; plan T8, T9).

La déconnexion efface le cookie du navigateur ; elle n'appelle pas l'API. Limite connue (ADR-005) :
un jeton copié avant reste valide auprès de l'API jusqu'à son expiration.
"""

import pytest
from aides_formulaires import JETON, jeton_csrf, repondre, set_cookies

PROFIL = {"id": 7, "email": "a@exemple.org", "has_avatar": False}


def _connecte(client, backend_simule) -> str:
    """Connexion réelle par le formulaire ; renvoie le jeton anti-CSRF de la page de profil."""
    csrf = jeton_csrf(client, "/connexion")
    backend_simule.repondre(repondre(200, {"access_token": JETON, "token_type": "bearer"}))
    assert client.post(
        "/connexion", data={"csrf": csrf, "email": "a@exemple.org", "mot_de_passe": "x"}, follow_redirects=False
    ).status_code == 303
    backend_simule.repondre(repondre(200, PROFIL))
    return jeton_csrf(client, "/profil")


def test_deconnexion_efface_le_cookie_et_redirige(client, backend_simule):
    # Given un étudiant connecté, sur sa page de profil
    csrf = _connecte(client, backend_simule)
    appels_avant = len(backend_simule.requetes)

    # When il soumet le formulaire de déconnexion
    reponse = client.post("/deconnexion", data={"csrf": csrf}, follow_redirects=False)

    # Then 303 vers l'accueil ; cookie de session supprimé (même Path, attributs, expiration immédiate)
    assert reponse.status_code == 303
    assert reponse.headers["location"] == "/"
    [efface] = set_cookies(reponse, "gearshare_session")
    attributs = [a.strip().lower() for a in efface.split(";")]
    assert "max-age=0" in attributs and "path=/" in attributs
    assert "httponly" in attributs and "samesite=lax" in attributs
    # And le jeton anti-CSRF est renouvelé (I7) ; aucune requête à l'API
    [nouveau] = set_cookies(reponse, "gearshare_csrf")
    assert nouveau.split(";")[0] != f"gearshare_csrf={csrf}"
    assert len(backend_simule.requetes) == appels_avant
    assert "gearshare_session" not in client.cookies


def test_apres_deconnexion_le_profil_redirige(client, backend_simule):
    # Given un étudiant connecté puis déconnecté, dans le même navigateur (cookies conservés)
    csrf = _connecte(client, backend_simule)
    client.post("/deconnexion", data={"csrf": csrf}, follow_redirects=False)
    appels_avant = len(backend_simule.requetes)
    # When il redemande son profil
    reponse = client.get("/profil", follow_redirects=False)
    # Then 303 vers la connexion, sans appel à l'API (plus de cookie de session)
    assert reponse.status_code == 303
    assert reponse.headers["location"] == "/connexion"
    assert len(backend_simule.requetes) == appels_avant


def test_ancien_jeton_csrf_refuse_apres_deconnexion(client, backend_simule):
    # Given une déconnexion faite, et le jeton anti-CSRF connu avant elle
    csrf = _connecte(client, backend_simule)
    client.post("/deconnexion", data={"csrf": csrf}, follow_redirects=False)
    # When un formulaire est soumis avec l'ancien jeton
    # Then 403 : le renouvellement a invalidé l'ancien jeton pour ce navigateur
    reponse = client.post("/connexion", data={"csrf": csrf, "email": "a@exemple.org", "mot_de_passe": "x"})
    assert reponse.status_code == 403


def test_deconnexion_sans_session_redirige(client, backend_simule):
    # Given un navigateur sans session, avec un jeton anti-CSRF valide
    csrf = jeton_csrf(client, "/connexion")
    # When / Then 303 vers l'accueil (idempotente), cookie effacé quand même, sans appel à l'API
    reponse = client.post("/deconnexion", data={"csrf": csrf}, follow_redirects=False)
    assert reponse.status_code == 303
    assert reponse.headers["location"] == "/"
    assert len(set_cookies(reponse, "gearshare_session")) == 1
    assert backend_simule.requetes == []


@pytest.mark.parametrize("cas", ["jeton_absent", "jeton_different", "cookie_csrf_absent"])
def test_deconnexion_sans_csrf_renvoie_403(client, backend_simule, cas):
    # Given un étudiant connecté, et une déconnexion soumise sans jeton anti-CSRF valide
    # (par exemple depuis un autre site : déconnexion forcée)
    csrf = _connecte(client, backend_simule)
    donnees = {"csrf": csrf}
    if cas == "jeton_absent":
        donnees = {}
    elif cas == "jeton_different":
        donnees = {"csrf": csrf[:-1] + ("A" if csrf[-1] != "A" else "B")}
    else:
        client.cookies.delete("gearshare_csrf")
    # When le POST arrive
    reponse = client.post("/deconnexion", data=donnees, follow_redirects=False)
    # Then 403 ; le cookie de session est CONSERVÉ (ni posé ni supprimé, AC-10)
    assert reponse.status_code == 403
    assert set_cookies(reponse, "gearshare_session") == []
    assert client.cookies["gearshare_session"] == JETON


def test_deconnexion_par_get_renvoie_405(client, backend_simule):
    # Given un étudiant connecté
    _connecte(client, backend_simule)
    # When un GET vise /deconnexion (lien, image, préchargement)
    reponse = client.get("/deconnexion", follow_redirects=False)
    # Then 405, en-tête Allow: POST, et la session n'est pas touchée
    assert reponse.status_code == 405
    assert reponse.headers["allow"] == "POST"
    assert set_cookies(reponse, "gearshare_session") == []
    assert client.cookies["gearshare_session"] == JETON
