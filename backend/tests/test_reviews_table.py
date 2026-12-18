"""Table reviews : invariants garantis par la base (FEATURE-006, étape 1 ; AC-4, AC-5, AC-10).

Écritures SQL directes : la base doit refuser seule un doublon ou une note hors bornes, même si le
code Python se trompait (CLAUDE.md : invariants aussi garantis en base). La base ne connaît pas
« aujourd'hui » : la règle « emprunt terminé » est vérifiée par le service (fiche, limites assumées).
"""

from datetime import date

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

INSERER = text("INSERT INTO reviews (reservation_id, rating, comment) VALUES (:reservation, :note, :commentaire)")


@pytest.fixture
def reservations(engine, base_vide):
    """Deux réservations d'un même objet par un même emprunteur (deux emprunts distincts)."""
    with engine.begin() as c:
        proprietaire = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")).scalar_one()
        emprunteur = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('e@exemple.org','x') RETURNING id")).scalar_one()
        objet = c.execute(text("INSERT INTO items (owner_id, title, description) VALUES (:p, 'A', 'd') RETURNING id"), {"p": proprietaire}).scalar_one()
        return [
            c.execute(
                text("INSERT INTO reservations (item_id, borrower_id, start_date, end_date) VALUES (:i, :e, :d, :f) RETURNING id"),
                {"i": objet, "e": emprunteur, "d": date(2030, 1, debut), "f": date(2030, 1, debut + 1)},
            ).scalar_one()
            for debut in (1, 10)
        ]


def _avis(engine, reservation, note=4, commentaire="Très bien."):
    with engine.begin() as c:
        c.execute(INSERER, {"reservation": reservation, "note": note, "commentaire": commentaire})


def _refus(engine, contrainte, sqlstate, **valeurs):
    with pytest.raises(IntegrityError) as erreur:
        _avis(engine, **valeurs)
    assert erreur.value.orig.sqlstate == sqlstate
    assert erreur.value.orig.diag.constraint_name == contrainte


def _nombre(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM reviews")).scalar_one()


def test_colonnes_reviews(engine):
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("reviews")}
    # Ni auteur ni objet : ils se déduisent de la réservation (D5).
    assert set(colonnes) == {"id", "reservation_id", "rating", "comment", "created_at"}
    assert [n for n, c in colonnes.items() if c["nullable"]] == ["comment"]


def test_avis_valide_insere(engine, reservations):
    # Given une réservation ; When un avis valide est inséré ; Then il est enregistré
    _avis(engine, reservations[0])
    assert _nombre(engine) == 1


def test_avis_sans_commentaire_insere(engine, reservations):
    _avis(engine, reservations[0], commentaire=None)
    assert _nombre(engine) == 1


@pytest.mark.parametrize("note", [0, 6], ids=["sous_le_minimum", "au_dela_du_maximum"])
def test_note_hors_bornes_refusee(engine, reservations, note):
    _refus(engine, "ck_reviews_note_bornee", "23514", reservation=reservations[0], note=note)


def test_notes_limites_acceptees(engine, reservations):
    _avis(engine, reservations[0], note=1)
    _avis(engine, reservations[1], note=5)
    assert _nombre(engine) == 2


@pytest.mark.parametrize("commentaire", ["", "  \t\n "], ids=["vide", "sans_caractere_visible"])
def test_commentaire_sans_caractere_visible_refuse(engine, reservations, commentaire):
    _refus(engine, "ck_reviews_commentaire_valide", "23514", reservation=reservations[0], commentaire=commentaire)


def test_commentaire_trop_long_refuse(engine, reservations):
    # Given / When 1 001 caractères → refusé ; 1 000 → accepté
    _refus(engine, "ck_reviews_commentaire_valide", "23514", reservation=reservations[0], commentaire="é" * 1001)
    _avis(engine, reservations[0], commentaire="é" * 1000)
    assert _nombre(engine) == 1


def test_second_avis_meme_reservation_refuse(engine, reservations):
    # Given un avis sur la réservation ; When un second ; Then l'unicité le refuse (23505)
    _avis(engine, reservations[0])
    _refus(engine, "uq_reviews_reservation_id", "23505", reservation=reservations[0])
    # And un avis sur l'autre emprunt du même objet reste possible (AC-4)
    _avis(engine, reservations[1])
    assert _nombre(engine) == 2


def test_reservation_inexistante_refusee(engine, reservations):
    _refus(engine, "fk_reviews_reservation_id_reservations", "23503", reservation=999_999)


def test_noms_des_contraintes(engine):
    with engine.connect() as c:
        noms = set(c.execute(text("SELECT conname FROM pg_constraint WHERE conrelid = 'reviews'::regclass")).scalars())
    assert noms == {
        "pk_reviews", "fk_reviews_reservation_id_reservations", "uq_reviews_reservation_id",
        "ck_reviews_note_bornee", "ck_reviews_commentaire_valide",
    }


def test_definition_des_check(engine):
    # compare_metadata ignore les CHECK : leur définition réelle est comparée au texte attendu.
    with engine.connect() as c:
        definitions = dict(c.execute(text(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = 'reviews'::regclass AND contype = 'c'"
        )).all())
    assert definitions == {
        "ck_reviews_note_bornee": "CHECK (((rating >= 1) AND (rating <= 5)))",
        "ck_reviews_commentaire_valide": (
            "CHECK (((comment IS NULL) OR ((comment ~ '[^[:space:]]'::text) AND (char_length(comment) <= 1000))))"
        ),
    }
