"""API des photos d'annonces (EVOL-003, étape 3 ; AC-1 à AC-10).

Base de test réelle ; images fabriquées en mémoire. `has_photo` est lu par GET /items/{id}.
"""

import asyncio
import io

import pytest
from PIL import Image
from sqlalchemy import event, text

from app.main import app

from app.db import get_session_factory
from app.security.tokens import create_access_token
from tests import images_de_test as fab
from tests.comptes import inscrire_verifie

TAILLE_MAX = 2 * 1024 * 1024
CORPS_401 = {"detail": "Authentification requise"}


def _bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


@pytest.fixture
def scene(client, compte, jeton):
    objet = client.post("/items", json={"title": "Perceuse", "description": "D"}, headers=_bearer(jeton)).json()["id"]
    session = get_session_factory()()
    try:
        autre = inscrire_verifie(session, "autre@exemple.org", "Mot-de-passe-autre-42")
        session.commit()
        jeton_autre = create_access_token(str(autre.id))
    finally:
        session.close()
    return {"objet": objet, "jeton": jeton, "autre": jeton_autre}


def _envoyer(client, scene, donnees, type_="image/png", jeton=None, objet=None, **options):
    entetes = {**_bearer(jeton or scene["jeton"]), **({"Content-Type": type_} if type_ else {})}
    return client.put(f"/items/{objet or scene['objet']}/photo", content=donnees, headers=entetes, **options)


def _a_une_photo(client, scene) -> bool:
    return client.get(f"/items/{scene['objet']}", headers=_bearer(scene["jeton"])).json()["has_photo"]


def _lire(client, scene, jeton=None):
    return client.get(f"/items/{scene['objet']}/photo", headers=_bearer(jeton or scene["jeton"]))


