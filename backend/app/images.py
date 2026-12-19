"""Contrôle et ré-encodage des photos par Pillow (EVOL-003 ; ADR-012 ; plan, T3).

Module d'infrastructure, comme app/courriel.py : le service l'appelle par `images.normaliser(...)`.
Le fichier reçu n'est JAMAIS stocké : seuls ses pixels, ré-encodés dans une image neuve.

Étapes, dans cet ordre :
1. taille : plus de 2 097 152 octets → ImageTropVolumineuse, avant toute lecture par Pillow ;
2. en-tête seul, lu par les SEULS lecteurs JPEG, PNG et WebP (aucun autre greffon de Pillow ne voit le
   fichier) ; un JPEG multi-images de téléphone est lu comme « MPO » et traité comme JPEG (revue, I2) ;
3. dimensions de l'en-tête (côté de 1 à 10 000 px ; 40 mégapixels au plus en JPEG, 16 en PNG et WebP)
   → ImageDimensionsRefusees, AVANT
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

from app.limites_photo import COTE_MAX_STOCKE, TAILLE_MAX_OCTETS

COTE_MAX_LU = 10_000
# Pixels au plus selon le type (décision de l'équipe du 2026-12-19, d'après les pics mesurés : ADR-012).
# Le JPEG est décodé réduit (draft) ; le PNG et le WebP sont décodés en entier.
PIXELS_MAX = {"image/jpeg": 40_000_000, "image/png": 16_000_000, "image/webp": 16_000_000}
_LECTEURS = ["JPEG", "PNG", "WEBP"]
_TYPES = {"JPEG": "image/jpeg", "MPO": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
_ENREGISTREMENT = {
    "image/jpeg": ("JPEG", {"quality": 85}),
    "image/png": ("PNG", {"optimize": True}),
    "image/webp": ("WEBP", {"quality": 85}),
}
# Mémoire d'un décodage, pic mesuré aux limites (ADR-012) : 284 Mo au plus (WebP RGBA de 16 Mpx), 79 Mo
# pour un JPEG de 40 Mpx. Deux décodages au plus en même temps (revue du plan, I5), soit environ 570 Mo.
DECODAGES_SIMULTANES = threading.BoundedSemaphore(2)
# Attente bornée d'une place (revue du code, I1) : au-delà, ServiceOccupe (503) plutôt qu'une requête
# qui garde sa connexion à la base sans fin.
ATTENTE_DECODAGE_SECONDES = 10.0


class ImageInvalide(Exception):
    """Contenu illisible, ou format autre que JPEG, PNG ou WebP."""


class ImageDimensionsRefusees(Exception):
    """Côté de moins de 1 px ou de plus de 10 000 px, ou plus de pixels que PIXELS_MAX[type]."""


class ImageTropVolumineuse(Exception):
    """Plus de 2 097 152 octets (reçus, ou après ré-encodage)."""


class ServiceOccupe(Exception):
    """Aucune place de décodage libérée à temps (ATTENTE_DECODAGE_SECONDES)."""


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
        raise ImageDimensionsRefusees() from None
    except Exception:  # fichier non reconnu par les trois lecteurs, ou en-tête corrompu
        raise ImageInvalide() from None
    if format_ not in _TYPES:
        raise ImageInvalide()
    media_type = _TYPES[format_]
    cotes_acceptes = 1 <= largeur <= COTE_MAX_LU and 1 <= hauteur <= COTE_MAX_LU
    if not cotes_acceptes or largeur * hauteur > PIXELS_MAX[media_type]:
        raise ImageDimensionsRefusees()
    return media_type, largeur, hauteur


_SEIZE_BITS = ("I", "I;16", "I;16B", "I;16L", "I;16N")


def _huit_bits(image: Image.Image) -> Image.Image:
    """Niveaux de gris 16 bits ramenés à 8 bits par division (revue du code, m4) : sans cela, la
    conversion écrête et un gris moyen devient blanc."""
    if image.mode not in _SEIZE_BITS:
        return image
    return image.convert("I").point(lambda v: v / 256).convert("L")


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
        ImageOps.exif_transpose(image, in_place=True)  # sans copie (revue du code, I2)
        image = _huit_bits(image)
        cible = _mode_cible(image, media_type)
        if image.mode not in ("P", "PA", "1"):
            image.thumbnail((COTE_MAX_STOCKE, COTE_MAX_STOCKE))  # réduire AVANT de convertir (I2)
        if image.mode != cible:
            image = image.convert(cible)
        image.thumbnail((COTE_MAX_STOCKE, COTE_MAX_STOCKE))  # palettes : après conversion ; sinon sans effet
        propre = Image.new(image.mode, image.size)  # aucune métadonnée (info vide)
        propre.paste(image)
    sortie = io.BytesIO()
    format_, options = _ENREGISTREMENT[media_type]
    propre.save(sortie, format_, **options)
    return ImageNormalisee(sortie.getvalue(), media_type, propre.width, propre.height)


def normaliser(donnees: bytes) -> ImageNormalisee:
    """Image vérifiée, sans métadonnées, 1 600 px de côté au plus ; sinon l'une des quatre exceptions."""
    if len(donnees) > TAILLE_MAX_OCTETS:
        raise ImageTropVolumineuse()
    media_type, _, _ = _en_tete(donnees)
    if not DECODAGES_SIMULTANES.acquire(timeout=ATTENTE_DECODAGE_SECONDES):
        raise ServiceOccupe()
    try:
        resultat = _reencoder(donnees, media_type)
    except Exception:  # toute erreur de Pillow sur un contenu hostile ou exotique (revue, I4)
        raise ImageInvalide() from None
    finally:
        DECODAGES_SIMULTANES.release()
    if len(resultat.contenu) > TAILLE_MAX_OCTETS:
        raise ImageTropVolumineuse()
    return resultat
