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
from sqlalchemy.exc import OperationalError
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
    # hide_parameters : le texte d'une erreur SQL ne contient jamais les paramètres de la requête
    # (e-mail, haché de mot de passe...). Sans lui, la trace d'une 500 ordinaire, journalisée par le
    # serveur, les contiendrait en clair (revue ciblée du 2026-12-17, I2).
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": DELAI_CONNEXION_S},
    )


def est_indisponibilite(exc: OperationalError) -> bool:
    """Vrai si l'OperationalError signale une base réellement INDISPONIBLE (→ 503) ; faux pour une
    erreur de fonctionnement d'une base disponible (→ 500 ordinaire).

    Décision de l'équipe du 2026-12-17 (réserve d'ADR-004), fondée sur un diagnostic réel avec notre
    pilote (psycopg 3.3.10, libpq 18, SQLAlchemy 2.0.59, PostgreSQL 17.12) :
    - connexion perdue en cours de session (arrêt du serveur, pg_terminate_backend, plantage) :
      SQLAlchemy marque connection_invalidated, d'après l'état réel de la connexion psycopg
      (fermée ou cassée), pas d'après un message ;
    - connexion impossible (refus, nom inconnu, délai dépassé, serveur en démarrage ou en arrêt,
      trop de connexions) : psycopg lève l'erreur SANS SQLSTATE, même quand le serveur en a envoyé
      un (57P03, 53300). Une règle « classe SQLSTATE 08 » ne reconnaîtrait donc aucun de ces cas.
    - à l'inverse, une base joignable qui refuse une requête (verrou mortel 40P01, annulation 57014,
      sérialisation 40001, verrou indisponible 55P03) envoie toujours un SQLSTATE et ne perd pas la
      connexion : ce n'est pas une indisponibilité.
    Le texte des messages n'est JAMAIS analysé.
    Limites connues : une erreur de configuration à la connexion (mot de passe, base absente) arrive
    elle aussi sans SQLSTATE et donne 503 ; si une future version de psycopg exposait le SQLSTATE du
    serveur à la connexion, ces refus du serveur passeraient en 500. Les tests sur un port fermé ne
    le détecteraient PAS (l'erreur y vient du client, sans serveur) : c'est le test
    test_refus_du_serveur_a_la_connexion_renvoie_503 (base absente sur le serveur de test) qui le
    signale.
    """
    if exc.connection_invalidated:
        return True
    return getattr(exc.orig, "sqlstate", None) is None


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
