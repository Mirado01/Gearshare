"""POST /auth/login : connexion (FEATURE-001, étape 3a ; AC-4, AC-5, AC-6)."""

import logging

import jwt
import pytest
from sqlalchemy import text

from app.config import get_settings

HACHE_CORROMPU = "$argon2id$v=19$m=65536,t=3,p=4$abc$def"


def test_connexion_renvoie_un_jeton_bearer(client, compte):
    # Given un compte existant
    identifiant, email, mot_de_passe = compte

    # When il se connecte, avec une autre casse pour l'e-mail
    reponse = client.post("/auth/login", json={"email": email.upper(), "password": mot_de_passe})

    # Then 200, un jeton bearer dont le sujet est l'identifiant, et rien d'autre que sub, iat, exp (AC-4)
    assert reponse.status_code == 200
    corps = reponse.json()
    assert set(corps) == {"access_token", "token_type"}
    assert corps["token_type"] == "bearer"
    charge = jwt.decode(
        corps["access_token"], get_settings().jwt_secret.get_secret_value(), algorithms=["HS256"]
    )
    assert charge["sub"] == str(identifiant)
    assert set(charge) == {"sub", "iat", "exp"}


def test_connexion_refusee_meme_reponse(client, compte):
    # Given un compte existant
    _, email, _ = compte

    # When on se connecte avec une adresse inconnue, puis avec un mauvais mot de passe
    inconnu = client.post("/auth/login", json={"email": "inconnu@exemple.org", "password": "x" * 10})
    mauvais = client.post("/auth/login", json={"email": email, "password": "Mauvais-mot-de-passe"})

    # Then 401 dans les deux cas, avec le même corps et WWW-Authenticate (AC-5)
    for reponse in (inconnu, mauvais):
        assert reponse.status_code == 401
        assert reponse.headers["www-authenticate"] == "Bearer"
    assert inconnu.json() == mauvais.json() == {"detail": "Adresse e-mail ou mot de passe incorrect"}


@pytest.mark.parametrize(
    "corps",
    [
        {"password": "x" * 10},
        {"email": "a@exemple.org"},
        {"email": "pas-un-email", "password": "x" * 10},
        {"email": "a@exemple.org", "password": ""},
        {"email": "a@exemple.org", "password": "x" * 129},
    ],
    ids=["email_absent", "mot_de_passe_absent", "email_mal_forme", "mot_de_passe_vide", "129_caracteres"],
)
def test_connexion_invalide_renvoie_422(client, corps):
    # When / Then une demande mal formée est refusée avant toute vérification (AC-5)
    assert client.post("/auth/login", json=corps).status_code == 422


def test_connexion_hache_illisible_renvoie_500_sans_detail(client, engine, base_vide, caplog):
    # Given un compte dont le haché stocké est corrompu (écrit directement en base)
    with engine.begin() as connexion:
        connexion.execute(
            text("INSERT INTO users (email, password_hash) VALUES (:e, :h)"),
            {"e": "corrompu@exemple.org", "h": HACHE_CORROMPU},
        )

    # When on tente de se connecter
    with caplog.at_level(logging.DEBUG):
        reponse = client.post("/auth/login", json={"email": "corrompu@exemple.org", "password": "x" * 10})

    # Then 500 avec un corps fixe, distinct du 401 ; ni le haché ni l'e-mail dans la réponse ou les journaux (AC-6, Q5)
    assert reponse.status_code == 500
    assert reponse.json() == {"detail": "Erreur interne"}
    for texte in (reponse.text, caplog.text):
        assert HACHE_CORROMPU not in texte
        assert "corrompu@exemple.org" not in texte
    assert "hache_illisible" in caplog.text  # une ligne fixe est bien écrite
