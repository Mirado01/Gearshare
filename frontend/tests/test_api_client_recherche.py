"""Client de l'API : recherche d'annonces (FEATURE-003, étape 3 ; AC-9, AC-11, AC-13)."""

import httpx2
import pytest

from app import api_client
from app.api_client import BackendIndisponible, Materiel, Refus, ReponseInattendue, Resultats
from app.config import get_settings

JETON = "jeton.temoin.signe"


def _objet(n: int) -> dict:
    return {"id": n, "owner_id": 7, "has_photo": False, "title": f"Objet {n}", "description": "Desc.", "created_at": "2026-12-17T10:00:00+00:00"}


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


def test_rechercher_transmet_mot_cle_et_page_en_parametres(api, backend_simule):
    # Given une API qui répond une liste
    backend_simule.repondre(_reponse(200, [_objet(1)]))
    # When le frontend cherche un mot-clé contenant des caractères spéciaux d'URL, page 3
    resultat = api_client.rechercher(api, JETON, 'a&page=9 #"<é', 3)
    # Then GET /items, jeton en Bearer, mot-clé transmis EXACTEMENT (encodé par httpx, revue du plan I3),
    # 21 demandés (20 affichés + 1 pour savoir s'il y a une suite), décalage (3-1)*20
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path) == ("GET", "/items")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert dict(requete.url.params) == {"q": 'a&page=9 #"<é', "limit": "21", "offset": "40"}
    assert resultat == Resultats(materiels=[Materiel(id=1, titre="Objet 1", description="Desc.", proprietaire_id=7, a_une_photo=False)], suivants=False)


def test_rechercher_sans_mot_cle_n_envoie_pas_q(api, backend_simule):
    backend_simule.repondre(_reponse(200, []))
    assert api_client.rechercher(api, JETON, "", 1) == Resultats(materiels=[], suivants=False)
    assert dict(backend_simule.requetes[0].url.params) == {"limit": "21", "offset": "0"}


def test_rechercher_21_resultats_annonce_une_suite(api, backend_simule):
    # Given 21 annonces reçues : 20 gardées, et une suite existe (revue du plan, m6)
    backend_simule.repondre(_reponse(200, [_objet(n) for n in range(1, 22)]))
    resultat = api_client.rechercher(api, JETON, "", 1)
    assert [m.id for m in resultat.materiels] == list(range(1, 21))
    assert resultat.suivants is True


@pytest.mark.parametrize(("statut", "attendu"), [(401, Refus.SESSION_REFUSEE), (422, Refus.DONNEES_INVALIDES)])
def test_rechercher_refus_prevus(api, backend_simule, statut, attendu):
    backend_simule.repondre(_reponse(statut))
    assert api_client.rechercher(api, JETON, "x", 1) is attendu


@pytest.mark.parametrize(
    "fabrique",
    [_reponse(500), _reponse(404), _reponse(200, {"id": 1}), _reponse(200, [{"id": "1"}]),
     _reponse(200, [_objet(n) for n in range(22)]), lambda r: httpx2.Response(200, content=b"pas du json")],
    ids=["500", "404", "objet_au_lieu_de_liste", "element_hors_contrat", "plus_que_demande", "non_json"],
)
def test_rechercher_reponse_hors_contrat(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(ReponseInattendue):
        api_client.rechercher(api, JETON, "x", 1)


def test_rechercher_api_indisponible(api, backend_simule):
    backend_simule.repondre(_reponse(503))
    with pytest.raises(BackendIndisponible):
        api_client.rechercher(api, JETON, "x", 1)


def test_rechercher_cookie_mal_forme_sans_appel(api, backend_simule):
    assert api_client.rechercher(api, "pas un jeton", "x", 1) is Refus.SESSION_REFUSEE
    assert backend_simule.requetes == []
