"""Erreurs transverses de l'API (FEATURE-001, étape 3a) : 422 sans la saisie, 503 base injoignable,
erreurs de programmation jamais déguisées en erreurs métier.
"""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker

from app.db import get_db, session_scope
from app.main import app
from app.services import accounts

SECRET = "Secret-tres-long-42"
# 129 caractères : refusé par les deux routes (8-128 à l'inscription, 1-128 à la connexion ; Q4).
TROP_LONG = "Mot-de-passe-trop-long-" + "z" * 106


@pytest.mark.parametrize("route", ["/users", "/auth/login"])
@pytest.mark.parametrize(
    "contenu",
    [
        {"json": {"email": "a@exemple.org", "password": TROP_LONG}},
        {"json": {"password": SECRET}},
        {"content": '{"email": "a@exemple.org", "password": "' + SECRET, "headers": {"content-type": "application/json"}},
    ],
    ids=["mot_de_passe_trop_long", "email_absent", "json_tronque"],
)
def test_422_ne_renvoie_jamais_la_saisie(client, route, contenu):
    # Given une requête refusée par la validation, qui contient un mot de passe (revue du plan, I1)
    # When elle est envoyée
    reponse = client.post(route, **contenu)

    # Then 422 ; chaque erreur ne porte que loc, type et msg ; ni la saisie, ni le mot de passe (AC-3, AC-5)
    assert reponse.status_code == 422
    for erreur in reponse.json()["detail"]:
        assert set(erreur) == {"loc", "type", "msg"}
    assert TROP_LONG not in reponse.text
    assert SECRET not in reponse.text


@pytest.fixture
def base_injoignable(engine_injoignable):
    """Remplace get_db par une session sur une base qui refuse la connexion (AC-16)."""

    def get_db_injoignable():
        yield from session_scope(sessionmaker(bind=engine_injoignable))

    app.dependency_overrides[get_db] = get_db_injoignable
    yield
    app.dependency_overrides.pop(get_db, None)


@pytest.mark.parametrize(
    ("route", "corps"),
    [
        ("/users", {"email": "a@exemple.org", "password": SECRET}),
        ("/auth/login", {"email": "a@exemple.org", "password": SECRET}),
    ],
    ids=["inscription", "connexion"],
)
def test_base_injoignable_renvoie_503(base_injoignable, route, corps, caplog):
    # Given une base injoignable
    # When on s'inscrit ou on se connecte
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.post(route, json=corps)

    # Then 503 avec un corps fixe, sans URL ni mot de passe de la base dans la réponse ou nos journaux (AC-16)
    assert reponse.status_code == 503
    assert reponse.json() == {"detail": "Service indisponible"}
    for texte in (reponse.text, caplog.text):
        assert "sonde" not in texte and "127.0.0.1" not in texte and SECRET not in texte
    assert "base_indisponible" in caplog.text


@pytest.mark.parametrize(
    "erreur",
    [RuntimeError("bogue"), ProgrammingError("SELECT", {}, Exception("bogue SQL"))],
    ids=["erreur_python", "erreur_sql_non_operationnelle"],
)
def test_erreur_de_programmation_reste_une_500(monkeypatch, engine, base_vide, erreur):
    # Given le service d'inscription qui échoue sur une erreur de programmation (pas une règle métier)
    def inscrire_en_echec(*args, **kwargs):
        raise erreur

    monkeypatch.setattr(accounts, "inscrire", inscrire_en_echec)

    # When on s'inscrit
    with TestClient(app, raise_server_exceptions=False) as client:
        reponse = client.post("/users", json={"email": "a@exemple.org", "password": SECRET})

    # Then 500 : ni 409 (doublon), ni 422, ni 503 (seule OperationalError signifie « base indisponible »)
    assert reponse.status_code == 500
