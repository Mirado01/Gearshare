"""Repository de santé : détection réelle de la disponibilité de la base (S3b, EA-3).

Tout se passe sur de vraies connexions : la base de test, un port fermé, une connexion coupée
par PostgreSQL lui-même (pg_terminate_backend). Aucun mock.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.repositories.health import database_is_reachable


def test_depot_detecte_une_base_joignable(engine):
    # Given une session sur la base de test
    with Session(bind=engine) as session:
        # When on demande si la base est joignable
        # Then oui
        assert database_is_reachable(session) is True


def test_depot_signale_une_base_injoignable_sans_exception(engine_injoignable):
    # Given une session vers une base qui refuse la connexion
    session = Session(bind=engine_injoignable)
    try:
        # When on demande si la base est joignable
        joignable = database_is_reachable(session)
        # Then non, sans exception ; la frontière transactionnelle peut ensuite valider et fermer
        assert joignable is False
        session.commit()
        assert session.in_transaction() is False
    finally:
        session.close()


def test_depot_annule_la_transaction_si_la_connexion_est_coupee(engine):
    # Given une session dont la transaction a commencé sur la base de test...
    session = Session(bind=engine)
    try:
        pid = session.execute(text("SELECT pg_backend_pid()")).scalar_one()
        # ...et dont la connexion est coupée par PostgreSQL (ce pid seulement, base _test)
        with engine.connect() as autre:
            assert autre.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid}).scalar_one()

        # When on demande si la base est joignable
        joignable = database_is_reachable(session)

        # Then non, et la transaction a été annulée : le commit de get_db ne lève rien
        # (sans rollback() : PendingRollbackError, constaté par la sonde du reviewer)
        assert joignable is False
        session.commit()
        assert session.in_transaction() is False
    finally:
        session.close()


def test_depot_ne_masque_pas_une_erreur_qui_n_est_pas_une_indisponibilite(engine):
    # Given une session sur une base JOIGNABLE, dont la transaction est déjà en échec
    # à cause d'une requête invalide (erreur de programmation, pas une panne)
    with Session(bind=engine) as session:
        with pytest.raises(ProgrammingError):
            session.execute(text("SELECT * FROM table_qui_n_existe_pas"))

        # When on demande si la base est joignable
        # Then l'erreur remonte telle quelle : elle n'est pas transformée en « base indisponible »
        with pytest.raises(DBAPIError) as erreur:
            database_is_reachable(session)
        assert not isinstance(erreur.value, OperationalError)
        session.rollback()


def test_depot_ne_transforme_pas_une_erreur_de_fonctionnement_en_indisponibilite(engine, monkeypatch):
    # Given une VRAIE erreur de fonctionnement de PostgreSQL sur la base de test : une requête annulée
    # (QueryCanceled, 57014 ; la base reste disponible)
    with engine.connect() as connexion:
        connexion.execute(text("SET LOCAL statement_timeout = 50"))
        with pytest.raises(OperationalError) as reelle:
            connexion.execute(text("SELECT pg_sleep(1)"))
    assert reelle.value.orig.sqlstate == "57014"

    # ...relevée par le SELECT 1 du dépôt. Un SELECT 1 ne peut pas être annulé de façon fiable :
    # l'erreur réelle ci-dessus est relancée à sa place (seul le point de levée est substitué).
    with Session(bind=engine) as session:
        def execute(*args, **kwargs):
            raise reelle.value

        monkeypatch.setattr(session, "execute", execute)

        # When on demande si la base est joignable
        # Then l'erreur remonte telle quelle : pas d'état « degraded » pour une base disponible
        with pytest.raises(OperationalError) as remontee:
            database_is_reachable(session)
        assert remontee.value is reelle.value
