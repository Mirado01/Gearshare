"""Service des photos d'annonces (EVOL-003, étape 3 ; AC-1, AC-2, AC-8, AC-10).

Base de test réelle, sans HTTP. `has_photo` est vérifié par l'API (revue du plan, m3).
"""

import threading
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select, text

from app import images
from app.db import get_session_factory
from app.models import ItemPhoto
from app.services import items
from app.services.exceptions import (
    DimensionsRefusees, ObjetIntrouvable, PasLeProprietaire, PhotoIntrouvable, PhotoInvalide, PhotoTropVolumineuse,
)
from tests import images_de_test as fab
from tests.comptes import inscrire_verifie

M = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def annonce(session):
    proprietaire = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")
    autre = inscrire_verifie(session, "a@exemple.org", "Mot-de-passe-42")
    objet = items.publier(session, proprietaire.id, "Perceuse", "D")
    session.commit()
    return proprietaire.id, autre.id, objet.id


def _photos(session) -> int:
    return session.scalar(select(func.count()).select_from(ItemPhoto))


def test_definir_puis_lire(session, annonce):
    proprietaire, _, objet = annonce
    items.definir_photo(session, proprietaire, objet, fab.png(), M)
    contenu, media_type = items.lire_photo(session, objet)
    assert media_type == "image/png" and contenu.startswith(b"\x89PNG")


def test_remplacement_une_seule_photo(session, annonce):
    proprietaire, _, objet = annonce
    items.definir_photo(session, proprietaire, objet, fab.png(), M)
    items.definir_photo(session, proprietaire, objet, fab.jpeg(), M)
    assert _photos(session) == 1
    assert items.lire_photo(session, objet)[1] == "image/jpeg"


def test_pas_le_proprietaire_refuse_avant_tout_decodage(session, annonce, monkeypatch):
    _, autre, objet = annonce

    def interdit(_):
        pytest.fail("décodage d'une image envoyée par un autre que le propriétaire")

    monkeypatch.setattr(images, "normaliser", interdit)
    with pytest.raises(PasLeProprietaire):
        items.definir_photo(session, autre, objet, fab.png(), M)
    with pytest.raises(PasLeProprietaire):
        items.supprimer_photo(session, autre, objet)


def test_objet_inexistant(session, annonce):
    proprietaire, _, _ = annonce
    with pytest.raises(ObjetIntrouvable):
        items.definir_photo(session, proprietaire, 999_999, fab.png(), M)
    with pytest.raises(ObjetIntrouvable):
        items.supprimer_photo(session, proprietaire, 999_999)
    with pytest.raises(ObjetIntrouvable):
        items.lire_photo(session, 999_999)


@pytest.mark.parametrize(("donnees", "exception"), [
    (b"texte", PhotoInvalide),
    (fab.png_d_en_tete(20_000, 10), DimensionsRefusees),
    (b"x" * (images.TAILLE_MAX_OCTETS + 1), PhotoTropVolumineuse),
], ids=["illisible", "dimensions", "trop_volumineuse"])
def test_erreurs_d_image_traduites(session, annonce, donnees, exception):
    proprietaire, _, objet = annonce
    with pytest.raises(exception):
        items.definir_photo(session, proprietaire, objet, donnees, M)
    assert _photos(session) == 0


def test_supprimer(session, annonce):
    proprietaire, _, objet = annonce
    items.definir_photo(session, proprietaire, objet, fab.png(), M)
    items.supprimer_photo(session, proprietaire, objet)
    assert _photos(session) == 0
    with pytest.raises(PhotoIntrouvable):
        items.supprimer_photo(session, proprietaire, objet)
    with pytest.raises(PhotoIntrouvable):
        items.lire_photo(session, objet)


def test_deux_envois_simultanes_sans_erreur(session, annonce):
    """Revue du plan, m2 : deux PUT simultanés (double clic) ne provoquent pas de violation de clé."""
    proprietaire, _, objet = annonce
    items.definir_photo(session, proprietaire, objet, fab.png(), M)  # A : non validé, ligne verrouillée
    erreurs: list[BaseException] = []

    def second_envoi():
        autre = get_session_factory()()
        try:
            autre.execute(text("SET lock_timeout = '5s'"))
            items.definir_photo(autre, proprietaire, objet, fab.jpeg(), M)
            autre.commit()
        except BaseException as erreur:  # noqa: BLE001 - rapportée au fil principal
            erreurs.append(erreur)
        finally:
            autre.close()

    fil = threading.Thread(target=second_envoi)
    fil.start()
    fil.join(0.5)
    assert fil.is_alive()  # B attend la fin de la transaction de A
    session.commit()
    fil.join(5)
    assert erreurs == []
    session.expire_all()
    assert _photos(session) == 1 and items.lire_photo(session, objet)[1] == "image/jpeg"
