"""Formulaire de publication d'un objet (FEATURE-002, étape 5 ; AC-9, AC-10, AC-12).

Le frontend relaie l'API : la session est validée par GET /users/me (revue du plan, I3), la
publication par POST /items. Seul le transport est simulé.
"""

import httpx2
import pytest
from aides_formulaires import CHAMP_CSRF, JETON, jeton_csrf, repondre, set_cookies

PROFIL = {"id": 7, "email": "a@exemple.org", "has_avatar": False}
OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "Tente", "description": "Deux places.", "created_at": "2026-12-17T10:00:00+00:00"}
CHAMPS = {"titre": "Tente", "description": "Deux places."}


def selon_chemin(reponses: dict):
    """Fabrique de BackendSimule : une réponse par chemin appelé."""
    return lambda requete: reponses[requete.url.path](requete)


def _avec_session(client, jeton=JETON):
    client.cookies.set("gearshare_session", jeton)


def _formulaire_affiche(client, backend_simule, reponse_publication):
    """Affiche le formulaire avec une session acceptée, programme la réponse de POST /items et
    renvoie le jeton anti-CSRF du navigateur."""
    _avec_session(client)
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, PROFIL), "/items": reponse_publication}))
    return jeton_csrf(client, "/materiel/nouveau")


def _assert_session_effacee(reponse):
    [efface] = set_cookies(reponse, "gearshare_session")
    assert "max-age=0" in efface.lower()


# --- Formulaire (AC-9) ---


def test_formulaire_sans_session_redirige(client, backend_simule):
    # Given un navigateur sans cookie de session
    # When il demande le formulaire
    reponse = client.get("/materiel/nouveau", follow_redirects=False)
    # Then 303 vers la connexion, sans appel à l'API
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []


def test_formulaire_session_refusee_efface_le_cookie(client, backend_simule):
    # Given un cookie de session que l'API refuse (GET /users/me → 401)
    _avec_session(client)
    backend_simule.repondre(repondre(401))
    # When le formulaire est demandé
    reponse = client.get("/materiel/nouveau", follow_redirects=False)
    # Then cookie effacé et 303 vers la connexion
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    _assert_session_effacee(reponse)


def test_formulaire_affiche_le_jeton_csrf(client, backend_simule):
    # Given une session acceptée par l'API
    _avec_session(client)
    backend_simule.repondre(repondre(200, PROFIL))
    # When le formulaire est demandé
    page = client.get("/materiel/nouveau")
    # Then 200, session vérifiée par GET /users/me, formulaire POST /materiel avec le jeton anti-CSRF
    assert page.status_code == 200
    assert [r.url.path for r in backend_simule.requetes] == ["/users/me"]
    assert '<form method="post" action="/materiel" enctype="multipart/form-data">' in page.text
    assert CHAMP_CSRF.search(page.text).group(1) == client.cookies["gearshare_csrf"]


def test_formulaire_sans_attribut_de_validation(client, backend_simule):
    # Given / When le formulaire affiché
    _avec_session(client)
    backend_simule.repondre(repondre(200, PROFIL))
    page = client.get("/materiel/nouveau").text
    # Then aucune règle de saisie côté frontend : l'API décide (AC-12)
    for attribut in ("required", "maxlength", "minlength", "pattern"):
        assert attribut not in page


# --- Publication (AC-9, AC-10) ---


@pytest.mark.parametrize("cas", ["jeton_absent", "jeton_different", "cookie_absent"])
def test_publier_sans_csrf_403_sans_appel(client, backend_simule, cas):
    # Given un formulaire affiché, puis une soumission sans jeton anti-CSRF valide
    csrf = _formulaire_affiche(client, backend_simule, repondre(201, OBJET))
    appels_avant = len(backend_simule.requetes)
    if cas == "jeton_absent":
        donnees = dict(CHAMPS)
    elif cas == "jeton_different":
        donnees = {**CHAMPS, "csrf": csrf[:-1] + ("A" if csrf[-1] != "A" else "B")}
    else:
        client.cookies.delete("gearshare_csrf")
        donnees = {**CHAMPS, "csrf": csrf}
    # When le formulaire est envoyé
    reponse = client.post("/materiel", data=donnees, follow_redirects=False)
    # Then 403, sans appel à l'API ni cookie touché (le CSRF est vérifié en premier)
    assert reponse.status_code == 403
    assert len(backend_simule.requetes) == appels_avant
    assert set_cookies(reponse, "gearshare_session") == []


def test_publier_redirige_vers_l_annonce(client, backend_simule):
    # Given un formulaire affiché avec une session acceptée, et une API qui crée l'objet 5
    csrf = _formulaire_affiche(client, backend_simule, repondre(201, OBJET))
    # When le formulaire est envoyé
    reponse = client.post("/materiel", data={**CHAMPS, "csrf": csrf}, follow_redirects=False)
    # Then POST /items avec le jeton de session, puis 303 vers l'annonce (Post/Redirect/Get)
    requete = backend_simule.requetes[-1]
    assert (requete.method, requete.url.path) == ("POST", "/items")
    assert requete.headers["authorization"] == f"Bearer {JETON}"
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5")


def test_publier_422_reaffiche_la_saisie(client, backend_simule):
    # Given une API qui refuse les données (422)
    csrf = _formulaire_affiche(client, backend_simule, repondre(422))
    saisie = {"titre": "<b>Tente</b>", "description": "Deux & places"}
    # When le formulaire est envoyé
    page = client.post("/materiel", data={**saisie, "csrf": csrf})
    # Then 422, saisie réaffichée ÉCHAPPÉE, message fixe, formulaire toujours protégé
    assert page.status_code == 422
    assert "&lt;b&gt;Tente&lt;/b&gt;" in page.text and "<b>Tente</b>" not in page.text
    assert "Deux &amp; places" in page.text
    assert "Données invalides" in page.text
    assert CHAMP_CSRF.search(page.text)


def test_publier_sans_session_redirige_sans_appel(client, backend_simule):
    # Given un formulaire affiché, puis la session supprimée du navigateur
    csrf = _formulaire_affiche(client, backend_simule, repondre(201, OBJET))
    client.cookies.delete("gearshare_session")
    appels_avant = len(backend_simule.requetes)
    # When il est envoyé
    reponse = client.post("/materiel", data={**CHAMPS, "csrf": csrf}, follow_redirects=False)
    # Then 303 vers la connexion, sans appel à l'API
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert len(backend_simule.requetes) == appels_avant


def test_publier_session_refusee_redirige(client, backend_simule):
    # Given une API qui refuse le jeton à la publication (expiré entre-temps : 401)
    csrf = _formulaire_affiche(client, backend_simule, repondre(401))
    # When le formulaire est envoyé
    reponse = client.post("/materiel", data={**CHAMPS, "csrf": csrf}, follow_redirects=False)
    # Then cookie effacé et 303 vers la connexion
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    _assert_session_effacee(reponse)


@pytest.mark.parametrize(
    ("fabrique", "statut"),
    [(repondre(503), 503), (lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x")), 503), (repondre(500), 502)],
    ids=["api_503", "reseau", "api_500"],
)
def test_publier_erreurs_de_l_api(client, backend_simule, fabrique, statut):
    # Given une API indisponible (503, réseau) ou en erreur (500, hors contrat)
    csrf = _formulaire_affiche(client, backend_simule, fabrique)
    # When le formulaire est envoyé
    page = client.post("/materiel", data={**CHAMPS, "csrf": csrf})
    # Then page 503 ou 502, sans toucher à la session
    assert page.status_code == statut
    assert set_cookies(page, "gearshare_session") == []
