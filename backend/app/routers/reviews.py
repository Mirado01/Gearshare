"""Router du domaine « avis » (FEATURE-006). Traduit HTTP ↔ métier, sans règle ni SQL.

Exceptions métier → statuts : ReservationIntrouvable 404, PasVotreEmprunt 403, EmpruntNonTermine et
AvisDejaDepose 409 (conflit avec l'état métier, synthèse § 2.3), ObjetIntrouvable 404.
L'auteur est toujours le titulaire du jeton ; « aujourd'hui » vient de la dépendance Aujourdhui.
"""

from fastapi import APIRouter, HTTPException, status

from app.db import SessionDep
from app.dependencies import AUTHENTIFICATION_REQUISE, Aujourdhui, CompteCourant
from app.routers.items import OBJET_INTROUVABLE, IdentifiantObjet
from app.schemas.reviews import AvisObjetRead, ReviewCreate, ReviewRead
from app.services import reviews
from app.services.exceptions import (
    AvisDejaDepose,
    EmpruntNonTermine,
    ObjetIntrouvable,
    PasVotreEmprunt,
    ReservationIntrouvable,
)

router = APIRouter(tags=["reviews"])

RESERVATION_INTROUVABLE = "Réservation introuvable"
PAS_VOTRE_EMPRUNT = "Seul l'emprunteur peut laisser un avis sur cet emprunt"
EMPRUNT_NON_TERMINE = "L'emprunt n'est pas terminé"
AVIS_DEJA_DEPOSE = "Un avis a déjà été déposé pour cet emprunt"


@router.post(
    "/reviews",
    status_code=status.HTTP_201_CREATED,
    response_model=ReviewRead,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE},
        status.HTTP_403_FORBIDDEN: {"description": PAS_VOTRE_EMPRUNT},
        status.HTTP_404_NOT_FOUND: {"description": RESERVATION_INTROUVABLE},
        status.HTTP_409_CONFLICT: {"description": f"{EMPRUNT_NON_TERMINE} / {AVIS_DEJA_DEPOSE}"},
    },
)
def create_review(donnees: ReviewCreate, compte: CompteCourant, session: SessionDep, jour: Aujourdhui) -> ReviewRead:
    try:
        avis = reviews.deposer(session, compte.id, donnees.reservation_id, donnees.rating, donnees.comment, jour)
    except ReservationIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=RESERVATION_INTROUVABLE) from exc
    except PasVotreEmprunt as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=PAS_VOTRE_EMPRUNT) from exc
    except EmpruntNonTermine as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=EMPRUNT_NON_TERMINE) from exc
    except AvisDejaDepose as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=AVIS_DEJA_DEPOSE) from exc
    return ReviewRead.model_validate(avis)


@router.get(
    "/items/{item_id}/reviews",
    response_model=AvisObjetRead,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE},
        status.HTTP_404_NOT_FOUND: {"description": OBJET_INTROUVABLE},
    },
)
def read_item_reviews(item_id: IdentifiantObjet, compte: CompteCourant, session: SessionDep) -> AvisObjetRead:
    """Avis de l'objet, anonymes, du plus récent au plus ancien (AC-7)."""
    try:
        return AvisObjetRead.model_validate(reviews.avis_de_l_objet(session, item_id))
    except ObjetIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE) from exc
