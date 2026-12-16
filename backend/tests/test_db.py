"""Session SQLAlchemy et frontière transactionnelle (EA-1), ciblage de la base de test (AC-10),
configuration paresseuse (EA-2). Tout se passe sur la vraie base de test, sans mock.
"""

import os
import subprocess
import sys
from pathlib import Path
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text

from app.db import SessionDep, get_db, get_engine

BACKEND = Path(__file__).resolve().parents[1]


class ExceptionTemoin(Exception):
    """Exception propre au test, pour vérifier que c'est bien elle qui remonte."""


def _valeurs(engine, table):
    """Lit la table par une NOUVELLE connexion : ne voit que ce qui a été validé."""
    with engine.connect() as connexion:
        return connexion.execute(text(f"SELECT valeur FROM {table} ORDER BY valeur")).scalars().all()


def test_session_valide_la_transaction_en_cas_de_succes(engine, table_temoin):
    # Given une table témoin vide et une session obtenue par la dépendance (même engine que la fixture)
    assert get_engine() is engine
    generateur = get_db()
    session = next(generateur)

    # When une ligne est insérée et la requête se termine normalement
    session.execute(text(f"INSERT INTO {table_temoin} VALUES ('validee')"))
    with pytest.raises(StopIteration):
        next(generateur)

    # Then la ligne est visible ailleurs, et la connexion est rendue au pool
    assert _valeurs(engine, table_temoin) == ["validee"]
    assert engine.pool.checkedout() == 0


def test_session_annule_la_transaction_en_cas_d_exception(engine, table_temoin):
    # Given une session dans laquelle une ligne a été insérée (même engine que la fixture)
    assert get_engine() is engine
    generateur = get_db()
    session = next(generateur)
    session.execute(text(f"INSERT INTO {table_temoin} VALUES ('annulee')"))

    # When une exception remonte pendant la requête
    with pytest.raises(ExceptionTemoin):
        generateur.throw(ExceptionTemoin())

    # Then c'est cette exception qui remonte, rien n'est enregistré, et la connexion est rendue
    assert _valeurs(engine, table_temoin) == []
    assert engine.pool.checkedout() == 0


def test_route_fastapi_valide_ou_annule_selon_la_reponse(engine, table_temoin):
    # Given une petite application dont les routes reçoivent la session par SessionDep
    application = FastAPI()

    @application.post("/valide", status_code=201)
    def valide(session: SessionDep):
        session.execute(text(f"INSERT INTO {table_temoin} VALUES ('valide')"))
        return {}

    @application.post("/conflit")
    def conflit(session: SessionDep):
        session.execute(text(f"INSERT INTO {table_temoin} VALUES ('conflit')"))
        raise HTTPException(status_code=409, detail="conflit")

    with TestClient(application) as client:
        # When la route réussit
        reponse = client.post("/valide")
        # Then la ligne est validée
        # (TestClient attend la fin de tout l'appel : ce test ne dit PAS si le commit précède
        #  la réponse ; c'est test_echec_du_commit_ne_renvoie_pas_de_succes qui le montre)
        assert reponse.status_code == 201
        assert _valeurs(engine, table_temoin) == ["valide"]

        # When la route lève une HTTPException
        reponse = client.post("/conflit")
        # Then l'exception atteint la dépendance : l'insertion est annulée
        assert reponse.status_code == 409
        assert _valeurs(engine, table_temoin) == ["valide"]


@pytest.fixture
def table_unicite_differee(engine):
    """Table réelle dont la contrainte UNIQUE n'est vérifiée qu'au COMMIT (DEFERRABLE INITIALLY DEFERRED)."""
    nom = "temoin_unicite_differee"  # constante du test, jamais une entrée utilisateur
    with engine.begin() as connexion:
        connexion.execute(text(f"DROP TABLE IF EXISTS {nom}"))
        connexion.execute(
            text(
                f"CREATE TABLE {nom} (valeur text NOT NULL, "
                f"CONSTRAINT uq_{nom}_valeur UNIQUE (valeur) DEFERRABLE INITIALLY DEFERRED)"
            )
        )
    yield nom
    with engine.begin() as connexion:
        connexion.execute(text(f"DROP TABLE IF EXISTS {nom}"))


def test_echec_du_commit_ne_renvoie_pas_de_succes(engine, table_unicite_differee):
    # Given une route qui écrit un doublon : rien n'échoue avant le commit (contrainte différée)
    application = FastAPI()

    @application.post("/doublon", status_code=201)
    def doublon(session: SessionDep):
        session.execute(text(f"INSERT INTO {table_unicite_differee} VALUES ('a'), ('a')"))
        return {}

    # When la requête est traitée et que le commit échoue
    with TestClient(application, raise_server_exceptions=False) as client:
        reponse = client.post("/doublon")

    # Then le client ne reçoit pas un succès pour une écriture non validée, et rien n'est enregistré
    # (revue PR S3a, C1 : avec la portée par défaut, la réponse 201 partait avant le commit)
    assert reponse.status_code == 500
    assert _valeurs(engine, table_unicite_differee) == []


