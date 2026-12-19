"""Normalisation des photos par Pillow (EVOL-003, étape 2 ; AC-3, AC-5, AC-6, AC-7).

Images fabriquées en mémoire (tests/images_de_test.py). Chaque sortie est rouverte par Pillow : on
vérifie ce qui est réellement stocké, pas ce que le code croit avoir fait.
"""

import io
import threading
import time

import pytest
from PIL import ExifTags, Image

from app import images
from app.images import ImageDimensionsRefusees as DimensionsRefusees
from app.images import ImageInvalide, ImageTropVolumineuse
from tests import images_de_test as fab


def _rouvrir(resultat) -> Image.Image:
    sortie = Image.open(io.BytesIO(resultat.contenu))
    sortie.load()
    return sortie


def _sans_metadonnees(sortie: Image.Image) -> None:
    assert len(sortie.getexif()) == 0
    assert not set(sortie.info) & {"exif", "xmp", "icc_profile", "Comment", "XML:com.adobe.xmp", "comment"}


@pytest.mark.parametrize(("fabrique", "format_", "type_"), [
    (fab.jpeg, "JPEG", "image/jpeg"), (fab.png, "PNG", "image/png"), (fab.webp, "WEBP", "image/webp"),
])
def test_formats_acceptes_et_reencodes(fabrique, format_, type_):
    resultat = images.normaliser(fabrique())
    sortie = _rouvrir(resultat)
    assert (resultat.media_type, sortie.format) == (type_, format_)
    assert (resultat.largeur, resultat.hauteur) == sortie.size == (40, 20)


def test_jpeg_exif_gps_supprime_et_orientation_appliquee():
    # Given un JPEG 40×20 avec GPS et une orientation « tourner de 90° » (6)
    resultat = images.normaliser(fab.jpeg(exif=fab.exif_gps(orientation=6)))
    # Then les pixels sont tournés (20×40) et plus aucune métadonnée ne reste
    sortie = _rouvrir(resultat)
    assert sortie.size == (20, 40)
    _sans_metadonnees(sortie)


def test_png_exif_textes_et_xmp_supprimes():
    """Revue du plan, I1 : pas seulement JPEG."""
    source = Image.open(io.BytesIO(fab.png_avec_metadonnees()))
    assert {"Comment", "exif"} <= set(source.info)  # le test porte bien sur des métadonnées présentes
    _sans_metadonnees(_rouvrir(images.normaliser(fab.png_avec_metadonnees())))


def test_webp_exif_et_xmp_supprimes():
    donnees = fab.webp(exif=fab.exif_gps(), xmp=fab.XMP)
    assert {"exif", "xmp"} <= set(Image.open(io.BytesIO(donnees)).info)
    _sans_metadonnees(_rouvrir(images.normaliser(donnees)))


def test_jpeg_de_telephone_mpo_accepte_comme_jpeg():
    """Revue du plan, I2 : Pillow lit un JPEG multi-images comme « MPO »."""
    resultat = images.normaliser(fab.mpo())
    sortie = _rouvrir(resultat)
    assert (resultat.media_type, sortie.format) == ("image/jpeg", "JPEG")
    _sans_metadonnees(sortie)


@pytest.mark.parametrize(("fabrique", "type_"), [
    (lambda: fab.jpeg(mode="CMYK"), "image/jpeg"),
    (lambda: fab.png(mode="P", transparency=0), "image/png"),
    (lambda: fab.png(mode="I;16"), "image/png"),
    (lambda: fab.png(mode="LA"), "image/png"),
    (lambda: fab.webp(mode="RGBA"), "image/webp"),
], ids=["jpeg_cmyk", "png_palette_transparente", "png_16_bits", "png_gris_alpha", "webp_rgba"])
def test_modes_exotiques_acceptes(fabrique, type_):
    """Revue du plan, I4 : aucune image décodable ne donne une erreur imprévue."""
    resultat = images.normaliser(fabrique())
    assert resultat.media_type == type_
    assert _rouvrir(resultat).size == (40, 20)


def test_transparence_conservee_en_png():
    sortie = _rouvrir(images.normaliser(fab.png(mode="RGBA")))
    assert sortie.mode == "RGBA"


@pytest.mark.parametrize("orientation", [0, 9, 65535], ids=["zero", "neuf", "hors_norme"])
def test_orientation_invalide_sans_erreur_imprevue(orientation):
    try:
        images.normaliser(fab.jpeg(exif=fab.exif_gps(orientation=orientation)))
    except ImageInvalide:
        pass  # refus propre accepté ; toute autre exception ferait échouer le test


def test_grande_image_reduite_a_1600():
    resultat = images.normaliser(fab.jpeg(3200, 1000))
    assert (resultat.largeur, resultat.hauteur) == _rouvrir(resultat).size == (1600, 500)


@pytest.mark.parametrize("donnees", [
    b"ceci n'est pas une image",
    fab.image("GIF"),
    fab.image("BMP"),
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    fab.jpeg()[:120],
    fab.png()[:-20],
    b"",
], ids=["texte", "gif", "bmp", "svg", "jpeg_tronque", "png_tronque", "vide"])
def test_contenu_non_accepte_refuse(donnees):
    with pytest.raises(ImageInvalide):
        images.normaliser(donnees)


@pytest.mark.parametrize(("largeur", "hauteur"), [(10_001, 10), (10, 10_001), (7000, 6000), (100_000, 100_000)],
                         ids=["largeur", "hauteur", "plus_de_40_mpx", "bombe"])
