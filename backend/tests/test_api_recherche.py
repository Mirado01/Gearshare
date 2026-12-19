"""API : recherche d'annonces, GET /items (FEATURE-003, étape 2 ; AC-1 à AC-8).

Base de test réelle. Chaque POST est une transaction distincte : created_at croît avec l'id ;
l'ordre par date contre l'ordre par id est vérifié au niveau du service (revue du plan, I1).
"""

import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import get_session_factory
from app.main import app
from app.security.tokens import create_access_token
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

CORPS_401 = {"detail": "Authentification requise"}


def _bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def _autre_compte() -> tuple[int, str]:
    session = get_session_factory()()
    try:
        autre = inscrire_verifie(session, "autre@exemple.org", "Mot-de-passe-autre-42")
        session.commit()
        return autre.id, create_access_token(str(autre.id))
    finally:
        session.close()


def _publier(client, jeton, titre, description="Sans détail."):
    reponse = client.post("/items", json={"title": titre, "description": description}, headers=_bearer(jeton))
    assert reponse.status_code == 201
    return reponse.json()


def _chercher(client, jeton, **params):
    return client.get("/items", params=params, headers=_bearer(jeton))


def _titres(reponse):
    assert reponse.status_code == 200
    return [o["title"] for o in reponse.json()]


# --- Nominal (AC-1, AC-2) ---


def test_recherche_par_mot_cle(client, compte, jeton):
    # Given des annonces de deux étudiants
    _, jeton_b = _autre_compte()
    _publier(client, jeton, "Perceuse sans fil")
    _publier(client, jeton_b, "Caisse à outils", "Contient une PERCEUSE.")
    _publier(client, jeton, "Tente", "Deux places.")
    _publier(client, jeton_b, "Vélo de ville")
    # When / Then le mot-clé est cherché dans le titre ou la description, sans casse, chez tous les étudiants
    assert _titres(_chercher(client, jeton, q="perceuse")) == ["Caisse à outils", "Perceuse sans fil"]
    # And la casse des lettres accentuées est repliée par la locale de la base (revue du plan, m4)
    assert _titres(_chercher(client, jeton, q="VÉLO")) == ["Vélo de ville"]
    # And chaque résultat a la forme d'ItemRead
    [objet] = _chercher(client, jeton, q="tente").json()
    assert set(objet) == {"id", "title", "description", "owner_id", "created_at", "has_photo"}  # EVOL-003


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "   "}], ids=["absent", "vide", "espaces"])
def test_recherche_sans_mot_cle_renvoie_tout(client, compte, jeton, params):
    # Given trois annonces
    for titre in ("A", "B", "C"):
        _publier(client, jeton, titre)
    # When / Then sans mot-clé utile, toutes, de la plus récente à la plus ancienne (AC-2, AC-3)
    assert _titres(_chercher(client, jeton, **params)) == ["C", "B", "A"]


def test_recherche_mot_cle_espaces_avant_longueur(client, compte, jeton):
    # Given un mot-clé de 100 caractères entouré d'espaces (revue du plan, m1)
    _publier(client, jeton, "t" * 100)
    # When / Then les espaces sont retirés AVANT la mesure : 200, et l'annonce est trouvée
    assert _titres(_chercher(client, jeton, q="   " + "t" * 100 + "   ")) == ["t" * 100]


# --- Ordre et pagination (AC-3, AC-4) ---


def test_recherche_triee_et_paginee(client, compte, jeton):
    # Given 21 annonces publiées dans l'ordre 1..21
    for n in range(1, 22):
        _publier(client, jeton, f"Objet {n:02d}")
    complet = [f"Objet {n:02d}" for n in range(21, 0, -1)]

    # When / Then sans paramètre : les 20 plus récentes (limit par défaut 20)
    assert _titres(_chercher(client, jeton)) == complet[:20]
    # And deux pages contiguës donnent les 4 premières du tri complet, sans recouvrement ni trou
    page1 = _titres(_chercher(client, jeton, limit=2, offset=0))
    page2 = _titres(_chercher(client, jeton, limit=2, offset=2))
    assert page1 + page2 == complet[:4]
    # And les bornes acceptées répondent 200 ; un décalage au-delà des résultats donne une liste vide
    assert len(_titres(_chercher(client, jeton, limit=1))) == 1
    assert len(_titres(_chercher(client, jeton, limit=50))) == 21
    assert _titres(_chercher(client, jeton, offset=10000)) == []


