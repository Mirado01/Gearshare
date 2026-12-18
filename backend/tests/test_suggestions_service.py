"""Calcul des plages libres (EVOL-005, étape 1 ; AC-1 à AC-6, AC-8).

`plages_libres` est une fonction pure : les cas limites de dates sont testés sans base. Les dates aux
bornes sont imposées (revue du plan, I2) : J, J+59, adjacence, plages d'un seul jour. Le dernier test
utilise la base réelle pour l'objet absent.
"""

from datetime import date, timedelta

import pytest

from app.services import reservations
from app.services.exceptions import ObjetIntrouvable
from app.services.reservations import Plage, plages_libres

J = date(2030, 1, 1)


def _j(n: int) -> date:
    return J + timedelta(days=n)


def _plages(*bornes: tuple[int, int]) -> list[Plage]:
    return [Plage(_j(d), _j(f)) for d, f in bornes]


def _periodes(*bornes: tuple[int, int]) -> list[tuple[date, date]]:
    return [(_j(d), _j(f)) for d, f in bornes]


def test_sans_reservation_une_plage_de_60_jours():
    # Given aucune réservation ; When on calcule ; Then une seule plage J → J+59 (AC-1)
    assert plages_libres([], J) == _plages((0, 59))


def test_plages_entre_reservations():
    # Given J+10 → J+12 et J+20 → J+20 ; Then les trois plages qui les entourent (AC-2)
    assert plages_libres(_periodes((10, 12), (20, 20)), J) == _plages((0, 9), (13, 19), (21, 59))


def test_reservation_en_cours_rognee():
    # Given une réservation commencée avant J et finie à J ; Then la première plage commence à J+1 (AC-3)
    assert plages_libres(_periodes((-3, 0)), J) == _plages((1, 59))


def test_reservation_commencant_aujourd_hui():
    # Given J → J+2 ; Then aucune plage vide avant, la première commence à J+3 (AC-3)
    assert plages_libres(_periodes((0, 2)), J) == _plages((3, 59))


def test_reservation_couvrant_la_fin_de_fenetre():
    # Given J+59 → J+70 ; Then la dernière plage finit à J+58 (AC-3)
    assert plages_libres(_periodes((59, 70)), J) == _plages((0, 58))


def test_reservation_apres_la_fenetre_ignoree():
    # Given J+60 → J+61, juste après la fenêtre ; Then la plage va jusqu'à J+59 (AC-3)
    assert plages_libres(_periodes((60, 61)), J) == _plages((0, 59))


def test_plage_d_un_jour_en_debut_de_fenetre():
    # Given J+1 → J+5 ; Then la plage J → J est proposée en premier (AC-3, AC-4)
    assert plages_libres(_periodes((1, 5)), J) == _plages((0, 0), (6, 59))


def test_plage_d_un_jour_en_fin_de_fenetre():
    # Given J → J+58 ; Then seule la plage J+59 → J+59 reste (AC-3, AC-4)
    assert plages_libres(_periodes((0, 58)), J) == _plages((59, 59))


def test_reservations_adjacentes_sans_plage_vide():
    # Given J+10 → J+12 puis J+13 → J+15 ; Then aucune plage entre elles (AC-4)
    assert plages_libres(_periodes((10, 12), (13, 15)), J) == _plages((0, 9), (16, 59))


def test_un_seul_jour_libre_entre_deux_reservations():
    # Given J+10 → J+15 et J+17 → J+20 ; Then la plage J+16 → J+16 est proposée (AC-4)
    assert plages_libres(_periodes((10, 15), (17, 20)), J) == _plages((0, 9), (16, 16), (21, 59))


def test_au_plus_cinq_plages_les_plus_proches():
    # Given cinq réservations d'un jour qui découpent la fenêtre en six plages, la 6e étant la plage
    # finale [c, J+59] (revue du plan, I1) ; Then exactement les cinq premières (AC-5)
    periodes = _periodes((2, 2), (5, 5), (8, 8), (11, 11), (14, 14))
    assert plages_libres(periodes, J) == _plages((0, 1), (3, 4), (6, 7), (9, 10), (12, 13))


def test_fenetre_entierement_reservee_liste_vide():
    # Given une réservation qui couvre toute la fenêtre et au-delà ; Then aucune plage (AC-6)
    assert plages_libres(_periodes((-2, 80)), J) == []


def test_suggestions_objet_absent_leve_objet_introuvable(session):
    # Given une base sans objet ; When on demande les suggestions ; Then ObjetIntrouvable (AC-8 → 404)
    with pytest.raises(ObjetIntrouvable):
        reservations.suggestions(session, 999, J)