def test_dimensions_refusees_sans_decodage(largeur, hauteur):
    with pytest.raises(DimensionsRefusees):
        images.normaliser(fab.png_d_en_tete(largeur, hauteur))


# --- Limite de pixels par format (décision de l'équipe du 2026-12-19) : JPEG 40 Mpx, PNG et WebP 16 Mpx ---
# Le JPEG est décodé réduit (draft) ; le PNG et le WebP sont décodés en entier (pic mesuré : ADR-012).


@pytest.mark.parametrize(("fabrique", "largeur", "hauteur"), [
    (fab.png, 4000, 4000),
    (fab.webp, 4000, 4000),
    (fab.jpeg, 8000, 5000),
], ids=["png_16_mpx", "webp_16_mpx", "jpeg_40_mpx"])
def test_limite_de_pixels_exacte_acceptee(fabrique, largeur, hauteur):
    # Given une image d'exactement la limite de son format ; When normalisée ; Then acceptée et réduite
    resultat = images.normaliser(fabrique(largeur, hauteur))
    assert max(resultat.largeur, resultat.hauteur) == 1600


@pytest.mark.parametrize(("fabrique", "largeur", "hauteur"), [
    (fab.png, 4001, 4000),
    (fab.webp, 4001, 4000),
    (fab.jpeg, 8001, 5000),
], ids=["png_16_mpx_plus_1_colonne", "webp_16_mpx_plus_1_colonne", "jpeg_40_mpx_plus_1_colonne"])
def test_limite_de_pixels_depassee_refusee_avant_decodage(fabrique, largeur, hauteur, monkeypatch):
    # Given une image réelle d'une colonne de plus que la limite de son format
    donnees = fabrique(largeur, hauteur)

    def decodage_interdit(*_):
        pytest.fail("pixels décodés malgré des dimensions refusées")

    monkeypatch.setattr(images, "_reencoder", decodage_interdit)
    # When normalisée ; Then refusée sur les seules dimensions de l'en-tête, sans décodage des pixels
    with pytest.raises(DimensionsRefusees):
        images.normaliser(donnees)


def test_jpeg_au_dela_de_la_limite_png_accepte():
    # Given un JPEG de 4001 × 4000 (refusé en PNG ou WebP) ; Then accepté : la limite dépend du format
    assert images.normaliser(fab.jpeg(4001, 4000)).media_type == "image/jpeg"


def test_dimensions_limites_acceptees_a_la_lecture():
    # 10 000 × 1 de côté exactement : accepté (puis réduit)
    resultat = images.normaliser(fab.png(10_000, 1))
    assert (resultat.largeur, resultat.hauteur) == (1600, 1)


def test_trop_volumineuse_avant_tout_decodage():
    with pytest.raises(ImageTropVolumineuse):
        images.normaliser(b"\x89PNG" + b"\x00" * images.TAILLE_MAX_OCTETS)


def test_taille_maximale_exacte_non_refusee_pour_la_taille():
    # 2 097 152 octets illisibles : refus pour le contenu, pas pour la taille (revue du plan, m4)
    with pytest.raises(ImageInvalide):
        images.normaliser(b"x" * images.TAILLE_MAX_OCTETS)


def test_decodages_limites_a_deux_en_meme_temps(monkeypatch):
    """Revue du code, I3 : trois normalisations simultanées, deux décodages au plus en même temps."""
    entres, liberer = [], threading.Event()

    def reencodage_bloquant(donnees, media_type):
        entres.append(threading.get_ident())
        liberer.wait(5)
        return images.ImageNormalisee(b"x", media_type, 1, 1)

    monkeypatch.setattr(images, "_reencoder", reencodage_bloquant)
    fils = [threading.Thread(target=images.normaliser, args=(fab.png(),)) for _ in range(3)]
    for fil in fils:
        fil.start()
    time.sleep(0.3)
    assert len(entres) == 2  # le troisième attend
    liberer.set()
    for fil in fils:
        fil.join(5)
    assert len(entres) == 3


def test_attente_du_decodage_bornee(monkeypatch):
    """Revue du code, I1 : sémaphore occupé au-delà du délai → ServiceOccupe (503), pas d'attente sans fin."""
    monkeypatch.setattr(images, "ATTENTE_DECODAGE_SECONDES", 0.1)
    occupe = threading.BoundedSemaphore(1)
    occupe.acquire()
    monkeypatch.setattr(images, "DECODAGES_SIMULTANES", occupe)
    with pytest.raises(images.ServiceOccupe):
        images.normaliser(fab.png())


def test_niveaux_16_bits_ramenes_a_8_bits_sans_ecretage():
    """Revue du code, m4 : un gris moyen d'un PNG 16 bits reste un gris moyen (il devenait blanc)."""
    tampon = io.BytesIO()
    Image.new("I;16", (4, 4), 32768).save(tampon, "PNG")
    resultat = _rouvrir(images.normaliser(tampon.getvalue()))
    assert resultat.mode == "L" and resultat.getpixel((0, 0)) == 128



@pytest.mark.parametrize("fabrique", [fab.jpeg, fab.png, fab.webp], ids=["jpeg", "png", "webp"])
def test_profil_icc_non_recopie(fabrique):
    """Revue du plan, I1 : l'enregistrement PNG de Pillow recopie par défaut le profil ICC de la source ;
    l'image neuve (pixels seuls) l'empêche, pour les trois formats."""
    donnees = fabrique(icc_profile=b"profil-temoin-gps")
    assert "icc_profile" in Image.open(io.BytesIO(donnees)).info
    _sans_metadonnees(_rouvrir(images.normaliser(donnees)))
