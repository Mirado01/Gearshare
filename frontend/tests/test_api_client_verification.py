"""Client de la vérification d'adresse vers l'API (EVOL-001, étape 6 ; AC-18 à AC-20, partie client).

Seul le transport est simulé. Le client relaie les réponses de l'API ; il reconnaît les corps fixes
du contrat par égalité exacte (ADR-009), jamais par un texte approché.
"""

import json

import httpx2
import pytest
from fastapi.testclient import TestClient

from app import api_client
from app.api_client import BackendIndisponible, CompteNonVerifie, DonneesInvalides, Refus, ReponseInattendue
from app.config import get_settings
from app.main import app
from aides_formulaires import JETON as JETON_PAGE, set_cookies

EMAIL = "a@exemple.org"
JETON = "jeton.temoin.signe"
NON_VERIFIE = {"detail": "Adresse e-mail non vérifiée"}


@pytest.fixture
def api(backend_simule):
    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def _reponse(statut: int, corps=None):
    if statut == 204:
        return lambda requete: httpx2.Response(204)
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


# --- verifier_email ---


def test_verifier_email_envoie_du_json(api, backend_simule):
    backend_simule.repondre(_reponse(204))
    assert api_client.verifier_email(api, EMAIL, "042917") is None
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path) == ("POST", "/email-verifications")
    assert json.loads(requete.content) == {"email": EMAIL, "code": "042917"}
    assert "authorization" not in requete.headers


@pytest.mark.parametrize(
    ("statut", "corps", "attendu"),
    [(400, {"detail": "Code incorrect"}, Refus.CODE_INCORRECT),
     (400, {"detail": "Trop de tentatives : demandez un nouveau code"}, Refus.TROP_DE_TENTATIVES),
     (400, {"detail": "Code expiré : demandez un nouveau code"}, Refus.CODE_EXPIRE),
     (400, {"detail": "autre refus"}, Refus.CODE_REFUSE),
     (409, {"detail": "Adresse e-mail déjà vérifiée"}, Refus.DEJA_VERIFIEE)],
    ids=["incorrect", "trop_de_tentatives", "expire", "autre_400", "deja_verifiee"],
)
def test_verifier_email_204_et_refus(api, backend_simule, statut, corps, attendu):
    backend_simule.repondre(_reponse(statut, corps))
    assert api_client.verifier_email(api, EMAIL, "123456") is attendu


def test_verifier_email_422_detaille(api, backend_simule):
    corps = {"detail": [{"loc": ["body", "code"], "type": "string_pattern_mismatch", "msg": "x"}]}
    backend_simule.repondre(_reponse(422, corps))
    resultat = api_client.verifier_email(api, EMAIL, "12")
    assert isinstance(resultat, DonneesInvalides) and resultat.erreurs[0].champ == "code"


# --- renvoyer_code ---


def test_renvoyer_code_202_429_503(api, backend_simule):
    backend_simule.repondre(_reponse(202, {"detail": "Si un compte non vérifié existe, un nouveau code a été envoyé"}))
    assert api_client.renvoyer_code(api, EMAIL) is None
    assert json.loads(backend_simule.requetes[-1].content) == {"email": EMAIL}
    assert backend_simule.requetes[-1].url.path == "/verification-codes"
    backend_simule.repondre(_reponse(429, {"detail": "Patientez avant de demander un nouveau code"}))
    assert api_client.renvoyer_code(api, EMAIL) is Refus.RENVOI_TROP_RAPIDE
    # 503 de l'ENVOI (corps exact) : refus affiché sur la page (revue du plan, I3)
    backend_simule.repondre(_reponse(503, {"detail": "Envoi du code impossible, réessayez plus tard"}))
    assert api_client.renvoyer_code(api, EMAIL) is Refus.ENVOI_IMPOSSIBLE
    # 503 de la BASE (autre corps) : indisponibilité générale, page 503
    backend_simule.repondre(_reponse(503, {"detail": "Service indisponible"}))
    with pytest.raises(BackendIndisponible):
        api_client.renvoyer_code(api, EMAIL)


def test_renvoyer_code_statut_imprevu_502(api, backend_simule):
    backend_simule.repondre(_reponse(500))
    with pytest.raises(ReponseInattendue):
        api_client.renvoyer_code(api, EMAIL)


# --- 403 « non vérifié » ---


def test_se_connecter_403_non_verifie_est_un_refus(api, backend_simule):
    # La connexion n'a pas de jeton : le 403 est un refus, traité par la page (cookie de préremplissage)
    backend_simule.repondre(_reponse(403, NON_VERIFIE))
    assert api_client.se_connecter(api, EMAIL, "Mot-de-passe-42") is Refus.NON_VERIFIE


@pytest.mark.parametrize(
    "appel",
    [lambda api: api_client.lire_profil(api, JETON), lambda api: api_client.rechercher(api, JETON, "", 1),
     lambda api: api_client.reserver(api, JETON, 5, "2030-01-10", "2030-01-12"),
     lambda api: api_client.lire_emprunts(api, JETON)],
    ids=["lire_profil", "rechercher", "reserver", "lire_emprunts"],
)
def test_403_non_verifie_leve_compte_non_verifie_partout(api, backend_simule, appel):
    backend_simule.repondre(_reponse(403, NON_VERIFIE))
    with pytest.raises(CompteNonVerifie):
        appel(api)


def test_autre_403_inchange(api, backend_simule):
    # Le 403 « propre objet » de la réservation reste un refus ordinaire
    backend_simule.repondre(_reponse(403, {"detail": "Vous ne pouvez pas réserver votre propre objet"}))
    assert api_client.reserver(api, JETON, 5, "2030-01-10", "2030-01-12") is Refus.PROPRE_OBJET


# --- Gestionnaire central (AC-20) ---


def test_gestionnaire_redirige_et_efface_la_session(backend_simule):
    # Given une session dont le compte n'est pas vérifié ; When une page protégée est demandée
    backend_simule.repondre(_reponse(403, NON_VERIFIE))
    with TestClient(app) as client:
        client.cookies.set("gearshare_session", JETON_PAGE)
        reponse = client.get("/profil", follow_redirects=False)
    # Then 303 vers la vérification, session effacée
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/verification?non_verifie=1")
    [efface] = set_cookies(reponse, "gearshare_session")
    assert "max-age=0" in efface.lower()


# --- Délai des requêtes qui envoient un e-mail (revue de la PR EVOL-001, I1) ---


@pytest.mark.parametrize(
    ("appel", "statut"),
    [(lambda api: api_client.inscrire(api, EMAIL, "Mot-de-passe-42"), 201),
     (lambda api: api_client.renvoyer_code(api, EMAIL), 202)],
    ids=["inscription", "renvoi"],
)
def test_requetes_avec_envoi_ont_un_delai_allonge(api, backend_simule, appel, statut):
    # Given l'API qui envoie un e-mail pendant la requête (délai SMTP du backend : 2 s par opération)
    backend_simule.repondre(_reponse(statut, {"id": 1, "email": EMAIL}))
    appel(api)
    # Then le frontend attend jusqu'à DELAI_ENVOI_SECONDES, sans abandonner une inscription réussie
    delais = backend_simule.requetes[-1].extensions["timeout"]
    assert delais["read"] == api_client.DELAI_ENVOI_SECONDES == 15


def test_autres_requetes_gardent_le_delai_court(api, backend_simule):
    backend_simule.repondre(_reponse(204))
    api_client.verifier_email(api, EMAIL, "123456")
    assert backend_simule.requetes[-1].extensions["timeout"]["read"] == api_client.DELAI_SECONDES
