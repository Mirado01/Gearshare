"""Table login_throttle (SEC-002, étape 1 ; AC-9) : la base refuse seule un compteur hors bornes."""

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

INSERER = text(
    "INSERT INTO login_throttle (email_key, failures, window_started_at, locked_until) "
    "VALUES (:cle, :echecs, now(), :verrou)"
)


def _inserer(engine, cle="a@exemple.org", echecs=1, verrou=None):
    with engine.begin() as c:
        c.execute(INSERER, {"cle": cle, "echecs": echecs, "verrou": verrou})


def _refus(engine, contrainte, sqlstate, **valeurs):
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, **valeurs)
    assert erreur.value.orig.sqlstate == sqlstate
    assert erreur.value.orig.diag.constraint_name == contrainte


def test_colonnes(engine):
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("login_throttle")}
    assert set(colonnes) == {"email_key", "failures", "window_started_at", "locked_until"}
    assert [n for n, c in colonnes.items() if c["nullable"]] == ["locked_until"]


@pytest.mark.parametrize("echecs", [0, 5])
def test_bornes_acceptees(engine, base_vide, echecs):
    _inserer(engine, echecs=echecs)


@pytest.mark.parametrize("echecs", [-1, 6])
def test_echecs_hors_bornes_refuses(engine, base_vide, echecs):
    _refus(engine, "ck_login_throttle_echecs_bornes", "23514", echecs=echecs)


def test_verrou_sans_limite_atteinte_refuse(engine, base_vide):
    # Given 4 échecs, When un verrou est posé, Then la base refuse (un verrou n'existe qu'à 5 échecs)
    _refus(engine, "ck_login_throttle_verrou_si_limite_atteinte", "23514", echecs=4, verrou="2030-01-01T12:00:00Z")


def test_verrou_a_la_limite_accepte(engine, base_vide):
    _inserer(engine, echecs=5, verrou="2030-01-01T12:00:00Z")


def test_une_seule_ligne_par_adresse(engine, base_vide):
    _inserer(engine)
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine)
    assert erreur.value.orig.sqlstate == "23505"
