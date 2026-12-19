"""Déposer un avis depuis « Mon historique » et consulter les avis sur l'annonce
(FEATURE-006, étape 5 ; AC-12 à AC-15)."""

import json
import re

import httpx2
import pytest
from aides_formulaires import CHAMP_CSRF, JETON, jeton_csrf, repondre, selon_chemin, set_cookies

EMPRUNTS = "/users/me/borrowings"
PRETS = "/users/me/loans"
BASE = {"item_id": 5, "item_title": "Perceuse", "start_date": "2030-01-10", "end_date": "2030-01-12",
        "owner_email": "b@exemple.org"}
POSSIBLE = {**BASE, "id": 3, "status": "terminee", "has_review": False, "can_review": True}
POSSIBLE_2 = {**BASE, "id": 4, "status": "terminee", "has_review": False, "can_review": True}
DEPOSE = {**BASE, "id": 6, "status": "terminee", "has_review": True, "can_review": False}
EN_COURS = {**BASE, "id": 7, "status": "en_cours", "has_review": False, "can_review": False}
PRET = {"id": 9, "item_id": 8, "item_title": "Tente", "start_date": "2030-01-01", "end_date": "2030-01-02",
        "status": "terminee", "borrower_email": "c@exemple.org"}
FORMULAIRE = re.compile(r'action="/historique/emprunts/(\d+)/avis"')


def _avec_session(client, jeton=JETON):
    client.cookies.set("gearshare_session", jeton)


def _api(emprunts=None, prets=None, avis=None):
    return selon_chemin({
        EMPRUNTS: emprunts or repondre(200, [POSSIBLE]),
        PRETS: prets or repondre(200, [PRET]),
        "/reviews": avis or repondre(201, {"id": 1}),
    })


def _formulaires(page) -> list[int]:
    return [int(i) for i in FORMULAIRE.findall(page.text)]


def _historique_affiche(client, backend_simule, **reponses):
    _avec_session(client)
    backend_simule.repondre(_api(**reponses))
    return jeton_csrf(client, "/historique")


def _deposer(client, csrf, reservation=3, **donnees):
    corps = {"note": "4", "commentaire": "Bien.", "csrf": csrf, **donnees}
    return client.post(f"/historique/emprunts/{reservation}/avis", data=corps, follow_redirects=False)


# --- Affichage dans l'historique (AC-12) ---


def test_formulaire_affiche_seulement_si_can_review(client, backend_simule):
    # Given : avis possible, avis déposé, en cours ; et un emprunt « terminee » SANS indicateur, puis un
    # indicateur contraire au statut : la page suit l'indicateur, jamais le statut (pas de règle métier)
    sans_indicateur = {**POSSIBLE, "id": 10, "can_review": False}
    contraire = {**EN_COURS, "id": 11, "can_review": True}
    _avec_session(client)
    backend_simule.repondre(_api(repondre(200, [POSSIBLE, DEPOSE, EN_COURS, sans_indicateur, contraire])))
    page = client.get("/historique")
    # Then un formulaire pour 3 et 11 seulement, avec note 1 à 5, commentaire et jeton anti-CSRF
    assert page.status_code == 200
    assert _formulaires(page) == [3, 11]
    assert all(f'<option value="{n}">{n}</option>' in page.text for n in range(1, 6))
    assert 'name="commentaire"' in page.text and CHAMP_CSRF.search(page.text)
    # And aucun attribut de validation : l'API juge (pas de règle métier dans le frontend)
    assert "required" not in page.text and "maxlength" not in page.text


def test_avis_depose_affiche(client, backend_simule):
    _avec_session(client)
    backend_simule.repondre(_api(repondre(200, [DEPOSE])))
    page = client.get("/historique")
    assert "Avis déposé" in page.text and _formulaires(page) == []


def test_pas_de_formulaire_dans_mes_prets(client, backend_simule):
    # Given aucun emprunt, un prêt terminé ; Then aucun formulaire (revue du plan, m2)
    _avec_session(client)
    backend_simule.repondre(_api(repondre(200, [])))
    page = client.get("/historique")
    assert _formulaires(page) == [] and "Avis déposé" not in page.text


# --- Envoi (AC-13) ---


def test_deposer_csrf_absent_403_sans_appel(client, backend_simule):
    _avec_session(client)
    reponse = client.post("/historique/emprunts/3/avis", data={"note": "4"}, follow_redirects=False)
    assert reponse.status_code == 403
    assert backend_simule.requetes == []


