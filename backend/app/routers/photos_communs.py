"""Éléments HTTP communs aux photos (EVOL-003 annonce, EVOL-004 profil ; ADR-012).

AUCUN APIRouter ici (revue du plan EVOL-004, m5) : seulement la lecture bornée du corps, les corps
d'erreur fixes (reconnus par égalité exacte par le frontend, ADR-009), la traduction des refus d'image
du service en statuts, et la réponse d'une image. Déplacés depuis routers/items.py sans changement de
comportement.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException, Request, Response, status

from app.limites_photo import TAILLE_MAX_OCTETS, TYPES_ACCEPTES
from app.services.exceptions import DimensionsRefusees, PhotoInvalide, PhotoServiceOccupe, PhotoTropVolumineuse

PHOTO_INTROUVABLE = "Photo introuvable"
TYPE_REFUSE = "Type de fichier non accepté : JPEG, PNG ou WebP"
TROP_VOLUMINEUSE = "Photo trop volumineuse (2 Mo au plus)"
PHOTO_ILLISIBLE = "Image illisible ou format non accepté"
DIMENSIONS_REFUSEES = "Dimensions de l'image non acceptées"
SERVICE_OCCUPE = "Service occupé, réessayez dans un instant"
TYPES_ANNONCES = set(TYPES_ACCEPTES)

# Cache de lecture : annonce (EVOL-003) revalidée à chaque affichage ; photo de profil (EVOL-004) jamais
# conservée par le navigateur, comme la page /profil (donnée personnelle ; revue du plan, I5).
CACHE_ANNONCE = "private, no-cache"
CACHE_PERSONNEL = "no-store"

REPONSES_ENVOI = {
    status.HTTP_413_CONTENT_TOO_LARGE: {"description": TROP_VOLUMINEUSE},
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: {"description": TYPE_REFUSE},
    status.HTTP_422_UNPROCESSABLE_CONTENT: {"description": f"{PHOTO_ILLISIBLE} ; {DIMENSIONS_REFUSEES}"},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"description": SERVICE_OCCUPE},
}
REPONSE_IMAGE = {
    status.HTTP_200_OK: {"content": {t: {} for t in sorted(TYPES_ANNONCES)}, "description": "Photo ré-encodée"}
}


async def corps_de_la_photo(request: Request) -> bytes:
    """Corps brut de la requête, lu avec une borne (EVOL-003, plan T5) : jamais plus de TAILLE_MAX_OCTETS + 1
    octets en mémoire, que la taille soit annoncée par Content-Length ou non. Sans accès à la base."""
    type_annonce = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if type_annonce not in TYPES_ANNONCES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=TYPE_REFUSE)
    longueur = request.headers.get("content-length", "")
    if longueur.isdigit() and int(longueur) > TAILLE_MAX_OCTETS:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=TROP_VOLUMINEUSE)
    recu = bytearray()
    async for morceau in request.stream():
        recu += morceau
        if len(recu) > TAILLE_MAX_OCTETS:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=TROP_VOLUMINEUSE)
    return bytes(recu)


@contextmanager
def refus_d_image_en_http() -> Iterator[None]:
    """Traduit les refus d'image du service en 413, 422 ou 503 (corps fixes)."""
    try:
        yield
    except PhotoTropVolumineuse as exc:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=TROP_VOLUMINEUSE) from exc
    except DimensionsRefusees as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=DIMENSIONS_REFUSEES) from exc
    except PhotoInvalide as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=PHOTO_ILLISIBLE) from exc
    except PhotoServiceOccupe as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=SERVICE_OCCUPE) from exc


def reponse_image(contenu: bytes, media_type: str, cache: str) -> Response:
    """Octets ré-encodés, type réel ; nosniff interdit au navigateur d'en deviner un autre."""
    entetes = {"Cache-Control": cache, "X-Content-Type-Options": "nosniff"}
    return Response(content=contenu, media_type=media_type, headers=entetes)
