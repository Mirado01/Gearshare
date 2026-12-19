"""GET /users/me et get_current_user (FEATURE-001, étape 3b ; AC-7, AC-8, AC-9, AC-16).

Cours, séance 5, p. 11 (« piège majeur ») : on teste le jeton absent, invalide, expiré, signé par une
autre clé, et l'utilisateur inexistant, pas seulement le succès. Les jetons refusés sont fabriqués
dans le test (même méthode que tests/test_tokens.py, S5) ; aucun paramètre spécial en production.
"""

import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings
from app.main import app
from app.security.tokens import create_access_token
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

CORPS_401 = {"detail": "Authentification requise"}
AUTRE_CLE = "autre-cle-de-test-" + "z" * 46


def _cle() -> str:
    return get_settings().jwt_secret.get_secret_value()


def _jeton(sub: str, cle: str | None = None, exp: timedelta = timedelta(minutes=5)) -> str:
    maintenant = datetime.now(UTC)
    charge = {"sub": sub, "iat": maintenant - timedelta(minutes=10), "exp": maintenant + exp}
    return jwt.encode(charge, cle or _cle(), algorithm="HS256")


def _bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def _assert_401(reponse) -> None:
    assert reponse.status_code == 401
    assert reponse.headers["www-authenticate"] == "Bearer"
    assert reponse.json() == CORPS_401


# --- Succès (AC-7) ---


def test_profil_renvoie_le_compte_du_jeton(client, jeton, compte, engine):
    # Given deux étudiants A (fixture compte) et B, chacun avec son jeton
    from app.db import get_session_factory

    with get_session_factory()() as session:
        b = inscrire_verifie(session, "b@exemple.org", "Mot-de-passe-de-B")
        session.commit()
        jeton_b = create_access_token(str(b.id))

    # When chacun demande son profil
    profil_a = client.get("/users/me", headers=_bearer(jeton))
    profil_b = client.get("/users/me", headers=_bearer(jeton_b))

    # Then chacun reçoit le sien : l'identifiant, l'e-mail et (EVOL-004) l'indicateur de photo de profil,
    # jamais le haché ni les octets de la photo
    assert profil_a.status_code == profil_b.status_code == 200
    assert profil_a.json() == {"id": compte[0], "email": compte[1], "has_avatar": False}
    assert profil_b.json() == {"id": b.id, "email": "b@exemple.org", "has_avatar": False}
    assert "argon2" not in profil_a.text + profil_b.text


# --- Non authentifié (AC-8) ---


@pytest.mark.parametrize(
    "entetes",
    [{}, {"Authorization": "Basic YTpi"}, {"Authorization": "Bearer "}, {"Authorization": "Bearer"}],
    ids=["sans_en_tete", "schema_basic", "bearer_vide", "bearer_sans_espace"],
)
def test_profil_sans_jeton_renvoie_401(client, entetes):
    # When / Then 401 avec WWW-Authenticate, corps fixe (AC-8)
    _assert_401(client.get("/users/me", headers=entetes))


# --- Jeton refusé, compte absent (AC-9) ---


@pytest.mark.parametrize(
    "fabriquer",
    [
        lambda compte: _jeton(str(compte[0]), exp=-timedelta(seconds=1)),
        lambda compte: create_access_token(str(compte[0]))[:-6] + "AAAAAA",
        lambda compte: _jeton(str(compte[0]), cle=AUTRE_CLE),
        lambda compte: "pas.un.jeton",
        lambda compte: create_access_token("999999"),
        lambda compte: create_access_token("abc"),
        lambda compte: create_access_token("+1"),
        lambda compte: create_access_token("１"),
        lambda compte: create_access_token("0"),
        lambda compte: create_access_token(str(2**63)),
    ],
    ids=[
        "expire",
        "signature_alteree",
        "autre_cle",
        "malforme",
        "compte_inexistant",
        "sub_non_numerique",
        "sub_avec_signe",
        "sub_chiffre_non_ascii",
        "sub_zero",
        "sub_au_dela_de_bigint",
    ],
)
def test_profil_jeton_refuse_renvoie_401(client, compte, fabriquer):
    # Given un jeton refusé, ou valide mais qui désigne un compte inexistant ou un sujet invalide
    # When / Then 401 (jamais 404 ni 500), corps fixe sans la cause (AC-9 ; revue du plan, m2)
    _assert_401(client.get("/users/me", headers=_bearer(fabriquer(compte))))


def test_profil_compte_supprime_renvoie_401(client, compte, jeton, engine):
    # Given un jeton valide dont le compte a été supprimé depuis
    with engine.begin() as connexion:
        connexion.execute(text("DELETE FROM users WHERE id = :id"), {"id": compte[0]})
    # When / Then 401 : ressource absente, mais pour l'API le jeton ne désigne plus personne (AC-9)
    _assert_401(client.get("/users/me", headers=_bearer(jeton)))


# --- Base indisponible (AC-16) ---


def test_profil_base_injoignable_renvoie_503(base_injoignable, caplog):
    # Given un jeton valide (signé, sujet correct) et une base injoignable
    jeton = create_access_token("1")

    # When le profil est demandé
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.get("/users/me", headers=_bearer(jeton))

    # Then 503 avec un corps fixe ; ni l'adresse de la base ni le jeton dans la réponse ou nos journaux
    assert reponse.status_code == 503
    assert reponse.json() == {"detail": "Service indisponible"}
    for texte in (reponse.text, caplog.text):
        assert "sonde" not in texte and "127.0.0.1" not in texte and jeton not in texte
