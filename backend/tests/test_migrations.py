"""Migrations Alembic : réversibilité (AC-9), une seule tête (critère complémentaire de SOCLE-S3a),
garde-fou appliqué avant toute opération (AC-10, correction 3 de notre relecture).
"""

import os

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from tests import db_guard
from tests.alembic_helpers import alembic_config_pour
from tests.db_guard import UnsafeTestDatabase


def test_migrations_aller_retour(engine):
    # Given la base de test migrée jusqu'à la tête
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    tete = ScriptDirectory.from_config(config).get_current_head()

    try:
        # When toutes les migrations sont défaites
        command.downgrade(config, "base")

        # Then plus aucune version enregistrée, et aucune table hors alembic_version
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT count(*) FROM alembic_version")).scalar_one() == 0
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    finally:
        # When elles sont réappliquées (même si une assertion a échoué : la suite reste utilisable)
        command.upgrade(config, "head")

    # Then la base est de nouveau à la tête du script
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == tete


def test_migration_0002_aller_retour(engine):
    """AC-15 (FEATURE-001) : la migration 0002 crée la table users et son index, et se défait seule."""
    # Given la base de test migrée jusqu'à la tête
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    assert "users" in inspect(engine).get_table_names()
    assert "uq_users_email_lower" in {i["name"] for i in inspect(engine).get_indexes("users")}

    try:
        # When on revient à la révision 0001 (destructif : base de TEST uniquement, garde-fou appliqué)
        command.downgrade(config, "0001")

        # Then la table (et donc son index) n'existe plus, et la base est à 0001
        assert "users" not in inspect(engine).get_table_names()
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001"
    finally:
        command.upgrade(config, "head")

    # Then après upgrade, la table et l'index sont recréés
    assert "users" in inspect(engine).get_table_names()
    assert "uq_users_email_lower" in {i["name"] for i in inspect(engine).get_indexes("users")}


def test_migration_0003_aller_retour(engine, base_vide):
    """AC-7 (FEATURE-002) : la migration 0003 crée la table items, et se défait seule sans toucher users."""
    # Given la base de test migrée jusqu'à la tête
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    assert "items" in inspect(engine).get_table_names()

    try:
        # When on revient à la révision 0002 (destructif : base de TEST uniquement, garde-fou appliqué)
        command.downgrade(config, "0002")

        # Then la table items n'existe plus, users est intacte, et la base est à 0002
        tables = set(inspect(engine).get_table_names())
        assert "items" not in tables and "users" in tables
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0002"
    finally:
        command.upgrade(config, "head")

    # Then après upgrade, la table et son index sont recréés
    assert "items" in inspect(engine).get_table_names()
    assert "ix_items_owner_id" in {i["name"] for i in inspect(engine).get_indexes("items")}


def test_migration_0004_aller_retour(engine, base_vide):
    """AC-8 (FEATURE-004) : 0004 crée la table reservations ; sa descente la supprime sans toucher items."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    assert "reservations" in inspect(engine).get_table_names()
    try:
        # When retour à 0003 (destructif : base de TEST uniquement)
        command.downgrade(config, "0003")
        tables = set(inspect(engine).get_table_names())
        assert "reservations" not in tables and {"items", "users"} <= tables
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0003"
            # L'extension reste (la descente ne la supprime pas) : la remontée la retrouve.
            assert connexion.execute(text("SELECT count(*) FROM pg_extension WHERE extname = 'btree_gist'")).scalar_one() == 1
    finally:
        command.upgrade(config, "head")
    assert "reservations" in inspect(engine).get_table_names()


def test_migration_0005_aller_retour(engine, base_vide):
    """AC-10 (FEATURE-006) : 0005 crée la table reviews ; sa descente la supprime sans toucher reservations."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    assert "reviews" in inspect(engine).get_table_names()
    try:
        # When retour à 0004 (destructif pour les avis : base de TEST uniquement)
        command.downgrade(config, "0004")
        tables = set(inspect(engine).get_table_names())
        assert "reviews" not in tables and {"reservations", "items", "users"} <= tables
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0004"
    finally:
        command.upgrade(config, "head")
    # Then après upgrade, la table et sa contrainte d'unicité sont recréées
    assert "reviews" in inspect(engine).get_table_names()
    assert {"uq_reviews_reservation_id"} == {u["name"] for u in inspect(engine).get_unique_constraints("reviews")}


