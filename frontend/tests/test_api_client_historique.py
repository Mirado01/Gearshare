"""Client de l'API : historique (FEATURE-005, étape 3 ; AC-11 et AC-12, partie client)."""

from datetime import date

import httpx2
import pytest

from app import api_client
from app.api_client import BackendIndisponible, EntreeHistorique, Refus, ReponseInattendue
from app.config import get_settings

JETON = "jeton.temoin.signe"
EMPRUNT = {"id": 3, "item_id": 5, "item_title": "Perceuse", "start_date": "2030-01-10", "end_date": "2030-01-12",
           "status": "en_cours", "owner_email": "b@exemple.org", "has_review": False, "can_review": False}
PRET = {"id": 4, "item_id": 6, "item_title": "Tente", "start_date": "2030-02-01", "end_date": "2030-02-01",
        "status": "a_venir", "borrower_email": "c@exemple.org"}
LECTURES = {"lire_emprunts": ("/users/me/borrowings", EMPRUNT), "lire_prets": ("/users/me/loans", PRET)}


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


def test_lire_emprunts(api, backend_simule):
    # Given une API qui renvoie un emprunt
    backend_simule.repondre(_reponse(200, [EMPRUNT]))
    # When le frontend lit les emprunts
    resultat = api_client.lire_emprunts(api, JETON)
    # Then GET /users/me/borrowings avec le Bearer, et l'entrée avec l'e-mail du propriétaire en contact
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.headers["authorization"]) == ("GET", "/users/me/borrowings", f"Bearer {JETON}")
    assert resultat == [EntreeHistorique(id=3, item_id=5, titre="Perceuse", debut=date(2030, 1, 10), fin=date(2030, 1, 12),
                                         statut="en_cours", contact="b@exemple.org")]


def test_lire_prets(api, backend_simule):
    backend_simule.repondre(_reponse(200, [PRET]))
    resultat = api_client.lire_prets(api, JETON)
    [requete] = backend_simule.requetes
    assert requete.url.path == "/users/me/loans"
    assert resultat == [EntreeHistorique(id=4, item_id=6, titre="Tente", debut=date(2030, 2, 1), fin=date(2030, 2, 1),
                                         statut="a_venir", contact="c@exemple.org")]


@pytest.mark.parametrize("lecture", LECTURES)
def test_historique_vide(api, backend_simule, lecture):
    backend_simule.repondre(_reponse(200, []))
    assert getattr(api_client, lecture)(api, JETON) == []


@pytest.mark.parametrize("lecture", LECTURES)
def test_historique_session_refusee(api, backend_simule, lecture):
    backend_simule.repondre(_reponse(401))
    assert getattr(api_client, lecture)(api, JETON) is Refus.SESSION_REFUSEE


@pytest.mark.parametrize("lecture", LECTURES)
def test_cookie_mal_forme_sans_appel(api, backend_simule, lecture):
    # Given un cookie qui n'a pas la forme d'un JWT (revue du plan, m3) ; Then refus sans appel
    assert getattr(api_client, lecture)(api, "pas un jeton") is Refus.SESSION_REFUSEE
    assert backend_simule.requetes == []


def _modifie(lecture, **champs):
    _, entree = LECTURES[lecture]
    return [{**entree, **champs}]


@pytest.mark.parametrize("lecture", LECTURES)
@pytest.mark.parametrize(
    "corps",
    [
        pytest.param(lambda l: {"detail": "objet au lieu d'une liste"}, id="objet_au_lieu_de_liste"),
        pytest.param(lambda l: _modifie(l, status="annulee"), id="statut_inconnu"),
        pytest.param(lambda l: _modifie(l, start_date="2030-13-01"), id="date_impossible"),
        pytest.param(lambda l: [{k: v for k, v in LECTURES[l][1].items() if k != "item_title"}], id="champ_manquant"),
        pytest.param(lambda l: _modifie(l, item_id="5"), id="identifiant_texte"),
        pytest.param(lambda l: _modifie(l, owner_email=None, borrower_email=None), id="contact_absent"),
    ],
)
def test_historique_hors_contrat(api, backend_simule, lecture, corps):
    backend_simule.repondre(_reponse(200, corps(lecture)))
    with pytest.raises(ReponseInattendue):
        getattr(api_client, lecture)(api, JETON)


@pytest.mark.parametrize("fabrique", [_reponse(500), _reponse(404), lambda r: httpx2.Response(200, content=b"pas du json")],
                         ids=["500", "404", "non_json"])
def test_historique_statut_ou_corps_inattendu(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(ReponseInattendue):
        api_client.lire_emprunts(api, JETON)


def test_historique_api_indisponible(api, backend_simule):
    backend_simule.repondre(_reponse(503))
    with pytest.raises(BackendIndisponible):
        api_client.lire_prets(api, JETON)


# --- FEATURE-006 : indicateurs d'avis des emprunts (AC-8, AC-12) ---


def test_emprunts_indicateurs_lus(api, backend_simule):
    # Given deux emprunts : l'un avec avis, l'autre où un avis est possible
    backend_simule.repondre(_reponse(200, [{**EMPRUNT, "has_review": True}, {**EMPRUNT, "id": 9, "can_review": True}]))
    # When / Then les indicateurs reçus sont repris tels quels
    resultat = api_client.lire_emprunts(api, JETON)
    assert [(e.id, e.avis_depose, e.avis_possible) for e in resultat] == [(3, True, False), (9, False, True)]


@pytest.mark.parametrize(
    "corps",
    [
        pytest.param({k: v for k, v in EMPRUNT.items() if k != "can_review"}, id="indicateur_absent"),
        pytest.param({**EMPRUNT, "has_review": "false"}, id="indicateur_texte"),
        pytest.param({**EMPRUNT, "can_review": 1}, id="indicateur_entier"),
    ],
)
def test_emprunts_indicateur_absent_hors_contrat(api, backend_simule, corps):
    backend_simule.repondre(_reponse(200, [corps]))
    with pytest.raises(ReponseInattendue):
        api_client.lire_emprunts(api, JETON)


def test_prets_sans_indicateurs(api, backend_simule):
    # Given un prêt (aucun indicateur dans le contrat) ; Then lu sans avis possible
    backend_simule.repondre(_reponse(200, [PRET]))
    [pret] = api_client.lire_prets(api, JETON)
    assert (pret.avis_depose, pret.avis_possible) == (False, False)