def test_deposer_succes_303_puis_message(client, backend_simule):
    # Given l'historique affiché ; When l'avis est envoyé
    csrf = _historique_affiche(client, backend_simule)
    reponse = _deposer(client, csrf, note="5", commentaire="Très bien.\r\nMerci.")
    # Then POST /reviews avec le jeton, la réservation de l'URL, la note entière, le commentaire en LF
    requete = backend_simule.requetes[-1]
    assert (requete.method, requete.url.path, requete.headers["authorization"]) == ("POST", "/reviews", f"Bearer {JETON}")
    assert json.loads(requete.content) == {"reservation_id": 3, "rating": 5, "comment": "Très bien.\nMerci."}
    # And 303 vers l'historique, qui affiche la confirmation fixe
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/historique?avis=depose")
    assert "Merci : votre avis est enregistré." in client.get("/historique?avis=depose").text


def test_message_seulement_pour_la_valeur_prevue(client, backend_simule):
    _avec_session(client)
    backend_simule.repondre(_api())
    assert "votre avis est enregistré" not in client.get("/historique?avis=autre").text


# --- Refus (AC-14) ---


@pytest.mark.parametrize(
    ("statut", "message"),
    [
        (409, "Impossible de déposer cet avis : l'emprunt n'est pas terminé ou un avis a déjà été déposé."),
        (422, "Avis invalide : choisissez une note de 1 à 5 et vérifiez le commentaire."),
        (403, "Vous ne pouvez évaluer que vos propres emprunts."),
    ],
)
def test_deposer_refus_409_422_403(client, backend_simule, statut, message):
    csrf = _historique_affiche(client, backend_simule, avis=repondre(statut))
    page = _deposer(client, csrf)
    assert page.status_code == statut
    assert message.replace("'", "&#39;") in page.text
    assert "Mes emprunts" in page.text  # historique réaffiché


def test_saisie_conservee_dans_le_seul_bon_formulaire(client, backend_simule):
    # Given deux emprunts où un avis est possible (revue du plan, I6)
    csrf = _historique_affiche(client, backend_simule, emprunts=repondre(200, [POSSIBLE, POSSIBLE_2]), avis=repondre(422))
    # When l'avis de la réservation 4 est refusé
    page = _deposer(client, csrf, reservation=4, note="2", commentaire="<b>Saisie</b> à garder")
    # Then la saisie revient, échappée, dans le formulaire de 4 seulement
    assert page.status_code == 422
    debut_4 = page.text.index('action="/historique/emprunts/4/avis"')
    debut_3 = page.text.index('action="/historique/emprunts/3/avis"')
    assert debut_3 < debut_4
    assert page.text.count("&lt;b&gt;Saisie&lt;/b&gt; à garder") == 1 and "<b>Saisie</b>" not in page.text
    assert page.text.index("&lt;b&gt;Saisie") > debut_4
    assert page.text.count('<option value="2" selected>2</option>') == 1
    assert page.text.index('<option value="2" selected>') > debut_4


def test_deposer_introuvable_404(client, backend_simule):
    csrf = _historique_affiche(client, backend_simule, avis=repondre(404))
    page = _deposer(client, csrf, reservation=999)
    assert page.status_code == 404 and "introuvable" in page.text.lower()


@pytest.mark.parametrize("identifiant", ["0", "abc", "01", "1" * 20])
def test_identifiant_mal_forme_404_sans_appel(client, backend_simule, identifiant):
    csrf = _historique_affiche(client, backend_simule)
    appels = len(backend_simule.requetes)
    assert _deposer(client, csrf, reservation=identifiant).status_code == 404
    assert len(backend_simule.requetes) == appels


