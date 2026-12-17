"""Cookie de session et jeton anti-CSRF (FEATURE-001, étape 4 ; plan T8, T9 ; fiche, règles communes).

Cours, séance 5, §6.6, p. 11 : le cookie porte le jeton ; ses attributs comptent ; le CSRF est un
risque quand le navigateur joint le cookie à une requête venue d'un autre site.
"""

import pytest
from starlette.requests import Request
from starlette.responses import Response

from app import session
from app.config import get_settings


@pytest.fixture(autouse=True)
def cache_vide():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _requete(cookies: dict[str, str] | None = None) -> Request:
    entetes = []
    if cookies:
        valeur = "; ".join(f"{nom}={val}" for nom, val in cookies.items())
        entetes.append((b"cookie", valeur.encode()))
    return Request({"type": "http", "method": "GET", "path": "/", "headers": entetes})


def _set_cookie(reponse: Response, nom: str) -> tuple[str, set[str], dict[str, str]]:
    """Valeur, attributs sans valeur (HttpOnly, Secure) et attributs avec valeur, en minuscules."""
    lignes = [l for l in reponse.headers.getlist("set-cookie") if l.startswith(f"{nom}=")]
    assert len(lignes) == 1, lignes
    morceaux = [m.strip() for m in lignes[0].split(";")]
    valeur = morceaux[0].split("=", 1)[1].strip('"')
    drapeaux = {m.lower() for m in morceaux[1:] if "=" not in m}
    attributs = {m.split("=", 1)[0].lower(): m.split("=", 1)[1] for m in morceaux[1:] if "=" in m}
    return valeur, drapeaux, attributs


# --- Cookie de session (le jeton d'accès) ---


@pytest.mark.parametrize("secure", [True, False], ids=["secure_vrai", "secure_faux"])
def test_cookie_de_session_attributs(monkeypatch, secure):
    # Given COOKIE_SECURE vraie (production) ou fausse (poste en HTTP)
    monkeypatch.setenv("COOKIE_SECURE", str(secure).lower())
    reponse = Response()

    # When le frontend pose le cookie de session
    session.poser_session(reponse, "jeton-temoin")

    # Then HttpOnly, SameSite=Lax, Path=/, Secure selon la configuration, et AUCUNE durée :
    # cookie de session du navigateur, l'expiration réelle est celle du jeton (T8)
    valeur, drapeaux, attributs = _set_cookie(reponse, session.COOKIE_SESSION)
    assert valeur == "jeton-temoin"
    assert "httponly" in drapeaux
    assert attributs["samesite"].lower() == "lax"
    assert attributs["path"] == "/"
    assert ("secure" in drapeaux) is secure
    assert "max-age" not in attributs and "expires" not in attributs


@pytest.mark.parametrize("secure", [True, False], ids=["secure_vrai", "secure_faux"])
def test_effacer_le_cookie_de_session(monkeypatch, secure):
    # Given COOKIE_SECURE vraie (production) ou fausse (poste en HTTP)
    monkeypatch.setenv("COOKIE_SECURE", str(secure).lower())
    reponse = Response()

    # When le frontend efface la session (déconnexion, jeton refusé)
    session.effacer_session(reponse)

    # Then même nom et même Path, expiration immédiate, et les mêmes attributs de sécurité que
    # lors de la pose, Secure compris (AC-14 ; revue de la PR, I1)
    valeur, drapeaux, attributs = _set_cookie(reponse, session.COOKIE_SESSION)
    assert valeur == ""
    assert attributs["max-age"] == "0"
    assert attributs["path"] == "/"
    assert "httponly" in drapeaux and attributs["samesite"].lower() == "lax"
    assert ("secure" in drapeaux) is secure


@pytest.mark.parametrize(
    ("cookies", "attendu"),
    [({"gearshare_session": "abc"}, "abc"), ({}, None), ({"gearshare_session": ""}, None)],
    ids=["present", "absent", "vide"],
)
def test_lire_session(cookies, attendu):
    # Given / When / Then le jeton est lu dans le cookie ; absent ou vide → None
    assert session.lire_session(_requete(cookies)) == attendu


# --- Jeton anti-CSRF par double soumission (T9) ---


def test_assurer_csrf_cree_un_jeton_si_absent():
    # Given un navigateur sans cookie anti-CSRF
    reponse = Response()
    # When une page de formulaire est préparée
    jeton = session.assurer_csrf(_requete(), reponse)
    # Then un jeton aléatoire long, posé dans un cookie HttpOnly, SameSite=Lax, Path=/
    assert len(jeton) >= 43
    valeur, drapeaux, attributs = _set_cookie(reponse, session.COOKIE_CSRF)
    assert valeur == jeton
    assert "httponly" in drapeaux and attributs["samesite"].lower() == "lax" and attributs["path"] == "/"


def test_assurer_csrf_reutilise_le_jeton_existant():
    # Given un navigateur qui a déjà un jeton anti-CSRF
    reponse = Response()
    # When une autre page de formulaire est préparée
    jeton = session.assurer_csrf(_requete({"gearshare_csrf": "jeton-existant-" + "x" * 30}), reponse)
    # Then le même jeton est réutilisé, sans nouveau cookie (plusieurs onglets restent valides)
    assert jeton == "jeton-existant-" + "x" * 30
    assert reponse.headers.getlist("set-cookie") == []


def test_renouveler_csrf_change_le_jeton():
    # Given un jeton anti-CSRF connu (avant connexion ou déconnexion)
    ancien = "ancien-jeton-" + "x" * 40
    reponse = Response()
    # When il est renouvelé (I7, décision de l'équipe : à la connexion et à la déconnexion)
    nouveau = session.renouveler_csrf(reponse)
    # Then un autre jeton, posé dans le cookie : l'ancien ne vaut plus pour ce navigateur
    assert nouveau != ancien
    assert _set_cookie(reponse, session.COOKIE_CSRF)[0] == nouveau
    assert session.renouveler_csrf(Response()) != nouveau  # aléatoire à chaque appel


def test_csrf_valide_accepte():
    # Given un cookie et un champ de formulaire identiques
    jeton = "jeton-" + "a" * 40
    # When / Then accepté
    assert session.csrf_valide(_requete({"gearshare_csrf": jeton}), jeton) is True


@pytest.mark.parametrize(
    ("cookies", "champ"),
    [
        ({"gearshare_csrf": "jeton-" + "a" * 40}, ""),
        ({"gearshare_csrf": "jeton-" + "a" * 40}, None),
        ({}, "jeton-" + "a" * 40),
        ({"gearshare_csrf": "jeton-" + "a" * 40}, "jeton-" + "b" * 40),
        ({"gearshare_csrf": ""}, ""),
        ({}, None),
        ({"gearshare_csrf": "jeton-" + "a" * 40}, "jeton-" + "é" * 40),
    ],
    ids=["champ_vide", "champ_absent", "cookie_absent", "valeurs_differentes", "deux_vides", "rien", "champ_non_ascii"],
)
def test_csrf_refuse(cookies, champ):
    # Given un formulaire sans jeton, sans cookie, ou avec deux valeurs différentes (AC-10)
    # When / Then refusé ; deux valeurs vides ne sont jamais « égales » au sens de la protection ;
    # un champ non ASCII est refusé sans lever d'exception (compare_digest refuse les str non ASCII)
    assert session.csrf_valide(_requete(cookies), champ) is False
