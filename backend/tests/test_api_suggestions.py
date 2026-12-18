"""API des suggestions de disponibilités (EVOL-005, étape 2 ; AC-2, AC-3, AC-6 à AC-10).

Mêmes outils que les tests de l'API des réservations, importés plutôt que recopiés : « aujourd'hui »
est fixé au 2030-01-01 par la fixture autouse `jour_fixe` (AC-9), base de test réelle.
"""

import pytest
from sqlalchemy import text

from tests.test_api_reservations import (  # noqa: F401  (jour_fixe et scene sont des fixtures)
    CORPS_401,
    _bearer,
    _j,
    _jeton_expire,
    _nombre,
    _reserver,
    jour_fixe,
    scene,
)


def _inserer(engine, item_id: int, emprunteur: int, *bornes: tuple[int, int]) -> None:
    """Réservations insérées en SQL : une période passée ou en cours ne peut pas être créée par l'API."""
    with engine.begin() as c:
        for debut, fin in bornes:
            c.execute(text("INSERT INTO reservations (item_id, borrower_id, start_date, end_date) VALUES (:i, :b, :d, :f)"),
                      {"i": item_id, "b": emprunteur, "d": _j(debut), "f": _j(fin)})


def _suggestions(client, scene, jeton=None):
    return client.get(f"/items/{scene['objet']}/suggestions", headers=_bearer(jeton or scene["jeton"]))


def test_suggestions_nominal_entre_reservations(client, scene, engine):
    # Given aujourd'hui = 2030-01-01 (fixé) et des réservations J+10 → J+12 et J+20 → J+20
    _inserer(engine, scene["objet"], scene["emprunteur"], (10, 12), (20, 20))
    # When un étudiant connecté demande les suggestions
    reponse = _suggestions(client, scene)
    # Then les plages libres de J à J+59, par date de début (AC-2, AC-9)
    assert reponse.status_code == 200
    assert reponse.json() == [
        {"start_date": _j(0), "end_date": _j(9)},
        {"start_date": _j(13), "end_date": _j(19)},
        {"start_date": _j(21), "end_date": _j(59)},
    ]


def test_suggestions_ignore_reservation_terminee(client, scene, engine):
    # Given une réservation finie hier (J-1) : le filtre end_date >= jour du repository l'écarte (AC-3)
    _inserer(engine, scene["objet"], scene["emprunteur"], (-5, -1))
    # Then la fenêtre entière est libre
    assert _suggestions(client, scene).json() == [{"start_date": _j(0), "end_date": _j(59)}]


def test_suggestions_sans_donnee_personnelle(client, scene, engine):
    # Given une réservation ; Then chaque élément n'a que les deux dates (AC-7)
    _inserer(engine, scene["objet"], scene["emprunteur"], (3, 4))
    assert all(set(e) == {"start_date", "end_date"} for e in _suggestions(client, scene).json())
    assert len(_suggestions(client, scene).json()) == 2


def test_suggestions_objet_entierement_reserve_liste_vide(client, scene, engine):
    # Given une réservation en cours qui couvre toute la fenêtre ; Then 200 et [] (AC-6)
    _inserer(engine, scene["objet"], scene["emprunteur"], (-1, 70))
    reponse = _suggestions(client, scene)
    assert (reponse.status_code, reponse.json()) == (200, [])


def test_suggestions_proprietaire_les_recoit_aussi(client, scene):
    # Given le propriétaire de l'objet ; Then 200, pas de 403 (AC-8, option 7.3 a)
    reponse = _suggestions(client, scene, jeton=scene["proprietaire"])
    assert (reponse.status_code, reponse.json()) == (200, [{"start_date": _j(0), "end_date": _j(59)}])


def test_suggestions_objet_absent_404(client, scene):
    reponse = client.get(f"/items/{scene['objet'] + 1000}/suggestions", headers=_bearer(scene["jeton"]))
    assert (reponse.status_code, reponse.json()) == (404, {"detail": "Objet introuvable"})


@pytest.mark.parametrize("invalide", ["0", "abc", str(2**63)])
def test_suggestions_identifiant_invalide_422(client, scene, invalide):
    assert client.get(f"/items/{invalide}/suggestions", headers=_bearer(scene["jeton"])).status_code == 422


@pytest.mark.parametrize("entetes", [
    lambda s: {},
    lambda s: _bearer(s["jeton"][:-2] + ("aa" if not s["jeton"].endswith("aa") else "bb")),
    lambda s: _bearer(_jeton_expire(s["emprunteur"])),
], ids=["sans_jeton", "signature_alteree", "expire"])
def test_suggestions_sans_authentification_401(client, scene, entetes):
    reponse = client.get(f"/items/{scene['objet']}/suggestions", headers=entetes(scene))
    assert reponse.status_code == 401
    assert reponse.headers["www-authenticate"] == "Bearer"
    assert reponse.json() == CORPS_401


def test_suggestion_prise_entre_temps_409(client, scene, engine):
    # Given une suggestion J+13 → J+19 lue par l'emprunteur
    _inserer(engine, scene["objet"], scene["emprunteur"], (10, 12), (20, 20))
    suggestion = _suggestions(client, scene).json()[1]
    assert suggestion == {"start_date": _j(13), "end_date": _j(19)}
    # And une réservation J+15 → J+16 créée entre-temps par un autre étudiant
    _inserer(engine, scene["objet"], scene["emprunteur"], (15, 16))
    avant = _nombre(engine)
    # When l'emprunteur réserve la suggestion lue
    reponse = _reserver(client, scene["jeton"], scene["objet"], suggestion["start_date"], suggestion["end_date"])
    # Then 409, rien n'est enregistré : la suggestion n'était qu'indicative (AC-10)
    assert (reponse.status_code, reponse.json()) == (409, {"detail": "Créneau déjà réservé"})
    assert _nombre(engine) == avant
