"""Migrations Alembic : réversibilité (AC-9), une seule tête (critère complémentaire de SOCLE-S3a),
garde-fou appliqué avant toute opération (AC-10, correction 3 de notre relecture).
"""

import os

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from tests import db_guard
from tests.alembic_helpers import alembic_config_pour
from tests.db_guard import UnsafeTestDatabase


def test_migrations_aller_retour(engine):
    # Given la base de test migrée jusqu'à la tête
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    tete = ScriptDirectory.from_config(config).get_current_head()

    try:
        # When toutes les migrations sont défaites
        command.downgrade(config, "base")

        # Then plus aucune version enregistrée, et aucune table hors alembic_version
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT count(*) FROM alembic_version")).scalar_one() == 0
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    finally:
        # When elles sont réappliquées (même si une assertion a échoué : la suite reste utilisable)
        command.upgrade(config, "head")

    # Then la base est de nouveau à la tête du script
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == tete


def test_une_seule_tete_de_migration():
    # Given le répertoire des migrations
    script = ScriptDirectory.from_config(alembic_config_pour(os.environ["TEST_DATABASE_URL"]))

    # When / Then il n'a qu'une tête (pas de branches divergentes)
    assert len(script.get_heads()) == 1


@pytest.mark.parametrize(
    "url",
    [
        # base de l'application : suffixe _test absent
        "postgresql+psycopg://demo:demo@db:5432/gearshare",
        # suffixe correct, mais même base que l'URL d'origine de l'application (voir ci-dessous)
        "postgresql+psycopg://demo:autre@db:5432/commune_test",
    ],
)
def test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test(monkeypatch, url):
    # Given une URL d'application d'origine connue (état d'entrée, pas un mock du garde-fou)
    monkeypatch.setattr(
        db_guard, "_url_application_originale", "postgresql+psycopg://demo:demo@db/commune_test"
    )

    # When / Then la configuration Alembic est refusée avant d'être construite
    with pytest.raises(UnsafeTestDatabase):
        alembic_config_pour(url)
