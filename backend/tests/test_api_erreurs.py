"""Erreurs transverses de l'API (FEATURE-001, étape 3a) : 422 sans la saisie, 503 base injoignable,
erreurs de programmation jamais déguisées en erreurs métier.
"""

import logging
import threading
import time
import traceback

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.main import app
from tests.db_guard import ensure_test_database_url, url_application_originale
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

    # Then 422 ; chaque erreur porte loc, type et msg, plus éventuellement ctx limité aux bornes de
    # longueur (messages précis, 2026-12-18) ; ni la saisie, ni le mot de passe (AC-3, AC-5)
    assert reponse.status_code == 422
    for erreur in reponse.json()["detail"]:
        assert set(erreur) - {"ctx"} == {"loc", "type", "msg"}
        assert set(erreur.get("ctx", {})) <= {"min_length", "max_length"}
    assert TROP_LONG not in reponse.text
    assert SECRET not in reponse.text


@pytest.mark.parametrize(
    ("mot_de_passe", "type_attendu", "ctx_attendu"),
    [("court", "string_too_short", {"min_length": 8}), (TROP_LONG, "string_too_long", {"max_length": 128})],
    ids=["trop_court", "trop_long"],
)
def test_422_inscription_porte_la_borne_du_mot_de_passe(client, mot_de_passe, type_attendu, ctx_attendu):
    # Given un mot de passe hors des bornes de l'inscription (Q4 : 8 à 128 caractères)
    # When on s'inscrit
    reponse = client.post("/users", json={"email": "a@exemple.org", "password": mot_de_passe})
    # Then 422 ; l'erreur du champ porte son type et la borne dépassée, pour un message précis
    # côté frontend sans que celui-ci recopie la règle ; jamais la saisie
    assert reponse.status_code == 422
    [erreur] = reponse.json()["detail"]
    assert erreur["loc"] == ["body", "password"]
    assert (erreur["type"], erreur["ctx"]) == (type_attendu, ctx_attendu)
    assert mot_de_passe not in reponse.text


def test_422_sans_borne_de_longueur_n_a_pas_de_ctx(client):
    # Une adresse refusée n'a pas de borne de longueur : pas de ctx (rien d'autre que les bornes n'est exposé)
    reponse = client.post("/users", json={"email": "pas-une-adresse", "password": SECRET})
    assert reponse.status_code == 422
    [erreur] = reponse.json()["detail"]
    assert erreur["loc"] == ["body", "email"] and "ctx" not in erreur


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
    [
        RuntimeError("bogue"),
        ProgrammingError("SELECT", {}, Exception("bogue SQL")),
        # TimeoutError INTÉGRÉE à Python (homonyme de sqlalchemy.exc.TimeoutError) : jamais un 503
        TimeoutError("délai dépassé hors du pool"),
    ],
    ids=["erreur_python", "erreur_sql_non_operationnelle", "timeout_python_ordinaire"],
)
def test_erreur_de_programmation_reste_une_500(monkeypatch, engine, base_vide, erreur):
    # Given le service d'inscription qui échoue sur une erreur de programmation (pas une règle métier)
    def inscrire_en_echec(*args, **kwargs):
        raise erreur

    monkeypatch.setattr(accounts, "inscrire", inscrire_en_echec)

    # When on s'inscrit
    with TestClient(app, raise_server_exceptions=False) as client:
        reponse = client.post("/users", json={"email": "a@exemple.org", "password": SECRET})

    # Then 500 : ni 409 (doublon), ni 422, ni 503 (seules OperationalError et l'épuisement du pool,
    # sqlalchemy.exc.TimeoutError, signifient « base indisponible »)
    assert reponse.status_code == 500


MESSAGE_EMAIL_INVALIDE = "Adresse e-mail invalide"


