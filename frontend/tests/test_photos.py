"""Pages de la photo d'une annonce (EVOL-003, étape 5 ; AC-13 à AC-18).

Backend simulé. Le frontend relaie, sans juger ni le format ni la taille de l'image (AC-17).
"""

import re

import httpx2
import pytest
from aides_formulaires import JETON, jeton_csrf, repondre, selon_chemin

from app import limite_corps

PROFIL_PROPRIETAIRE = {"id": 7, "email": "p@exemple.org", "has_avatar": False}
PROFIL_AUTRE = {"id": 8, "email": "a@exemple.org", "has_avatar": False}
AUCUN_AVIS = {"count": 0, "average": None, "reviews": []}
PNG = b"\x89PNG\r\n\x1a\n-octets-temoins"


def _objet(photo: bool) -> dict:
    return {"id": 5, "owner_id": 7, "has_photo": photo, "title": "Perceuse", "description": "D",
            "created_at": "2026-12-17T10:00:00+00:00"}


def _annonce(photo=False, profil=PROFIL_PROPRIETAIRE, **autres) -> dict:
    return {"/items/5": repondre(200, _objet(photo)), "/items/5/reservations": repondre(200, []),
            "/items/5/suggestions": repondre(200, []), "/items/5/reviews": repondre(200, AUCUN_AVIS),
            "/users/me": repondre(200, profil), **autres}


def _connecte(client):
    client.cookies.set("gearshare_session", JETON)


def _csrf(client, backend_simule, **reponses) -> str:
    backend_simule.repondre(selon_chemin(_annonce(**reponses)))
    jeton = jeton_csrf(client, "/materiel/5")
    backend_simule.requetes.clear()
    return jeton


def _put(statut, corps=None):
    def repondre_put(requete):
        if statut == 204:
            return httpx2.Response(204)
        return httpx2.Response(statut, json=corps or {"detail": "x"})
    return repondre_put


# --- Page de l'annonce (AC-14) ---


def test_annonce_avec_photo_et_formulaires_du_proprietaire(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin(_annonce(photo=True)))
    page = client.get("/materiel/5")
    assert page.status_code == 200
    assert '<img class="photo-annonce" src="/materiel/5/photo" alt="Photo : Perceuse">' in page.text
    assert 'action="/materiel/5/photo"' in page.text and 'enctype="multipart/form-data"' in page.text
    assert 'action="/materiel/5/photo/suppression"' in page.text
    assert "/users/me" in [r.url.path for r in backend_simule.requetes]


def test_annonce_sans_photo_image_par_defaut_sans_bouton_supprimer(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin(_annonce(photo=False)))
    page = client.get("/materiel/5")
    assert 'src="/static/photo-par-defaut.svg"' in page.text
    assert 'action="/materiel/5/photo"' in page.text
    assert "/photo/suppression" not in page.text


def test_autre_etudiant_ne_voit_pas_les_formulaires(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin(_annonce(photo=True, profil=PROFIL_AUTRE)))
    page = client.get("/materiel/5")
    assert 'src="/materiel/5/photo"' in page.text
    assert 'action="/materiel/5/photo' not in page.text


@pytest.mark.parametrize(("code", "message"), [
    ("ajoutee", "La photo a été enregistrée."),
    ("supprimee", "La photo a été supprimée."),
    ("trop_volumineuse", "La photo est trop volumineuse (2 Mo au plus)."),
    ("format_refuse", "Format non accepté : choisissez une image JPEG, PNG ou WebP."),
    ("illisible", "Le fichier n'est pas une image JPEG, PNG ou WebP lisible."),
    ("dimensions", "Les dimensions de l'image ne sont pas acceptées."),
    ("pas_proprietaire", "Seul le propriétaire de l'annonce peut modifier sa photo."),
    ("aucune", "Choisissez une photo avant d'envoyer."),
    ("photo_introuvable", "Cette annonce n'a pas de photo."),
])
def test_message_de_photo_par_code(client, backend_simule, code, message):
    _connecte(client)
    backend_simule.repondre(selon_chemin(_annonce()))
    page = client.get(f"/materiel/5?photo={code}")
    assert message.replace("'", "&#39;") in page.text


def test_code_de_photo_inconnu_n_affiche_rien(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin(_annonce()))
    page = client.get("/materiel/5?photo=<script>")
    assert page.status_code == 200 and "<script>" not in page.text and 'class="message-photo"' not in page.text


def test_profil_refuse_redirige_vers_la_connexion(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin(_annonce(**{"/users/me": repondre(401)})))
    page = client.get("/materiel/5", follow_redirects=False)
    assert (page.status_code, page.headers["location"]) == (303, "/connexion")


# --- Relais de l'image (AC-15) ---


