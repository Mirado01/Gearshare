"""POST /auth/login limité (SEC-002 ; AC-1 à AC-8, AC-10, AC-11).

« Maintenant » est FIXÉ par app.dependency_overrides : aucune durée ne dépend de l'horloge réelle.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.dependencies import get_maintenant
from app.main import app
from app.services import accounts, connexions

T0 = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
BLOQUEE = {"detail": "Trop de tentatives de connexion : réessayez plus tard"}
REFUSEE = {"detail": "Adresse e-mail ou mot de passe incorrect"}
FAUX = "Mauvais-mot-de-passe-1"


class Horloge:
    instant = T0


@pytest.fixture(autouse=True)
def horloge():
    Horloge.instant = T0
    app.dependency_overrides[get_maintenant] = lambda: Horloge.instant
    yield Horloge
    app.dependency_overrides.pop(get_maintenant, None)


def _a(minutes: float) -> None:
    Horloge.instant = T0 + timedelta(minutes=minutes)


def _login(client, email, mot_de_passe):
    return client.post("/auth/login", json={"email": email, "password": mot_de_passe})


def _echouer(client, email, fois):
    for _ in range(fois):
        assert _login(client, email, FAUX).status_code == 401


def test_cinq_echecs_verrouillent_meme_avec_le_bon_mot_de_passe(client, compte):
    # Given un compte et 5 échecs de connexion
    _, email, mdp = compte
    _echouer(client, email, 5)
    # When la 6e tentative utilise le BON mot de passe
    reponse = _login(client, email, mdp)
    # Then 429, corps fixe et Retry-After de 15 minutes (AC-1) ; aucun jeton
    assert reponse.status_code == 429
    assert reponse.json() == BLOQUEE
    assert reponse.headers["retry-after"] == "900"
    assert "access_token" not in reponse.text


def test_quatre_echecs_puis_succes_remettent_le_compteur_a_zero(client, compte):
    # Given 4 échecs, When la bonne connexion réussit, Then 200 (AC-2) ...
    _, email, mdp = compte
    _echouer(client, email, 4)
    assert _login(client, email, mdp).status_code == 200
    # ... et 4 nouveaux échecs ne verrouillent pas (le compteur est reparti de zéro)
    _echouer(client, email, 4)
    assert _login(client, email, mdp).status_code == 200


def test_adresse_inconnue_traitee_pareil(client, base_vide):
    # Given une adresse SANS compte, When 5 essais échouent, Then la 6e reçoit le même 429 (AC-3)
    _echouer(client, "fantome@exemple.org", 5)
    reponse = _login(client, "fantome@exemple.org", FAUX)
    assert reponse.status_code == 429 and reponse.json() == BLOQUEE


def test_retry_after_diminue_puis_le_verrou_expire(client, compte):
    _, email, mdp = compte
    _echouer(client, email, 5)
    # Given 10 minutes plus tard, Then il reste 5 minutes (AC-4)
    _a(10)
    avant = _login(client, email, mdp)
    assert avant.status_code == 429 and avant.headers["retry-after"] == "300"
    # Given 15 minutes pile après le 5e échec, Then la connexion est de nouveau possible (AC-4)
    _a(15)
    assert _login(client, email, mdp).status_code == 200


def test_la_fenetre_de_15_minutes_est_glissante(client, compte):
    # Given 4 échecs au temps 0, puis un 5e 16 minutes plus tard (fenêtre écoulée), Then pas de verrou (AC-5)
    _, email, mdp = compte
    _echouer(client, email, 4)
    _a(16)
    _echouer(client, email, 1)
    assert _login(client, email, mdp).status_code == 200


def test_la_casse_de_l_adresse_ne_contourne_pas_la_limite(client, compte):
    # Given des échecs avec des casses différentes, Then ils comptent ensemble (AC-6)
    _, email, mdp = compte
    for variante in (email, email.upper(), email.title(), email, email.upper()):
        assert _login(client, variante, FAUX).status_code == 401
    assert _login(client, email, mdp).status_code == 429


def test_le_verrou_d_une_adresse_ne_touche_pas_les_autres(client, compte):
    # Given une adresse verrouillée, Then une autre adresse se connecte normalement (AC-7)
    from app.db import get_session_factory
    from tests.comptes import inscrire_verifie

    ouverte = get_session_factory()()
    try:
        inscrire_verifie(ouverte, "autre@exemple.org", "Autre-mot-de-passe-42")
        ouverte.commit()
    finally:
        ouverte.close()
    _, email, _ = compte
    _echouer(client, email, 5)
    assert _login(client, email, FAUX).status_code == 429
    assert _login(client, "autre@exemple.org", "Autre-mot-de-passe-42").status_code == 200


def test_compte_non_verifie_bon_mot_de_passe_ne_compte_pas(client, base_vide, courriels):
    # Given un compte NON vérifié, When 6 connexions avec le bon mot de passe, Then toujours 403 (AC-8) :
    # l'essai n'est pas un échec, donc jamais de 429
    from app.db import get_session_factory

    ouverte = get_session_factory()()
    try:
        accounts.inscrire(ouverte, "nv@exemple.org", "Mot-de-passe-nv-42")
        ouverte.commit()
    finally:
        ouverte.close()
    for _ in range(6):
        reponse = _login(client, "nv@exemple.org", "Mot-de-passe-nv-42")
        assert reponse.status_code == 403
        assert reponse.json() == {"detail": "Adresse e-mail non vérifiée"}
    # et un mauvais mot de passe, lui, est compté
    _echouer(client, "nv@exemple.org", 5)
    assert _login(client, "nv@exemple.org", "Mot-de-passe-nv-42").status_code == 429


def test_l_echec_est_enregistre_en_base_malgre_le_401(client, compte, engine):
    # Given un échec de connexion (401), Then le compteur est bien VALIDÉ en base (AC-10) : un refus levé
    # en exception aurait annulé la transaction et effacé la tentative
    _, email, _ = compte
    _echouer(client, email, 2)
    with engine.connect() as c:
        ligne = c.execute(text("SELECT email_key, failures, locked_until FROM login_throttle")).one()
    assert tuple(ligne) == (email, 2, None)
    _echouer(client, email, 3)
    with engine.connect() as c:
        verrou = c.execute(text("SELECT locked_until FROM login_throttle")).scalar_one()
    assert verrou == T0 + timedelta(minutes=15)


def test_pendant_le_verrou_le_mot_de_passe_n_est_pas_examine(client, compte, monkeypatch):
    # Given une adresse verrouillée, Then aucun hachage n'est calculé pour les essais suivants (AC-1) :
    # l'attaquant n'apprend rien et ne coûte rien au serveur
    _, email, mdp = compte
    _echouer(client, email, 5)

    def interdit(*args, **kwargs):
        raise AssertionError("mot de passe examiné pendant le verrou")

    monkeypatch.setattr(accounts, "verify_password", interdit)
    assert _login(client, email, mdp).status_code == 429


def test_purge_des_compteurs_anciens(client, compte, engine):
    # Given un vieux compteur d'une adresse inventée (> 1 jour, non verrouillé), When un échec est compté,
    # Then il est purgé ; un compteur récent reste (AC-11)
    _, email, _ = compte
    with engine.begin() as c:
        c.execute(text("INSERT INTO login_throttle VALUES ('vieux@exemple.org', 2, :t, NULL)"),
                  {"t": T0 - timedelta(days=2)})
        c.execute(text("INSERT INTO login_throttle VALUES ('recent@exemple.org', 2, :t, NULL)"),
                  {"t": T0 - timedelta(hours=2)})
    _echouer(client, email, 1)
    with engine.connect() as c:
        cles = {r[0] for r in c.execute(text("SELECT email_key FROM login_throttle"))}
    assert cles == {email, "recent@exemple.org"}


def test_service_renvoie_une_issue_sans_lever(session, compte):
    # Given le service seul, Then un échec est RENVOYÉ (Etat.REFUSEE), pas levé (AC-10)
    _, email, _ = compte
    assert connexions.tenter(session, email, FAUX, T0).etat is connexions.Etat.REFUSEE
