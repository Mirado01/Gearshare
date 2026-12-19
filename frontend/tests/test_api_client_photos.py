"""Client de l'API : photo d'une annonce (EVOL-003, étape 4 ; AC-13 à AC-17, partie client).

Seul le transport est simulé. Le client relaie les octets et le type annoncé, sans rien juger (AC-17).
"""

import httpx2
import pytest

from app import api_client
from app.api_client import Materiel, Photo, Refus, ReponseInattendue
from app.config import get_settings

JETON = "jeton.temoin.signe"
PNG = b"\x89PNG\r\n\x1a\n-octets-temoins"


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


# --- envoyer_photo ---


def test_envoyer_photo_relaie_octets_et_type(api, backend_simule):
    backend_simule.repondre(lambda r: httpx2.Response(204))
    assert api_client.envoyer_photo(api, JETON, 5, PNG, "image/png") is None
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path) == ("PUT", "/items/5/photo")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert requete.headers["content-type"] == "image/png"
    assert requete.content == PNG


def test_envoyer_photo_type_absent_relaye_tel_quel(api, backend_simule):
    # Le client ne juge pas le type : un type absent devient application/octet-stream (le backend dira 415)
    backend_simule.repondre(_reponse(415))
    assert api_client.envoyer_photo(api, JETON, 5, PNG, "") is Refus.PHOTO_FORMAT_REFUSE
    assert backend_simule.requetes[0].headers["content-type"] == "application/octet-stream"


def test_envoyer_photo_delai_allonge(api, backend_simule):
    vus = []

    def capter(requete):
        vus.append(requete.extensions["timeout"]["read"])
        return httpx2.Response(204)

    backend_simule.repondre(capter)
    api_client.envoyer_photo(api, JETON, 5, PNG, "image/png")
    assert vus == [api_client.DELAI_ENVOI_SECONDES]


@pytest.mark.parametrize(("statut", "corps", "attendu"), [
    (401, None, Refus.SESSION_REFUSEE),
    (403, None, Refus.PAS_PROPRIETAIRE),
    (404, None, Refus.INTROUVABLE),
    (413, None, Refus.PHOTO_TROP_VOLUMINEUSE),
    (415, None, Refus.PHOTO_FORMAT_REFUSE),
    (422, {"detail": "Image illisible ou format non accepté"}, Refus.PHOTO_ILLISIBLE),
    (422, {"detail": "Dimensions de l'image non acceptées"}, Refus.PHOTO_DIMENSIONS),
    (422, {"detail": [{"loc": ["path", "item_id"], "type": "less_than_equal"}]}, Refus.INTROUVABLE),
], ids=["401", "403", "404", "413", "415", "422_illisible", "422_dimensions", "422_identifiant"])
def test_envoyer_photo_refus_prevus(api, backend_simule, statut, corps, attendu):
    backend_simule.repondre(_reponse(statut, corps))
    assert api_client.envoyer_photo(api, JETON, 5, PNG, "image/png") is attendu


def test_envoyer_photo_hors_contrat(api, backend_simule):
    backend_simule.repondre(_reponse(500))
    with pytest.raises(ReponseInattendue):
        api_client.envoyer_photo(api, JETON, 5, PNG, "image/png")


def test_envoyer_photo_jeton_mal_forme_sans_appel(api, backend_simule):
    assert api_client.envoyer_photo(api, "pas-un-jeton", 5, PNG, "image/png") is Refus.SESSION_REFUSEE
    assert backend_simule.requetes == []


# --- supprimer_photo ---


