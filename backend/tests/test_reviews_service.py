"""Repository et service des avis (FEATURE-006, étape 2a ; AC-1 à AC-4, AC-6, AC-7).

Base de test réelle, sans HTTP. « Aujourd'hui » est passé en paramètre. Les réservations sont créées
par le service au jour JOUR_DE_CREATION, puis les avis déposés à AUJOURD_HUI : aucune écriture SQL
directe (revue du plan, I3).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError

from app.repositories import reviews as depot
from app.services import items, reservations, reviews
from app.services.exceptions import (
    AvisDejaDepose,
    EmpruntNonTermine,
    ObjetIntrouvable,
    PasVotreEmprunt,
    ReservationIntrouvable,
)
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

AUJOURD_HUI = date(2030, 6, 15)
JOUR_DE_CREATION = AUJOURD_HUI - timedelta(days=100)


def _j(n: int) -> date:
    return AUJOURD_HUI + timedelta(days=n)


@pytest.fixture
def scene(session):
    """A emprunte la perceuse de B ; C est un tiers ; B possède aussi une tente."""
    comptes = {nom: inscrire_verifie(session, f"{nom}@exemple.org", "Mot-de-passe-42").id for nom in "abc"}
    perceuse = items.publier(session, comptes["b"], "Perceuse", "Deux batteries.").id
    tente = items.publier(session, comptes["b"], "Tente", "Quatre places.").id
    session.commit()
    return comptes, {"perceuse": perceuse, "tente": tente}


def _reserver(session, emprunteur: int, objet: int, debut: int, fin: int) -> int:
    reservation = reservations.reserver(session, emprunteur, objet, _j(debut), _j(fin), JOUR_DE_CREATION)
    session.commit()
    return reservation.id


def _deposer(session, auteur, reservation, note=4, commentaire="Très bien.", jour=AUJOURD_HUI):
    avis = reviews.deposer(session, auteur, reservation, note, commentaire, jour)
    session.commit()
    return avis


def _nombre_d_avis(session) -> int:
    return session.execute(text("SELECT count(*) FROM reviews")).scalar_one()


def test_deposer_nominal_rattache_a_la_reservation(session, scene):
    # Given A a emprunté la perceuse, emprunt terminé hier
    comptes, objets = scene
    reservation = _reserver(session, comptes["a"], objets["perceuse"], -3, -1)
    # When A dépose un avis
    avis = _deposer(session, comptes["a"], reservation, 5, "Parfait.")
    # Then l'avis est rattaché à la réservation, donc à son objet
    assert (avis.reservation_id, avis.item_id, avis.rating, avis.comment) == (reservation, objets["perceuse"], 5, "Parfait.")
    assert avis.id > 0 and avis.created_at is not None
    assert _nombre_d_avis(session) == 1


def test_deposer_sans_commentaire(session, scene):
    comptes, objets = scene
    reservation = _reserver(session, comptes["a"], objets["perceuse"], -3, -1)
    assert _deposer(session, comptes["a"], reservation, 3, None).comment is None


def test_deposer_reservation_absente(session, scene):
    comptes, _ = scene
    with pytest.raises(ReservationIntrouvable):
        reviews.deposer(session, comptes["a"], 999_999, 4, None, AUJOURD_HUI)


@pytest.mark.parametrize("auteur", ["b", "c"], ids=["proprietaire", "tiers"])
def test_deposer_par_un_autre_que_l_emprunteur_refuse(session, scene, auteur):
    # Given l'emprunt terminé de A ; When le propriétaire ou un tiers dépose un avis
    comptes, objets = scene
    reservation = _reserver(session, comptes["a"], objets["perceuse"], -3, -1)
    # Then refus, rien n'est enregistré
    with pytest.raises(PasVotreEmprunt):
        reviews.deposer(session, comptes[auteur], reservation, 4, None, AUJOURD_HUI)
    assert _nombre_d_avis(session) == 0


@pytest.mark.parametrize(
    ("debut", "fin"),
    [pytest.param(-3, 0, id="fin_aujourd_hui"), pytest.param(-1, 2, id="en_cours"), pytest.param(1, 2, id="a_venir")],
)
def test_deposer_emprunt_non_termine_refuse(session, scene, debut, fin):
    comptes, objets = scene
    reservation = _reserver(session, comptes["a"], objets["perceuse"], debut, fin)
    with pytest.raises(EmpruntNonTermine):
        reviews.deposer(session, comptes["a"], reservation, 4, None, AUJOURD_HUI)
    assert _nombre_d_avis(session) == 0


def test_deposer_pas_l_emprunteur_avant_non_termine(session, scene):
    # Given un emprunt EN COURS de A ; When un tiers dépose ; Then 403 avant 409 (ordre de la fiche)
    comptes, objets = scene
    reservation = _reserver(session, comptes["a"], objets["perceuse"], -1, 2)
    with pytest.raises(PasVotreEmprunt):
        reviews.deposer(session, comptes["c"], reservation, 4, None, AUJOURD_HUI)


def test_second_avis_refuse_premier_inchange(session, scene):
    # Given un avis déjà déposé
    comptes, objets = scene
    reservation = _reserver(session, comptes["a"], objets["perceuse"], -3, -1)
    premier = _deposer(session, comptes["a"], reservation, 5, "Premier.")
    # When un second envoi ; Then refus tranché par la base (aucune lecture préalable), premier intact
    with pytest.raises(AvisDejaDepose):
        reviews.deposer(session, comptes["a"], reservation, 1, "Second.", AUJOURD_HUI)
    session.commit()  # la session reste utilisable (point de sauvegarde)
    contenu = session.execute(text("SELECT id, rating, comment FROM reviews")).all()
    assert [tuple(ligne) for ligne in contenu] == [(premier.id, 5, "Premier.")]


def test_deux_emprunts_du_meme_objet_deux_avis(session, scene):
    comptes, objets = scene
    r1 = _reserver(session, comptes["a"], objets["perceuse"], -20, -18)
    r2 = _reserver(session, comptes["a"], objets["perceuse"], -3, -1)
    _deposer(session, comptes["a"], r1)
    _deposer(session, comptes["a"], r2)
    assert _nombre_d_avis(session) == 2


@pytest.mark.parametrize(
    ("notes", "attendu"),
    [
        pytest.param([4, 5, 5], 4.7, id="arrondi_au_dixieme"),
        pytest.param([4, 4, 4, 5], 4.3, id="moitie_vers_le_haut"),
        pytest.param([3], 3.0, id="une_note"),
        pytest.param([], None, id="aucune"),
    ],
)
def test_moyenne_arrondie(notes, attendu):
    assert reviews.moyenne(notes) == attendu


def test_avis_de_l_objet_seulement_les_siens_et_ordonnes(session, scene):
    # Given deux avis sur la perceuse (A puis C) et un sur la tente
    comptes, objets = scene
    r1 = _reserver(session, comptes["a"], objets["perceuse"], -20, -18)
    r2 = _reserver(session, comptes["c"], objets["perceuse"], -3, -1)
    r3 = _reserver(session, comptes["a"], objets["tente"], -3, -1)
    ancien = _deposer(session, comptes["a"], r1, 4, "Ancien.")
    recent = _deposer(session, comptes["c"], r2, 5, None)
    _deposer(session, comptes["a"], r3, 1, "Tente.")
    # When on lit les avis de la perceuse
    resultat = reviews.avis_de_l_objet(session, objets["perceuse"])
    # Then seulement les siens, du plus récent au plus ancien
    assert [a.id for a in resultat.avis] == [recent.id, ancien.id]
    assert (resultat.nombre, resultat.moyenne) == (2, 4.5)


def test_avis_de_meme_date_par_id_decroissant(session, scene):
    # Given deux avis déposés dans UNE transaction : now() leur donne le même created_at (revue de la PR, m1)
    comptes, objets = scene
    r1 = _reserver(session, comptes["a"], objets["perceuse"], -20, -18)
    r2 = _reserver(session, comptes["c"], objets["perceuse"], -3, -1)
    premier = reviews.deposer(session, comptes["a"], r1, 4, None, AUJOURD_HUI)
    second = reviews.deposer(session, comptes["c"], r2, 5, None, AUJOURD_HUI)
    session.commit()
    assert premier.created_at == second.created_at
    # When / Then l'id décroissant départage
    assert [a.id for a in reviews.avis_de_l_objet(session, objets["perceuse"]).avis] == [second.id, premier.id]


def test_avis_objet_sans_avis(session, scene):
    _, objets = scene
    resultat = reviews.avis_de_l_objet(session, objets["tente"])
    assert (resultat.nombre, resultat.moyenne, resultat.avis) == (0, None, [])


def test_avis_objet_absent(session, scene):
    with pytest.raises(ObjetIntrouvable):
        reviews.avis_de_l_objet(session, 999_999)


def test_lecture_des_avis_une_seule_requete(session, engine, scene):
    # Given trois avis sur la perceuse, de deux emprunteurs
    comptes, objets = scene
    for auteur, debut in (("a", -30), ("c", -20), ("a", -10)):
        _deposer(session, comptes[auteur], _reserver(session, comptes[auteur], objets["perceuse"], debut, debut + 1))
    session.expire_all()
    requetes = []

    def compter(*_):
        requetes.append(1)

    event.listen(engine, "before_cursor_execute", compter)
    try:
        # When le repository lit les avis, tous les champs consultés
        lignes = depot.de_l_objet(session, objets["perceuse"])
        assert len(lignes) == 3 and all(l.id and l.rating and l.created_at for l in lignes)
        # Then une seule requête SQL, quel que soit le nombre d'avis (revue du plan, I7)
        assert len(requetes) == 1
    finally:
        event.remove(engine, "before_cursor_execute", compter)


def test_autre_violation_non_traduite(session, scene):
    # Given une note hors bornes passée au repository (le schéma l'aurait refusée avant)
    comptes, objets = scene
    reservation = _reserver(session, comptes["a"], objets["perceuse"], -3, -1)
    # When / Then le CHECK remonte tel quel : ce n'est pas un doublon (revue du plan, m8)
    with pytest.raises(IntegrityError):
        depot.creer(session, reservation, 9, None)
