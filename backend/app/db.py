"""Accès à la base : engine, sessions et frontière transactionnelle (cours, séance 4, p. 9 ; séance 3, p. 8).

- Rien n'est créé à l'import : l'engine naît au premier besoin (configuration paresseuse, EA-2).
- Une session par requête, injectée par SessionDep (get_db, portée « function ») (EA-1).
- get_db est le SEUL endroit du backend qui appelle commit() : la frontière transactionnelle est
  centralisée. Les repositories font flush() après une écriture, pour qu'une violation de contrainte
  apparaisse dans le service (et devienne une exception métier) plutôt qu'au commit.
- Exception unique, documentée (EA-3, revue PR S3b, m3) : repositories/health.py appelle
  session.rollback() quand la base est injoignable, pour que le commit de get_db ne lève pas
  PendingRollbackError. Ce rollback annule TOUTE l'unité de travail de la requête : ne pas appeler
  database_is_reachable() dans une route qui écrit (la connexion serait de toute façon perdue).
"""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


# Délai de la tentative de connexion TCP à PostgreSQL, en secondes (S3b-D3, ADR-004). 2 est le minimum
# accepté par psycopg. Sans lui, une adresse muette bloque 130 s (défaut de psycopg 3.3).
# Limites : ne borne NI la résolution DNS du nom de la base (faite avant la tentative), NI une requête
# sur une connexion déjà établie vers une base figée. Il s'applique à CHAQUE adresse résolue : si le nom
# résout vers N adresses, l'attente peut atteindre 2 s × N. Ce n'est pas une durée maximale absolue.
DELAI_CONNEXION_S = 2


def creer_engine(url: str) -> Engine:
    """Engine avec les réglages de connexion de l'application (utilisé aussi par les tests)."""
    # pool_pre_ping : une connexion morte (redémarrage de db) est détectée et remplacée.
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": DELAI_CONNEXION_S})


@lru_cache
def get_engine() -> Engine:
    return creer_engine(str(get_settings().database_url))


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


# Session à utiliser dans TOUTES les routes : `def route(session: SessionDep): ...`
# scope="function" : la sortie de get_db (donc le commit) s'exécute AVANT l'envoi de la réponse.
# Avec la portée par défaut ("request") de FastAPI 0.168.1, elle s'exécute après : un commit qui échoue
# laisserait partir un 201 pour une écriture annulée (revue PR S3a, C1 ; constaté par
# test_echec_du_commit_ne_renvoie_pas_de_succes). Ne pas écrire Depends(get_db) directement.
SessionDep = Annotated[Session, Depends(get_db, scope="function")]