@pytest.mark.parametrize("route", ["/users", "/auth/login"])
@pytest.mark.parametrize(
    "email",
    ["a,b@exemple.org", "a@exem_ple.org", "a b@exemple.org", "Nom <a@exemple.org>", "sans-arobase"],
    ids=["virgule", "souligne_dans_le_domaine", "espace", "nom_affiche", "sans_arobase"],
)
def test_422_email_invalide_message_fixe(client, route, email):
    # Given une adresse refusée par la validation (email-validator recopie parfois le caractère fautif)
    # When elle est envoyée
    reponse = client.post(route, json={"email": email, "password": "Mot-de-passe-valide-42"})
    # Then 422 ; l'erreur sur l'e-mail a un message FIXE, qui ne cite rien de la saisie
    # (AC-3 ; revue de la PR, m4) ; loc et type restent ceux de la validation
    assert reponse.status_code == 422
    [erreur] = [e for e in reponse.json()["detail"] if e["loc"][-1] == "email"]
    assert erreur["msg"] == MESSAGE_EMAIL_INVALIDE
    assert erreur["loc"] == ["body", "email"]
    assert email not in reponse.text


def test_422_email_absent_garde_le_message_de_validation(client):
    # Given un corps sans e-mail
    # When / Then le message reste celui de pydantic (« Field required »), qui ne contient aucune
    # saisie : seul le cas « adresse invalide » est remplacé
    reponse = client.post("/users", json={"password": "Mot-de-passe-valide-42"})
    [erreur] = reponse.json()["detail"]
    assert (erreur["type"], erreur["msg"]) == ("missing", "Field required")


@pytest.mark.parametrize(
    ("route", "corps"),
    [
        ("/users", {"email": "pool@exemple.org", "password": SECRET}),
        ("/auth/login", {"email": "pool@exemple.org", "password": SECRET}),
    ],
    ids=["inscription", "connexion"],
)
def test_pool_epuise_renvoie_503(pool_epuise, route, corps, caplog):
    # Given toutes les connexions du pool occupées (vrai pool épuisé, base de test uniquement)
    # When on s'inscrit ou on se connecte
    with caplog.at_level(logging.DEBUG), TestClient(app) as client:
        reponse = client.post(route, json=corps)

    # Then 503 avec le corps fixe, jamais 500 (CLAUDE.md : dépendance indisponible ; revue de la PR)
    assert reponse.status_code == 503
    assert reponse.json() == {"detail": "Service indisponible"}
    # Ni détail interne (message du pool, adresse ou mot de passe de la base), ni saisie, ni e-mail
    url = pool_epuise.url
    interdits = ["QueuePool", "timed out", url.render_as_string(hide_password=False), url.database,
                 SECRET, corps["email"]]
    if url.password:
        interdits.append(url.password)
    for texte in (reponse.text, caplog.text):
        for interdit in interdits:
            assert interdit not in texte
    # Une ligne de journal dédiée, distincte de celle d'une base injoignable
    assert "pool_epuise" in caplog.text
    assert "base_indisponible" not in caplog.text


# Classification des OperationalError (décision de l'équipe du 2026-12-17, réserve d'ADR-004) :
# 503 seulement si la connexion est perdue (connection_invalidated) ou si l'erreur vient du client,
# sans SQLSTATE (connexion impossible). Toute autre OperationalError reste une 500 ordinaire.
# Les erreurs sont RÉELLES, produites par PostgreSQL sur la base de test ; seul le service
# d'inscription est remplacé, pour exécuter la requête qui les provoque dans la vraie session.


def _inscription_qui_execute(monkeypatch, action, vues):
    """Remplace accounts.inscrire par ``action(session)`` ; note l'exception psycopg réellement levée."""

    def inscrire(session, email, mot_de_passe, maintenant=None):  # EVOL-001 : le router passe « maintenant »
        try:
            action(session)
        except Exception as erreur:
            vues.append(type(getattr(erreur, "orig", erreur)).__name__)
            raise
        raise AssertionError("la requête aurait dû échouer")

    monkeypatch.setattr(accounts, "inscrire", inscrire)


