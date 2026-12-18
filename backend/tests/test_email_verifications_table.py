"""Table email_verifications et colonne users.email_verified_at (EVOL-001, étape 1 ; AC-14, AC-15).

Écritures SQL directes : la base refuse seule un compteur hors bornes, une expiration incohérente ou
une seconde ligne pour un même compte, même si le code Python se trompait (CLAUDE.md).
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

ENVOI = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
INSERER = text(
    "INSERT INTO email_verifications (user_id, code_hash, expires_at, attempts, sent_at) "
    "VALUES (:u, 'h', :exp, :att, :env)"
)


@pytest.fixture
def compte_sql(engine, base_vide):
    with engine.begin() as c:
        return c.execute(text("INSERT INTO users (email, password_hash) VALUES ('a@exemple.org','x') RETURNING id")).scalar_one()


def _inserer(engine, compte, attempts=0, expires_at=ENVOI + timedelta(minutes=10)):
    with engine.begin() as c:
        c.execute(INSERER, {"u": compte, "exp": expires_at, "att": attempts, "env": ENVOI})


def _refus(engine, contrainte, sqlstate, **valeurs):
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, **valeurs)
    assert erreur.value.orig.sqlstate == sqlstate
    assert erreur.value.orig.diag.constraint_name == contrainte


def test_colonnes(engine):
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("email_verifications")}
    assert set(colonnes) == {"user_id", "code_hash", "expires_at", "attempts", "sent_at"}
    assert [n for n, c in colonnes.items() if c["nullable"]] == []
    comptes = {c["name"]: c for c in inspect(engine).get_columns("users")}
    assert comptes["email_verified_at"]["nullable"] is True


def test_nouveau_compte_sql_non_verifie(engine, compte_sql):
    # Given un compte inséré sans date de vérification ; Then il est non vérifié (NULL)
    with engine.connect() as c:
        assert c.execute(text("SELECT email_verified_at FROM users WHERE id = :i"), {"i": compte_sql}).scalar_one() is None


@pytest.mark.parametrize("attempts", [-1, 6], ids=["negatif", "au_dela_de_cinq"])
def test_tentatives_bornees_par_check(engine, compte_sql, attempts):
    _refus(engine, "ck_email_verifications_tentatives_bornees", "23514", compte=compte_sql, attempts=attempts)


def test_tentatives_limites_acceptees(engine, compte_sql):
    _inserer(engine, compte_sql, attempts=5)


def test_expiration_apres_envoi_par_check(engine, compte_sql):
    _refus(engine, "ck_email_verifications_expiration_apres_envoi", "23514", compte=compte_sql, expires_at=ENVOI)


def test_une_seule_verification_par_compte(engine, compte_sql):
    _inserer(engine, compte_sql)
    _refus(engine, "pk_email_verifications", "23505", compte=compte_sql)


def test_compte_inexistant_refuse(engine, base_vide):
    _refus(engine, "fk_email_verifications_user_id_users", "23503", compte=999)


def test_suppression_du_compte_supprime_la_verification(engine, compte_sql):
    _inserer(engine, compte_sql)
    with engine.begin() as c:
        c.execute(text("DELETE FROM users WHERE id = :i"), {"i": compte_sql})
        assert c.execute(text("SELECT count(*) FROM email_verifications")).scalar_one() == 0
