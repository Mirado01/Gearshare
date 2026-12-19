"""Contrôle et ré-encodage des photos par Pillow (EVOL-003 ; ADR-012 ; plan, T3).

Module d'infrastructure, comme app/courriel.py : le service l'appelle par `images.normaliser(...)`.
Le fichier reçu n'est JAMAIS stocké : seuls ses pixels, ré-encodés dans une image neuve.

Étapes, dans cet ordre :
1. taille : plus de 2 097 152 octets → ImageTropVolumineuse, avant toute lecture par Pillow ;
2. en-tête seul, lu par les SEULS lecteurs JPEG, PNG et WebP (aucun autre greffon de Pillow ne voit le
   fichier) ; un JPEG multi-images de téléphone est lu comme « MPO » et traité comme JPEG (revue, I2) ;
3. dimensions de l'en-tête (côté de 1 à 10 000 px, 40 mégapixels au plus) → DimensionsRefusees, AVANT
   tout décodage : une « bombe de décompression » n'est jamais chargée ;
4. verify(), puis décodage complet, deux au plus en même temps (sémaphore ; revue, I5) ;
5. orientation EXIF appliquée aux pixels, première image seulement, mode converti explicitement
   (revue, I4), réduction à 1 600 px de côté ;
6. image NEUVE construite à partir des seuls pixels : aucun EXIF, XMP, profil ICC ni texte n'est
   recopié, quel que soit le format (revue, I1) ; ré-encodage dans le format d'origine.
Toute erreur de Pillow après l'ouverture (fichier tronqué, corrompu, mode imprévu…) devient
ImageInvalide : une image hostile ne peut pas produire une erreur 500.
"""

import io
import threading
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps

TAILLE_MAX_OCTETS = 2 * 1024 * 1024
COTE_MAX_LU = 10_000
PIXELS_MAX = 40_000_000
COTE_MAX_STOCKE = 1600
_LECTEURS = ["JPEG", "PNG", "WEBP"]
_TYPES = {"JPEG": "image/jpeg", "MPO": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
_ENREGISTREMENT = {
    "image/jpeg": ("JPEG", {"quality": 85}),
    "image/png": ("PNG", {"optimize": True}),
    "image/webp": ("WEBP", {"quality": 85}),
}
# Décodage d'une image de 40 Mpx : environ 160 Mo. Deux au plus en même temps (revue du plan, I5).
DECODAGES_SIMULTANES = threading.BoundedSemaphore(2)


class ImageInvalide(Exception):
    """Contenu illisible, ou format autre que JPEG, PNG ou WebP."""


class DimensionsRefusees(Exception):
    """Côté de moins de 1 px ou de plus de 10 000 px, ou plus de 40 mégapixels."""


class ImageTropVolumineuse(Exception):
    """Plus de 2 097 152 octets (reçus, ou après ré-encodage)."""


@dataclass(frozen=True)
class ImageNormalisee:
    contenu: bytes
    media_type: str
    largeur: int
    hauteur: int


def _ouvrir(donnees: bytes) -> Image.Image:
    return Image.open(io.BytesIO(donnees), formats=_LECTEURS)


def _en_tete(donnees: bytes) -> tuple[str, int, int]:
    """(type, largeur, hauteur) lus dans l'en-tête, sans décoder les pixels."""
    try:
        with warnings.catch_warnings():
            # Au-delà du seuil de Pillow, refus net (et non un simple avertissement).
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with _ouvrir(donnees) as image:
                format_, (largeur, hauteur) = image.format, image.size
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise DimensionsRefusees() from None
    except Exception:  # fichier non reconnu par les trois lecteurs, ou en-tête corrompu
        raise ImageInvalide() from None
    if format_ not in _TYPES:
        raise ImageInvalide()
    if not (1 <= largeur <= COTE_MAX_LU and 1 <= hauteur <= COTE_MAX_LU) or largeur * hauteur > PIXELS_MAX:
        raise DimensionsRefusees()
    return _TYPES[format_], largeur, hauteur


def _mode_cible(image: Image.Image, media_type: str) -> str:
    transparente = image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info)
    if media_type == "image/jpeg":
        return "L" if image.mode in ("1", "L") else "RGB"
    if transparente:
        return "RGBA"
    if media_type == "image/png" and image.mode in ("1", "L"):
        return "L"
    return "RGB"


def _reencoder(donnees: bytes, media_type: str) -> ImageNormalisee:
    with _ouvrir(donnees) as image:
        image.verify()
    with _ouvrir(donnees) as image:
        image.seek(0)  # première image seulement (MPO, PNG ou WebP animés)
        if media_type == "image/jpeg":
            image.draft(None, (COTE_MAX_STOCKE, COTE_MAX_STOCKE))  # décodage réduit, moins de mémoire
        image.load()
        image = ImageOps.exif_transpose(image)
        image = image.convert(_mode_cible(image, media_type))
        image.thumbnail((COTE_MAX_STOCKE, COTE_MAX_STOCKE))
        propre = Image.new(image.mode, image.size)  # aucune métadonnée (info vide)
        propre.paste(image)
    sortie = io.BytesIO()
    format_, options = _ENREGISTREMENT[media_type]
    propre.save(sortie, format_, **options)
    return ImageNormalisee(sortie.getvalue(), media_type, propre.width, propre.height)


def normaliser(donnees: bytes) -> ImageNormalisee:
    """Image vérifiée, sans métadonnées, 1 600 px de côté au plus ; sinon l'une des trois exceptions."""
    if len(donnees) > TAILLE_MAX_OCTETS:
        raise ImageTropVolumineuse()
    media_type, _, _ = _en_tete(donnees)
    with DECODAGES_SIMULTANES:
        try:
            resultat = _reencoder(donnees, media_type)
        except Exception:  # toute erreur de Pillow sur un contenu hostile ou exotique (revue, I4)
            raise ImageInvalide() from None
    if len(resultat.contenu) > TAILLE_MAX_OCTETS:
        raise ImageTropVolumineuse()
    return resultat
