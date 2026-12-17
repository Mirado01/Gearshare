"""Table items : invariants garantis par la base (FEATURE-002, étape 1 ; AC-7).

Écritures SQL directes, sans passer par l'API : la base doit refuser seule ce que l'API refuse
(CLAUDE.md). Base de test uniquement (fixture base_vide).
"""

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DataError, IntegrityError

INSERER = text(
    "INSERT INTO items (owner_id, title, description) VALUES (:owner, :titre, :description)"
)


@pytest.fixture
def proprietaire(engine, base_vide):
    """Identifiant d'un compte réel, propriétaire des objets insérés."""
    with engine.begin() as connexion:
        return connexion.execute(
            text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org', 'x') RETURNING id")
        ).scalar_one()


def _inserer(engine, owner, titre="Perceuse", description="Avec deux batteries."):
    with engine.begin() as connexion:
        connexion.execute(INSERER, {"owner": owner, "titre": titre, "description": description})


def test_colonnes_items_non_nulles(engine):
    # Given / When la table items inspectée
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("items")}
    # Then les colonnes attendues existent, toutes NOT NULL
    assert set(colonnes) == {"id", "owner_id", "title", "description", "created_at"}
    assert all(not c["nullable"] for c in colonnes.values())


def test_owner_id_doit_designer_un_compte(engine, base_vide):
    # Given aucun compte d'identifiant 999
    # When un objet est inséré avec ce propriétaire
    # Then la clé étrangère le refuse (23503)
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, 999)
    assert erreur.value.orig.sqlstate == "23503"
    assert erreur.value.orig.diag.constraint_name == "fk_items_owner_id_users"


@pytest.mark.parametrize(
    ("titre", "description", "contrainte"),
    [
        ("   ", "Ok", "ck_items_title_non_vide"),
        ("\t\n", "Ok", "ck_items_title_non_vide"),
        ("Ok", "", "ck_items_description_non_vide"),
        ("Ok", " \n ", "ck_items_description_non_vide"),
    ],
    ids=["titre_espaces", "titre_tabulation_saut_de_ligne", "description_vide", "description_blanche"],
)
def test_titre_ou_description_vide_refuse_en_base(engine, proprietaire, titre, description, contrainte):
    # Given un compte existant
    # When un objet sans aucun caractère visible dans le titre ou la description est inséré
    # Then la contrainte CHECK le refuse (23514), même par une écriture SQL directe
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, proprietaire, titre, description)
    assert erreur.value.orig.sqlstate == "23514"
    assert erreur.value.orig.diag.constraint_name == contrainte


def test_longueurs_maximales_imposees_en_base(engine, proprietaire):
    # Given un compte existant
    # When / Then les longueurs maximales sont acceptées...
    _inserer(engine, proprietaire, "t" * 100, "d" * 2000)
    # ...un titre de 101 caractères est refusé par VARCHAR(100) (22001)...
    with pytest.raises(DataError) as titre_long:
        _inserer(engine, proprietaire, "t" * 101, "Ok")
    assert titre_long.value.orig.sqlstate == "22001"
    # ...et une description de 2 001 caractères par la contrainte CHECK (23514)
    with pytest.raises(IntegrityError) as description_longue:
        _inserer(engine, proprietaire, "Ok", "d" * 2001)
    assert description_longue.value.orig.diag.constraint_name == "ck_items_description_longueur"


def test_noms_des_contraintes_check(engine):
    # Given / When les contraintes CHECK de la table (non comparées par compare_metadata ; rF2, m2)
    noms = {c["name"] for c in inspect(engine).get_check_constraints("items")}
    # Then ce sont exactement celles du modèle, sous leur nom issu de la convention
    assert noms == {"ck_items_title_non_vide", "ck_items_description_non_vide", "ck_items_description_longueur"}


def test_index_sur_le_proprietaire(engine):
    # Given / When les index de la table
    index = {i["name"]: i["column_names"] for i in inspect(engine).get_indexes("items")}
    # Then owner_id est indexé (une clé étrangère ne l'est pas automatiquement)
    assert index.get("ix_items_owner_id") == ["owner_id"]


def test_created_at_renseignee_par_la_base(engine, proprietaire):
    # Given un objet inséré sans created_at
    _inserer(engine, proprietaire)
    # When / Then la base l'a renseignée
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT created_at FROM items")).scalar_one() is not None
