"""Réserver depuis la page de l'annonce (FEATURE-004, étape 5 ; AC-10 à AC-13)."""

import httpx2
import pytest
from markupsafe import escape
from aides_formulaires import CHAMP_CSRF, JETON, jeton_csrf, repondre, selon_chemin, set_cookies

OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "Perceuse", "description": "Deux batteries.", "created_at": "2026-12-17T10:00:00+00:00"}
PERIODES = [{"start_date": "2030-01-10", "end_date": "2030-01-12"}]
RESERVATION = {"id": 3, "item_id": 5, "borrower_id": 8, "start_date": "2030-01-20", "end_date": "2030-01-21",
               "created_at": "2026-12-17T10:00:00+00:00"}
DATES = {"debut": "2030-01-20", "fin": "2030-01-21"}


def _api(reservation=None, objet=None, periodes=None):
    return selon_chemin({
        "/items/5": objet or repondre(200, OBJET),
        "/items/5/reservations": periodes or repondre(200, PERIODES),
        "/items/5/suggestions": repondre(200, []),  # EVOL-005
        "/reservations": reservation or repondre(201, RESERVATION),
        "/items/5/reviews": repondre(200, {"count": 0, "average": None, "reviews": []}),  # FEATURE-006
        "/users/me": repondre(200, {"id": 8, "email": "e@exemple.org", "has_avatar": False}),  # EVOL-003 : pas le propriétaire
    })


def _annonce_affichee(client, backend_simule, **reponses):
    """Session acceptée, page de l'annonce affichée ; renvoie le jeton anti-CSRF."""
    client.cookies.set("gearshare_session", JETON)
    backend_simule.repondre(_api(**reponses))
    return jeton_csrf(client, "/materiel/5")


def _reserver(client, csrf, **donnees):
    return client.post("/materiel/5/reservations", data={**DATES, "csrf": csrf, **donnees}, follow_redirects=False)


# --- Affichage (AC-10, AC-13) ---


def test_annonce_affiche_les_periodes_et_le_formulaire(client, backend_simule):
    client.cookies.set("gearshare_session", JETON)
    backend_simule.repondre(_api())
    page = client.get("/materiel/5")
    assert page.status_code == 200
    assert "du 10/01/2030 au 12/01/2030" in page.text
    assert '<form method="post" action="/materiel/5/reservations">' in page.text
    assert CHAMP_CSRF.search(page.text).group(1) == client.cookies["gearshare_csrf"]
    # Aucune règle de saisie dans le frontend (AC-13)
    for attribut in ("required", "min=", "max=", "pattern"):
        assert attribut not in page.text


def test_annonce_sans_reservation_a_venir(client, backend_simule):
    client.cookies.set("gearshare_session", JETON)
    backend_simule.repondre(_api(periodes=repondre(200, [])))
    assert "Aucune réservation à venir." in client.get("/materiel/5").text


# --- Réservation (AC-11) ---


def test_reserver_csrf_absent_403_sans_appel(client, backend_simule):
    _annonce_affichee(client, backend_simule)
    appels = len(backend_simule.requetes)
    reponse = client.post("/materiel/5/reservations", data=DATES, follow_redirects=False)
    assert reponse.status_code == 403
    assert len(backend_simule.requetes) == appels


def test_reserver_redirige_puis_confirme(client, backend_simule):
    csrf = _annonce_affichee(client, backend_simule)
    reponse = _reserver(client, csrf)
    # POST /reservations avec le jeton et les dates saisies telles quelles
    requete = backend_simule.requetes[-1]
    assert (requete.method, requete.url.path, requete.headers["authorization"]) == ("POST", "/reservations", f"Bearer {JETON}")
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5?reservation=confirmee")
    # Après la redirection, message fixe de confirmation
    assert "Votre réservation est confirmée." in client.get("/materiel/5?reservation=confirmee").text


# --- Refus (AC-12) ---


@pytest.mark.parametrize(
    ("statut", "message"),
    [(409, "Ce créneau chevauche une réservation existante."),
     (422, "Veuillez vérifier les dates saisies."),
     (403, "Vous ne pouvez pas réserver votre propre matériel.")],
)
def test_reserver_refus_reaffiche_l_annonce(client, backend_simule, statut, message):
    csrf = _annonce_affichee(client, backend_simule, reservation=repondre(statut))
    page = _reserver(client, csrf, debut="<b>2030</b>")
    assert page.status_code == statut
    assert str(escape(message)) in page.text  # apostrophe échappée par Jinja2
    # La saisie est réaffichée, échappée ; l'annonce et ses périodes aussi ; le formulaire reste protégé
    assert 'value="&lt;b&gt;2030&lt;/b&gt;"' in page.text and "<b>2030</b>" not in page.text
    assert "Perceuse" in page.text and "du 10/01/2030 au 12/01/2030" in page.text
    assert CHAMP_CSRF.search(page.text)


def test_reserver_objet_disparu_404(client, backend_simule):
    csrf = _annonce_affichee(client, backend_simule)
    backend_simule.repondre(_api(reservation=repondre(404), objet=repondre(404)))
    assert _reserver(client, csrf).status_code == 404


def test_reserver_identifiant_au_dela_de_bigint_404(client, backend_simule):
    # L'API refuse item_id en 422, puis la relecture de l'annonce renvoie « introuvable » → 404 (revue du plan, m4)
    csrf = _annonce_affichee(client, backend_simule)
    grand = "9300000000000000000"
    backend_simule.repondre(selon_chemin({"/reservations": repondre(422), f"/items/{grand}": repondre(422)}))
    page = client.post(f"/materiel/{grand}/reservations", data={**DATES, "csrf": csrf})
    assert page.status_code == 404


def test_reserver_identifiant_mal_forme_404_sans_appel(client, backend_simule):
    csrf = _annonce_affichee(client, backend_simule)
    appels = len(backend_simule.requetes)
    assert client.post("/materiel/abc/reservations", data={**DATES, "csrf": csrf}).status_code == 404
    assert len(backend_simule.requetes) == appels


def test_reserver_sans_session_redirige_sans_appel(client, backend_simule):
    csrf = _annonce_affichee(client, backend_simule)
    client.cookies.delete("gearshare_session")
    appels = len(backend_simule.requetes)
    reponse = _reserver(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert len(backend_simule.requetes) == appels


def test_reserver_session_refusee_redirige(client, backend_simule):
    csrf = _annonce_affichee(client, backend_simule, reservation=repondre(401))
    reponse = _reserver(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    [efface] = set_cookies(reponse, "gearshare_session")
    assert "max-age=0" in efface.lower()


@pytest.mark.parametrize(
    ("fabrique", "statut"),
    [(repondre(503), 503), (lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x")), 503), (repondre(500), 502)],
    ids=["api_503", "reseau", "api_500"],
)
def test_reserver_erreurs_de_l_api(client, backend_simule, fabrique, statut):
    csrf = _annonce_affichee(client, backend_simule, reservation=fabrique)
    page = _reserver(client, csrf)
    assert page.status_code == statut
    assert set_cookies(page, "gearshare_session") == []
