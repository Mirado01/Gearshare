"""Client de l'API : avis (FEATURE-006, étape 4 ; AC-13 à AC-15, partie client)."""

import json
from datetime import UTC, datetime

import httpx2
import pytest

from app import api_client
from app.api_client import Avis, AvisObjet, BackendIndisponible, Refus, ReponseInattendue
from app.config import get_settings

JETON = "jeton.temoin.signe"
AVIS_OBJET = {
    "count": 2, "average": 4.5,
    "reviews": [
        {"id": 8, "rating": 5, "comment": None, "created_at": "2030-06-14T23:30:00Z"},
        {"id": 7, "rating": 4, "comment": "Bien.\nMerci.", "created_at": "2030-06-01T10:00:00+00:00"},
    ],
}


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


def _corps_envoye(backend_simule) -> dict:
    [requete] = backend_simule.requetes
    return json.loads(requete.content)


# --- Dépôt (AC-13, AC-14) ---


def test_deposer_avis_envoie_entier_et_omet_commentaire_vide(api, backend_simule):
    # Given une API qui accepte l'avis
    backend_simule.repondre(_reponse(201, {"id": 1}))
    # When le frontend dépose la note « 4 » sans commentaire
    resultat = api_client.deposer_avis(api, JETON, 12, "4", "")
    # Then POST /reviews avec le Bearer, la note en entier JSON, sans commentaire
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.headers["authorization"]) == ("POST", "/reviews", f"Bearer {JETON}")
    assert _corps_envoye(backend_simule) == {"reservation_id": 12, "rating": 4}
    assert resultat is None


def test_deposer_avis_crlf_normalise(api, backend_simule):
    # Given un commentaire de textarea (CRLF) ; Then transmis avec des LF (revue du plan, m6)
    backend_simule.repondre(_reponse(201, {"id": 1}))
    api_client.deposer_avis(api, JETON, 12, "5", "Bien.\r\nMerci.")
    assert _corps_envoye(backend_simule) == {"reservation_id": 12, "rating": 5, "comment": "Bien.\nMerci."}


@pytest.mark.parametrize(
    ("note", "envoyee"),
    [("cinq", "cinq"), ("", ""), ("4.5", "4.5"), ("9" * 5000, "9" * 5000), ("４", "４"), ("-1", -1), ("123", 123)],
    ids=["lettres", "vide", "decimale", "tres_longue", "chiffre_pleine_chasse", "negative", "trois_chiffres"],
)
def test_deposer_avis_note_non_numerique_transmise_telle_quelle(api, backend_simule, note, envoyee):
    # Given une note quelconque ; When dépôt ; Then entier seulement pour -?[0-9]{1,3}, sinon chaîne
    # telle quelle, jamais d'exception de conversion (revue du plan, I5) ; l'API juge
    backend_simule.repondre(_reponse(422))
    assert api_client.deposer_avis(api, JETON, 12, note, "") is Refus.DONNEES_INVALIDES
    assert _corps_envoye(backend_simule)["rating"] == envoyee


@pytest.mark.parametrize(
    ("statut", "refus"),
    [(401, Refus.SESSION_REFUSEE), (403, Refus.PAS_VOTRE_EMPRUNT), (404, Refus.INTROUVABLE),
     (409, Refus.AVIS_IMPOSSIBLE), (422, Refus.DONNEES_INVALIDES)],
)
def test_deposer_avis_refus(api, backend_simule, statut, refus):
    backend_simule.repondre(_reponse(statut))
    assert api_client.deposer_avis(api, JETON, 12, "4", "") is refus


def test_deposer_avis_cookie_mal_forme_sans_appel(api, backend_simule):
    assert api_client.deposer_avis(api, "pas un jeton", 12, "4", "") is Refus.SESSION_REFUSEE
    assert backend_simule.requetes == []


@pytest.mark.parametrize("statut", [200, 500, 400])
def test_deposer_avis_statut_inattendu_502(api, backend_simule, statut):
    backend_simule.repondre(_reponse(statut))
    with pytest.raises(ReponseInattendue):
        api_client.deposer_avis(api, JETON, 12, "4", "")


@pytest.mark.parametrize("fabrique", [_reponse(503), lambda r: (_ for _ in ()).throw(httpx2.ConnectError("refus"))],
                         ids=["503", "transport"])
def test_deposer_avis_indisponible(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(BackendIndisponible):
        api_client.deposer_avis(api, JETON, 12, "4", "")


# --- Lecture (AC-15) ---


def test_lire_avis_contenu(api, backend_simule):
    backend_simule.repondre(_reponse(200, AVIS_OBJET))
    resultat = api_client.lire_avis(api, JETON, 5)
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.headers["authorization"]) == ("GET", "/items/5/reviews", f"Bearer {JETON}")
    assert resultat == AvisObjet(nombre=2, moyenne=4.5, avis=[
        Avis(id=8, note=5, commentaire=None, date=datetime(2030, 6, 14, 23, 30, tzinfo=UTC)),
        Avis(id=7, note=4, commentaire="Bien.\nMerci.", date=datetime(2030, 6, 1, 10, 0, tzinfo=UTC)),
    ])


def test_lire_avis_vide(api, backend_simule):
    backend_simule.repondre(_reponse(200, {"count": 0, "average": None, "reviews": []}))
    assert api_client.lire_avis(api, JETON, 5) == AvisObjet(nombre=0, moyenne=None, avis=[])


def _avis_modifie(**champs):
    return {**AVIS_OBJET, "reviews": [{**AVIS_OBJET["reviews"][0], **champs}, AVIS_OBJET["reviews"][1]]}


@pytest.mark.parametrize(
    "corps",
    [
        pytest.param([AVIS_OBJET], id="liste_au_lieu_d_objet"),
        pytest.param({k: v for k, v in AVIS_OBJET.items() if k != "average"}, id="champ_manquant"),
        pytest.param({**AVIS_OBJET, "average": "4.5"}, id="moyenne_non_numerique"),
        pytest.param({**AVIS_OBJET, "average": True}, id="moyenne_booleen"),
        pytest.param({**AVIS_OBJET, "reviews": {"id": 1}}, id="avis_non_liste"),
        pytest.param({**AVIS_OBJET, "count": 3}, id="nombre_incoherent"),
        pytest.param({**AVIS_OBJET, "average": None}, id="moyenne_absente_avec_avis"),
        pytest.param({"count": 0, "average": 4.0, "reviews": []}, id="moyenne_sans_avis"),
        pytest.param(_avis_modifie(rating="5"), id="note_texte"),
        pytest.param(_avis_modifie(comment=3), id="commentaire_non_texte"),
        pytest.param(_avis_modifie(created_at="hier"), id="date_illisible"),
        pytest.param(_avis_modifie(created_at="2030-06-14T23:30:00"), id="date_sans_fuseau"),
    ],
)
def test_lire_avis_hors_contrat(api, backend_simule, corps):
    backend_simule.repondre(_reponse(200, corps))
    with pytest.raises(ReponseInattendue):
        api_client.lire_avis(api, JETON, 5)


@pytest.mark.parametrize(("statut", "refus"), [(401, Refus.SESSION_REFUSEE), (404, Refus.INTROUVABLE), (422, Refus.INTROUVABLE)])
def test_lire_avis_refus(api, backend_simule, statut, refus):
    backend_simule.repondre(_reponse(statut))
    assert api_client.lire_avis(api, JETON, 5) is refus


def test_lire_avis_indisponible(api, backend_simule):
    backend_simule.repondre(_reponse(503))
    with pytest.raises(BackendIndisponible):
        api_client.lire_avis(api, JETON, 5)