@pytest.mark.parametrize("type_", ["image/jpeg", "image/png", "image/webp"])
def test_relais_de_l_image(client, backend_simule, type_):
    _connecte(client)
    backend_simule.repondre(lambda r: httpx2.Response(200, content=PNG, headers={"Content-Type": type_}))
    reponse = client.get("/materiel/5/photo")
    assert (reponse.status_code, reponse.content, reponse.headers["content-type"]) == (200, PNG, type_)
    assert reponse.headers["cache-control"] == "private, no-cache"
    assert reponse.headers["x-content-type-options"] == "nosniff"
    [requete] = backend_simule.requetes
    assert (requete.url.path, requete.headers["authorization"]) == ("/items/5/photo", f"Bearer {JETON}")


def test_relais_404(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(repondre(404))
    assert client.get("/materiel/5/photo").status_code == 404


def test_relais_type_hors_contrat_502(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(lambda r: httpx2.Response(200, content=b"<script>", headers={"Content-Type": "text/html"}))
    reponse = client.get("/materiel/5/photo")
    assert reponse.status_code == 502 and "<script>" not in reponse.text


def test_relais_sans_session(client, backend_simule):
    reponse = client.get("/materiel/5/photo", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []


@pytest.mark.parametrize("identifiant", ["0", "abc", "01"])
def test_relais_identifiant_mal_forme_404_sans_appel(client, backend_simule, identifiant):
    _connecte(client)
    assert client.get(f"/materiel/{identifiant}/photo").status_code == 404
    assert backend_simule.requetes == []


# --- Changer ou supprimer (AC-16, AC-17) ---


def test_changer_la_photo(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_put(204))
    reponse = client.post("/materiel/5/photo", data={"csrf": csrf}, files={"photo": ("p.png", PNG, "image/png")},
                          follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5?photo=ajoutee")
    [requete] = backend_simule.requetes
    assert (requete.method, requete.url.path, requete.content) == ("PUT", "/items/5/photo", PNG)
    assert requete.headers["content-type"] == "image/png"


@pytest.mark.parametrize(("statut", "corps", "code"), [
    (413, None, "trop_volumineuse"),
    (415, None, "format_refuse"),
    (422, {"detail": "Image illisible ou format non accepté"}, "illisible"),
    (422, {"detail": "Dimensions de l'image non acceptées"}, "dimensions"),
    (403, None, "pas_proprietaire"),
])
def test_changer_la_photo_refus(client, backend_simule, statut, corps, code):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_put(statut, corps))
    reponse = client.post("/materiel/5/photo", data={"csrf": csrf}, files={"photo": ("p.png", PNG, "image/png")},
                          follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, f"/materiel/5?photo={code}")


def test_changer_sans_fichier_aucun_appel(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    reponse = client.post("/materiel/5/photo", data={"csrf": csrf}, files={"photo": ("", b"", "application/octet-stream")},
                          follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5?photo=aucune")
    assert backend_simule.requetes == []


@pytest.mark.parametrize("chemin", ["/materiel/5/photo", "/materiel/5/photo/suppression"])
def test_sans_csrf_403_sans_appel(client, backend_simule, chemin):
    _connecte(client)
    reponse = client.post(chemin, data={"csrf": "faux"}, files={"photo": ("p.png", PNG, "image/png")})
    assert reponse.status_code == 403
    assert backend_simule.requetes == []


def test_changer_annonce_introuvable_404(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_put(404))
    reponse = client.post("/materiel/5/photo", data={"csrf": csrf}, files={"photo": ("p.png", PNG, "image/png")})
    assert reponse.status_code == 404


def test_changer_session_refusee(client, backend_simule):
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_put(401))
    reponse = client.post("/materiel/5/photo", data={"csrf": csrf}, files={"photo": ("p.png", PNG, "image/png")},
                          follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")


def test_relais_borne_a_limite_plus_un_octet(client, backend_simule):
    # Given un fichier plus gros que 2 Mo mais sous la borne de réception : le frontend relaie au plus
    # 2 097 153 octets, et c'est le backend qui répond 413 (AC-17)
    _connecte(client)
    csrf = _csrf(client, backend_simule)
    backend_simule.repondre(_put(413))
    gros = b"x" * (2 * 1024 * 1024 + 10_000)
    client.post("/materiel/5/photo", data={"csrf": csrf}, files={"photo": ("g.png", gros, "image/png")},
                follow_redirects=False)
    assert len(backend_simule.requetes[0].content) == 2 * 1024 * 1024 + 1


@pytest.mark.parametrize(("statut", "corps", "code"), [
    (204, None, "supprimee"),
    (404, {"detail": "Photo introuvable"}, "photo_introuvable"),
    (403, None, "pas_proprietaire"),
])
def test_supprimer_la_photo(client, backend_simule, statut, corps, code):
    _connecte(client)
    csrf = _csrf(client, backend_simule, photo=True)
    backend_simule.repondre(_put(statut, corps))
    reponse = client.post("/materiel/5/photo/suppression", data={"csrf": csrf}, follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, f"/materiel/5?photo={code}")
    assert (backend_simule.requetes[0].method, backend_simule.requetes[0].url.path) == ("DELETE", "/items/5/photo")


# --- Publication avec photo (AC-13) ---


def _csrf_publication(client, backend_simule) -> str:
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, PROFIL_PROPRIETAIRE)}))
    jeton = jeton_csrf(client, "/materiel/nouveau")
    backend_simule.requetes.clear()
    return jeton


def _publication(put):
    return selon_chemin({"/items": repondre(201, _objet(False)), "/items/5/photo": put})


def test_publier_avec_photo(client, backend_simule):
    _connecte(client)
    csrf = _csrf_publication(client, backend_simule)
    backend_simule.repondre(_publication(_put(204)))
    reponse = client.post("/materiel", data={"csrf": csrf, "titre": "Perceuse", "description": "D"},
                          files={"photo": ("p.webp", PNG, "image/webp")}, follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5?photo=ajoutee")
    assert [(r.method, r.url.path) for r in backend_simule.requetes] == [("POST", "/items"), ("PUT", "/items/5/photo")]
    assert backend_simule.requetes[1].headers["content-type"] == "image/webp"


def test_publier_photo_refusee_annonce_publiee(client, backend_simule):
    _connecte(client)
    csrf = _csrf_publication(client, backend_simule)
    backend_simule.repondre(_publication(_put(422, {"detail": "Image illisible ou format non accepté"})))
    reponse = client.post("/materiel", data={"csrf": csrf, "titre": "Perceuse", "description": "D"},
                          files={"photo": ("faux.jpg", b"texte", "image/jpeg")}, follow_redirects=False)
    # L'annonce est publiée : redirection vers elle, avec le motif du refus de la photo
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5?photo=illisible")


def test_publier_sans_photo_inchange(client, backend_simule):
    _connecte(client)
    csrf = _csrf_publication(client, backend_simule)
    backend_simule.repondre(_publication(_put(204)))
    reponse = client.post("/materiel", data={"csrf": csrf, "titre": "Perceuse", "description": "D"},
                          files={"photo": ("", b"", "application/octet-stream")}, follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/materiel/5")
    assert [r.url.path for r in backend_simule.requetes] == ["/items"]


def test_formulaire_de_publication_multipart_avec_apercu(client, backend_simule):
    _connecte(client)
    backend_simule.repondre(selon_chemin({"/users/me": repondre(200, PROFIL_PROPRIETAIRE)}))
    page = client.get("/materiel/nouveau")
    assert 'enctype="multipart/form-data"' in page.text
    assert re.search(r'<input type="file" id="photo" name="photo" accept="image/jpeg,image/png,image/webp" data-apercu="apercu-photo">', page.text)
    assert '<script src="/static/apercu-photo.js" defer></script>' in page.text


# --- Borne de réception (revue du plan, I3) et fichiers statiques (AC-14, AC-18) ---


def test_corps_annonce_trop_gros_413_sans_appel(client, backend_simule):
    _connecte(client)
    reponse = client.post("/materiel/5/photo", content=b"x" * (limite_corps.LIMITE_OCTETS + 1),
                          headers={"Content-Type": "multipart/form-data; boundary=b"})
    assert reponse.status_code == 413
    assert "trop volumineux" in reponse.text
    assert backend_simule.requetes == []


def test_corps_trop_gros_en_flux_413_sans_appel(client, backend_simule):
    _connecte(client)

    def morceaux():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    reponse = client.post("/materiel/5/photo", content=morceaux(),
                          headers={"Content-Type": "multipart/form-data; boundary=b"})
    assert reponse.status_code == 413
    assert backend_simule.requetes == []


def test_image_par_defaut_et_script_d_apercu_servis(client):
    svg = client.get("/static/photo-par-defaut.svg")
    assert svg.status_code == 200 and svg.headers["content-type"].startswith("image/svg+xml")
    script = client.get("/static/apercu-photo.js")
    assert script.status_code == 200 and "createObjectURL" in script.text
    assert "fetch(" not in script.text and "XMLHttpRequest" not in script.text  # aperçu seulement



def test_depassement_apres_le_debut_de_la_reponse_interrompt():
    """Revue du code, m5 : si l'application a déjà commencé sa réponse, le dépassement l'interrompt (le serveur
    ferme la connexion) au lieu d'envoyer une réponse tronquée."""
    import asyncio

    envoyes = []

    async def application(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        while (await receive()).get("more_body"):
            pass
        await send({"type": "http.response.body", "body": b"fin"})

    morceaux = [b"x" * 600, b"x" * 600]

    async def recevoir():
        return {"type": "http.request", "body": morceaux.pop(0), "more_body": bool(morceaux)}

    async def envoyer(message):
        envoyes.append(message)

    portee = {"type": "http", "headers": [], "method": "POST", "path": "/"}
    with pytest.raises(Exception):
        asyncio.run(limite_corps.LimiteCorps(application, limite=1000)(portee, recevoir, envoyer))
    assert [m["type"] for m in envoyes] == ["http.response.start"]