def test_recherche_sans_resultat_liste_vide(client, compte, jeton):
    # Given aucune annonce : 200 et [] (jamais 404)
    assert _titres(_chercher(client, jeton)) == []
    # Given une annonce qui ne correspond pas : 200 et []
    _publier(client, jeton, "Tente")
    assert _titres(_chercher(client, jeton, q="perceuse")) == []


def test_recherche_jokers_litteraux(client, compte, jeton):
    # Given « 50% » dans une seule annonce
    _publier(client, jeton, "Remise 50%")
    _publier(client, jeton, "Rallonge 500 W")
    # When / Then % est un caractère ordinaire (AC-5)
    assert _titres(_chercher(client, jeton, q="%")) == ["Remise 50%"]
    assert _titres(_chercher(client, jeton, q="50%")) == ["Remise 50%"]


# --- Paramètres invalides (AC-6) ---


@pytest.mark.parametrize(
    ("params", "champ"),
    [
        ({"q": "q" * 101}, "q"),
        ({"q": "Per\x00ceuse"}, "q"),
        ({"limit": 0}, "limit"),
        ({"limit": 51}, "limit"),
        ({"limit": "abc"}, "limit"),
        ({"limit": "1.5"}, "limit"),
        ({"offset": -1}, "offset"),
        ({"offset": 10001}, "offset"),
        ({"offset": "abc"}, "offset"),
    ],
    ids=["q_trop_long", "q_avec_nul", "limit_0", "limit_51", "limit_texte", "limit_decimal",
         "offset_negatif", "offset_trop_grand", "offset_texte"],
)
def test_recherche_parametres_invalides(client, compte, jeton, params, champ):
    # When / Then 422 sur ce paramètre, jamais 500, sans recopier la saisie
    reponse = _chercher(client, jeton, **params)
    assert reponse.status_code == 422
    [erreur] = reponse.json()["detail"]
    assert erreur["loc"] == ["query", champ]
    assert set(erreur) - {"ctx"} == {"loc", "type", "msg"}  # ctx : bornes de longueur seulement
    assert set(erreur.get("ctx", {})) <= {"min_length", "max_length"}
    assert "ceuse" not in reponse.text and "q" * 101 not in reponse.text


# --- Authentification (AC-7) et base indisponible (AC-8) ---


def _jeton_expire(compte):
    maintenant = datetime.now(UTC)
    charge = {"sub": str(compte[0]), "iat": maintenant - timedelta(minutes=10), "exp": maintenant - timedelta(seconds=1)}
    return jwt.encode(charge, get_settings().jwt_secret.get_secret_value(), algorithm="HS256")


@pytest.mark.parametrize(
    "entetes",
    [
        lambda compte, jeton: {},
        lambda compte, jeton: _bearer(jeton[:-2] + ("aa" if not jeton.endswith("aa") else "bb")),
        lambda compte, jeton: _bearer(_jeton_expire(compte)),
    ],
    ids=["sans_jeton", "signature_alteree", "expire"],
)
def test_recherche_sans_authentification(client, compte, jeton, entetes):
    reponse = client.get("/items", params={"q": "x"}, headers=entetes(compte, jeton))
    assert reponse.status_code == 401
    assert reponse.headers["www-authenticate"] == "Bearer"
    assert reponse.json() == CORPS_401


def test_recherche_base_injoignable_503(base_injoignable, caplog):
    jeton = create_access_token("1")
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.get("/items", headers=_bearer(jeton))
    assert reponse.status_code == 503
    assert reponse.json() == {"detail": "Service indisponible"}
