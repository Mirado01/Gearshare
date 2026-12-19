"""Client des comptes vers l'API (FEATURE-001, étape 4 ; plan T12 ; ADR-006).

Seul le transport est simulé (BackendSimule, S4 T1) : le client réel est construit par le code de
production. Le frontend relaie les réponses de l'API, il ne vérifie aucune règle métier.
"""

import json
import logging

import httpx2
import pytest

from app import api_client
from app.api_client import BackendIndisponible, DonneesInvalides, Profil, Refus, ReponseInattendue
from app.config import get_settings

EMAIL = "a@exemple.org"
MOT_DE_PASSE = "Mot-de-passe-temoin-42"
JETON = "jeton.temoin.signe"


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


def test_client_envoie_du_json(api, backend_simule):
    # Given l'API qui accepte l'inscription
    backend_simule.repondre(_reponse(201, {"id": 1, "email": EMAIL}))
    # When le frontend inscrit un visiteur
    api_client.inscrire(api, EMAIL, MOT_DE_PASSE)
    # Then un POST JSON vers /users, avec les seuls champs attendus (HTTP/JSON, cahier des charges § 3)
    requete = backend_simule.requetes[-1]
    assert (requete.method, requete.url.path) == ("POST", "/users")
    assert requete.headers["content-type"] == "application/json"
    assert json.loads(requete.content) == {"email": EMAIL, "password": MOT_DE_PASSE}


def test_connexion_envoie_du_json(api, backend_simule):
    backend_simule.repondre(_reponse(200, {"access_token": JETON, "token_type": "bearer"}))
    assert api_client.se_connecter(api, EMAIL, MOT_DE_PASSE) == JETON
    requete = backend_simule.requetes[-1]
    assert (requete.method, requete.url.path) == ("POST", "/auth/login")
    assert json.loads(requete.content) == {"email": EMAIL, "password": MOT_DE_PASSE}


def test_client_envoie_le_jeton_en_bearer(api, backend_simule):
    # Given l'API qui renvoie le profil
    backend_simule.repondre(_reponse(200, {"id": 7, "email": EMAIL, "has_avatar": False}))
    # When le frontend lit le profil avec le jeton de la session
    profil = api_client.lire_profil(api, JETON)
    # Then GET /users/me avec Authorization: Bearer <jeton>, et le profil relayé
    requete = backend_simule.requetes[-1]
    assert (requete.method, requete.url.path) == ("GET", "/users/me")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert profil == Profil(id=7, email=EMAIL, a_une_photo=False)


@pytest.mark.parametrize(
    ("appel", "statut", "corps", "attendu"),
    [
        ("inscrire", 201, {"id": 1, "email": EMAIL}, None),
        ("inscrire", 409, None, Refus.EMAIL_DEJA_UTILISE),
        ("inscrire", 422, None, DonneesInvalides(())),  # corps sans liste d'erreurs : aucun détail
        ("se_connecter", 401, None, Refus.IDENTIFIANTS_REFUSES),
        ("se_connecter", 422, None, Refus.DONNEES_INVALIDES),
        ("lire_profil", 401, None, None),
    ],
    ids=["inscrit", "doublon", "inscription_invalide", "identifiants_refuses", "connexion_invalide", "jeton_refuse"],
)
def test_client_traduit_les_statuts(api, backend_simule, appel, statut, corps, attendu):
    # Given une réponse de l'API
    backend_simule.repondre(_reponse(statut, corps))
    # When / Then le résultat relayé au frontend
    arguments = (JETON,) if appel == "lire_profil" else (EMAIL, MOT_DE_PASSE)
    assert getattr(api_client, appel)(api, *arguments) == attendu


@pytest.mark.parametrize("appel", ["inscrire", "se_connecter", "lire_profil"])
@pytest.mark.parametrize(
    ("fabrique", "exception"),
    [
        (_reponse(503), BackendIndisponible),
        (lambda r: (_ for _ in ()).throw(httpx2.ConnectError("refus")), BackendIndisponible),
        (_reponse(500), ReponseInattendue),
        (_reponse(418), ReponseInattendue),
        (lambda r: httpx2.Response(200, content=b"pas du json"), ReponseInattendue),
        (_reponse(200, {"inattendu": True}), ReponseInattendue),
        (_reponse(200, [1, 2]), ReponseInattendue),
    ],
    ids=["api_503", "reseau", "api_500", "statut_inconnu", "corps_non_json", "corps_inattendu", "corps_liste"],
)
def test_client_erreurs_de_l_api(api, backend_simule, appel, fabrique, exception):
    # Given une API indisponible (503, réseau) ou une réponse que le contrat ne prévoit pas
    backend_simule.repondre(fabrique)
    arguments = (JETON,) if appel == "lire_profil" else (EMAIL, MOT_DE_PASSE)
    # When / Then BackendIndisponible (page 503 de S4, AC-16) ou ReponseInattendue (502, T12)
    with pytest.raises(exception):
        getattr(api_client, appel)(api, *arguments)


def test_client_ne_journalise_ni_mot_de_passe_ni_jeton(api, backend_simule, caplog):
    # Given une API qui répond de façon inattendue, en renvoyant le jeton dans son corps
    backend_simule.repondre(_reponse(500, {"detail": JETON}))
    # When la connexion échoue
    with caplog.at_level(logging.DEBUG), pytest.raises(ReponseInattendue):
        api_client.se_connecter(api, EMAIL, MOT_DE_PASSE)
    # Then une ligne de journal, sans le mot de passe, sans le jeton, sans le corps reçu
    assert "statut 500" in caplog.text
    assert MOT_DE_PASSE not in caplog.text and JETON not in caplog.text


@pytest.mark.parametrize("cookie", ["", "jeton avec espace", "jeton\u00e9", "a.b.c\r\nX-Injecte: 1"],
                         ids=["vide", "espace", "non_ascii", "retour_ligne"])
def test_lire_profil_jeton_mal_forme_sans_appel(api, backend_simule, cookie):
    # Given un cookie de session que le navigateur peut modifier, et qui n'a pas la forme d'un JWT
    # When le frontend lit le profil
    # Then session refusée (None), sans requête au backend : aucun en-tête construit avec la saisie
    assert api_client.lire_profil(api, cookie) is None
    assert backend_simule.requetes == []


@pytest.mark.parametrize(
    "jeton",
    ["pas un jeton", "", "a.b", "a.b.c\r\nX-Injecte: 1", 42],
    ids=["texte", "vide", "deux_segments", "retour_ligne", "nombre"],
)
def test_connexion_jeton_mal_forme_est_inattendu(api, backend_simule, jeton):
    # Given une API qui répond 200 avec un access_token qui n'a pas la forme d'un JWT compact
    backend_simule.repondre(_reponse(200, {"access_token": jeton, "token_type": "bearer"}))
    # When / Then réponse hors contrat → ReponseInattendue (page 502, T12) : la valeur n'est
    # jamais rendue au frontend, donc jamais posée en cookie (revue de la PR, m1)
    with pytest.raises(ReponseInattendue):
        api_client.se_connecter(api, EMAIL, MOT_DE_PASSE)
