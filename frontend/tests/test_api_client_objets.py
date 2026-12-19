"""Client de l'API : objets à prêter (FEATURE-002, étape 4 ; AC-10 et AC-11, partie client).

Seul le transport est simulé ; le client réel est construit par le code de production.
"""

import json

import httpx2
import pytest

from app import api_client
from app.api_client import BackendIndisponible, Materiel, Refus, ReponseInattendue
from app.config import get_settings

JETON = "jeton.temoin.signe"
OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "Tente", "description": "Deux places.", "created_at": "2026-12-17T10:00:00+00:00"}


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


# --- publier ---


def test_publier_envoie_le_jeton_et_le_corps(api, backend_simule):
    # Given une API qui accepte la publication
    backend_simule.repondre(_reponse(201, OBJET))
    # When le frontend publie
    resultat = api_client.publier(api, JETON, "Tente", "Deux places.")
    # Then POST /items, Authorization: Bearer, corps JSON {title, description} ; l'identifiant est renvoyé
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path) == ("POST", "/items")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert json.loads(requete.content) == {"title": "Tente", "description": "Deux places."}
    assert resultat == 5


@pytest.mark.parametrize(("statut", "attendu"), [(401, Refus.SESSION_REFUSEE), (422, Refus.DONNEES_INVALIDES)])
def test_publier_refus_prevus(api, backend_simule, statut, attendu):
    backend_simule.repondre(_reponse(statut))
    assert api_client.publier(api, JETON, "Tente", "Deux places.") is attendu


@pytest.mark.parametrize(
    "fabrique",
    [_reponse(500), _reponse(404), _reponse(201, {"title": "sans id"}), _reponse(201, {"id": "5"}),
     lambda r: httpx2.Response(201, content=b"pas du json")],
    ids=["500", "404", "id_absent", "id_texte", "non_json"],
)
def test_publier_reponse_hors_contrat(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(ReponseInattendue):
        api_client.publier(api, JETON, "Tente", "Deux places.")


def test_publier_api_indisponible(api, backend_simule):
    backend_simule.repondre(_reponse(503))
    with pytest.raises(BackendIndisponible):
        api_client.publier(api, JETON, "Tente", "Deux places.")


# --- lire_materiel ---


def test_lire_materiel_envoie_le_jeton(api, backend_simule):
    backend_simule.repondre(_reponse(200, OBJET))
    resultat = api_client.lire_materiel(api, JETON, 5)
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path) == ("GET", "/items/5")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert resultat == Materiel(id=5, titre="Tente", description="Deux places.", proprietaire_id=7, a_une_photo=False)


@pytest.mark.parametrize(
    ("statut", "attendu"),
    [(401, Refus.SESSION_REFUSEE), (404, Refus.INTROUVABLE), (422, Refus.INTROUVABLE)],
    ids=["401", "404", "422_identifiant_hors_bigint"],
)
def test_lire_materiel_refus_prevus(api, backend_simule, statut, attendu):
    # 422 : identifiant que l'API refuse (au-delà de BIGINT) → page 404, pas 502 (revue du plan, I2)
    backend_simule.repondre(_reponse(statut))
    assert api_client.lire_materiel(api, JETON, 5) is attendu


@pytest.mark.parametrize(
    "fabrique",
    [_reponse(500), _reponse(200, {**OBJET, "title": None}), _reponse(200, {"id": 5})],
    ids=["500", "titre_null", "champs_absents"],
)
def test_lire_materiel_hors_contrat(api, backend_simule, fabrique):
    backend_simule.repondre(fabrique)
    with pytest.raises(ReponseInattendue):
        api_client.lire_materiel(api, JETON, 5)


@pytest.mark.parametrize("appel", ["publier", "lire_materiel"])
def test_cookie_mal_forme_sans_appel(api, backend_simule, appel):
    # Given un cookie de session qui n'a pas la forme d'un jeton
    # When / Then session refusée, sans aucun appel à l'API (le cookie n'entre jamais dans un en-tête)
    if appel == "publier":
        resultat = api_client.publier(api, "pas un jeton", "Tente", "Deux places.")
    else:
        resultat = api_client.lire_materiel(api, "pas un jeton", 5)
    assert resultat is Refus.SESSION_REFUSEE
    assert backend_simule.requetes == []