def _nombre(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM item_photos")).scalar_one()


# --- AC-1, AC-2, AC-9 : ajout, remplacement, lecture ---


@pytest.mark.parametrize(("fabrique", "type_"), [(fab.jpeg, "image/jpeg"), (fab.png, "image/png"), (fab.webp, "image/webp")])
def test_ajout_204_puis_lecture(client, scene, fabrique, type_):
    assert _a_une_photo(client, scene) is False
    reponse = _envoyer(client, scene, fabrique(), type_)
    assert (reponse.status_code, reponse.content) == (204, b"")
    assert _a_une_photo(client, scene) is True
    # Lecture par un AUTRE étudiant connecté : octets ré-encodés, type réel, en-têtes de sûreté
    lue = _lire(client, scene, scene["autre"])
    assert lue.status_code == 200
    assert lue.headers["content-type"] == type_
    assert lue.headers["cache-control"] == "private, no-cache"
    assert lue.headers["x-content-type-options"] == "nosniff"
    assert Image.open(io.BytesIO(lue.content)).size == (40, 20)


def test_remplacement(client, scene, engine):
    assert _envoyer(client, scene, fab.png(), "image/png").status_code == 204
    assert _envoyer(client, scene, fab.jpeg(), "image/jpeg").status_code == 204
    assert _nombre(engine) == 1
    assert _lire(client, scene).headers["content-type"] == "image/jpeg"


def test_exif_gps_absent_de_l_image_servie(client, scene):
    _envoyer(client, scene, fab.jpeg(exif=fab.exif_gps(orientation=6)), "image/jpeg")
    servie = Image.open(io.BytesIO(_lire(client, scene).content))
    assert len(servie.getexif()) == 0 and servie.size == (20, 40)


# --- AC-3, AC-4 : contenu réellement vérifié, type annoncé ---


@pytest.mark.parametrize("donnees", [b"<?php echo 1; ?>", fab.image("GIF"), fab.jpeg()[:100]],
                         ids=["texte_renomme", "gif", "jpeg_tronque"])
def test_contenu_illisible_422_malgre_un_type_image(client, scene, engine, donnees):
    reponse = _envoyer(client, scene, donnees, "image/jpeg")
    assert (reponse.status_code, reponse.json()) == (422, {"detail": "Image illisible ou format non accepté"})
    assert _nombre(engine) == 0


@pytest.mark.parametrize("type_", ["text/plain", "image/gif", "image/svg+xml", "application/octet-stream", None],
                         ids=["texte", "gif", "svg", "octets", "absent"])
def test_type_annonce_refuse_415(client, scene, type_):
    reponse = _envoyer(client, scene, fab.png(), type_)
    assert reponse.status_code == 415
    assert reponse.json() == {"detail": "Type de fichier non accepté : JPEG, PNG ou WebP"}


def test_type_annonce_different_du_contenu_accepte(client, scene):
    assert _envoyer(client, scene, fab.jpeg(), "image/png").status_code == 204
    assert _lire(client, scene).headers["content-type"] == "image/jpeg"  # type du contenu réel


def test_type_sans_casse_et_parametres(client, scene):
    """Revue du plan, m5."""
    assert _envoyer(client, scene, fab.png(), "IMAGE/PNG; charset=binary").status_code == 204


# --- AC-5, AC-6 : taille et dimensions ---

CORPS_413 = {"detail": "Photo trop volumineuse (2 Mo au plus)"}


def test_trop_volumineuse_annoncee_413(client, scene):
    reponse = _envoyer(client, scene, b"x" * (TAILLE_MAX + 1), "image/png")
    assert (reponse.status_code, reponse.json()) == (413, CORPS_413)


def test_trop_volumineuse_en_flux_sans_longueur_413(client, scene):
    # Given un corps envoyé par morceaux, sans Content-Length : la taille est constatée en lisant
    def morceaux():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    reponse = _envoyer(client, scene, morceaux(), "image/png")
    assert (reponse.status_code, reponse.json()) == (413, CORPS_413)


def test_taille_maximale_exacte_refusee_pour_le_contenu_pas_la_taille(client, scene):
    """Revue du plan, m4 : 2 097 152 octets illisibles → 422, pas 413."""
    assert _envoyer(client, scene, b"x" * TAILLE_MAX, "image/png").status_code == 422


def test_dimensions_refusees_422(client, scene):
    reponse = _envoyer(client, scene, fab.png_d_en_tete(20_000, 20_000), "image/png")
    assert (reponse.status_code, reponse.json()) == (422, {"detail": "Dimensions de l'image non acceptées"})


def test_png_de_plus_de_16_mpx_refuse_422(client, scene):
    """AC-6 (décision du 2026-12-19) : 4001 × 4000 px en PNG → 422, sans décodage (en-tête seul)."""
    reponse = _envoyer(client, scene, fab.png_d_en_tete(4001, 4000), "image/png")
    assert (reponse.status_code, reponse.json()) == (422, {"detail": "Dimensions de l'image non acceptées"})


# --- AC-8 : autorisation et ordre des contrôles ---


@pytest.mark.parametrize("methode", ["PUT", "DELETE", "GET"])
def test_sans_jeton_401(client, scene, methode):
    reponse = client.request(methode, f"/items/{scene['objet']}/photo", content=fab.png(),
                             headers={"Content-Type": "image/png"})
    assert (reponse.status_code, reponse.json()) == (401, CORPS_401)


def test_401_avant_415(client, scene):
    """Revue du plan, m1 : le jeton est vérifié avant le type annoncé."""
    reponse = client.put(f"/items/{scene['objet']}/photo", content=b"x", headers={"Content-Type": "text/plain"})
    assert reponse.status_code == 401


def test_autre_etudiant_403_avant_le_contenu(client, scene, engine):
    # Même un contenu illisible donne 403, pas 422 : il n'est jamais décodé pour un autre étudiant
    reponse = _envoyer(client, scene, b"illisible", "image/png", jeton=scene["autre"])
    assert (reponse.status_code, reponse.json()) == (403, {"detail": "Seul le propriétaire peut modifier la photo"})
    _envoyer(client, scene, fab.png())
    reponse = client.delete(f"/items/{scene['objet']}/photo", headers=_bearer(scene["autre"]))
    assert reponse.status_code == 403
    assert _nombre(engine) == 1


def test_annonce_inexistante_404(client, scene):
    corps = {"detail": "Objet introuvable"}
    assert _envoyer(client, scene, fab.png(), objet=999_999).json() == corps
    assert client.delete("/items/999999/photo", headers=_bearer(scene["jeton"])).status_code == 404
    reponse = client.get("/items/999999/photo", headers=_bearer(scene["jeton"]))
    assert (reponse.status_code, reponse.json()) == (404, corps)


# --- AC-10 : suppression ---


def test_suppression_204_puis_404(client, scene):
    _envoyer(client, scene, fab.png())
    reponse = client.delete(f"/items/{scene['objet']}/photo", headers=_bearer(scene["jeton"]))
    assert (reponse.status_code, reponse.content) == (204, b"")
    assert _a_une_photo(client, scene) is False
    corps = {"detail": "Photo introuvable"}
    assert (_lire(client, scene).status_code, _lire(client, scene).json()) == (404, corps)
    second = client.delete(f"/items/{scene['objet']}/photo", headers=_bearer(scene["jeton"]))
    assert (second.status_code, second.json()) == (404, corps)


# --- Revue du code, I1 : aucune connexion à la base pendant la réception du corps ---


def test_aucune_connexion_prise_pendant_la_reception(client, scene, engine):
    # Given un PUT dont le corps arrive en trois morceaux, appelé directement en ASGI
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
        "path": f"/items/{scene['objet']}/photo", "raw_path": f"/items/{scene['objet']}/photo".encode(),
        "query_string": b"", "root_path": "", "client": ("127.0.0.1", 1), "server": ("test", 80),
        "headers": [(b"authorization", f"Bearer {scene['jeton']}".encode()), (b"content-type", b"image/png")],
    }
    # When le corps est reçu
    asyncio.run(app(portee, recevoir, envoyer))
    # Then aucune connexion n'est sortie du pool tant que le corps n'est pas entièrement reçu
    assert connexions_prises == [0, 0, 0]
    assert reponse[0]["status"] == 204