def test_session_coupee_par_postgresql_renvoie_503(monkeypatch, engine, base_vide, caplog):
    # Given une session dont la connexion est réellement coupée par PostgreSQL pendant la requête
    # (pg_terminate_backend : AdminShutdown, 57P01, connexion invalidée par SQLAlchemy)
    def couper_puis_lire(session):
        pid = session.execute(text("SELECT pg_backend_pid()")).scalar_one()
        with engine.connect() as autre:
            assert autre.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid}).scalar_one()
        session.execute(text("SELECT 1"))

    vues = []
    _inscription_qui_execute(monkeypatch, couper_puis_lire, vues)

    # When on s'inscrit
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.post("/users", json={"email": "a@exemple.org", "password": SECRET})

    # Then 503 avec le corps fixe : la base est réellement devenue indisponible pour cette requête
    assert vues == ["AdminShutdown"]
    assert reponse.status_code == 503
    assert reponse.json() == {"detail": "Service indisponible"}
    assert "base_indisponible" in caplog.text


def test_requete_annulee_reste_une_500(monkeypatch, engine, base_vide, caplog):
    # Given une requête réellement annulée par PostgreSQL (statement_timeout : QueryCanceled, 57014),
    # sur une base parfaitement disponible
    def requete_trop_longue(session):
        session.execute(text("SET LOCAL statement_timeout = 50"))
        session.execute(text("SELECT pg_sleep(1)"))

    vues = []
    _inscription_qui_execute(monkeypatch, requete_trop_longue, vues)

    # When on s'inscrit
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app, raise_server_exceptions=False) as client:
        reponse = client.post("/users", json={"email": "a@exemple.org", "password": SECRET})

    # Then 500 ordinaire : ce n'est pas une indisponibilité de la base, rien n'est déguisé en 503
    assert vues == ["QueryCanceled"]
    assert reponse.status_code == 500
    assert "base_indisponible" not in caplog.text


def test_verrou_indisponible_reste_une_500(monkeypatch, compte, engine, caplog):
    # Given une ligne verrouillée par une autre transaction, et une requête FOR UPDATE NOWAIT sur elle
    # (LockNotAvailable, 55P03, base disponible)
    identifiant = compte[0]

    def verrouiller_sans_attendre(session):
        session.execute(text("SELECT id FROM users WHERE id = :id FOR UPDATE NOWAIT"), {"id": identifiant})

    vues = []
    _inscription_qui_execute(monkeypatch, verrouiller_sans_attendre, vues)
    detenteur = engine.connect()
    try:
        detenteur.execute(text("SELECT id FROM users WHERE id = :id FOR UPDATE"), {"id": identifiant})

        # When on s'inscrit
        with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app, raise_server_exceptions=False) as client:
            reponse = client.post("/users", json={"email": "b@exemple.org", "password": SECRET})
    finally:
        detenteur.rollback()
        detenteur.close()

    # Then 500 ordinaire, pas 503
    assert vues == ["LockNotAvailable"]
    assert reponse.status_code == 500
    assert "base_indisponible" not in caplog.text


# --- I1 de la revue ciblée : erreur RENVOYÉE PAR LE SERVEUR à l'établissement de la connexion ---


@pytest.fixture
def engine_base_absente(engine):
    """Moteur de l'application (creer_engine) vers le serveur de TEST, sur une base qui n'existe pas.

    Le serveur répond, mais refuse la connexion (FATAL 3D000 côté PostgreSQL) : c'est le même chemin
    que « serveur en démarrage » (57P03) ou « trop de connexions » (53300), reproductible sans écriture.
    Le nom passe par le garde-fou (suffixe _test, différent de la base de l'application).
    """
    from app.db import creer_engine

    url = engine.url.set(database=engine.url.database.removesuffix("_test") + "_absente_test")
    url = ensure_test_database_url(url.render_as_string(hide_password=False), url_application_originale())
    moteur = creer_engine(url)
    yield moteur
    moteur.dispose()


