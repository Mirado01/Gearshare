"""Client de l'API : réservations (FEATURE-004, étape 4 ; AC-10 à AC-13, partie client)."""

import json
from datetime import date

import httpx2
import pytest

from app import api_client
from app.api_client import BackendIndisponible, DonneesInvalides, Periode, Refus, ReponseInattendue
from app.config import get_settings

JETON = "jeton.temoin.signe"
RESERVATION = {"id": 3, "item_id": 5, "borrower_id": 8, "start_date": "2030-01-10", "end_date": "2030-01-12",
               "created_at": "2026-12-17T10:00:00+00:00"}


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


# --- reserver ---


def test_reserver_transmet_les_dates_telles_quelles(api, backend_simule):
    # Given une API qui accepte
    backend_simule.repondre(_reponse(201, RESERVATION))
    # When le frontend réserve avec les dates saisies (même mal formées : l'API juge, AC-13)
    resultat = api_client.reserver(api, JETON, 5, "2030-01-10", "pas une date")
    # Then POST /reservations, Bearer, corps JSON avec les dates TEXTUELLES, sans conversion
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path) == ("POST", "/reservations")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert json.loads(requete.content) == {"item_id": 5, "start_date": "2030-01-10", "end_date": "pas une date"}
    assert resultat is None


@pytest.mark.parametrize(
    ("statut", "attendu"),
    [(401, Refus.SESSION_REFUSEE), (403, Refus.PROPRE_OBJET), (404, Refus.INTROUVABLE),
     (409, Refus.CRENEAU_PRIS)],
)
def test_reserver_refus_prevus(api, backend_simule, statut, attendu):
    backend_simule.repondre(_reponse(statut))
    assert api_client.reserver(api, JETON, 5, "2030-01-10", "2030-01-12") is attendu


def test_reserver_422_date_dans_le_passe(api, backend_simule):
    # Corps fixe du contrat (FEATURE-004, AC-5) → refus distinct, pour un message précis
    backend_simule.repondre(_reponse(422, {"detail": "La réservation ne peut pas commencer dans le passé"}))
    assert api_client.reserver(api, JETON, 5, "2020-01-10", "2020-01-12") is Refus.DATE_PASSEE


def test_reserver_422_validation_relaie_les_erreurs(api, backend_simule):
    corps = {"detail": [{"loc": ["body"], "type": "value_error", "msg": "Value error, la date de fin précède la date de début"}]}
    backend_simule.repondre(_reponse(422, corps))
    assert api_client.reserver(api, JETON, 5, "2030-01-12", "2030-01-10") == DonneesInvalides(
        (api_client.ErreurChamp("body", "value_error"),)
    )


def test_reserver_422_autre_texte_n_est_pas_la_date_passee(api, backend_simule):
    # Tout autre corps texte n'est PAS reconnu comme la règle du passé : message général
    backend_simule.repondre(_reponse(422, {"detail": "x"}))
    assert api_client.reserver(api, JETON, 5, "2030-01-10", "2030-01-12") == DonneesInvalides(())


@pytest.mark.parametrize("fabrique", [_reponse(500), _reponse(400)], ids=["500", "400"])
def test_reserver_hors_contrat(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(ReponseInattendue):
        api_client.reserver(api, JETON, 5, "2030-01-10", "2030-01-12")


# --- lire_periodes ---


def test_lire_periodes(api, backend_simule):
    backend_simule.repondre(_reponse(200, [{"start_date": "2030-01-10", "end_date": "2030-01-12"}]))
    resultat = api_client.lire_periodes(api, JETON, 5)
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.headers["authorization"]) == ("GET", "/items/5/reservations", f"Bearer {JETON}")
    assert resultat == [Periode(debut=date(2030, 1, 10), fin=date(2030, 1, 12))]


@pytest.mark.parametrize(("statut", "attendu"), [(401, Refus.SESSION_REFUSEE), (404, Refus.INTROUVABLE), (422, Refus.INTROUVABLE)])
def test_lire_periodes_refus(api, backend_simule, statut, attendu):
    backend_simule.repondre(_reponse(statut))
    assert api_client.lire_periodes(api, JETON, 5) is attendu


@pytest.mark.parametrize(
    "fabrique",
    [_reponse(500), _reponse(200, {"start_date": "x"}), _reponse(200, [{"start_date": "2030-13-01", "end_date": "2030-01-02"}]),
     _reponse(200, [{"start_date": 1}]), lambda r: httpx2.Response(200, content=b"pas du json")],
    ids=["500", "objet_au_lieu_de_liste", "date_impossible", "champ_manquant", "non_json"],
)
def test_lire_periodes_hors_contrat(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(ReponseInattendue):
        api_client.lire_periodes(api, JETON, 5)


@pytest.mark.parametrize("appel", ["reserver", "lire_periodes"])
def test_cookie_mal_forme_sans_appel(api, backend_simule, appel):
    if appel == "reserver":
        resultat = api_client.reserver(api, "pas un jeton", 5, "2030-01-10", "2030-01-12")
    else:
        resultat = api_client.lire_periodes(api, "pas un jeton", 5)
    assert resultat is Refus.SESSION_REFUSEE
    assert backend_simule.requetes == []


def test_api_indisponible(api, backend_simule):
    backend_simule.repondre(_reponse(503))
    with pytest.raises(BackendIndisponible):
        api_client.reserver(api, JETON, 5, "2030-01-10", "2030-01-12")


# --- lire_suggestions (EVOL-005, étape 3 ; AC-14, partie client) ---


def test_lire_suggestions_nominal(api, backend_simule):
    # Given une API qui renvoie une plage libre
    backend_simule.repondre(_reponse(200, [{"start_date": "2030-01-01", "end_date": "2030-01-09"}]))
    # When le frontend lit les suggestions
    resultat = api_client.lire_suggestions(api, JETON, 5)
    # Then GET /items/5/suggestions avec Bearer, et la plage décodée
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.headers["authorization"]) == ("GET", "/items/5/suggestions", f"Bearer {JETON}")
    assert resultat == [Periode(debut=date(2030, 1, 1), fin=date(2030, 1, 9))]


def test_lire_suggestions_401_session_refusee(api, backend_simule):
    backend_simule.repondre(_reponse(401))
    assert api_client.lire_suggestions(api, JETON, 5) is Refus.SESSION_REFUSEE


@pytest.mark.parametrize("statut", [404, 422])
def test_lire_suggestions_404_et_422_introuvable(api, backend_simule, statut):
    backend_simule.repondre(_reponse(statut))
    assert api_client.lire_suggestions(api, JETON, 5) is Refus.INTROUVABLE


@pytest.mark.parametrize(
    "fabrique",
    [_reponse(500), _reponse(200, {"start_date": "x"}), _reponse(200, [{"start_date": "2030-13-01", "end_date": "2030-01-02"}]),
     _reponse(200, [{"start_date": "2030-01-01"}])],
    ids=["500", "objet_au_lieu_de_liste", "date_impossible", "cle_absente"],
)
def test_lire_suggestions_hors_contrat_502(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(ReponseInattendue):
        api_client.lire_suggestions(api, JETON, 5)


def test_lire_suggestions_503(api, backend_simule):
    backend_simule.repondre(_reponse(503))
    with pytest.raises(BackendIndisponible):
        api_client.lire_suggestions(api, JETON, 5)