def test_type_refuse_sans_aucune_requete_sql(client, scene, engine):
    """Le 415 (et le 413) d'un jeton valide est rendu sans lire le compte en base."""
    requetes: list[str] = []

    def compter(conn, cursor, statement, *args):
        requetes.append(statement)

    event.listen(engine, "before_cursor_execute", compter)
    try:
        assert _envoyer(client, scene, b"x", "text/plain").status_code == 415
        assert _envoyer(client, scene, b"x" * (TAILLE_MAX + 1), "image/png").status_code == 413
    finally:
        event.remove(engine, "before_cursor_execute", compter)
    assert requetes == []


def test_service_occupe_503(client, scene, monkeypatch):
    from app import images

    def occupe(_):
        raise images.ServiceOccupe()

    monkeypatch.setattr(images, "normaliser", occupe)
    reponse = _envoyer(client, scene, fab.png())
    assert (reponse.status_code, reponse.json()) == (503, {"detail": "Service occupé, réessayez dans un instant"})


# --- Revue du code, m1 : ordre 415 et 413 avant 404 et 403 ---


@pytest.mark.parametrize(("donnees", "type_", "statut"), [
    (b"x", "text/plain", 415),
    (b"x" * (TAILLE_MAX + 1), "image/png", 413),
], ids=["415", "413"])
def test_type_et_taille_avant_404_et_403(client, scene, donnees, type_, statut):
    # Given une annonce inexistante, puis l'annonce d'un autre ; When un envoi au type ou à la taille refusés
    # Then le type et la taille sont jugés d'abord, sans rien révéler de l'annonce
    assert _envoyer(client, scene, donnees, type_, objet=999_999).status_code == statut
    assert _envoyer(client, scene, donnees, type_, jeton=scene["autre"]).status_code == statut


# --- Revue du code, m2 : jamais les octets dans l'annonce ---


def test_annonce_sans_les_octets(client, scene, engine):
    _envoyer(client, scene, fab.png())
    requetes: list[str] = []

    def capter(conn, cursor, statement, *args):
        requetes.append(statement)

    event.listen(engine, "before_cursor_execute", capter)
    try:
        lue = client.get(f"/items/{scene['objet']}", headers=_bearer(scene["jeton"])).json()
        liste = client.get("/items", headers=_bearer(scene["jeton"])).json()
    finally:
        event.remove(engine, "before_cursor_execute", capter)
    assert "content" not in lue and lue["has_photo"] is True
    assert all("content" not in objet for objet in liste)
    assert not any("item_photos.content" in requete for requete in requetes)
