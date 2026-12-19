"""Photo de profil sur le site (EVOL-004, étape 4 ; AC-9 à AC-13).

Backend simulé. Le frontend relaie, sans juger ni le format ni la taille (AC-12).
"""

import httpx2
import pytest
from aides_formulaires import JETON, jeton_csrf, repondre, selon_chemin

PNG = b"\x89PNG\r\n\x1a\n-octets-temoins"
AVATAR = "/users/me/avatar"


def _profil(photo: bool) -> dict:
    return {"id": 7, "email": "a@exemple.org", "has_avatar": photo}


def _connecte(client):
    client.cookies.set("gearshare_session", JETON)


def _csrf(client, backend_simule, photo=False) -> str:
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, _profil(photo))}))
    jeton = jeton_csrf(client, "/profil")
    backend_simule.requetes.clear()
    return jeton


def _statut(statut, corps=None):
    def reponse(requete):
        if statut == 204:
            return httpx2.Response(204)
        return httpx2.Response(statut, json=corps or {"detail": "x"})
    return reponse


def _envoyer(client, csrf, fichier=("p.png", PNG, "image/png")):
    return client.post("/profil/photo", data={"csrf": csrf}, files={"photo": fichier}, follow_redirects=False)


# --- AC-9 : page du profil ---


def test_profil_avec_photo(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, _profil(True))}))
    page = client.get("/profil")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    assert '<img class="photo-profil" src="/profil/photo" alt="Ma photo de profil">' in page.text
    assert 'action="/profil/photo"' in page.text and 'enctype="multipart/form-data"' in page.text
    assert 'action="/profil/photo/suppression"' in page.text
    assert 'data-apercu="apercu-photo"' in page.text
    assert '<script src="/static/apercu-photo.js" defer></script>' in page.text


def test_profil_sans_photo_image_par_defaut(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, _profil(False))}))
    page = client.get("/profil")
    assert 'src="/static/avatar-par-defaut.svg"' in page.text
    assert 'action="/profil/photo"' in page.text
    assert "/profil/photo/suppression" not in page.text and 'src="/profil/photo"' not in page.text


@pytest.mark.parametrize(("code", "message"), [
    ("ajoutee", "Votre photo de profil a été enregistrée."),
    ("supprimee", "Votre photo de profil a été supprimée."),
    ("photo_introuvable", "Vous n'avez pas de photo de profil."),
    ("trop_volumineuse", "La photo est trop volumineuse (2 Mo au plus)."),
    ("format_refuse", "Format non accepté : choisissez une image JPEG, PNG ou WebP."),
    ("illisible", "Le fichier n'est pas une image JPEG, PNG ou WebP lisible."),
    ("dimensions", "Les dimensions de l'image ne sont pas acceptées."),
    ("aucune", "Choisissez une photo avant d'envoyer."),
])
def test_message_par_code(client, backend_simule, code, message):
    """Revue du plan, I2 : textes exacts du profil, jamais ceux d'une annonce."""
    _connecte(client)
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, _profil(False))}))
    page = client.get(f"/profil?photo={code}")
    assert message.replace("'", "&#39;") in page.text
    assert "annonce" not in page.text.split('class="message-photo"')[1].split("</p>")[0]


@pytest.mark.parametrize("code", ["pas_proprietaire", "<script>", "inconnu"])
def test_code_sans_message_sur_le_profil(client, backend_simule, code):
    _connecte(client)
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, _profil(False))}))
    page = client.get(f"/profil?photo={code}")
    assert page.status_code == 200 and 'class="message-photo"' not in page.text and "<script>" not in page.text


# --- AC-10 : relais ---


@pytest.mark.parametrize("type_", ["image/jpeg", "image/png", "image/webp"])
def test_relais(client, backend_simule, type_):
    _connecte(client)
    backend_simule.repondre(lambda r: httpx2.Response(200, content=PNG, headers={"Content-Type": type_}))
    reponse = client.get("/profil/photo")
    assert (reponse.status_code, reponse.content, reponse.headers["content-type"]) == (200, PNG, type_)
    assert reponse.headers["cache-control"] == "no-store"
    assert reponse.headers["x-content-type-options"] == "nosniff"
    [requete] = backend_simule.requetes
    assert (requete.url.path, requete.headers["authorization"]) == (AVATAR, f"Bearer {JETON}")


