"""Éléments communs aux pages de photo (EVOL-003 annonce, EVOL-004 profil ; ADR-012).

Déplacés depuis pages_materiel.py sans changement de comportement. Le frontend relaie : il ne juge ni
le format ni la taille (le backend répond 413, 415 ou 422). Il lit au plus LIMITE_RELAIS octets du
fichier : un octet de plus que la limite du backend suffit à ce que celui-ci réponde 413, sans tout
garder en mémoire (la requête est déjà bornée par LimiteCorps).
"""

from fastapi import UploadFile
from fastapi.responses import Response

from app.api_client import Photo, Refus

LIMITE_RELAIS = 2 * 1024 * 1024 + 1

# Messages des refus de l'image, communs aux deux pages (choisis par le code de la redirection PRG).
# Chaque page ajoute les siens (ajout, suppression, absence de photo) : revue du plan EVOL-004, I2.
MESSAGES_REFUS_IMAGE = {
    Refus.PHOTO_TROP_VOLUMINEUSE.value: "La photo est trop volumineuse (2 Mo au plus).",
    Refus.PHOTO_FORMAT_REFUSE.value: "Format non accepté : choisissez une image JPEG, PNG ou WebP.",
    Refus.PHOTO_ILLISIBLE.value: "Le fichier n'est pas une image JPEG, PNG ou WebP lisible.",
    Refus.PHOTO_DIMENSIONS.value: "Les dimensions de l'image ne sont pas acceptées.",
    "aucune": "Choisissez une photo avant d'envoyer.",
}

# Cache : annonce revalidée à chaque affichage ; photo de profil jamais conservée (donnée personnelle).
CACHE_ANNONCE = "private, no-cache"
CACHE_PERSONNEL = "no-store"


def fichier_choisi(photo: UploadFile | None) -> bool:
    """Un champ de fichier laissé vide arrive avec un nom vide."""
    return photo is not None and bool(photo.filename)


def lire_fichier(photo: UploadFile) -> tuple[bytes, str]:
    """(au plus LIMITE_RELAIS octets, type annoncé par le navigateur)."""
    return photo.file.read(LIMITE_RELAIS), photo.content_type or ""


def reponse_image(photo: Photo, cache: str) -> Response:
    entetes = {"Cache-Control": cache, "X-Content-Type-Options": "nosniff"}
    return Response(content=photo.contenu, media_type=photo.media_type, headers=entetes)
