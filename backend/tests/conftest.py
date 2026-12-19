"""Fixtures partagées des tests du backend (cours, séance 2, p. 6 ; séance 4, p. 9)."""

import os

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, make_url, text
from sqlalchemy.exc import OperationalError

from app.main import app
from tests.db_guard import (
    UnsafeTestDatabase,
    ensure_test_database_url,
    memoriser_url_application,
    url_application_originale,
)
from tests.execution_unique import MESSAGE_VERROU_PRIS, prendre_le_verrou

# Nom fixe, choisi par nous (jamais une entrée utilisateur) : la concaténation SQL ci-dessous est sûre.
TABLE_TEMOIN = "temoin_transaction"

# Clé de signature propre aux tests (S5, T7) : les tests ne dépendent jamais du .env du poste.
# 64 caractères (S5-D2), valeur de test sans aucun usage réel.
CLE_JWT_DE_TEST = "cle-de-test-uniquement-" + "t" * 41


def pytest_configure(config):
    """Avant toute collecte : la suite ne vise que la base de test (AC-10).

    1. TEST_DATABASE_URL est obligatoire et passe par le garde-fou.
    2. DATABASE_URL est remplacée par cette URL dans le processus pytest : l'application
       testée (configuration lue paresseusement) vise donc la base de test par son chemin normal.
    En cas de refus, la suite s'arrête avant le premier test.
    """
    test_url = os.environ.get("TEST_DATABASE_URL")
    if not test_url:
        pytest.exit(
            "Base de test refusée : TEST_DATABASE_URL est absente (voir doc/runbook.md).",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )
    url_application = os.environ.get("DATABASE_URL")
    try:
        url = ensure_test_database_url(test_url, url_application)
    except UnsafeTestDatabase as erreur:
        pytest.exit(f"Base de test refusée : {erreur}", returncode=pytest.ExitCode.USAGE_ERROR)
    memoriser_url_application(url_application)
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    # 3. Configuration de sécurité connue pour toute la suite (S5, T7) : clé de test, durée par défaut.
    os.environ["JWT_SECRET"] = CLE_JWT_DE_TEST
    os.environ.pop("JWT_EXPIRE_MINUTES", None)
    # 4. SMTP (EVOL-001) : un hôte qui ne peut pas exister (.invalid, RFC 6761). Aucun test n'envoie
    # de vrai message : la fixture autouse « courriels » capture les envois (revue du plan, m2).
    os.environ["SMTP_HOST"] = "smtp-interdit.invalid"
    os.environ["SMTP_PORT"] = "25"
    os.environ["SMTP_FROM"] = "no-reply@gearshare.exemple.org"
    os.environ["SMTP_STARTTLS"] = "false"
    os.environ.pop("SMTP_USERNAME", None)
    os.environ.pop("SMTP_PASSWORD", None)
    # 5. EVOL-002 (plan, T9) : aucune tâche de reprise de l'outbox pendant les tests ; les tests
    # appellent eux-mêmes reprise_outbox.traiter_dus() ou démarrent une tâche explicitement.
    os.environ["OUTBOX_ENABLED"] = "false"


class SMTPInterdit:
    """Remplace smtplib.SMTP pendant les tests : toute connexion réelle fait échouer le test."""

    def __init__(self, *args, **kwargs):
        pytest.fail("connexion SMTP réelle tentée pendant un test (utiliser la fixture courriels)")


@pytest.fixture
def vrai_courriel():
    """Marqueur : le test utilise le vrai module app.courriel (test_courriel.py seulement)."""


@pytest.fixture(autouse=True)
def courriels(request, monkeypatch):
    """Envois capturés : liste de (destinataire, code). Le vrai module app.courriel n'est appelé que
    par les tests qui demandent la fixture vrai_courriel ; ailleurs, smtplib.SMTP échoue bruyamment."""
    import smtplib

    from app import courriel

    envoyes: list[tuple[str, str]] = []
    if "vrai_courriel" not in request.fixturenames:
        monkeypatch.setattr(courriel, "envoyer_code", lambda destinataire, code: envoyes.append((destinataire, code)))
        monkeypatch.setattr(smtplib, "SMTP", SMTPInterdit)
    return envoyes


class MessagesCaptures(list):
    """Notifications capturées : liste de (destinataire, sujet, corps). `echec = True` fait lever
    EnvoiImpossible au prochain envoi, comme un serveur SMTP injoignable (EVOL-002)."""

    echec = False


@pytest.fixture
def messages(monkeypatch):
    """Remplace courriel.envoyer_message par une capture (EVOL-002, plan T9)."""
    from app import courriel

    captures = MessagesCaptures()

    def envoyer(destinataire, sujet, corps):
        if captures.echec:
            raise courriel.EnvoiImpossible()
        captures.append((destinataire, sujet, corps))

    monkeypatch.setattr(courriel, "envoyer_message", envoyer)
    return captures


