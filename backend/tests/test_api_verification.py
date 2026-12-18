"""API de la vérification de l'adresse e-mail (EVOL-001, étape 4 ; AC-1 à AC-13, AC-16).

« Maintenant » est FIXÉ par app.dependency_overrides (comme « aujourd'hui » pour les réservations) :
aucune borne de temps ne dépend de l'horloge réelle. Envois capturés par la fixture `courriels`.
"""

import logging
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import get_session_factory
from app.dependencies import get_maintenant
from app.main import app
from app.security.tokens import create_access_token
from app.services import accounts
from tests.comptes import inscrire_verifie

T0 = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
EMAIL = "nouveau@exemple.org"
MDP = "Mot-de-passe-nouveau-42"
NON_VERIFIE = {"detail": "Adresse e-mail non vérifiée"}
RENVOI_ACCEPTE = {"detail": "Si un compte non vérifié existe, un nouveau code a été envoyé"}
INCORRECT = {"detail": "Code incorrect"}
TROP = {"detail": "Trop de tentatives : demandez un nouveau code"}
EXPIRE = {"detail": "Code expiré : demandez un nouveau code"}
DEJA = {"detail": "Adresse e-mail déjà vérifiée"}


class Horloge:
    instant = T0


@pytest.fixture(autouse=True)
def horloge():
    Horloge.instant = T0
    app.dependency_overrides[get_maintenant] = lambda: Horloge.instant
    yield Horloge
    app.dependency_overrides.pop(get_maintenant, None)


def _a(secondes: int) -> None:
    Horloge.instant = T0 + timedelta(seconds=secondes)


def _inscrire(client, courriels) -> str:
    reponse = client.post("/users", json={"email": EMAIL, "password": MDP})
    assert reponse.status_code == 201
    return courriels[-1][1]


def _verifier(client, code, email=EMAIL, **extra):
    return client.post("/email-verifications", json={"email": email, "code": code, **extra})


def _renvoyer(client, email=EMAIL):
    return client.post("/verification-codes", json={"email": email})


def _faux(code: str) -> str:
    return f"{(int(code) + 1) % 10**6:06d}"