def test_modele_et_migration_concordent(engine):
    """Le modèle (Base.metadata) et le schéma créé par les migrations décrivent la même chose
    (revue du plan, m5) : une migration écrite à la main ne peut pas diverger du modèle."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.models import Base

    # Given / When la base migrée est comparée au modèle
    with engine.connect() as connexion:
        differences = compare_metadata(MigrationContext.configure(connexion), Base.metadata)

    # Then aucune différence
    assert differences == []


def test_une_seule_tete_de_migration():
    # Given le répertoire des migrations
    script = ScriptDirectory.from_config(alembic_config_pour(os.environ["TEST_DATABASE_URL"]))

    # When / Then il n'a qu'une tête (pas de branches divergentes)
    assert len(script.get_heads()) == 1


@pytest.mark.parametrize(
    "url",
    [
        # base de l'application : suffixe _test absent
        "postgresql+psycopg://demo:demo@db:5432/gearshare",
        # suffixe correct, mais même base que l'URL d'origine de l'application (voir ci-dessous)
        "postgresql+psycopg://demo:autre@db:5432/commune_test",
    ],
)
def test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test(monkeypatch, url):
    # Given une URL d'application d'origine connue (état d'entrée, pas un mock du garde-fou)
    monkeypatch.setattr(
        db_guard, "_url_application_originale", "postgresql+psycopg://demo:demo@db/commune_test"
    )

    # When / Then la configuration Alembic est refusée avant d'être construite
    with pytest.raises(UnsafeTestDatabase):
        alembic_config_pour(url)


def test_comptes_existants_marques_verifies_par_la_migration(engine, base_vide):
    """EVOL-001, AC-15 : 0006 marque vérifiés les comptes déjà présents ; sa descente supprime la table
    et la colonne sans toucher aux comptes (base de TEST uniquement)."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    try:
        # Given la base revenue à 0005 avec un compte existant
        command.downgrade(config, "0005")
        assert "email_verifications" not in inspect(engine).get_table_names()
        assert "email_verified_at" not in {c["name"] for c in inspect(engine).get_columns("users")}
        with engine.begin() as connexion:
            connexion.execute(text("INSERT INTO users (email, password_hash) VALUES ('ancien@exemple.org', 'x')"))
        # When 0006 est appliquée
        command.upgrade(config, "head")
    finally:
        command.upgrade(config, "head")
    # Then le compte existant est vérifié, et la table des codes existe
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT email_verified_at IS NOT NULL FROM users")).scalar_one() is True
    assert "email_verifications" in inspect(engine).get_table_names()


