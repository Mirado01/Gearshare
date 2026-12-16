"""Configuration explicite (AC-4, partie DATABASE_URL ; critères complémentaires de SOCLE-S3a).

Les tests construisent Settings() directement, et vident le cache de get_settings()
avant et après chaque test : une valeur posée ici ne doit jamais fuir vers les tests
qui utilisent la base (revue du plan S3a, point C2).
"""

import pytest
from pydantic import ValidationError

from app import check_config
from app.config import Settings, get_settings

URL_VALIDE = "postgresql+psycopg://demo:demo@db:5432/gearshare_test"


@pytest.fixture(autouse=True)
def caches_vides():
    # Seul get_settings : ces tests ne créent jamais d'engine. Vider aussi get_engine ferait naître
    # un second engine, jamais libéré, à côté de la fixture « engine » (revue PR S3a, I1).
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _variables_en_erreur(erreur: ValidationError) -> set:
    return {e["loc"][0] for e in erreur.errors()}


def test_config_database_url_absente_est_signalee(monkeypatch):
    # Given aucune variable DATABASE_URL
    monkeypatch.delenv("DATABASE_URL", raising=False)

    # When la configuration est construite
    with pytest.raises(ValidationError) as erreur:
        Settings()

    # Then l'erreur nomme la variable
    assert _variables_en_erreur(erreur.value) == {"DATABASE_URL"}


@pytest.mark.parametrize(
    "url",
    [
        "pas-une-url",  # pas une URL du tout
        "postgresql+psycopg://demo:demo@db:5432",  # aucun nom de base (revue PR S3a, M5)
    ],
)
def test_config_database_url_invalide_est_signalee(monkeypatch, url):
    # Given une DATABASE_URL inutilisable
    monkeypatch.setenv("DATABASE_URL", url)

    # When / Then
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {"DATABASE_URL"}


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://demo:demo@db:5432/gearshare",  # pilote par défaut : psycopg2, non installé
        "postgresql+psycopg2://demo:demo@db:5432/gearshare",  # psycopg2 explicite
    ],
)
def test_config_database_url_mauvais_pilote_est_signalee(monkeypatch, url):
    # Given une URL PostgreSQL bien formée, mais pour un pilote que l'application n'a pas
    monkeypatch.setenv("DATABASE_URL", url)

    # When / Then elle est refusée comme mal formée
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {"DATABASE_URL"}


def test_check_config_affiche_la_variable_sans_trace_de_pile(monkeypatch, capsys):
    # Given aucune variable DATABASE_URL
    monkeypatch.delenv("DATABASE_URL", raising=False)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 1, une ligne qui nomme la variable, pas de trace de pile
    sortie = capsys.readouterr()
    lignes = sortie.err.strip().splitlines()
    assert code == 1
    assert lignes == ["Configuration invalide : DATABASE_URL — champ obligatoire"]
    assert "Traceback" not in sortie.out + sortie.err


@pytest.mark.parametrize(
    "url",
    [
        # branche « value_error » : notre validateur (mauvais pilote)
        "postgresql+psycopg2://demo:temoin-secret@db:5432/gearshare",
        # branche « value_error », autre message : nom de base absent
        "postgresql+psycopg://demo:temoin-secret@db:5432",
        # branche générique : URL mal formée (port invalide) — 2e revue, I-b
        "postgresql+psycopg://demo:temoin-secret@db:abc/gearshare",
    ],
    ids=["mauvais_pilote", "sans_nom_de_base", "mal_formee"],
)
def test_check_config_n_affiche_pas_la_valeur_recue(monkeypatch, capsys, url):
    # Given une URL refusée qui contient un mot de passe témoin
    monkeypatch.setenv("DATABASE_URL", url)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then la variable est nommée, mais ni le mot de passe ni l'URL n'apparaissent
    sortie = capsys.readouterr()
    assert code == 1
    assert "DATABASE_URL" in sortie.err
    assert "temoin-secret" not in sortie.out + sortie.err
    assert "@db" not in sortie.out + sortie.err


def test_check_config_accepte_une_configuration_valide(monkeypatch, capsys):
    # Given une DATABASE_URL valide
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 0 et rien sur la sortie d'erreur
    assert code == 0
    assert capsys.readouterr().err == ""
