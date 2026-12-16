"""Session SQLAlchemy et frontière transactionnelle (EA-1), ciblage de la base de test (AC-10),
configuration paresseuse (EA-2). Tout se passe sur la vraie base de test, sans mock.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.orm import Session

from app.db import get_db

BACKEND = Path(__file__).resolve().parents[1]


class ExceptionTemoin(Exception):
    """Exception propre au test, pour vérifier que c'est bien elle qui remonte."""


def _valeurs(engine, table):
    """Lit la table par une NOUVELLE connexion : ne voit que ce qui a été validé."""
    with engine.connect() as connexion:
        return connexion.execute(text(f"SELECT valeur FROM {table} ORDER BY valeur")).scalars().all()


def test_session_valide_la_transaction_en_cas_de_succes(engine, table_temoin):
    # Given une table témoin vide et une session obtenue par la dépendance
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
    # Given une session dans laquelle une ligne a été insérée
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
    # Given une petite application dont les routes dépendent de get_db
    application = FastAPI()

    @application.post("/valide", status_code=201)
    def valide(session: Annotated[Session, Depends(get_db)]):
        session.execute(text(f"INSERT INTO {table_temoin} VALUES ('valide')"))
        return {}

    @application.post("/conflit")
    def conflit(session: Annotated[Session, Depends(get_db)]):
        session.execute(text(f"INSERT INTO {table_temoin} VALUES ('conflit')"))
        raise HTTPException(status_code=409, detail="conflit")

    with TestClient(application) as client:
        # When la route réussit
        reponse = client.post("/valide")
        # Then la ligne est déjà validée quand la réponse arrive
        assert reponse.status_code == 201
        assert _valeurs(engine, table_temoin) == ["valide"]

        # When la route lève une HTTPException
        reponse = client.post("/conflit")
        # Then l'exception atteint la dépendance : l'insertion est annulée
        assert reponse.status_code == 409
        assert _valeurs(engine, table_temoin) == ["valide"]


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


def _python(code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-W", "error", "-c", code],
        cwd=BACKEND,
        env=_sans_configuration(),
        capture_output=True,
        text=True,
        timeout=60,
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