@pytest.fixture(scope="session")
def execution_unique():
    """Une seule exécution des tests à la fois sur la base de test (fix/tests-execution-unique).

    Verrou consultatif PostgreSQL pris AVANT la migration et gardé jusqu'à la fin de la session ;
    si une autre exécution le détient, celle-ci s'arrête aussitôt avec un message explicite.
    """
    url_test = os.environ["TEST_DATABASE_URL"]
    try:
        connexion = prendre_le_verrou(url_test)
    except OperationalError:
        pytest.exit(
            f"Base de test « {make_url(url_test).database} » injoignable ou absente. "
            "Elle est créée au premier démarrage d'un volume neuf : voir doc/runbook.md.",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )
    if connexion is None:
        pytest.exit(MESSAGE_VERROU_PRIS, returncode=pytest.ExitCode.USAGE_ERROR)
    try:
        yield connexion
    finally:
        connexion.close()  # libère le verrou (session PostgreSQL fermée)


@pytest.fixture(scope="session", autouse=True)
def base_de_test_migree(execution_unique):
    """Migre la base de test jusqu'à la tête avant le premier test (AC-10), verrou déjà pris."""
    from tests.alembic_helpers import alembic_config_pour

    url_test = os.environ["TEST_DATABASE_URL"]
    try:
        command.upgrade(alembic_config_pour(url_test), "head")
    except OperationalError:
        pytest.exit(
            f"Base de test « {make_url(url_test).database} » injoignable ou absente. "
            "Elle est créée au premier démarrage d'un volume neuf : voir doc/runbook.md.",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )


@pytest.fixture(scope="session")
def engine():
    """Engine de l'application (get_engine), repassé au garde-fou avant usage (revue S3a, C2)."""
    from app.db import get_engine, get_session_factory

    moteur = get_engine()
    ensure_test_database_url(
        moteur.url.render_as_string(hide_password=False), url_application_originale()
    )
    yield moteur
    moteur.dispose()
    # Ne laisser en cache ni l'engine fermé, ni une fabrique de sessions liée à lui (revue PR S3a, I1).
    get_session_factory.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def table_temoin(engine):
    """Petite table réelle pour observer commit et rollback ; recréée à chaque test."""
    with engine.begin() as connexion:
        connexion.execute(text(f"DROP TABLE IF EXISTS {TABLE_TEMOIN}"))
        connexion.execute(text(f"CREATE TABLE {TABLE_TEMOIN} (valeur text NOT NULL)"))
    yield TABLE_TEMOIN
    with engine.begin() as connexion:
        connexion.execute(text(f"DROP TABLE IF EXISTS {TABLE_TEMOIN}"))


def _vider_les_tables(engine) -> None:
    """TRUNCATE des tables de Base.metadata PRÉSENTES en base.

    Si un test de migration a échoué sans revenir à la tête, l'erreur d'origine n'est pas masquée
    par un TRUNCATE sur une table absente. Les noms viennent du modèle (jamais d'une entrée
    utilisateur) et sont quotés par le dialecte.
    """
    from app.models import Base

    presentes = set(inspect(engine).get_table_names())
    tables = [table.name for table in Base.metadata.sorted_tables if table.name in presentes]
    if tables:
        quoter = engine.dialect.identifier_preparer.quote
        noms = ", ".join(quoter(nom) for nom in tables)
        with engine.begin() as connexion:
            connexion.execute(text(f"TRUNCATE {noms} RESTART IDENTITY CASCADE"))


@pytest.fixture
def base_vide(engine):
    """Vide les tables de l'application au début ET à la fin du test (FEATURE-001, T7 ; revue du
    plan, m6 ; revue de la PR, m2).

    - Au début : une exécution interrompue (Ctrl-C, conteneur tué) peut avoir laissé des lignes,
      que le démontage n'a jamais vidées ; sans ce nettoyage, le premier test qui compte les lignes
      échouait à tort.
    - À la fin : le test suivant, et toute fixture qui en dépend, trouvent une base vide.

    Pas « autouse » : seuls les tests qui touchent la base en dépendent (directement, ou par
    ``client``, ``session`` et ``compte``, qui s'installent donc APRÈS elle et sont démontées AVANT).
    """
    _vider_les_tables(engine)
    yield
    _vider_les_tables(engine)


