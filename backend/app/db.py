"""Accès à la base : engine, sessions et frontière transactionnelle (cours, séance 4, p. 9 ; séance 3, p. 8).

- Rien n'est créé à l'import : l'engine naît au premier besoin (configuration paresseuse, EA-2).
- Une session par requête, injectée par la dépendance get_db (EA-1).
- get_db est le SEUL endroit du backend qui appelle commit() : la frontière transactionnelle est
  centralisée. Les repositories font flush() après une écriture, pour qu'une violation de contrainte
  apparaisse dans le service (et devienne une exception métier) plutôt qu'au commit.
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    # pool_pre_ping : une connexion morte (redémarrage de db) est détectée et remplacée.
    return create_engine(str(get_settings().database_url), pool_pre_ping=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Ouvre une session ; commit si tout réussit, rollback puis relance sinon ; ferme toujours."""
    session = factory()
    try:
        yield session
        session.commit()  # dans le try : un échec du commit est lui aussi suivi d'un rollback
    except Exception:  # pas BaseException : un GeneratorExit ne valide rien et ferme seulement
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    """Dépendance FastAPI : une session par requête, avec la frontière transactionnelle."""
    yield from session_scope(get_session_factory())