@pytest.mark.parametrize(("statut", "corps", "attendu"), [
    (204, None, None),
    (401, None, Refus.SESSION_REFUSEE),
    (403, None, Refus.PAS_PROPRIETAIRE),
    (404, {"detail": "Photo introuvable"}, Refus.PHOTO_INTROUVABLE),
    (404, {"detail": "Objet introuvable"}, Refus.INTROUVABLE),
    (422, {"detail": [{"loc": ["path", "item_id"], "type": "less_than_equal"}]}, Refus.INTROUVABLE),
], ids=["204", "401", "403", "404_photo", "404_objet", "422_identifiant"])
def test_supprimer_photo(api, backend_simule, statut, corps, attendu):
    backend_simule.repondre(lambda r: httpx2.Response(204) if statut == 204 else _reponse(statut, corps)(r))
    assert api_client.supprimer_photo(api, JETON, 5) is attendu
    assert (backend_simule.requetes[0].method, backend_simule.requetes[0].url.path) == ("DELETE", "/items/5/photo")


# --- lire_photo ---


@pytest.mark.parametrize("type_", ["image/jpeg", "image/png", "image/webp"])
def test_lire_photo(api, backend_simule, type_):
    backend_simule.repondre(lambda r: httpx2.Response(200, content=PNG, headers={"Content-Type": type_}))
    assert api_client.lire_photo(api, JETON, 5) == Photo(contenu=PNG, media_type=type_)
    assert backend_simule.requetes[0].headers["authorization"] == f"Bearer {JETON}"


@pytest.mark.parametrize("type_", ["text/html", "image/svg+xml", "image/gif", ""])
def test_lire_photo_type_hors_contrat(api, backend_simule, type_):
    # Jamais un autre type relayé au navigateur (XSS par un type deviné)
    backend_simule.repondre(lambda r: httpx2.Response(200, content=PNG, headers={"Content-Type": type_}))
    with pytest.raises(ReponseInattendue):
        api_client.lire_photo(api, JETON, 5)


IDENTIFIANT_REFUSE = {"detail": [{"loc": ["path", "item_id"], "type": "less_than_equal"}]}


@pytest.mark.parametrize(("statut", "corps", "attendu"), [(401, None, Refus.SESSION_REFUSEE), (404, None, Refus.INTROUVABLE),
                                                          (422, IDENTIFIANT_REFUSE, Refus.INTROUVABLE)])
def test_lire_photo_refus(api, backend_simule, statut, corps, attendu):
    backend_simule.repondre(_reponse(statut, corps))
    assert api_client.lire_photo(api, JETON, 5) is attendu


@pytest.mark.parametrize("fonction", [
    lambda api: api_client.envoyer_photo(api, JETON, 5, PNG, "image/png"),
    lambda api: api_client.supprimer_photo(api, JETON, 5),
    lambda api: api_client.lire_photo(api, JETON, 5),
], ids=["envoyer", "supprimer", "lire"])
@pytest.mark.parametrize("corps", [{"detail": "Autre refus"}, {"detail": [{"loc": ["body"], "type": "missing"}]}],
                         ids=["texte_inconnu", "autre_champ"])
def test_422_hors_contrat(api, backend_simule, fonction, corps):
    """Revue du code, m3 : seul le 422 de l'identifiant vaut « introuvable » ; tout autre 422 est hors contrat."""
    backend_simule.repondre(_reponse(422, corps))
    with pytest.raises(ReponseInattendue):
        fonction(api)


# --- Materiel : propriétaire et présence d'une photo ---


def test_materiel_lit_proprietaire_et_photo(api, backend_simule):
    objet = {"id": 5, "owner_id": 7, "title": "T", "description": "D", "created_at": "2026-12-17T10:00:00+00:00",
             "has_photo": True}
    backend_simule.repondre(_reponse(200, objet))
    assert api_client.lire_materiel(api, JETON, 5) == Materiel(id=5, titre="T", description="D", proprietaire_id=7,
                                                               a_une_photo=True)


@pytest.mark.parametrize("modif", [{"has_photo": "oui"}, {"has_photo": None}, {"owner_id": "7"}],
                         ids=["photo_texte", "photo_nulle", "proprietaire_texte"])
def test_materiel_hors_contrat(api, backend_simule, modif):
    objet = {"id": 5, "owner_id": 7, "title": "T", "description": "D", "has_photo": False, **modif}
    backend_simule.repondre(_reponse(200, objet))
    with pytest.raises(ReponseInattendue):
        api_client.lire_materiel(api, JETON, 5)
