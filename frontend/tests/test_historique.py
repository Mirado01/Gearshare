"""Page « Mon historique » (FEATURE-005, étape 4 ; AC-9 à AC-12)."""

import httpx2
import pytest
from aides_formulaires import JETON, repondre, selon_chemin, set_cookies

EMPRUNTS = "/users/me/borrowings"
PRETS = "/users/me/loans"
EMPRUNT = {"id": 3, "item_id": 5, "item_title": "Perceuse <b>pro</b>", "start_date": "2030-01-10",
           "end_date": "2030-01-12", "status": "en_cours", "owner_email": "b@exemple.org",
           "has_review": False, "can_review": False}
PRET = {"id": 4, "item_id": 6, "item_title": "Tente", "start_date": "2030-02-01", "end_date": "2030-02-03",
        "status": "terminee", "borrower_email": "c@exemple.org"}


def _avec_session(client, jeton=JETON):
    client.cookies.set("gearshare_session", jeton)


def _api(emprunts=None, prets=None):
    return selon_chemin({EMPRUNTS: emprunts or repondre(200, []), PRETS: prets or repondre(200, [])})


def test_historique_affiche_les_deux_parties(client, backend_simule):
    # Given une session acceptée, un emprunt et un prêt
    _avec_session(client)
    backend_simule.repondre(_api(repondre(200, [EMPRUNT]), repondre(200, [PRET])))
    # When la page est demandée
    page = client.get("/historique")
    # Then les deux lectures avec le jeton, puis les deux parties avec lien, dates, libellé et contact
    assert [(r.url.path, r.headers["authorization"]) for r in backend_simule.requetes] == [
        (EMPRUNTS, f"Bearer {JETON}"), (PRETS, f"Bearer {JETON}")]
    assert page.status_code == 200
    texte = page.text
    assert texte.index("Mes emprunts") < texte.index("Perceuse") < texte.index("Mes prêts") < texte.index("Tente")
    assert 'href="/materiel/5"' in texte and 'href="/materiel/6"' in texte
    assert "du 10/01/2030 au 12/01/2030" in texte and "du 01/02/2030 au 03/02/2030" in texte
    assert "En cours" in texte and "Terminée" in texte
    assert "Propriétaire : b@exemple.org" in texte and "Emprunteur : c@exemple.org" in texte
    # And pas de mise en cache (page personnelle)
    assert page.headers["cache-control"] == "no-store"


def test_historique_libelle_suit_le_statut_recu(client, backend_simule):
    # Given un statut « à venir » sur des dates passées : le frontend ne compare aucune date (AC-12)
    _avec_session(client)
    backend_simule.repondre(_api(repondre(200, [{**EMPRUNT, "start_date": "2000-01-01", "end_date": "2000-01-02",
                                                 "status": "a_venir"}])))
    # When / Then le libellé affiché est celui du statut reçu
    texte = client.get("/historique").text
    assert "À venir" in texte and "Terminée" not in texte and "En cours" not in texte


def test_historique_echappe_les_donnees(client, backend_simule):
    # Given un titre contenant du HTML
    _avec_session(client)
    backend_simule.repondre(_api(repondre(200, [EMPRUNT])))
    # When / Then il est échappé
    texte = client.get("/historique").text
    assert "Perceuse &lt;b&gt;pro&lt;/b&gt;" in texte and "<b>pro</b>" not in texte


def test_historique_vide(client, backend_simule):
    # Given aucun emprunt ni prêt ; When / Then les deux messages (AC-10)
    _avec_session(client)
    backend_simule.repondre(_api())
    page = client.get("/historique")
    assert page.status_code == 200
    assert "Vous n'avez encore rien emprunté." in page.text  # texte fixe du gabarit, non échappé
    assert "Aucune réservation sur vos objets." in page.text


def test_historique_sans_session(client, backend_simule):
    # Given aucun cookie ; When / Then 303 vers la connexion, sans appel
    reponse = client.get("/historique", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []


@pytest.mark.parametrize(
    ("jeton", "fabrique"),
    [(JETON, _api(repondre(401))), (JETON, _api(prets=repondre(401))), ("pas un jeton", _api())],
    ids=["emprunts_401", "prets_401", "cookie_mal_forme"],
)
def test_historique_session_refusee(client, backend_simule, jeton, fabrique):
    # Given une session refusée par l'API, ou un cookie mal formé (revue du plan, m3)
    _avec_session(client, jeton)
    backend_simule.repondre(fabrique)
    # When / Then cookie effacé, 303 vers la connexion
    reponse = client.get("/historique", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    [efface] = set_cookies(reponse, "gearshare_session")
    assert "max-age=0" in efface.lower()


@pytest.mark.parametrize(
    "fabrique",
    [repondre(503), lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x"))],
    ids=["api_503", "reseau"],
)
def test_historique_backend_indisponible_503(client, backend_simule, fabrique):
    _avec_session(client)
    backend_simule.repondre(fabrique)
    page = client.get("/historique")
    assert page.status_code == 503
    assert set_cookies(page, "gearshare_session") == []


@pytest.mark.parametrize(
    "fabrique",
    [_api(repondre(500)), _api(prets=repondre(200, [{**PRET, "status": "annulee"}]))],
    ids=["api_500", "statut_inconnu"],
)
def test_historique_reponse_inattendue_502(client, backend_simule, fabrique):
    _avec_session(client)
    backend_simule.repondre(fabrique)
    page = client.get("/historique")
    assert page.status_code == 502
    assert set_cookies(page, "gearshare_session") == []


def test_navigation_propose_l_historique(client, backend_simule):
    # Given / When la page d'accueil ; Then un lien vers l'historique
    backend_simule.repondre(repondre(200, {"status": "ok", "database": "ok"}))
    assert 'href="/historique"' in client.get("/").text