def test_refus_du_serveur_a_la_connexion_renvoie_503(engine, engine_base_absente):
    # Given le serveur de test JOIGNABLE (même hôte, même port, mêmes identifiants : la vraie base répond)...
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT 1")).scalar_one() == 1
    # ...qui refuse la connexion à une base absente : l'erreur vient donc du serveur, pas du réseau.
    # Avec psycopg 3.3, elle arrive SANS SQLSTATE et sans invalidation (diagnostic du 2026-12-17).
    # Si ce test échoue après une mise à jour de psycopg, la classification (db.est_indisponibilite)
    # est à revoir : un refus du serveur (57P03, 53300...) ne serait plus reconnu comme une panne.
    with pytest.raises(OperationalError) as refus:
        engine_base_absente.connect()
    assert refus.value.orig.sqlstate is None
    assert refus.value.connection_invalidated is False

    # When une route a besoin de cette base
    from sqlalchemy.orm import sessionmaker

    from app.db import get_db, session_scope

    def get_db_base_absente():
        yield from session_scope(sessionmaker(bind=engine_base_absente))

    app.dependency_overrides[get_db] = get_db_base_absente
    try:
        with TestClient(app) as client:
            reponse = client.post("/auth/login", json={"email": "a@exemple.org", "password": SECRET})
    finally:
        app.dependency_overrides.pop(get_db, None)

    # Then 503 avec le corps fixe
    assert reponse.status_code == 503
    assert reponse.json() == {"detail": "Service indisponible"}


# --- I2 de la revue ciblée : paramètres SQL jamais écrits dans la trace d'une 500 ---


def test_trace_d_une_erreur_sql_ne_contient_pas_les_parametres(engine, base_vide):
    # Given une autre transaction qui a inséré la même adresse sans valider : le vrai INSERT de
    # l'inscription (service et dépôt réels, avec l'e-mail et le haché argon2 en paramètres) attend...
    email = "trace@exemple.org"
    detenteur = engine.connect()
    pid_detenteur = detenteur.execute(text("SELECT pg_backend_pid()")).scalar_one()
    detenteur.execute(
        text("INSERT INTO users (email, password_hash) VALUES (:email, 'x')"), {"email": email}
    )

    # ...puis PostgreSQL l'annule réellement (pg_cancel_backend : QueryCanceled, 57014, base disponible)
    annulations = []

    def annuler_l_insert_en_attente():
        with engine.connect() as annuleur:
            for _ in range(100):
                pids = annuleur.execute(text(
                    "SELECT pid FROM pg_stat_activity WHERE datname = current_database()"
                    " AND wait_event_type = 'Lock' AND query LIKE 'INSERT INTO users%'"
                )).scalars().all()
                if pids:
                    annulations.extend(
                        annuleur.execute(text("SELECT pg_cancel_backend(:pid)"), {"pid": pid}).scalar_one()
                        for pid in pids
                    )
                    return
                # pg_stat_activity est figée pour toute une transaction : la terminer avant de relire
                annuleur.rollback()
                time.sleep(0.05)
            # Garde-fou : INSERT jamais vu en attente → couper le détenteur pour libérer le verrou ;
            # le test échoue alors sur ses assertions au lieu de bloquer la suite
            annuleur.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid_detenteur})

    annuleur = threading.Thread(target=annuler_l_insert_en_attente)
    annuleur.start()
    try:
        # When on s'inscrit : l'erreur est une 500 ordinaire, que le serveur journalise avec sa trace
        # complète (uvicorn : « Exception in ASGI application »). TestClient la relance ici.
        with TestClient(app) as client, pytest.raises(OperationalError) as erreur:
            client.post("/users", json={"email": email, "password": SECRET})
    finally:
        annuleur.join(timeout=10)
        try:
            detenteur.rollback()
        finally:
            detenteur.close()

    # Then c'est bien l'annulation réelle d'un INSERT paramétré...
    assert annulations == [True]
    assert type(erreur.value.orig).__name__ == "QueryCanceled"
    assert "INSERT INTO users" in str(erreur.value)
    # ...et sa trace, telle que le serveur l'écrirait, ne contient ni l'e-mail, ni le haché, ni le
    # mot de passe : les paramètres sont masqués (creer_engine : hide_parameters=True)
    trace = "".join(traceback.format_exception(erreur.value))
    for secret in (email, "$argon2", SECRET):
        assert secret not in trace
    assert "SQL parameters hidden" in trace
