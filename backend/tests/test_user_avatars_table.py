"""Table user_avatars (EVOL-004, étape 1 ; AC-8) et indicateur has_avatar.

Écritures SQL directes : la base refuse seule une seconde photo, un type inconnu, une taille ou des
dimensions hors bornes (CLAUDE.md). Mêmes bornes que item_photos (app/limites_photo.py).
"""

import pytest
from sqlalchemy import event, inspect, text
from sqlalchemy.exc import IntegrityError

from app.models import User

INSERER = text(
    "INSERT INTO user_avatars (user_id, content, media_type, width, height, updated_at) "
    "VALUES (:compte, :contenu, :type, :l, :h, now())"
)


@pytest.fixture
def compte_sql(engine, base_vide):
    with engine.begin() as c:
        return c.execute(
            text("INSERT INTO users (email, password_hash) VALUES ('p@exemple.org','x') RETURNING id")
        ).scalar_one()


def _inserer(engine, compte, contenu=b"\x89PNG", media_type="image/png", largeur=10, hauteur=10):
    with engine.begin() as c:
        c.execute(INSERER, {"compte": compte, "contenu": contenu, "type": media_type, "l": largeur, "h": hauteur})


def _refus(engine, contrainte, sqlstate, compte, **valeurs):
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, compte, **valeurs)
    assert erreur.value.orig.sqlstate == sqlstate
    assert erreur.value.orig.diag.constraint_name == contrainte


def test_colonnes(engine):
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("user_avatars")}
    assert set(colonnes) == {"user_id", "content", "media_type", "width", "height", "updated_at"}
    assert [n for n, c in colonnes.items() if c["nullable"]] == []


@pytest.mark.parametrize("media_type", ["image/jpeg", "image/png", "image/webp"])
def test_types_acceptes(engine, compte_sql, media_type):
    _inserer(engine, compte_sql, media_type=media_type)


@pytest.mark.parametrize("media_type", ["image/gif", "image/svg+xml", "text/html"])
def test_type_inconnu_refuse(engine, compte_sql, media_type):
    _refus(engine, "ck_user_avatars_type_accepte", "23514", compte_sql, media_type=media_type)


@pytest.mark.parametrize("taille", [0, 2_097_153], ids=["vide", "au_dela_de_2_mo"])
def test_taille_bornee(engine, compte_sql, taille):
    _refus(engine, "ck_user_avatars_taille_bornee", "23514", compte_sql, contenu=b"x" * taille)


def test_taille_maximale_acceptee(engine, compte_sql):
    _inserer(engine, compte_sql, contenu=b"x" * 2_097_152)


@pytest.mark.parametrize(("largeur", "hauteur"), [(0, 10), (10, 0), (1601, 10), (10, 1601)],
                         ids=["largeur_nulle", "hauteur_nulle", "largeur_1601", "hauteur_1601"])
def test_dimensions_bornees(engine, compte_sql, largeur, hauteur):
    _refus(engine, "ck_user_avatars_dimensions_bornees", "23514", compte_sql, largeur=largeur, hauteur=hauteur)


def test_une_seule_photo_par_compte(engine, compte_sql):
    _inserer(engine, compte_sql)
    _refus(engine, "pk_user_avatars", "23505", compte_sql)


def test_compte_inexistant_refuse(engine, base_vide):
    _refus(engine, "fk_user_avatars_user_id_users", "23503", 999)


def test_suppression_du_compte_supprime_la_photo(engine, compte_sql):
    _inserer(engine, compte_sql)
    with engine.begin() as c:
        c.execute(text("DELETE FROM users WHERE id = :i"), {"i": compte_sql})
        assert c.execute(text("SELECT count(*) FROM user_avatars")).scalar_one() == 0


def test_has_avatar_differe_et_sans_les_octets(session, engine, compte_sql):
    """Revue du plan, m1 : la lecture d'un compte n'interroge pas user_avatars ; has_avatar n'est calculé
    que lorsqu'il est lu, sans charger les octets."""
    with engine.begin() as c:
        autre = c.execute(
            text("INSERT INTO users (email, password_hash) VALUES ('a@exemple.org','x') RETURNING id")
        ).scalar_one()
    _inserer(engine, compte_sql)
    requetes: list[str] = []

    def capter(conn, cursor, statement, *args):
        requetes.append(statement)

    event.listen(engine, "before_cursor_execute", capter)
    try:
        # When un compte est lu (comme par get_current_user)
        compte = session.get(User, compte_sql)
        lecture_du_compte = list(requetes)
        # Then aucune trace de user_avatars ; puis l'indicateur, lu à la demande, est juste
        valeurs = (compte.has_avatar, session.get(User, autre).has_avatar)
    finally:
        event.remove(engine, "before_cursor_execute", capter)
    assert len(lecture_du_compte) == 1 and "user_avatars" not in lecture_du_compte[0]
    assert valeurs == (True, False)
    assert not any("user_avatars.content" in r for r in requetes)
