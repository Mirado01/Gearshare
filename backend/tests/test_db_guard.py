"""Garde-fou de la base de test (AC-10 ; critère complémentaire de SOCLE-S3a)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.db_guard import UnsafeTestDatabase, ensure_test_database_url

BACKEND = Path(__file__).resolve().parents[1]
# URL de démonstration (aucune base réelle n'est contactée par ces tests, sauf indication).
URL_APPLICATION = "postgresql+psycopg://demo:demo@db:5432/gearshare"


@pytest.mark.parametrize(
    "nom_base",
    [
        "gearshare",  # la base de l'application elle-même
        "gearshare_test_old",  # « _test » présent mais pas en suffixe
        "test_gearshare",  # préfixe au lieu de suffixe
    ],
)
def test_garde_fou_refuse_une_base_sans_suffixe_test(nom_base):
    # Given une URL dont le nom de base ne se termine pas par _test
    url = f"postgresql+psycopg://demo:demo@db:5432/{nom_base}"

    # When / Then le garde-fou la refuse
    with pytest.raises(UnsafeTestDatabase, match="ne se termine pas par"):
        ensure_test_database_url(url)


@pytest.mark.parametrize("app_url", [None, URL_APPLICATION])
def test_garde_fou_accepte_une_base_de_test(app_url):
    # Given une URL de base de test, avec ou sans URL d'application connue
    url = "postgresql+psycopg://demo:demo@db:5432/gearshare_test"

    # When le garde-fou la vérifie
    resultat = ensure_test_database_url(url, app_url)

    # Then il la renvoie, analysée
    assert resultat.database == "gearshare_test"
    assert resultat.host == "db"


def test_garde_fou_refuse_l_url_de_l_application():
    # Given deux URL qui finissent toutes deux par _test et désignent la même base
    # (même hôte, même port — implicite d'un côté —, même nom), avec des mots de passe différents
    url_test = "postgresql+psycopg://demo:autre-mot-de-passe@db:5432/commune_test"
    url_application = "postgresql+psycopg://demo:demo@db/commune_test"

    # When / Then le garde-fou refuse : ce serait la base de l'application
    with pytest.raises(UnsafeTestDatabase, match="application"):
        ensure_test_database_url(url_test, url_application)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://demo:demo@db:5432",  # aucun nom de base
        "pas une url",  # chaîne illisible
    ],
)
def test_garde_fou_refuse_une_url_sans_base_ou_illisible(url):
    # Given une URL inutilisable
    # When / Then le garde-fou lève son exception, pas une erreur de bibliothèque
    with pytest.raises(UnsafeTestDatabase):
        ensure_test_database_url(url)


@pytest.mark.parametrize(
    ("variables", "motif"),
    [
        # base de l'application : suffixe _test absent
        ({"TEST_DATABASE_URL": URL_APPLICATION}, "ne se termine pas par"),
        # suffixe correct, mais même base que DATABASE_URL (port implicite d'un côté) : câblage
        # réel de pytest_configure, qui doit transmettre DATABASE_URL au garde-fou (2e revue, I-a)
        (
            {
                "TEST_DATABASE_URL": "postgresql+psycopg://demo:x@db:5432/commune_test",
                "DATABASE_URL": "postgresql+psycopg://demo:y@db/commune_test",
            },
            "aussi la base de l'application",
        ),
        # aucune URL de test
        ({"TEST_DATABASE_URL": None}, "TEST_DATABASE_URL est absente"),
    ],
    ids=["suffixe_absent", "meme_base_que_l_application", "url_de_test_absente"],
)
def test_la_suite_refuse_une_base_qui_n_est_pas_de_test(variables, motif):
    # Given un environnement où l'URL de test n'est pas sûre (aucune base n'est contactée :
    # le garde-fou refuse avant toute connexion)
    env = dict(os.environ)
    for nom, valeur in variables.items():
        if valeur is None:
            env.pop(nom, None)
        else:
            env[nom] = valeur

    # When pytest est lancé (sur un fichier de test rapide, dans un autre processus)
    resultat = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_health.py", "-p", "no:cacheprovider"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    sortie = resultat.stdout + resultat.stderr

    # Then la suite s'arrête avant le premier test, avec le code d'usage et le motif du refus
    assert resultat.returncode == pytest.ExitCode.USAGE_ERROR, sortie
    assert "Base de test refusée" in sortie
    assert motif in sortie
    assert "passed" not in sortie