def _tentatives(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT attempts FROM email_verifications")).scalar_one()


# --- AC-1, AC-2 : parcours complet ---


def test_parcours_inscription_verification_connexion(client, courriels):
    # Given une inscription : le compte existe, un code part, la connexion est refusée (non vérifié)
    code = _inscrire(client, courriels)
    assert courriels == [(EMAIL, code)]
    refus = client.post("/auth/login", json={"email": EMAIL, "password": MDP})
    assert (refus.status_code, refus.json()) == (403, NON_VERIFIE)
    # When le bon code est envoyé
    _a(30)
    reponse = _verifier(client, code)
    # Then 204 sans corps, puis la connexion réussit
    assert (reponse.status_code, reponse.content) == (204, b"")
    assert client.post("/auth/login", json={"email": EMAIL, "password": MDP}).status_code == 200


# --- AC-3 à AC-7 : refus métier ---


@pytest.mark.parametrize("cas", ["incorrect", "trop_de_tentatives", "expire", "deja_verifie", "adresse_inconnue"])
def test_verification_refus_metier(client, courriels, cas):
    code = _inscrire(client, courriels)
    if cas == "incorrect":
        reponse, attendu = _verifier(client, _faux(code)), (400, INCORRECT)
    elif cas == "trop_de_tentatives":
        for _ in range(5):
            _verifier(client, _faux(code))
        reponse, attendu = _verifier(client, code), (400, TROP)
    elif cas == "expire":
        _a(601)
        reponse, attendu = _verifier(client, code), (400, EXPIRE)
    elif cas == "deja_verifie":
        assert _verifier(client, code).status_code == 204
        reponse, attendu = _verifier(client, code), (409, DEJA)
    else:
        reponse, attendu = _verifier(client, code, email="inconnu@exemple.org"), (400, INCORRECT)
    assert (reponse.status_code, reponse.json()) == attendu


def test_tentatives_comptees_en_base_par_http(client, courriels, engine):
    # Given un code ; When un POST faux ; Then la tentative est VALIDÉE en base malgré le 400 (revue, C1)
    code = _inscrire(client, courriels)
    assert _verifier(client, _faux(code)).json() == INCORRECT
    assert _tentatives(engine) == 1
    # When 4 autres POST faux ; Then le 5e répond « trop de tentatives », et le bon code est refusé
    reponses = [_verifier(client, _faux(code)).json() for _ in range(4)]
    assert reponses == [INCORRECT] * 3 + [TROP]
    assert _tentatives(engine) == 5
    assert (_verifier(client, code).status_code, _verifier(client, code).json()) == (400, TROP)
    assert client.post("/auth/login", json={"email": EMAIL, "password": MDP}).status_code == 403


# --- AC-13 : données invalides ---


@pytest.mark.parametrize(
    "corps",
    [{"code": "12345"}, {"code": "1234567"}, {"code": "12a456"}, {"code": " 123456"}, {"code": "١٢٣٤٥٦"},
     {"code": 123456}, {}, {"code": "123456", "email": "pas-une-adresse"}, {"code": "123456", "inconnu": 1}],
    ids=["5_chiffres", "7_chiffres", "lettre", "espace", "chiffres_non_ascii", "entier", "code_absent",
         "adresse_invalide", "champ_inconnu"],
)
def test_verification_donnees_invalides_422_sans_compter(client, courriels, engine, corps):
    _inscrire(client, courriels)
    reponse = client.post("/email-verifications", json={"email": EMAIL, **corps})
    assert reponse.status_code == 422
    assert _tentatives(engine) == 0


def test_422_ne_recopie_pas_le_code(client, courriels):
    _inscrire(client, courriels)
    reponse = _verifier(client, "98765")
    assert reponse.status_code == 422 and "98765" not in reponse.text


# --- AC-8, AC-9, AC-10 : renvoi ---


def test_renvoi_202_corps_identique_pour_tous(client, courriels):
    ancien = _inscrire(client, courriels)
    inscrire_verifie_api("verifie@exemple.org")
    courriels.clear()  # seuls comptent les envois des renvois
    _a(60)
    reponses = [_renvoyer(client, e) for e in (EMAIL, "inconnu@exemple.org", "verifie@exemple.org")]
    assert [(r.status_code, r.json()) for r in reponses] == [(202, RENVOI_ACCEPTE)] * 3
    # Un seul nouvel e-mail : pour le compte non vérifié ; l'ancien code ne vaut plus rien
    assert [d for d, _ in courriels] == [EMAIL]
    nouveau = courriels[-1][1]
    if nouveau != ancien:
        assert _verifier(client, ancien).json() == INCORRECT
    assert _verifier(client, nouveau).status_code == 204


def inscrire_verifie_api(email: str) -> None:
    session = get_session_factory()()
    try:
        inscrire_verifie(session, email, MDP)
        session.commit()
    finally:
        session.close()


def test_renvoi_trop_rapide_429_retry_after(client, courriels):
    code = _inscrire(client, courriels)
    _a(45)
    reponse = _renvoyer(client)
    assert (reponse.status_code, reponse.json()) == (429, {"detail": "Patientez avant de demander un nouveau code"})
    assert reponse.headers["retry-after"] == "15"
    assert len(courriels) == 1
    assert _verifier(client, code).status_code == 204  # le code en cours reste valable


def test_renvoi_echec_smtp_503_ancien_code_valable_et_nouvel_essai_permis(client, courriels, monkeypatch):
    from app import courriel
    from app.courriel import EnvoiImpossible

    code = _inscrire(client, courriels)
    capture = courriel.envoyer_code

    def panne(destinataire, code_envoye):
        raise EnvoiImpossible()

    monkeypatch.setattr(courriel, "envoyer_code", panne)
    _a(60)
    reponse = _renvoyer(client)
    assert (reponse.status_code, reponse.json()) == (503, {"detail": "Envoi du code impossible, réessayez plus tard"})
    # Then rien n'a changé : l'ancien code vaut toujours, et un nouvel essai immédiat est permis
    monkeypatch.setattr(courriel, "envoyer_code", capture)
    assert _renvoyer(client).status_code == 202
    assert len(courriels) == 2



def test_renvoi_echec_smtp_ancien_code_toujours_accepte(client, courriels, monkeypatch):
    # Given un code reçu, puis un renvoi dont l'envoi échoue (503) (revue de la PR EVOL-001, m3)
    from app import courriel
    from app.courriel import EnvoiImpossible

    code = _inscrire(client, courriels)

    def panne(destinataire, code_envoye):
        raise EnvoiImpossible()

    monkeypatch.setattr(courriel, "envoyer_code", panne)
    _a(60)
    assert _renvoyer(client).status_code == 503
    # When l'ancien code est saisi ; Then il est accepté (AC-10 : le code en cours reste valable)
    assert _verifier(client, code).status_code == 204

# --- AC-11, AC-12 : connexion et routes protégées ---


def test_login_non_verifie_403_sans_jeton(client, courriels):
    _inscrire(client, courriels)
    reponse = client.post("/auth/login", json={"email": EMAIL, "password": MDP})
    assert (reponse.status_code, reponse.json()) == (403, NON_VERIFIE)
    assert "access_token" not in reponse.text


def test_login_non_verifie_mauvais_mot_de_passe_401(client, courriels):
    _inscrire(client, courriels)
    reponse = client.post("/auth/login", json={"email": EMAIL, "password": "Mauvais-mot-de-passe"})
    assert (reponse.status_code, reponse.json()) == (401, {"detail": "Adresse e-mail ou mot de passe incorrect"})


ROUTES_PROTEGEES = [
    ("GET", "/users/me", None), ("GET", "/items", None),
    ("POST", "/items", {"title": "Perceuse", "description": "Deux batteries."}),
    ("GET", "/items/1", None), ("GET", "/items/1/reservations", None), ("GET", "/items/1/suggestions", None),
    ("POST", "/reservations", {"item_id": 1, "start_date": "2030-01-02", "end_date": "2030-01-03"}),
    ("GET", "/users/me/borrowings", None), ("GET", "/users/me/loans", None),
    ("POST", "/reviews", {"reservation_id": 1, "rating": 5}), ("GET", "/items/1/reviews", None),
]


@pytest.mark.parametrize(("methode", "chemin", "corps"), ROUTES_PROTEGEES, ids=[f"{m}-{c}" for m, c, _ in ROUTES_PROTEGEES])
def test_routes_protegees_refusent_le_non_verifie(client, courriels, engine, methode, chemin, corps):
    # Given un jeton VALIDE d'un compte non vérifié (session existante ; forgé ici)
    session = get_session_factory()()
    try:
        compte = accounts.inscrire(session, EMAIL, MDP)
        session.commit()
    finally:
        session.close()
    jeton = create_access_token(str(compte.id))
    # When une route protégée est appelée ; Then 403, sans WWW-Authenticate, et rien d'écrit
    reponse = client.request(methode, chemin, json=corps, headers={"Authorization": f"Bearer {jeton}"})
    assert (reponse.status_code, reponse.json()) == (403, NON_VERIFIE)
    assert "www-authenticate" not in reponse.headers
    with engine.connect() as c:
        assert c.execute(text("SELECT (SELECT count(*) FROM items) + (SELECT count(*) FROM reservations) "
                              "+ (SELECT count(*) FROM reviews)")).scalar_one() == 0


def test_jeton_invalide_reste_401(client):
    reponse = client.get("/users/me", headers={"Authorization": "Bearer pas.un.jeton"})
    assert (reponse.status_code, reponse.json()) == (401, {"detail": "Authentification requise"})


# --- AC-16 : base indisponible ---


@pytest.mark.parametrize(
    ("methode", "chemin", "corps"),
    [("POST", "/email-verifications", {"email": EMAIL, "code": "123456"}),
     ("POST", "/verification-codes", {"email": EMAIL})],
    ids=["POST-/email-verifications", "POST-/verification-codes"],
)
def test_base_injoignable_503(base_injoignable, caplog, methode, chemin, corps):
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.request(methode, chemin, json=corps)
    assert (reponse.status_code, reponse.json()) == (503, {"detail": "Service indisponible"})
