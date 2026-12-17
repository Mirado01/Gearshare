"""Table reservations : invariants garantis par la base (FEATURE-004, étape 1 ; AC-2, AC-8).

Écritures SQL directes : la base doit refuser seule un chevauchement, même si le code Python se
trompait (CLAUDE.md : contrainte d'exclusion pour les créneaux). Dates fixes : la base ne connaît
pas « aujourd'hui », seul le service le vérifie.
"""

from datetime import date

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

INSERER = text(
    "INSERT INTO reservations (item_id, borrower_id, start_date, end_date) VALUES (:item, :emprunteur, :debut, :fin)"
)


@pytest.fixture
def objets(engine, base_vide):
    """(objet A, objet B, emprunteur) : deux objets d'un propriétaire, et un emprunteur."""
    with engine.begin() as c:
        proprietaire = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")).scalar_one()
        emprunteur = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('e@exemple.org','x') RETURNING id")).scalar_one()
        a, b = (
            c.execute(text("INSERT INTO items (owner_id, title, description) VALUES (:p, :t, 'd') RETURNING id"), {"p": proprietaire, "t": t}).scalar_one()
            for t in ("A", "B")
        )
    return a, b, emprunteur


def _reserver(engine, item, emprunteur, debut, fin):
    with engine.begin() as c:
        c.execute(INSERER, {"item": item, "emprunteur": emprunteur, "debut": debut, "fin": fin})


def _jour(n: int) -> date:
    return date(2030, 1, n)


def test_colonnes_reservations_non_nulles(engine):
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("reservations")}
    assert set(colonnes) == {"id", "item_id", "borrower_id", "start_date", "end_date", "created_at"}
    assert all(not c["nullable"] for c in colonnes.values())


@pytest.mark.parametrize(("champ", "contrainte"), [("item", "fk_reservations_item_id_items"), ("emprunteur", "fk_reservations_borrower_id_users")])
def test_cles_etrangeres_imposees(engine, objets, champ, contrainte):
    a, _, emprunteur = objets
    valeurs = {"item": a, "emprunteur": emprunteur, champ: 999_999}
    with pytest.raises(IntegrityError) as erreur:
        _reserver(engine, valeurs["item"], valeurs["emprunteur"], _jour(1), _jour(2))
    assert erreur.value.orig.sqlstate == "23503"
    assert erreur.value.orig.diag.constraint_name == contrainte


def test_fin_avant_debut_refusee_en_base(engine, objets):
    a, _, emprunteur = objets
    with pytest.raises(IntegrityError) as erreur:
        _reserver(engine, a, emprunteur, _jour(5), _jour(4))
    assert erreur.value.orig.sqlstate == "23514"
    assert erreur.value.orig.diag.constraint_name == "ck_reservations_periode_ordonnee"


@pytest.mark.parametrize(
    ("debut", "fin"),
    [(8, 10), (12, 14), (11, 11), (9, 13), (10, 12), (12, 12), (10, 10), (8, 11)],
    ids=["partiel_avant_jour_commun", "partiel_apres_jour_commun", "inclus", "englobant", "identique",
         "seulement_le_dernier_jour", "seulement_le_premier_jour", "partiel_avant"],
)
def test_chevauchement_refuse_en_base(engine, objets, debut, fin):
    # Given l'objet A réservé du 10 au 12 inclus
    a, _, emprunteur = objets
    _reserver(engine, a, emprunteur, _jour(10), _jour(12))
    # When une autre réservation de A partage au moins un jour
    # Then la contrainte d'exclusion la refuse (23P01), même par une écriture SQL directe
    with pytest.raises(IntegrityError) as erreur:
        _reserver(engine, a, emprunteur, _jour(debut), _jour(fin))
    assert erreur.value.orig.sqlstate == "23P01"
    assert erreur.value.orig.diag.constraint_name == "excl_reservations_creneau"


def test_creneaux_compatibles_acceptes(engine, objets):
    # Given l'objet A réservé du 10 au 12 inclus
    a, b, emprunteur = objets
    _reserver(engine, a, emprunteur, _jour(10), _jour(12))
    # When / Then adjacent avant (7-9), adjacent après (13-15), mêmes jours sur l'objet B : acceptés
    _reserver(engine, a, emprunteur, _jour(7), _jour(9))
    _reserver(engine, a, emprunteur, _jour(13), _jour(15))
    _reserver(engine, b, emprunteur, _jour(10), _jour(12))
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM reservations")).scalar_one() == 4


def test_noms_des_contraintes(engine):
    with engine.connect() as c:
        noms = set(c.execute(text("SELECT conname FROM pg_constraint WHERE conrelid = 'reservations'::regclass")).scalars())
    assert noms == {
        "pk_reservations", "fk_reservations_item_id_items", "fk_reservations_borrower_id_users",
        "ck_reservations_periode_ordonnee", "excl_reservations_creneau",
    }
    assert "ix_reservations_borrower_id" in {i["name"] for i in inspect(engine).get_indexes("reservations")}


def test_definition_de_la_contrainte_d_exclusion(engine):
    # compare_metadata ignore EXCLUDE et CHECK : la définition réelle est comparée au texte attendu
    # (revue du plan, m1), notamment les bornes '[]' (jours de fin inclus).
    with engine.connect() as c:
        definition = c.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'excl_reservations_creneau'")
        ).scalar_one()
    assert definition == "EXCLUDE USING gist (item_id WITH =, daterange(start_date, end_date, '[]'::text) WITH &&)"