def test_la_session_de_l_application_vise_la_base_de_test():
    # Given la suite de tests (DATABASE_URL remplacée par le conftest)
    attendu = make_url(os.environ["TEST_DATABASE_URL"]).database

    # When l'application ouvre une session par son chemin normal (get_db)
    generateur = get_db()
    session = next(generateur)
    base = session.execute(text("SELECT current_database()")).scalar_one()
    generateur.close()

    # Then c'est la base de test
    assert base == attendu
    assert base.endswith("_test")


def _sans_configuration() -> dict:
    """Copie de l'environnement SANS DATABASE_URL ni TEST_DATABASE_URL."""
    return {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "TEST_DATABASE_URL")}


def _python(code: str, timeout: float = 60, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-W", "error", "-c", code],
        cwd=BACKEND,
        env=_sans_configuration() if env is None else env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def test_import_de_l_application_sans_configuration():
    # Given un environnement sans configuration
    # When un autre processus importe seulement l'application
    resultat = _python("import app.main")

    # Then l'import réussit sans rien signaler
    assert resultat.returncode == 0, resultat.stderr
    assert resultat.stderr == ""


def test_creation_du_client_de_test_sans_configuration():
    # Given un environnement sans configuration
    # When un autre processus crée TestClient(app) et entre dans son contexte, sans requête HTTP
    resultat = _python(
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "from app.config import get_settings\n"
        "from app.db import get_engine\n"
        "with TestClient(app):\n"
        "    pass\n"
        "print(get_settings.cache_info().currsize, get_engine.cache_info().currsize)\n"
    )

    # Then ni configuration lue, ni engine (donc ni connexion) créé
    assert resultat.returncode == 0, resultat.stderr
    assert resultat.stderr == ""
    assert resultat.stdout.strip() == "0 0"


# Adresse réservée à la documentation (RFC 5737) : jamais attribuée sur un vrai réseau, elle ne répond pas.
URL_BASE_MUETTE = "postgresql+psycopg://sonde:sonde@192.0.2.1:5432/sonde_test"


def test_connexion_a_un_hote_muet_echoue_en_temps_borne():
    """S3b-D3 : la tentative de connexion TCP de l'engine de l'application est bornée (2 s).

    Ce test prouve cela, et seulement cela : ni une résolution DNS bloquée, ni une requête sur une
    connexion déjà établie vers une base figée ne sont bornées (fiche SOCLE-S3b, § 7).
    Sous-processus : sans délai (130 s par défaut dans psycopg), le test échoue proprement à 15 s
    au lieu de bloquer la suite. La durée est mesurée DANS le sous-processus.

    Revue PR S3b, I2 : le test exige que l'erreur d'origine soit psycopg.errors.ConnectionTimeout
    (vérification par la classe, constatée sur psycopg 3.3.10), pas seulement un échec rapide. Sur un
    réseau qui REFUSE l'adresse au lieu de l'ignorer, psycopg lève un simple OperationalError : le
    test échoue alors explicitement au lieu de passer sans rien prouver (pas de faux vert).
    """
    # Given l'application configurée vers une base dont l'adresse ne répond pas, dans un environnement
    # sans variable PG* héritée : psycopg lit par exemple PGCONNECT_TIMEOUT, qui pourrait faire passer le
    # test même si l'application ne fixait aucun délai (seconde revue PR S3b, m-b)
    env = {
        **{k: v for k, v in _sans_configuration().items() if not k.startswith("PG")},
        "DATABASE_URL": URL_BASE_MUETTE,
    }
    code = (
        "import time\n"
        "import psycopg.errors\n"
        "from sqlalchemy.exc import OperationalError\n"
        "from app.db import get_engine\n"
        "moteur = get_engine()\n"
        "debut = time.monotonic()\n"
        "try:\n"
        "    moteur.connect()\n"
        "except OperationalError as erreur:\n"
        "    origine = erreur.orig\n"
        "    print(isinstance(origine, psycopg.errors.ConnectionTimeout))\n"
        "    print(f'{type(origine).__module__}.{type(origine).__qualname__}')\n"
        "    print(f'{time.monotonic() - debut:.2f}')\n"
        "else:\n"
        "    print('connecte')\n"
    )

    # When l'engine de l'application tente de se connecter
    try:
        resultat = _python(code, timeout=15, env=env)
    except subprocess.TimeoutExpired:
        pytest.fail("connexion toujours en attente après 15 s : le délai de connexion n'est pas borné")

    # Then la tentative échoue PAR EXPIRATION DU DÉLAI (ConnectionTimeout), en moins de 5 s
    assert resultat.returncode == 0, resultat.stderr
    # Une connexion réussie ne prouve rien : l'adresse n'est pas muette (seconde revue PR S3b, m-a)
    assert "connecte" not in resultat.stdout, (
        "connexion établie : l'adresse de test n'est pas muette, le délai de connexion ne peut pas être vérifié"
    )
    est_un_timeout, classe, duree = resultat.stdout.split()
    assert est_un_timeout == "True", (
        f"erreur d'origine {classe} au lieu de psycopg.errors.ConnectionTimeout : "
        "l'adresse a-t-elle été refusée par le réseau au lieu d'être ignorée ?"
    )
    assert float(duree) < 5
