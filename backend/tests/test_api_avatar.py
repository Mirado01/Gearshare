"""API de la photo de profil (EVOL-004, étape 2 ; AC-1 à AC-7).

Base de test réelle ; images fabriquées en mémoire. Routes en /users/me/avatar : le compte est
toujours celui du jeton (aucun identifiant fourni par le client).
"""

import asyncio
import io

import pytest
from PIL import Image
from sqlalchemy import event, text

from app import images
from app.db import get_session_factory
from app.main import app
from app.security.tokens import create_access_token
from app.services import accounts
from tests import images_de_test as fab
from tests.comptes import inscrire_verifie

TAILLE_MAX = 2 * 1024 * 1024
CHEMIN = "/users/me/avatar"
CORPS_401 = {"detail": "Authentification requise"}
INTROUVABLE = {"detail": "Photo introuvable"}


def _bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def _envoyer(client, jeton, donnees, type_="image/png"):
    entetes = {**_bearer(jeton), **({"Content-Type": type_} if type_ else {})}
    return client.put(CHEMIN, content=donnees, headers=entetes)


def _profil(client, jeton) -> dict:
    return client.get("/users/me", headers=_bearer(jeton)).json()


def _nombre(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM user_avatars")).scalar_one()


@pytest.fixture
def autre(client):
    session = get_session_factory()()
    try:
        compte = inscrire_verifie(session, "autre@exemple.org", "Mot-de-passe-autre-42")
        session.commit()
        return create_access_token(str(compte.id))
    finally:
        session.close()


# --- AC-1, AC-2, AC-5 : ajout, remplacement, lecture ---


@pytest.mark.parametrize(("fabrique", "type_"), [(fab.jpeg, "image/jpeg"), (fab.png, "image/png"), (fab.webp, "image/webp")])
def test_ajout_204_puis_lecture(client, jeton, fabrique, type_):
    assert _profil(client, jeton)["has_avatar"] is False
    reponse = _envoyer(client, jeton, fabrique(), type_)
    assert (reponse.status_code, reponse.content) == (204, b"")
    assert _profil(client, jeton)["has_avatar"] is True
    lue = client.get(CHEMIN, headers=_bearer(jeton))
    assert lue.status_code == 200
    assert lue.headers["content-type"] == type_
    assert lue.headers["cache-control"] == "no-store"  # donnée personnelle (revue du plan, I5)
    assert lue.headers["x-content-type-options"] == "nosniff"
    assert Image.open(io.BytesIO(lue.content)).size == (40, 20)


def test_remplacement(client, jeton, engine):
    assert _envoyer(client, jeton, fab.png()).status_code == 204
    assert _envoyer(client, jeton, fab.jpeg(), "image/jpeg").status_code == 204
    assert _nombre(engine) == 1
    assert client.get(CHEMIN, headers=_bearer(jeton)).headers["content-type"] == "image/jpeg"


def test_exif_gps_absent_de_l_image_relue(client, jeton):
    _envoyer(client, jeton, fab.jpeg(exif=fab.exif_gps(orientation=6)), "image/jpeg")
    relue = client.get(CHEMIN, headers=_bearer(jeton)).content
    image = Image.open(io.BytesIO(relue))
    assert len(image.getexif()) == 0 and b"Exif" not in relue and image.size == (20, 40)


def test_chaque_compte_ne_voit_que_sa_photo(client, jeton, autre):
    _envoyer(client, jeton, fab.png())
    assert _profil(client, autre)["has_avatar"] is False
    reponse = client.get(CHEMIN, headers=_bearer(autre))
    assert (reponse.status_code, reponse.json()) == (404, INTROUVABLE)


# --- AC-3 : refus, par la route (revue du plan, m3) ---


@pytest.mark.parametrize("donnees", [b"<?php echo 1; ?>", fab.image("GIF"), fab.jpeg()[:100]],
                         ids=["texte_renomme", "gif", "jpeg_tronque"])
def test_contenu_illisible_422(client, jeton, engine, donnees):
    reponse = _envoyer(client, jeton, donnees, "image/jpeg")
    assert (reponse.status_code, reponse.json()) == (422, {"detail": "Image illisible ou format non accepté"})
    assert _nombre(engine) == 0


@pytest.mark.parametrize("type_", ["text/plain", "image/gif", None], ids=["texte", "gif", "absent"])
def test_type_refuse_415(client, jeton, type_):
    reponse = _envoyer(client, jeton, fab.png(), type_)
    assert (reponse.status_code, reponse.json()) == (415, {"detail": "Type de fichier non accepté : JPEG, PNG ou WebP"})


def test_trop_volumineuse_413(client, jeton):
    reponse = _envoyer(client, jeton, b"x" * (TAILLE_MAX + 1))
    assert (reponse.status_code, reponse.json()) == (413, {"detail": "Photo trop volumineuse (2 Mo au plus)"})


def test_trop_volumineuse_en_flux_sans_longueur_413(client, jeton):
    """Revue du code, m3 : taille constatée pendant la réception par morceaux, sans Content-Length."""
    def morceaux():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    reponse = _envoyer(client, jeton, morceaux())
    assert (reponse.status_code, reponse.json()) == (413, {"detail": "Photo trop volumineuse (2 Mo au plus)"})


def test_dimensions_refusees_422(client, jeton):
    reponse = _envoyer(client, jeton, fab.png_d_en_tete(4001, 4000))
    assert (reponse.status_code, reponse.json()) == (422, {"detail": "Dimensions de l'image non acceptées"})


def test_service_occupe_503(client, jeton, monkeypatch):
    def occupe(_):
        raise images.ServiceOccupe()

    monkeypatch.setattr(images, "normaliser", occupe)
    reponse = _envoyer(client, jeton, fab.png())
    assert (reponse.status_code, reponse.json()) == (503, {"detail": "Service occupé, réessayez dans un instant"})


# --- AC-4 : autorisation ---


@pytest.mark.parametrize("methode", ["PUT", "DELETE", "GET"])
def test_sans_jeton_401(client, base_vide, methode):
    reponse = client.request(methode, CHEMIN, content=fab.png(), headers={"Content-Type": "image/png"})
    assert (reponse.status_code, reponse.json()) == (401, CORPS_401)


def test_jeton_invalide_401(client, base_vide):
    assert _envoyer(client, "jeton.invalide.x", fab.png()).status_code == 401


def test_401_avant_415(client, base_vide):
    assert client.put(CHEMIN, content=b"x", headers={"Content-Type": "text/plain"}).status_code == 401


@pytest.mark.parametrize("methode", ["GET", "PUT", "DELETE"])
def test_aucune_route_vers_la_photo_d_un_autre(client, jeton, methode):
    """Revue du plan, m6 : /users/{id}/avatar n'existe pas (404, pas 405)."""
    reponse = client.request(methode, "/users/1/avatar", content=fab.png(),
                             headers={**_bearer(jeton), "Content-Type": "image/png"})
    assert (reponse.status_code, reponse.json()) == (404, {"detail": "Not Found"})


def test_compte_non_verifie_403_sans_ecriture_ni_decodage(client, engine, courriels, monkeypatch):
    """Revue du plan, I3 : un compte non vérifié reçoit 403 sur les trois routes, sans photo écrite ni décodée."""
    session = get_session_factory()()
    try:
        non_verifie = accounts.inscrire(session, "nv@exemple.org", "Mot-de-passe-nv-42")
        session.commit()
        jeton_nv = create_access_token(str(non_verifie.id))
    finally:
        session.close()

    def decodage_interdit(_):
        pytest.fail("image décodée pour un compte non vérifié")

    monkeypatch.setattr(images, "normaliser", decodage_interdit)
    attendu = (403, {"detail": "Adresse e-mail non vérifiée"})
    reponse = _envoyer(client, jeton_nv, fab.png())
    assert (reponse.status_code, reponse.json()) == attendu
    for methode in ("GET", "DELETE"):
        reponse = client.request(methode, CHEMIN, headers=_bearer(jeton_nv))
        assert (reponse.status_code, reponse.json()) == attendu
    assert _nombre(engine) == 0


# --- AC-6 : suppression ---


def test_suppression_204_puis_404(client, jeton):
    _envoyer(client, jeton, fab.png())
    reponse = client.delete(CHEMIN, headers=_bearer(jeton))
    assert (reponse.status_code, reponse.content) == (204, b"")
    assert _profil(client, jeton)["has_avatar"] is False
    lue = client.get(CHEMIN, headers=_bearer(jeton))
    assert (lue.status_code, lue.json()) == (404, INTROUVABLE)
    second = client.delete(CHEMIN, headers=_bearer(jeton))
    assert (second.status_code, second.json()) == (404, INTROUVABLE)


# --- AC-7 : aucune connexion pendant la réception ; 415 et 413 sans SQL ---


def test_aucune_connexion_prise_pendant_la_reception(client, jeton, engine):
    morceaux = [fab.png()[:10], fab.png()[10:20], fab.png()[20:]]
    connexions_prises: list[int] = []
    reponse: list[dict] = []

    async def recevoir():
        connexions_prises.append(engine.pool.checkedout())
        corps = morceaux.pop(0)
        return {"type": "http.request", "body": corps, "more_body": bool(morceaux)}

    async def envoyer(message):
        reponse.append(message)

    portee = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "PUT", "scheme": "http",
        "path": CHEMIN, "raw_path": CHEMIN.encode(), "query_string": b"", "root_path": "",
        "client": ("127.0.0.1", 1), "server": ("test", 80),
        "headers": [(b"authorization", f"Bearer {jeton}".encode()), (b"content-type", b"image/png")],
    }
    asyncio.run(app(portee, recevoir, envoyer))
    assert connexions_prises == [0, 0, 0]
    assert reponse[0]["status"] == 204


def test_type_et_taille_refuses_sans_requete_sql(client, jeton, engine):
    requetes: list[str] = []

    def compter(conn, cursor, statement, *args):
        requetes.append(statement)

    event.listen(engine, "before_cursor_execute", compter)
    try:
        assert _envoyer(client, jeton, b"x", "text/plain").status_code == 415
        assert _envoyer(client, jeton, b"x" * (TAILLE_MAX + 1)).status_code == 413
    finally:
        event.remove(engine, "before_cursor_execute", compter)
    assert requetes == []
