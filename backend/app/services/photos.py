"""Normalisation d'une photo, commune aux annonces (EVOL-003) et aux profils (EVOL-004) ; ADR-012.

Appelle app/images.py et traduit ses exceptions d'infrastructure en exceptions du service (déplacé
depuis services/items.py sans changement de comportement). Aucun import de SQLAlchemy ni de FastAPI.
"""

from app import images
from app.services.exceptions import DimensionsRefusees, PhotoInvalide, PhotoServiceOccupe, PhotoTropVolumineuse


def normaliser(donnees: bytes) -> images.ImageNormalisee:
    try:
        return images.normaliser(donnees)
    except images.ImageTropVolumineuse:
        raise PhotoTropVolumineuse() from None
    except images.ImageDimensionsRefusees:
        raise DimensionsRefusees() from None
    except images.ImageInvalide:
        raise PhotoInvalide() from None
    except images.ServiceOccupe:
        raise PhotoServiceOccupe() from None
