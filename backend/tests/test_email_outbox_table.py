"""Table email_outbox (EVOL-002, étape 1 ; AC-3, AC-11).

Écritures SQL directes : la base refuse seule un type ou un statut inconnu, un nombre d'essais hors
bornes, un état incohérent ou un doublon, même si le code Python se trompait (CLAUDE.md).
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

INSTANT = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
INSERER = text(
    "INSERT INTO email_outbox (kind, reservation_id, status, attempts, next_attempt_at, lease_until, sent_at) "
    "VALUES (:kind, :res, :status, :attempts, :due, :bail, :envoi)"
)


@pytest.fixture
def reservation_sql(engine, base_vide):
    """Une réservation minimale (propriétaire, emprunteur, objet), écrite en SQL."""
    with engine.begin() as c:
        p = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")).scalar_one()
        e = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('e@exemple.org','x') RETURNING id")).scalar_one()
        o = c.execute(
            text("INSERT INTO items (owner_id, title, description) VALUES (:p, 'Perceuse', 'Deux batteries.') RETURNING id"),
            {"p": p},
        ).scalar_one()
        return c.execute(
            text("INSERT INTO reservations (item_id, borrower_id, start_date, end_date) "
                 "VALUES (:o, :e, '2030-01-10', '2030-01-12') RETURNING id"),
            {"o": o, "e": e},
        ).scalar_one()


def _inserer(engine, reservation, kind="confirmation_emprunteur", status="en_attente", attempts=0,
             bail=None, envoi=None):
    with engine.begin() as c:
        c.execute(INSERER, {"kind": kind, "res": reservation, "status": status, "attempts": attempts,
                            "due": INSTANT, "bail": bail, "envoi": envoi})


def _refus(engine, contrainte, sqlstate, reservation, **valeurs):
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, reservation, **valeurs)
    assert erreur.value.orig.sqlstate == sqlstate
    assert erreur.value.orig.diag.constraint_name == contrainte


def test_colonnes(engine):
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("email_outbox")}
    assert set(colonnes) == {
        "id", "kind", "reservation_id", "status", "attempts", "next_attempt_at", "lease_until", "sent_at", "created_at",
    }
    assert {n for n, c in colonnes.items() if c["nullable"]} == {"lease_until", "sent_at"}


def test_index_partiel_des_lignes_dues(engine):
    index = {i["name"]: i for i in inspect(engine).get_indexes("email_outbox")}
    assert index["ix_email_outbox_dues"]["column_names"] == ["next_attempt_at"]


def test_valeurs_nominales_acceptees(engine, reservation_sql):
    # Given / When une ligne en attente avec bail, puis une ligne envoyée sans bail
    _inserer(engine, reservation_sql, bail=INSTANT)
    _inserer(engine, reservation_sql, kind="confirmation_proprietaire", status="envoye", attempts=5, envoi=INSTANT)
    # Then les valeurs par défaut sont posées par la base
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM email_outbox WHERE created_at IS NOT NULL")).scalar_one() == 2


def test_type_inconnu_refuse(engine, reservation_sql):
    _refus(engine, "ck_email_outbox_type_connu", "23514", reservation_sql, kind="rappel")


def test_statut_inconnu_refuse(engine, reservation_sql):
    _refus(engine, "ck_email_outbox_statut_connu", "23514", reservation_sql, status="perdu")


@pytest.mark.parametrize("attempts", [-1, 6], ids=["negatif", "au_dela_de_cinq"])
def test_essais_bornes(engine, reservation_sql, attempts):
    _refus(engine, "ck_email_outbox_essais_bornes", "23514", reservation_sql, attempts=attempts)


@pytest.mark.parametrize(
    "status, envoi", [("envoye", None), ("en_attente", INSTANT), ("abandonne", INSTANT)],
    ids=["envoye_sans_date", "en_attente_avec_date", "abandonne_avec_date"],
)
def test_date_d_envoi_si_et_seulement_si_envoye(engine, reservation_sql, status, envoi):
    _refus(engine, "ck_email_outbox_date_si_envoye", "23514", reservation_sql, status=status, envoi=envoi)


@pytest.mark.parametrize("status, envoi", [("envoye", INSTANT), ("abandonne", None)], ids=["envoye", "abandonne"])
def test_bail_seulement_en_attente(engine, reservation_sql, status, envoi):
    _refus(engine, "ck_email_outbox_bail_si_en_attente", "23514", reservation_sql, status=status, envoi=envoi,
           bail=INSTANT)


def test_doublon_refuse(engine, reservation_sql):
    """AC-3 : une seule notification d'un type donné par réservation."""
    _inserer(engine, reservation_sql)
    _refus(engine, "uq_email_outbox_reservation_id", "23505", reservation_sql)


def test_reservation_inexistante_refusee(engine, base_vide):
    _refus(engine, "fk_email_outbox_reservation_id_reservations", "23503", 999)