def test_deposer_sans_session_redirige_sans_appel(client, backend_simule):
    csrf = _historique_affiche(client, backend_simule)
    client.cookies.delete("gearshare_session")
    appels = len(backend_simule.requetes)
    reponse = _deposer(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert len(backend_simule.requetes) == appels


def test_deposer_session_refusee_401_connexion(client, backend_simule):
    csrf = _historique_affiche(client, backend_simule, avis=repondre(401))
    reponse = _deposer(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    [efface] = set_cookies(reponse, "gearshare_session")
    assert "max-age=0" in efface.lower()


def test_refus_puis_relecture_401_connexion(client, backend_simule):
    # Given un refus 409, puis une relecture de l'historique refusée (401) (revue du plan, I6)
    csrf = _historique_affiche(client, backend_simule)
    backend_simule.repondre(_api(emprunts=repondre(401), avis=repondre(409)))
    reponse = _deposer(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")


def test_refus_puis_relecture_503(client, backend_simule):
    csrf = _historique_affiche(client, backend_simule)
    backend_simule.repondre(_api(prets=repondre(503), avis=repondre(409)))
    assert _deposer(client, csrf).status_code == 503


@pytest.mark.parametrize(
    "fabrique", [repondre(503), lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x"))], ids=["api_503", "reseau"]
)
def test_deposer_503(client, backend_simule, fabrique):
    csrf = _historique_affiche(client, backend_simule, avis=fabrique)
    page = _deposer(client, csrf)
    assert page.status_code == 503 and set_cookies(page, "gearshare_session") == []


def test_deposer_502(client, backend_simule):
    csrf = _historique_affiche(client, backend_simule, avis=repondre(500))
    assert _deposer(client, csrf).status_code == 502


# --- Consultation sur l'annonce (AC-15) ---

OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "Perceuse", "description": "Deux batteries.", "created_at": "2026-12-17T10:00:00+00:00"}


def _annonce(client, backend_simule, avis):
    _avec_session(client)
    backend_simule.repondre(selon_chemin({"/items/5": repondre(200, OBJET), "/items/5/reservations": repondre(200, []),
                                          "/items/5/suggestions": repondre(200, []),  # EVOL-005
                                          "/items/5/reviews": avis,
                                          "/users/me": repondre(200, {"id": 8, "email": "e@exemple.org", "has_avatar": False})}))  # EVOL-003 : pas le propriétaire
    return client.get("/materiel/5", follow_redirects=False)


def test_annonce_affiche_moyenne_et_avis_echappes(client, backend_simule):
    corps = {"count": 2, "average": 4.5, "reviews": [
        {"id": 8, "rating": 5, "comment": "<script>x</script>\nLigne 2", "created_at": "2030-06-10T10:00:00Z"},
        {"id": 7, "rating": 4, "comment": None, "created_at": "2030-06-01T10:00:00Z"},
    ]}
    page = _annonce(client, backend_simule, repondre(200, corps))
    assert page.status_code == 200
    texte = page.text
    assert "Note moyenne : 4,5 / 5 (2 avis)" in texte
    assert texte.index("5 / 5") < texte.index("4 / 5")
    assert "le 10/06/2030" in texte and "le 01/06/2030" in texte
    assert "&lt;script&gt;x&lt;/script&gt;\nLigne 2" in texte and "<script>x" not in texte


def test_moyenne_entiere_avec_une_decimale(client, backend_simule):
    corps = {"count": 1, "average": 5.0, "reviews": [{"id": 8, "rating": 5, "comment": None, "created_at": "2030-06-10T10:00:00Z"}]}
    assert "Note moyenne : 5,0 / 5 (1 avis)" in _annonce(client, backend_simule, repondre(200, corps)).text


def test_date_de_l_avis_a_paris(client, backend_simule):
    # Given un avis déposé à 23 h 30 UTC le 14/06, soit 01 h 30 le 15/06 à Paris (revue du plan, m4)
    corps = {"count": 1, "average": 3.0, "reviews": [{"id": 8, "rating": 3, "comment": None, "created_at": "2030-06-14T23:30:00Z"}]}
    texte = _annonce(client, backend_simule, repondre(200, corps)).text
    assert "le 15/06/2030" in texte and "14/06/2030" not in texte


def test_annonce_sans_avis(client, backend_simule):
    page = _annonce(client, backend_simule, repondre(200, {"count": 0, "average": None, "reviews": []}))
    assert "Aucun avis pour le moment." in page.text and "Note moyenne" not in page.text


@pytest.mark.parametrize(
    ("fabrique", "statut"),
    [(repondre(401), 303), (repondre(404), 404), (repondre(503), 503), (repondre(500), 502),
     (repondre(200, {"count": 1, "average": 4.0, "reviews": []}), 502)],
    ids=["401", "404", "503", "500", "hors_contrat"],
)
def test_annonce_lecture_avis_erreurs(client, backend_simule, fabrique, statut):
    page = _annonce(client, backend_simule, fabrique)
    assert page.status_code == statut
    if statut == 303:
        assert page.headers["location"] == "/connexion"
