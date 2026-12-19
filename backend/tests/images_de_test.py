"""Fabrique d'images en mémoire pour les tests (EVOL-003). Pas de logique de production."""

import io
import struct
import zlib

from PIL import ExifTags, Image
from PIL.PngImagePlugin import PngInfo

XMP = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><exif:GPSLatitude>48,51N</exif:GPSLatitude></x:xmpmeta>'


def exif_gps(orientation: int | None = None) -> Image.Exif:
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "Telephone"
    if orientation is not None:
        exif[ExifTags.Base.Orientation] = orientation
    exif[ExifTags.IFD.GPSInfo] = {ExifTags.GPS.GPSLatitudeRef: "N", ExifTags.GPS.GPSLatitude: (48.0, 51.0, 24.0)}
    return exif


def image(format_: str, largeur: int = 40, hauteur: int = 20, mode: str = "RGB", **options) -> bytes:
    sortie = io.BytesIO()
    couleur = 128 if mode in ("L", "P", "I;16", "1") else (200, 50, 50, 255)[: len(mode)] if mode != "CMYK" else (0, 50, 50, 0)
    Image.new(mode, (largeur, hauteur), couleur).save(sortie, format_, **options)
    return sortie.getvalue()


def jpeg(largeur=40, hauteur=20, **options) -> bytes:
    return image("JPEG", largeur, hauteur, **options)


def png(largeur=40, hauteur=20, **options) -> bytes:
    return image("PNG", largeur, hauteur, **options)


def webp(largeur=40, hauteur=20, **options) -> bytes:
    return image("WEBP", largeur, hauteur, **options)


def png_avec_metadonnees() -> bytes:
    info = PngInfo()
    info.add_text("Comment", "pris au 12 rue Exemple")
    info.add_itxt("XML:com.adobe.xmp", XMP.decode())
    return png(pnginfo=info, exif=exif_gps())


def mpo() -> bytes:
    sortie = io.BytesIO()
    Image.new("RGB", (30, 20), "red").save(sortie, "MPO", save_all=True, append_images=[Image.new("RGB", (30, 20))],
                                          exif=exif_gps())
    return sortie.getvalue()


def png_d_en_tete(largeur: int, hauteur: int) -> bytes:
    """PNG valide de 1×1 dont l'en-tête annonce largeur×hauteur (CRC recalculé) : les dimensions sont
    lues sans qu'aucun pixel n'ait été alloué."""
    donnees = png(1, 1)
    debut = 8 + 8  # signature, longueur et type du bloc IHDR
    ihdr = struct.pack(">II", largeur, hauteur) + donnees[debut + 8 : debut + 13]
    crc = struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    return donnees[:debut] + ihdr + crc + donnees[debut + 17 :]
