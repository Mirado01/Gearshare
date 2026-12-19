"""Client de l'API : photo de profil (EVOL-004, étape 3 ; AC-9 à AC-12, partie client).

Seul le transport est simulé. Le client relaie octets et type annoncé sans les juger ; il ne reconnaît
que les statuts du contrat de /users/me/avatar (revue du plan, I1) : tout le reste est hors contrat.
"""

import httpx2
import pytest

from app import api_client
from app.api_client import CompteNonVerifie, Photo, Profil, Refus, ReponseInattendue
from app.config import get_settings

JETON = "jeton.temoin.signe"
PNG = b"\x89PNG\r\n\x1a\n-octets-temoins"
INTROUVABLE = {"detail": "Photo introuvable"}
NON_VERIFIE = {"detail": "Adresse e-mail non vérifiée"}


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


# --- envoyer_avatar ---


def test_envoyer_avatar_relaie_octets_et_type(api, backend_simule):
    backend_simule.repondre(lambda r: httpx2.Response(204))
    assert api_client.envoyer_avatar(api, JETON, PNG, "image/webp") is None
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.content) == ("PUT", "/users/me/avatar", PNG)
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert requete.headers["content-type"] == "image/webp"
    assert requete.extensions["timeout"]["read"] == api_client.DELAI_ENVOI_SECONDES


@pytest.mark.parametrize(("statut", "corps", "attendu"), [
    (401, None, Refus.SESSION_REFUSEE),
    (413, None, Refus.PHOTO_TROP_VOLUMINEUSE),
    (415, None, Refus.PHOTO_FORMAT_REFUSE),
    (422, {"detail": "Image illisible ou format non accepté"}, Refus.PHOTO_ILLISIBLE),
    (422, {"detail": "Dimensions de l'image non acceptées"}, Refus.PHOTO_DIMENSIONS),
], ids=["401", "413", "415", "422_illisible", "422_dimensions"])
def test_envoyer_avatar_refus_prevus(api, backend_simule, statut, corps, attendu):
    backend_simule.repondre(_reponse(statut, corps))
    assert api_client.envoyer_avatar(api, JETON, PNG, "image/png") is attendu


# --- Hors contrat (revue du plan, I1) : jamais de sens « annonce » pour l'avatar ---


APPELS = {
    "envoyer": lambda api: api_client.envoyer_avatar(api, JETON, PNG, "image/png"),
    "supprimer": lambda api: api_client.supprimer_avatar(api, JETON),
    "lire": lambda api: api_client.lire_avatar(api, JETON),
}


@pytest.mark.parametrize("appel", APPELS)
@pytest.mark.parametrize(("statut", "corps"), [
    (403, {"detail": "Seul le propriétaire peut modifier la photo"}),
    (404, {"detail": "Not Found"}),
    (422, {"detail": [{"loc": ["path", "item_id"], "type": "less_than_equal"}]}),
    (500, None),
], ids=["403_autre", "404_generique", "422_identifiant", "500"])
def test_statut_hors_contrat(api, backend_simule, appel, statut, corps):
    backend_simule.repondre(_reponse(statut, corps))
    with pytest.raises(ReponseInattendue):
        APPELS[appel](api)


@pytest.mark.parametrize("appel", APPELS)
def test_compte_non_verifie(api, backend_simule, appel):
    backend_simule.repondre(_reponse(403, NON_VERIFIE))
    with pytest.raises(CompteNonVerifie):
        APPELS[appel](api)


@pytest.mark.parametrize("appel", APPELS)
def test_jeton_mal_forme_sans_appel(api, backend_simule, appel):
    resultat = {
        "envoyer": lambda: api_client.envoyer_avatar(api, "pas-un-jeton", PNG, "image/png"),
        "supprimer": lambda: api_client.supprimer_avatar(api, "pas-un-jeton"),
        "lire": lambda: api_client.lire_avatar(api, "pas-un-jeton"),
    }[appel]()
    assert resultat is Refus.SESSION_REFUSEE and backend_simule.requetes == []


# --- supprimer_avatar ---


@pytest.mark.parametrize(("statut", "corps", "attendu"), [
    (204, None, None),
    (401, None, Refus.SESSION_REFUSEE),
    (404, INTROUVABLE, Refus.PHOTO_INTROUVABLE),
], ids=["204", "401", "404_photo"])
def test_supprimer_avatar(api, backend_simule, statut, corps, attendu):
    backend_simule.repondre(lambda r: httpx2.Response(204) if statut == 204 else _reponse(statut, corps)(r))
    assert api_client.supprimer_avatar(api, JETON) is attendu
    assert (backend_simule.requetes[0].method, backend_simule.requetes[0].url.path) == ("DELETE", "/users/me/avatar")


# --- lire_avatar ---


@pytest.mark.parametrize("type_", ["image/jpeg", "image/png", "image/webp"])
def test_lire_avatar(api, backend_simule, type_):
    backend_simule.repondre(lambda r: httpx2.Response(200, content=PNG, headers={"Content-Type": type_}))
    assert api_client.lire_avatar(api, JETON) == Photo(contenu=PNG, media_type=type_)
    assert backend_simule.requetes[0].url.path == "/users/me/avatar"


@pytest.mark.parametrize("type_", ["text/html", "image/svg+xml", ""])
def test_lire_avatar_type_hors_contrat(api, backend_simule, type_):
    backend_simule.repondre(lambda r: httpx2.Response(200, content=PNG, headers={"Content-Type": type_}))
    with pytest.raises(ReponseInattendue):
        api_client.lire_avatar(api, JETON)


@pytest.mark.parametrize(("statut", "corps", "attendu"), [(401, None, Refus.SESSION_REFUSEE),
                                                          (404, INTROUVABLE, Refus.PHOTO_INTROUVABLE)])
def test_lire_avatar_refus(api, backend_simule, statut, corps, attendu):
    backend_simule.repondre(_reponse(statut, corps))
    assert api_client.lire_avatar(api, JETON) is attendu


# --- Profil : présence de la photo (contrat strict) ---


@pytest.mark.parametrize("valeur", [True, False])
def test_profil_lit_has_avatar(api, backend_simule, valeur):
    backend_simule.repondre(_reponse(200, {"id": 7, "email": "a@exemple.org", "has_avatar": valeur}))
    assert api_client.lire_profil(api, JETON) == Profil(id=7, email="a@exemple.org", a_une_photo=valeur)


@pytest.mark.parametrize("corps", [{"id": 7, "email": "a@exemple.org"}, {"id": 7, "email": "a@exemple.org", "has_avatar": "oui"}],
                         ids=["absent", "texte"])
def test_profil_has_avatar_hors_contrat(api, backend_simule, corps):
    backend_simule.repondre(_reponse(200, corps))
    with pytest.raises(ReponseInattendue):
        api_client.lire_profil(api, JETON)
