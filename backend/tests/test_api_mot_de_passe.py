"""PUT /users/me/password (EVOL-006 ; AC-1 à AC-8). Horloge fixée comme pour la connexion (SEC-002)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.db import get_session_factory
from app.dependencies import get_maintenant
from app.main import app
from app.security.tokens import create_access_token
from app.services import accounts
from tests.test_api_connexion_limitee import Horloge, T0  # noqa: F401  (fixture « horloge » ci-dessous)

NOUVEAU = "Nouveau-mot-de-passe-77"
INCORRECT = {"detail": "Mot de passe actuel incorrect"}
BLOQUEE = {"detail": "Trop de tentatives de connexion : réessayez plus tard"}


@pytest.fixture(autouse=True)
def horloge():
    Horloge.instant = T0
    app.dependency_overrides[get_maintenant] = lambda: Horloge.instant
    yield Horloge
    app.dependency_overrides.pop(get_maintenant, None)


def _entetes(jeton):
    return {"Authorization": f"Bearer {jeton}"}


def _connexion(client, email, mdp):
    reponse = client.post("/auth/login", json={"email": email, "password": mdp})
    return reponse


def _jeton(client, email, mdp):
    reponse = _connexion(client, email, mdp)
    assert reponse.status_code == 200
    return reponse.json()["access_token"]


def _changer(client, jeton, actuel, nouveau=NOUVEAU):
    return client.put("/users/me/password", headers=_entetes(jeton),
                      json={"current_password": actuel, "new_password": nouveau})


def test_changement_reussi_revoque_les_anciens_jetons(client, compte):
    # Given deux jetons du même compte (deux appareils) obtenus avant le changement
    _, email, mdp = compte
    jeton_a, jeton_b = _jeton(client, email, mdp), _jeton(client, email, mdp)
    assert client.get("/users/me", headers=_entetes(jeton_b)).status_code == 200
    # When le mot de passe est changé avec le jeton A
    reponse = _changer(client, jeton_a, mdp)
    # Then 200 et un NOUVEAU jeton (AC-1)
    assert reponse.status_code == 200
    nouveau_jeton = reponse.json()["access_token"]
    assert reponse.json()["token_type"] == "bearer" and nouveau_jeton not in (jeton_a, jeton_b)
    # And le nouveau jeton fonctionne ; les deux anciens sont refusés, avec le 401 habituel (AC-1)
    assert client.get("/users/me", headers=_entetes(nouveau_jeton)).status_code == 200
    for ancien in (jeton_a, jeton_b):
        refus = client.get("/users/me", headers=_entetes(ancien))
        assert refus.status_code == 401 and refus.json() == {"detail": "Authentification requise"}
        assert refus.headers["www-authenticate"] == "Bearer"
    # And l'ancien mot de passe ne connecte plus, le nouveau oui (AC-1)
    assert _connexion(client, email, mdp).status_code == 401
    assert _connexion(client, email, NOUVEAU).status_code == 200


def test_deux_changements_de_suite(client, compte):
    # Given un premier changement, When le nouveau jeton en fait un second, Then la chaîne continue (AC-1)
    _, email, mdp = compte
    j1 = _changer(client, _jeton(client, email, mdp), mdp).json()["access_token"]
    j2 = _changer(client, j1, NOUVEAU, "Encore-un-autre-88").json()["access_token"]
    assert client.get("/users/me", headers=_entetes(j2)).status_code == 200
    assert client.get("/users/me", headers=_entetes(j1)).status_code == 401


def test_mot_de_passe_actuel_incorrect_403_et_rien_ne_change(client, compte, engine):
    # Given un jeton valide, When le mot de passe actuel est faux, Then 403 au corps fixe (AC-2)
    _, email, mdp = compte
    jeton = _jeton(client, email, mdp)
    reponse = _changer(client, jeton, "Mauvais-actuel-99")
    assert reponse.status_code == 403 and reponse.json() == INCORRECT
    # And l'échec a été compté en base, même compteur que la connexion (AC-3) : vérifié AVANT toute
    # connexion réussie, qui remettrait le compteur à zéro
    with engine.connect() as c:
        assert c.execute(text("SELECT failures FROM login_throttle")).scalar_one() == 1
    # And rien n'a changé : l'ancien mot de passe et le jeton fonctionnent encore (AC-2)
    assert client.get("/users/me", headers=_entetes(jeton)).status_code == 200
    assert _connexion(client, email, mdp).status_code == 200


def test_les_essais_sur_le_mot_de_passe_actuel_sont_limites(client, compte, engine):
    # Given 5 mots de passe actuels faux avec un jeton volé
    _, email, mdp = compte
    jeton = _jeton(client, email, mdp)
    for _ in range(5):
        assert _changer(client, jeton, "Mauvais-actuel-99").status_code == 403
    # When un 6e essai a le BON mot de passe, Then 429 : pas de devinette illimitée (AC-3)
    reponse = _changer(client, jeton, mdp)
    assert reponse.status_code == 429 and reponse.json() == BLOQUEE and reponse.headers["retry-after"] == "900"
    # And le même verrou bloque la connexion (compteur commun, SEC-002) (AC-3)
    assert _connexion(client, email, mdp).status_code == 429
    # And le mot de passe n'a pas changé : après le verrou, l'ancien fonctionne
    Horloge.instant = T0 + timedelta(minutes=15)
    assert _connexion(client, email, mdp).status_code == 200


def test_un_changement_reussi_remet_le_compteur_a_zero(client, compte, engine):
    _, email, mdp = compte
    jeton = _jeton(client, email, mdp)
    for _ in range(4):
        assert _changer(client, jeton, "Mauvais-actuel-99").status_code == 403
    assert _changer(client, jeton, mdp).status_code == 200
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM login_throttle")).scalar_one() == 0


@pytest.mark.parametrize("entetes", [None, {"Authorization": "Bearer abc.def.ghi"}, {"Authorization": "Basic xyz"}],
                         ids=["sans_jeton", "jeton_altere", "autre_schema"])
def test_sans_jeton_valide_401(client, compte, entetes):
    reponse = client.put("/users/me/password", headers=entetes,
                         json={"current_password": "x", "new_password": NOUVEAU})
    assert reponse.status_code == 401 and reponse.headers["www-authenticate"] == "Bearer"


def test_jeton_expire_401(client, compte):
    import jwt as pyjwt

    from app.config import get_settings

    identifiant, _, mdp = compte
    maintenant = datetime.now(UTC)
    expire = pyjwt.encode({"sub": str(identifiant), "iat": maintenant - timedelta(hours=2),
                           "exp": maintenant - timedelta(hours=1)},
                          get_settings().jwt_secret.get_secret_value(), algorithm="HS256")
    assert _changer(client, expire, mdp).status_code == 401


@pytest.mark.parametrize(
    ("corps", "champ", "type_"),
    [
        ({"current_password": "ok", "new_password": "court"}, "new_password", "string_too_short"),
        ({"current_password": "ok", "new_password": "x" * 129}, "new_password", "string_too_long"),
        ({"current_password": "", "new_password": NOUVEAU}, "current_password", "string_too_short"),
        ({"current_password": "ok"}, "new_password", "missing"),
        ({"new_password": NOUVEAU}, "current_password", "missing"),
    ],
    ids=["nouveau_trop_court", "nouveau_trop_long", "actuel_vide", "nouveau_absent", "actuel_absent"],
)
def test_donnees_invalides_422_sans_recopier_les_mots_de_passe(client, compte, corps, champ, type_):
    _, email, mdp = compte
    reponse = client.put("/users/me/password", headers=_entetes(_jeton(client, email, mdp)), json=corps)
    assert reponse.status_code == 422
    assert (champ, type_) in {(e["loc"][-1], e["type"]) for e in reponse.json()["detail"]}
    assert NOUVEAU not in reponse.text


def test_nouveau_identique_a_l_actuel_422(client, compte):
    # Given un nouveau mot de passe identique à l'actuel, Then 422 sur new_password, rien de changé (AC-5)
    _, email, mdp = compte
    jeton = _jeton(client, email, mdp)
    reponse = _changer(client, jeton, mdp, mdp)
    assert reponse.status_code == 422
    assert ("new_password", "value_error") in {(e["loc"][-1], e["type"]) for e in reponse.json()["detail"]}
    assert mdp not in reponse.text
    assert client.get("/users/me", headers=_entetes(jeton)).status_code == 200


def test_compte_non_verifie_403(client, base_vide, courriels):
    # Given un compte NON vérifié muni d'un jeton, Then 403 « non vérifiée », comme toute route protégée (AC-6)
    ouverte = get_session_factory()()
    try:
        cree = accounts.inscrire(ouverte, "nv@exemple.org", "Mot-de-passe-nv-42")
        ouverte.commit()
        identifiant = cree.id
    finally:
        ouverte.close()
    reponse = _changer(client, create_access_token(str(identifiant)), "Mot-de-passe-nv-42")
    assert reponse.status_code == 403 and reponse.json() == {"detail": "Adresse e-mail non vérifiée"}


def test_jeton_ancien_sans_claim_reste_valable_en_version_zero(client, compte):
    # Given un jeton sans claim « tv » (émis avant EVOL-006) et un compte en version 0, Then il est accepté (AC-7)
    identifiant, _, _ = compte
    assert client.get("/users/me", headers=_entetes(create_access_token(str(identifiant)))).status_code == 200


def test_jeton_de_version_future_ou_inconnue_401(client, compte):
    # Given des jetons signés correctement mais d'une version différente de celle du compte, Then 401 (AC-8)
    identifiant, _, _ = compte
    for version in (1, 7):
        assert client.get("/users/me", headers=_entetes(create_access_token(str(identifiant), version))).status_code == 401


def test_changement_d_un_compte_ne_touche_pas_les_autres(client, compte):
    # Given deux comptes, When l'un change son mot de passe, Then le jeton de l'autre reste valable (AC-1)
    from tests.comptes import inscrire_verifie

    ouverte = get_session_factory()()
    try:
        autre = inscrire_verifie(ouverte, "autre@exemple.org", "Autre-mot-de-passe-42")
        ouverte.commit()
        autre_id = autre.id
    finally:
        ouverte.close()
    jeton_autre = create_access_token(str(autre_id))
    _, email, mdp = compte
    assert _changer(client, _jeton(client, email, mdp), mdp).status_code == 200
    assert client.get("/users/me", headers=_entetes(jeton_autre)).status_code == 200