@pytest.fixture
def session(engine, base_vide):
    """Session de la fabrique de l'application, pour tester repositories et services sans HTTP.

    Rien n'est validé automatiquement : un test qui veut prouver que la transaction reste valide
    appelle lui-même session.commit(). Au démontage : close() SEUL, qui annule la transaction en
    cours et rend toujours la connexion au pool ; base_vide, démontée après, vide les tables.

    Pas de rollback() explicite avant close() : après un test DÉJÀ en échec qui a continué d'écrire
    dans une transaction annulée, rollback() émet un SAWarning, érigé en erreur par
    filterwarnings = error ; close() n'était alors pas atteint, la connexion restait prise et
    d'autres tests échouaient (test_db.py, checkedout() != 0). close() seul n'émet pas cet
    avertissement. Constaté par mutation à l'étape 2 de FEATURE-001.
    """
    from app.db import get_session_factory

    ouverte = get_session_factory()()
    try:
        yield ouverte
    finally:
        ouverte.close()


# Compte de test créé par le service, puis VALIDÉ : les requêtes du client HTTP ouvrent leurs propres
# sessions et doivent le voir (FEATURE-001, étape 3a).
EMAIL_COMPTE = "etudiant@exemple.org"
MOT_DE_PASSE_COMPTE = "Mot-de-passe-du-compte-42"


@pytest.fixture
def compte(engine, base_vide):
    """Un compte existant ; renvoie (identifiant, e-mail, mot de passe en clair)."""
    from app.db import get_session_factory
    from app.services import accounts

    ouverte = get_session_factory()()
    try:
        from tests.comptes import inscrire_verifie

        # EVOL-001 : compte VÉRIFIÉ, sinon il n'accède à aucune route protégée.
        cree = inscrire_verifie(ouverte, EMAIL_COMPTE, MOT_DE_PASSE_COMPTE)
        ouverte.commit()
        return cree.id, EMAIL_COMPTE, MOT_DE_PASSE_COMPTE
    finally:
        ouverte.close()


@pytest.fixture
def client(engine, base_vide):
    """Client HTTP de test : appelle l'application sans serveur réel.

    Dépend de ``engine`` : l'engine de l'application est repassé au garde-fou avant toute requête
    qui touche la base (S3b ; principe de la revue S3a, C2). Dépend de ``base_vide`` : les tables
    sont vidées après le test (FEATURE-001, T7).
    Le bloc ``with`` déclenche les événements de démarrage et d'arrêt de l'application.
    """
    with TestClient(app) as test_client:
        yield test_client


# Port fermé sur la machine locale : refus de connexion immédiat et réel, sans DNS ni réseau (S3b).
URL_BASE_INJOIGNABLE = "postgresql+psycopg://sonde:sonde@127.0.0.1:1/injoignable_test"


@pytest.fixture
def engine_injoignable():
    """Engine avec les réglages de l'application (creer_engine), vers une base qui refuse la connexion."""
    from app.db import creer_engine

    moteur = creer_engine(URL_BASE_INJOIGNABLE)
    yield moteur
    moteur.dispose()


@pytest.fixture
def base_injoignable(engine_injoignable):
    """Remplace get_db par une session sur une base qui refuse la connexion (FEATURE-001, AC-16).

    Les tests de l'API qui l'utilisent ouvrent leur propre TestClient (sans la fixture client).
    """
    from sqlalchemy.orm import sessionmaker

    from app.db import get_db, session_scope

    def get_db_injoignable():
        yield from session_scope(sessionmaker(bind=engine_injoignable))

    app.dependency_overrides[get_db] = get_db_injoignable
    yield
    app.dependency_overrides.pop(get_db, None)


# Attente maximale d'une connexion du pool réduit de pool_epuise, en secondes : courte pour la suite.
DELAI_POOL_S = 0.2


@pytest.fixture
def pool_epuise(engine):
    """Remplace get_db par des sessions sur un pool RÉELLEMENT épuisé de la base de test (revue de la PR).

    Le moteur vise la même base que ``engine`` (déjà passé au garde-fou : base ``*_test``), avec un pool
    d'UNE connexion, sans dépassement, et une attente de DELAI_POOL_S. Cette unique connexion est
    occupée pendant le test : toute requête qui a besoin de la base attend, puis SQLAlchemy lève
    sqlalchemy.exc.TimeoutError, exactement comme quand les 5 + 10 connexions par défaut sont prises.
    La frontière transactionnelle reste la vraie (session_scope). Renvoie le moteur réduit.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db import get_db, session_scope

    moteur = create_engine(
        engine.url, pool_size=1, max_overflow=0, pool_timeout=DELAI_POOL_S, pool_pre_ping=True
    )
    occupee = moteur.connect()

    def get_db_pool_epuise():
        yield from session_scope(sessionmaker(bind=moteur))

    app.dependency_overrides[get_db] = get_db_pool_epuise
    try:
        yield moteur
    finally:
        app.dependency_overrides.pop(get_db, None)
        occupee.close()
        moteur.dispose()


@pytest.fixture
def jeton(compte):
    """Jeton d'accès valide du compte de test (S5 : create_access_token(str(id)), ADR-005)."""
    from app.security.tokens import create_access_token

    return create_access_token(str(compte[0]))
