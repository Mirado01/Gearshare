"""Limites des photos d'annonces (EVOL-003 ; ADR-012), partagées par le modèle, app/images.py et le router.

Module neutre, sans dépendance (revue du code, m7) : charger les modèles (et Alembic) n'importe pas Pillow.
"""

TYPES_ACCEPTES = ("image/jpeg", "image/png", "image/webp")
TAILLE_MAX_OCTETS = 2 * 1024 * 1024
COTE_MAX_STOCKE = 1600