def test_relais_sans_photo_404(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(repondre(404, {"detail": "Photo introuvable"}))
    assert client.get("/profil/photo").status_code == 404


def test_relais_type_hors_contrat_502(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(lambda r: httpx2.Response(200, content=b"<script>", headers={"Content-Type": "text/html"}))
    reponse = client.get("/profil/photo")
    assert reponse.status_code == 502 and "<script>" not in reponse.text


def test_relais_sans_session(client, backend_simule):
    reponse = client.get("/profil/photo", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []


def test_relais_session_refusee(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(repondre(401, {"detail": "Authentification requise"}))
    reponse = client.get("/profil/photo", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")


# --- AC-11 : changer ou supprimer ---


def test_changer_la_photo(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_statut(204))
    reponse = _envoyer(client, csrf, ("p.webp", PNG, "image/webp"))
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/profil?photo=ajoutee")
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.content) == ("PUT", AVATAR, PNG)
    assert requete.headers["content-type"] == "image/webp"


@pytest.mark.parametrize(("statut", "corps", "code"), [
    (413, None, "trop_volumineuse"),
    (415, None, "format_refuse"),
    (422, {"detail": "Image illisible ou format non accepté"}, "illisible"),
    (422, {"detail": "Dimensions de l'image non acceptées"}, "dimensions"),
])
def test_changer_refus(client, backend_simule, statut, corps, code):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_statut(statut, corps))
    reponse = _envoyer(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, f"/profil?photo={code}")


def test_changer_sans_fichier_aucun_appel(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    reponse = _envoyer(client, csrf, ("", b"", "application/octet-stream"))
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/profil?photo=aucune")
    assert backend_simule.requetes == []


def test_changer_session_refusee(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_statut(401))
    reponse = _envoyer(client, csrf)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")


def test_relais_borne_a_limite_plus_un_octet(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_statut(413))
    _envoyer(client, csrf, ("g.png", b"x" * (2 * 1024 * 1024 + 10_000), "image/png"))
    assert len(backend_simule.requetes[0].content) == 2 * 1024 * 1024 + 1


@pytest.mark.parametrize("chemin", ["/profil/photo", "/profil/photo/suppression"])
def test_sans_csrf_403_sans_appel(client, backend_simule, chemin):
    _connecte(client)
    reponse = client.post(chemin, data={"csrf": "faux"}, files={"photo": ("p.png", PNG, "image/png")})
    assert reponse.status_code == 403 and backend_simule.requetes == []


@pytest.mark.parametrize("chemin", ["/profil/photo", "/profil/photo/suppression"])
def test_post_sans_session_redirige(client, backend_simule, chemin):
    csrf = _csrf(client, backend_simule)
    client.cookies.delete("gearshare_session")
    reponse = client.post(chemin, data={"csrf": csrf}, files={"photo": ("p.png", PNG, "image/png")},
                          follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []


@pytest.mark.parametrize(("statut", "corps", "code"), [
    (204, None, "supprimee"),
    (404, {"detail": "Photo introuvable"}, "photo_introuvable"),
])
def test_supprimer_la_photo(client, backend_simule, statut, corps, code):
    _connecte(client)
    csrf = _csrf(client, backend_simule, photo=True)
    backend_simule.repondre(_statut(statut, corps))
    reponse = client.post("/profil/photo/suppression", data={"csrf": csrf}, follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, f"/profil?photo={code}")
    assert (backend_simule.requetes[0].method, backend_simule.requetes[0].url.path) == ("DELETE", AVATAR)


def test_supprimer_session_refusee(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule, photo=True)
    backend_simule.repondre(_statut(401))
    reponse = client.post("/profil/photo/suppression", data={"csrf": csrf}, follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")


# --- AC-13 : affichage limité au profil (revue du plan, m4) ---

OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "Perceuse", "description": "D",
         "created_at": "2026-12-17T10:00:00+00:00"}


@pytest.mark.parametrize(("chemin", "reponses"), [
    ("/materiel/5", {"/items/5": repondre(200, OBJET), "/items/5/reservations": repondre(200, []),
                     "/items/5/suggestions": repondre(200, []),
                     "/items/5/reviews": repondre(200, {"count": 0, "average": None, "reviews": []}),
                     "/users/me": repondre(200, _profil(True))}),
    ("/materiel?q=perceuse", {"/items": repondre(200, [OBJET])}),
    ("/historique", {"/users/me/borrowings": repondre(200, []), "/users/me/loans": repondre(200, [])}),
], ids=["annonce", "recherche", "historique"])
def test_photo_de_profil_absente_des_autres_pages(client, backend_simule, chemin, reponses):
    _connecte(client)
    backend_simule.repondre(selon_chemin(reponses))
    page = client.get(chemin)
    assert page.status_code == 200
    assert "/profil/photo" not in page.text and "avatar-par-defaut" not in page.text


def test_avatar_par_defaut_servi(client):
    svg = client.get("/static/avatar-par-defaut.svg")
    assert svg.status_code == 200 and svg.headers["content-type"].startswith("image/svg+xml")
