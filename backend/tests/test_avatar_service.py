"""Service de la photo de profil (EVOL-004, étape 2 ; AC-1, AC-2, AC-3, AC-6).

Base de test réelle, sans HTTP. Le compte vient toujours de l'appelant (compte du jeton).
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app import images
from app.models import UserAvatar
from app.services import avatars
from app.services.exceptions import (
    DimensionsRefusees, PhotoIntrouvable, PhotoInvalide, PhotoServiceOccupe, PhotoTropVolumineuse,
)
from tests import images_de_test as fab
from tests.comptes import inscrire_verifie

M = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def comptes(session):
    a = inscrire_verifie(session, "a@exemple.org", "Mot-de-passe-42")
    b = inscrire_verifie(session, "b@exemple.org", "Mot-de-passe-42")
    session.commit()
    return a.id, b.id


def _nombre(session) -> int:
    return session.scalar(select(func.count()).select_from(UserAvatar))


def test_definir_lire_remplacer(session, comptes):
    a, _ = comptes
    avatars.definir(session, a, fab.png(), M)
    assert avatars.lire(session, a)[1] == "image/png"
    avatars.definir(session, a, fab.jpeg(), M)
    assert _nombre(session) == 1 and avatars.lire(session, a)[1] == "image/jpeg"


def test_photo_propre_a_chaque_compte(session, comptes):
    a, b = comptes
    avatars.definir(session, a, fab.png(), M)
    with pytest.raises(PhotoIntrouvable):
        avatars.lire(session, b)
    with pytest.raises(PhotoIntrouvable):
        avatars.supprimer(session, b)
    assert _nombre(session) == 1


def test_supprimer(session, comptes):
    a, _ = comptes
    avatars.definir(session, a, fab.png(), M)
    avatars.supprimer(session, a)
    assert _nombre(session) == 0
    with pytest.raises(PhotoIntrouvable):
        avatars.supprimer(session, a)


@pytest.mark.parametrize(("donnees", "exception"), [
    (b"texte", PhotoInvalide),
    (fab.png_d_en_tete(4001, 4000), DimensionsRefusees),
    (b"x" * (images.TAILLE_MAX_OCTETS + 1), PhotoTropVolumineuse),
], ids=["illisible", "dimensions", "trop_volumineuse"])
def test_erreurs_d_image_traduites(session, comptes, donnees, exception):
    a, _ = comptes
    with pytest.raises(exception):
        avatars.definir(session, a, donnees, M)
    assert _nombre(session) == 0


def test_service_occupe_traduit(session, comptes, monkeypatch):
    def occupe(_):
        raise images.ServiceOccupe()

    monkeypatch.setattr(images, "normaliser", occupe)
    with pytest.raises(PhotoServiceOccupe):
        avatars.definir(session, comptes[0], fab.png(), M)