def test_migration_0007_aller_retour(engine, base_vide):
    """EVOL-002, AC-11 : 0007 crée la table email_outbox ; sa descente la supprime sans toucher reservations
    (base de TEST uniquement)."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    assert "email_outbox" in inspect(engine).get_table_names()
    # Given une réservation et sa notification (revue du code, m5 : les lignes, pas seulement la table)
    with engine.begin() as c:
        p = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")).scalar_one()
        e = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('e@exemple.org','x') RETURNING id")).scalar_one()
        o = c.execute(text("INSERT INTO items (owner_id, title, description) VALUES (:p, 'T', 'D') RETURNING id"), {"p": p}).scalar_one()
        r = c.execute(text("INSERT INTO reservations (item_id, borrower_id, start_date, end_date) "
                           "VALUES (:o, :e, '2030-01-10', '2030-01-12') RETURNING id"), {"o": o, "e": e}).scalar_one()
        c.execute(text("INSERT INTO email_outbox (kind, reservation_id, status, attempts, next_attempt_at) "
                       "VALUES ('confirmation_emprunteur', :r, 'en_attente', 0, now())"), {"r": r})
    try:
        # When retour à 0006 (perd les notifications en attente : base de TEST uniquement)
        command.downgrade(config, "0006")
        tables = set(inspect(engine).get_table_names())
        assert "email_outbox" not in tables and {"reservations", "email_verifications"} <= tables
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT count(*) FROM reservations")).scalar_one() == 1
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0006"
    finally:
        command.upgrade(config, "head")
    # Then après upgrade, la table et son unicité sont recréées
    assert {"uq_email_outbox_reservation_id"} == {u["name"] for u in inspect(engine).get_unique_constraints("email_outbox")}


def test_migration_0008_aller_retour(engine, base_vide):
    """EVOL-003, AC-12 : 0008 crée item_photos ; sa descente la supprime (photos perdues) sans toucher
    items (base de TEST uniquement)."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    with engine.begin() as c:
        p = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")).scalar_one()
        o = c.execute(text("INSERT INTO items (owner_id, title, description) VALUES (:p, 'T', 'D') RETURNING id"), {"p": p}).scalar_one()
        c.execute(text("INSERT INTO item_photos (item_id, content, media_type, width, height, updated_at) "
                       "VALUES (:o, 'x', 'image/png', 1, 1, now())"), {"o": o})
    try:
        command.downgrade(config, "0007")
        tables = set(inspect(engine).get_table_names())
        assert "item_photos" not in tables and "items" in tables
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT count(*) FROM items")).scalar_one() == 1
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0007"
    finally:
        command.upgrade(config, "head")
    assert "item_photos" in inspect(engine).get_table_names()


def test_migration_0009_aller_retour(engine, base_vide):
    """EVOL-004, AC-8 : 0009 crée user_avatars ; sa descente la supprime (photos de profil perdues) sans
    toucher users (base de TEST uniquement)."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    with engine.begin() as c:
        p = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")).scalar_one()
        c.execute(text("INSERT INTO user_avatars (user_id, content, media_type, width, height, updated_at) "
                       "VALUES (:p, 'x', 'image/png', 1, 1, now())"), {"p": p})
    try:
        command.downgrade(config, "0008")
        tables = set(inspect(engine).get_table_names())
        assert "user_avatars" not in tables and "users" in tables
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0008"
    finally:
        command.upgrade(config, "head")
    assert "user_avatars" in inspect(engine).get_table_names()


def test_migration_0010_aller_retour(engine, base_vide):
    """SEC-002, AC-9 : 0010 crée login_throttle ; sa descente la supprime (compteurs perdus) sans toucher
    users (base de TEST uniquement)."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    with engine.begin() as c:
        c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x')"))
        c.execute(text("INSERT INTO login_throttle VALUES ('p@exemple.org', 1, now(), NULL)"))
    try:
        command.downgrade(config, "0009")
        tables = set(inspect(engine).get_table_names())
        assert "login_throttle" not in tables and "users" in tables
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0009"
    finally:
        command.upgrade(config, "head")
    assert "login_throttle" in inspect(engine).get_table_names()


def test_migration_0011_aller_retour(engine, base_vide):
    """EVOL-006, AC-9 : 0011 ajoute users.token_version (défaut 0, CHECK >= 0) ; sa descente la retire sans
    perdre le compte (base de TEST uniquement)."""
    config = alembic_config_pour(os.environ["TEST_DATABASE_URL"])
    with engine.begin() as c:
        c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x')"))
    with engine.connect() as c:
        assert c.execute(text("SELECT token_version FROM users")).scalar_one() == 0  # défaut appliqué
    with pytest.raises(IntegrityError) as erreur, engine.begin() as c:
        c.execute(text("UPDATE users SET token_version = -1"))
    assert erreur.value.orig.diag.constraint_name == "ck_users_version_jeton_positive"
    try:
        command.downgrade(config, "0010")
        colonnes = {c["name"] for c in inspect(engine).get_columns("users")}
        assert "token_version" not in colonnes and "email" in colonnes
        with engine.connect() as connexion:
            assert connexion.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
            assert connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0010"
    finally:
        command.upgrade(config, "head")
    assert "token_version" in {c["name"] for c in inspect(engine).get_columns("users")}

