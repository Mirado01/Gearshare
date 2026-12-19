"""Table item_photos (EVOL-003, étape 1 ; AC-12) et indicateur has_photo (AC-11).

Écritures SQL directes : la base refuse seule une seconde photo, un type inconnu, une taille ou des
dimensions hors bornes, même si le code Python se trompait (CLAUDE.md).
"""

import pytest
from sqlalchemy import event, inspect, text
from sqlalchemy.exc import IntegrityError

from app.services import items
from tests.comptes import inscrire_verifie

INSERER = text(
    "INSERT INTO item_photos (item_id, content, media_type, width, height, updated_at) "
    "VALUES (:item, :contenu, :type, :l, :h, now())"
)


@pytest.fixture
def objet_sql(engine, base_vide):
    with engine.begin() as c:
        p = c.execute(text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")).scalar_one()
        return c.execute(
            text("INSERT INTO items (owner_id, title, description) VALUES (:p, 'Perceuse', 'D') RETURNING id"), {"p": p}
        ).scalar_one()


def _inserer(engine, item, contenu=b"\x89PNG", media_type="image/png", largeur=10, hauteur=10):
    with engine.begin() as c:
        c.execute(INSERER, {"item": item, "contenu": contenu, "type": media_type, "l": largeur, "h": hauteur})


def _refus(engine, contrainte, sqlstate, item, **valeurs):
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, item, **valeurs)
    assert erreur.value.orig.sqlstate == sqlstate
    assert erreur.value.orig.diag.constraint_name == contrainte


def test_colonnes(engine):
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("item_photos")}
    assert set(colonnes) == {"item_id", "content", "media_type", "width", "height", "updated_at"}
    assert [n for n, c in colonnes.items() if c["nullable"]] == []


@pytest.mark.parametrize("media_type", ["image/jpeg", "image/png", "image/webp"])
def test_types_acceptes(engine, objet_sql, media_type):
    _inserer(engine, objet_sql, media_type=media_type)


@pytest.mark.parametrize("media_type", ["image/gif", "image/svg+xml", "text/html"])
def test_type_inconnu_refuse(engine, objet_sql, media_type):
    _refus(engine, "ck_item_photos_type_accepte", "23514", objet_sql, media_type=media_type)


@pytest.mark.parametrize("taille", [0, 2_097_153], ids=["vide", "au_dela_de_2_mo"])
def test_taille_bornee(engine, objet_sql, taille):
    _refus(engine, "ck_item_photos_taille_bornee", "23514", objet_sql, contenu=b"x" * taille)


def test_taille_maximale_acceptee(engine, objet_sql):
    _inserer(engine, objet_sql, contenu=b"x" * 2_097_152)


@pytest.mark.parametrize(("largeur", "hauteur"), [(0, 10), (10, 0), (1601, 10), (10, 1601)],
                         ids=["largeur_nulle", "hauteur_nulle", "largeur_1601", "hauteur_1601"])
def test_dimensions_bornees(engine, objet_sql, largeur, hauteur):
    _refus(engine, "ck_item_photos_dimensions_bornees", "23514", objet_sql, largeur=largeur, hauteur=hauteur)


def test_une_seule_photo_par_annonce(engine, objet_sql):
    _inserer(engine, objet_sql)
    _refus(engine, "pk_item_photos", "23505", objet_sql)


def test_annonce_inexistante_refusee(engine, base_vide):
    _refus(engine, "fk_item_photos_item_id_items", "23503", 999)


def test_suppression_de_l_annonce_supprime_la_photo(engine, objet_sql):
    _inserer(engine, objet_sql)
    with engine.begin() as c:
        c.execute(text("DELETE FROM items WHERE id = :i"), {"i": objet_sql})
        assert c.execute(text("SELECT count(*) FROM item_photos")).scalar_one() == 0


# --- has_photo (AC-11) ---


def test_has_photo_et_recherche_en_une_requete(session, engine):
    # Given deux annonces, dont une avec photo
    proprietaire = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")
    avec = items.publier(session, proprietaire.id, "Avec photo", "D")
    items.publier(session, proprietaire.id, "Sans photo", "D")
    session.commit()
    _inserer(engine, avec.id)
    session.expire_all()
    requetes = []

    def compter(*_):
        requetes.append(1)

    event.listen(engine, "before_cursor_execute", compter)
    try:
        # When la recherche lit les annonces et leur indicateur
        trouves = {o.title: o.has_photo for o in items.rechercher(session, None, 20, 0)}
    finally:
        event.remove(engine, "before_cursor_execute", compter)
    # Then l'indicateur est juste, en une seule requête, sans charger les octets
    assert trouves == {"Avec photo": True, "Sans photo": False}
    assert len(requetes) == 1
