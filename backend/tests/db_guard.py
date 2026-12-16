"""Garde-fou de la suite de tests : elle ne doit viser qu'une base de test (AC-10).

Les messages ne contiennent jamais l'URL complète (elle contient un mot de passe) :
seulement le nom de la base.
"""

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

SUFFIXE_BASE_DE_TEST = "_test"
PORT_POSTGRES_PAR_DEFAUT = 5432


class UnsafeTestDatabase(Exception):
    """L'URL fournie pour les tests ne désigne pas une base de test sûre."""


# DATABASE_URL telle qu'elle était AVANT que le conftest la remplace par l'URL de test :
# les vérifications ultérieures (engine, Alembic) comparent toujours à la vraie base de l'application.
_url_application_originale: str | None = None


def memoriser_url_application(url: str | None) -> None:
    global _url_application_originale
    _url_application_originale = url


def url_application_originale() -> str | None:
    return _url_application_originale


def _analyser(url: str, nom_variable: str) -> URL:
    try:
        return make_url(url)
    except ArgumentError:
        raise UnsafeTestDatabase(f"{nom_variable} illisible (URL SQLAlchemy attendue).") from None


def _meme_base(a: URL, b: URL) -> bool:
    """Même serveur et même base ; l'utilisateur et le mot de passe ne comptent pas."""
    return (
        a.host == b.host
        and (a.port or PORT_POSTGRES_PAR_DEFAUT) == (b.port or PORT_POSTGRES_PAR_DEFAUT)
        and a.database == b.database
    )


def ensure_test_database_url(test_url: str, app_url: str | None = None) -> URL:
    """Renvoie l'URL de test analysée, ou lève UnsafeTestDatabase si elle n'est pas sûre."""
    url = _analyser(test_url, "TEST_DATABASE_URL")
    if not url.database:
        raise UnsafeTestDatabase("TEST_DATABASE_URL ne contient aucun nom de base.")
    if not url.database.endswith(SUFFIXE_BASE_DE_TEST):
        raise UnsafeTestDatabase(
            f"la base « {url.database} » ne se termine pas par « {SUFFIXE_BASE_DE_TEST} »."
        )
    if app_url and _meme_base(url, _analyser(app_url, "DATABASE_URL")):
        raise UnsafeTestDatabase(
            f"la base « {url.database} » est aussi la base de l'application (DATABASE_URL)."
        )
    return url
