"""Page d'une annonce (FEATURE-002, étape 5 ; AC-11). Depuis FEATURE-004, la page lit aussi les
périodes réservées (GET /items/{id}/reservations)."""

import pytest
from aides_formulaires import JETON, repondre, selon_chemin, set_cookies

OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "<script>alert(1)</script>", "description": "Ligne 1\nLigne 2 & fin",
         "created_at": "2026-12-17T10:00:00+00:00"}
AUCUN_AVIS = {"count": 0, "average": None, "reviews": []}


def _avec_session(client):
    client.cookies.set("gearshare_session", JETON)


def test_annonce_affiche_titre_et_description_echappes(client, backend_simule):
    # Given une session acceptée et une annonce dont le titre contient du HTML
    _avec_session(client)
    backend_simule.repondre(selon_chemin({"/items/5": repondre(200, OBJET), "/items/5/reservations": repondre(200, []),
                                          "/items/5/suggestions": repondre(200, []),  # EVOL-005
                                          "/items/5/reviews": repondre(200, AUCUN_AVIS),
                                          "/users/me": repondre(200, {"id": 8, "email": "e@exemple.org", "has_avatar": False})}))  # EVOL-003 : pas le propriétaire
    # When la page de l'annonce est demandée
    page = client.get("/materiel/5")
    # Then GET /items/5 puis ses périodes, ses suggestions (EVOL-005) et ses avis (FEATURE-006), avec le jeton ; titre et description échappés (R2)
    assert [(r.url.path, r.headers["authorization"]) for r in backend_simule.requetes] == [
        ("/items/5", f"Bearer {JETON}"), ("/items/5/reservations", f"Bearer {JETON}"),
        ("/items/5/suggestions", f"Bearer {JETON}"), ("/items/5/reviews", f"Bearer {JETON}"),
        ("/users/me", f"Bearer {JETON}")]  # EVOL-003 : propriétaire ? (affichage du formulaire de photo)
    assert page.status_code == 200
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text and "<script>alert" not in page.text
    assert "Ligne 1\nLigne 2 &amp; fin" in page.text
    assert 'texte-multiligne"' in page.text  # SEC-001 : plus de style en ligne (CSP)
    # And pas de mise en cache (annonce réservée aux étudiants connectés ; revue du plan, m9)
    assert page.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("statut", [404, 422], ids=["absente", "identifiant_refuse_par_l_api"])
def test_annonce_absente_404(client, backend_simule, statut):
    # Given une API qui ne trouve pas l'annonce (404), ou refuse l'identifiant (422 : au-delà de BIGINT)
    _avec_session(client)
    backend_simule.repondre(repondre(statut))
    # When / Then page 404 en HTML, jamais 502 (revue du plan, I2)
    page = client.get("/materiel/9223372036854775808" if statut == 422 else "/materiel/5")
    assert page.status_code == 404
    assert page.headers["content-type"].startswith("text/html")
    assert "introuvable" in page.text.lower()


@pytest.mark.parametrize("identifiant", ["0", "abc", "-1", "01", "1.0", "1" * 20])
def test_annonce_identifiant_mal_forme_404_sans_appel(client, backend_simule, identifiant):
    # Given un identifiant qui n'est pas la forme d'un identifiant d'annonce
    _avec_session(client)
    # When / Then page 404, sans appel à l'API
    page = client.get(f"/materiel/{identifiant}")
    assert page.status_code == 404
    assert page.headers["content-type"].startswith("text/html")
    assert backend_simule.requetes == []


def test_annonce_sans_session_redirige(client, backend_simule):
    # Given aucun cookie de session
    # When / Then 303 vers la connexion, sans appel
    reponse = client.get("/materiel/5", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []


def test_annonce_session_refusee_efface_le_cookie(client, backend_simule):
    # Given une session refusée par l'API (401)
    _avec_session(client)
    backend_simule.repondre(repondre(401))
    # When / Then cookie effacé, 303 vers la connexion
    reponse = client.get("/materiel/5", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    [efface] = set_cookies(reponse, "gearshare_session")
    assert "max-age=0" in efface.lower()


def test_navigation_propose_la_publication(client, backend_simule):
    # Given / When la page d'accueil (le backend répond « disponible »)
    backend_simule.repondre(repondre(200, {"status": "ok", "database": "ok"}))
    # Then un lien vers le formulaire de publication
    assert 'href="/materiel/nouveau"' in client.get("/").text
