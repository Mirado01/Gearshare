"""Suggestions de disponibilités sur la page de l'annonce (EVOL-005, étape 4 ; AC-11 à AC-14).

Les plages viennent de l'API (GET /items/{id}/suggestions) : le frontend ne calcule aucune date. Le
lien d'une plage préremplit le formulaire avec son PREMIER jour, en début et en fin (option 7.1 c).
"""

import re

import httpx2
import pytest
from markupsafe import escape
from aides_formulaires import CHAMP_CSRF, JETON, repondre, selon_chemin, set_cookies

OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "Perceuse", "description": "Deux batteries.", "created_at": "2026-12-17T10:00:00+00:00"}
SUGGESTIONS = [{"start_date": "2030-01-01", "end_date": "2030-01-09"}, {"start_date": "2030-01-13", "end_date": "2030-01-13"}]
RESERVATION = {"id": 3, "item_id": 5, "borrower_id": 8, "start_date": "2030-01-13", "end_date": "2030-01-13",
               "created_at": "2026-12-17T10:00:00+00:00"}
FORMULAIRE = re.compile(r'<form method="post" action="/materiel/5/reservations">.*?</form>', re.S)


def _api(suggestions=None):
    return selon_chemin({
        "/items/5": repondre(200, OBJET),
        "/items/5/reservations": repondre(200, []),
        "/items/5/suggestions": suggestions or repondre(200, SUGGESTIONS),
        "/items/5/reviews": repondre(200, {"count": 0, "average": None, "reviews": []}),
        "/users/me": repondre(200, {"id": 8, "email": "e@exemple.org", "has_avatar": False}),  # EVOL-003 : pas le propriétaire
        "/reservations": repondre(201, RESERVATION),
    })


def _page(client, backend_simule, chemin="/materiel/5", **reponses):
    client.cookies.set("gearshare_session", JETON)
    backend_simule.repondre(_api(**reponses))
    return client.get(chemin, follow_redirects=False)


def _valeur(page, champ: str) -> str:
    return re.search(rf'id="{champ}" name="{champ}" value="([^"]*)"', page.text).group(1)


def test_annonce_affiche_les_suggestions_en_liens(client, backend_simule):
    # Given une API qui propose deux plages ; When la page de l'annonce est affichée
    page = _page(client, backend_simule)
    # Then la section liste les plages complètes, chacune en lien vers le formulaire prérempli avec
    # son premier jour en début ET en fin (AC-11, option 7.1 c)
    assert page.status_code == 200
    assert "Disponibilités suggérées" in page.text
    assert "du 01/01/2030 au 09/01/2030" in page.text and "du 13/01/2030 au 13/01/2030" in page.text
    assert 'href="/materiel/5?debut=2030-01-01&amp;fin=2030-01-01#reserver"' in page.text
    assert 'href="/materiel/5?debut=2030-01-13&amp;fin=2030-01-13#reserver"' in page.text
    assert 'id="reserver"' in page.text


def test_annonce_sans_suggestion_message(client, backend_simule):
    page = _page(client, backend_simule, suggestions=repondre(200, []))
    assert "Aucune disponibilité dans les 60 prochains jours." in page.text


def test_lien_preremplit_le_formulaire(client, backend_simule):
    # When on suit le lien d'une plage ; Then les deux champs de date valent son premier jour (AC-12)
    page = _page(client, backend_simule, "/materiel/5?debut=2030-01-01&fin=2030-01-01")
    assert (_valeur(page, "debut"), _valeur(page, "fin")) == ("2030-01-01", "2030-01-01")


def test_preremplissage_echappe_la_saisie(client, backend_simule):
    # Given des paramètres d'URL forgés ; Then ils sont échappés dans le champ, jamais interprétés (R3)
    forge = '"><script>alert(1)</script>'
    client.cookies.set("gearshare_session", JETON)
    backend_simule.repondre(_api())
    page = client.get("/materiel/5", params={"debut": forge, "fin": "x"})
    assert str(escape(forge)) in page.text
    assert "<script>alert(1)" not in page.text


def test_preremplissage_sans_controle_du_frontend(client, backend_simule):
    # Given une valeur absurde dans l'URL ; Then recopiée telle quelle : l'API jugera à l'envoi (AC-12, AC-13)
    page = _page(client, backend_simule, "/materiel/5?debut=pas-une-date&fin=2030-02-30")
    assert (_valeur(page, "debut"), _valeur(page, "fin")) == ("pas-une-date", "2030-02-30")
    formulaire = FORMULAIRE.search(page.text).group(0)
    assert not re.search(r"\b(min|max|required)\b", formulaire)


def test_reservation_preremplie_suit_le_chemin_existant(client, backend_simule):
    # Given la page affichée, puis le lien de la 2e plage suivi
    page = _page(client, backend_simule)
    lien = re.search(r'href="(/materiel/5\?debut=2030-01-13[^"#]*)#reserver"', page.text).group(1).replace("&amp;", "&")
    preremplie = client.get(lien)
    # When le formulaire prérempli est envoyé tel quel
    donnees = {"debut": _valeur(preremplie, "debut"), "fin": _valeur(preremplie, "fin"),
               "csrf": CHAMP_CSRF.search(preremplie.text).group(1)}
    reponse = client.post("/materiel/5/reservations", data=donnees, follow_redirects=False)
    # Then POST /reservations avec ces dates, puis 303 vers la confirmation (AC-13)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5?reservation=confirmee")
    envoi = [r for r in backend_simule.requetes if r.url.path == "/reservations"][-1]
    assert b'"start_date":"2030-01-13"' in envoi.content.replace(b" ", b"")
    assert b'"end_date":"2030-01-13"' in envoi.content.replace(b" ", b"")


@pytest.mark.parametrize(
    ("fabrique", "statut"),
    [(repondre(404), 404), (repondre(503), 503),
     (lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x")), 503),
     (repondre(200, {"start_date": "x"}), 502), (repondre(500), 502)],
    ids=["404", "api_503", "reseau", "hors_contrat", "api_500"],
)
def test_suggestions_refusees_chemins_d_erreur(client, backend_simule, fabrique, statut):
    # Given une lecture des suggestions qui échoue ; Then le chemin commun de la page (AC-14)
    page = _page(client, backend_simule, suggestions=fabrique)
    assert page.status_code == statut
    assert set_cookies(page, "gearshare_session") == []


def test_suggestions_session_refusee_redirige_et_efface(client, backend_simule):
    # Given un 401 à la lecture des suggestions ; Then cookie effacé et redirection (AC-14)
    page = _page(client, backend_simule, suggestions=repondre(401))
    assert (page.status_code, page.headers["location"]) == (303, "/connexion")
    [efface] = set_cookies(page, "gearshare_session")
    assert "max-age=0" in efface.lower()
