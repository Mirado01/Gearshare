"""Router du domaine « objets » : publication et consultation (FEATURE-002), recherche (FEATURE-003).

Traduit HTTP ↔ métier, sans règle métier ni SQL (CLAUDE.md). Les deux routes exigent un compte
authentifié (CompteCourant, D2) ; le propriétaire publié est TOUJOURS ce compte (AC-1).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status

from app.db import SessionDep
from app.dependencies import AUTHENTIFICATION_REQUISE, CompteCourant, JetonValide, Maintenant
from app.routers.photos_communs import (
    CACHE_ANNONCE,
    PHOTO_INTROUVABLE,
    REPONSE_IMAGE,
    REPONSES_ENVOI,
    corps_de_la_photo,
    refus_d_image_en_http,
    reponse_image,
)
from app.schemas.items import ItemCreate, ItemRead, MotCle
from app.services import items
from app.services.exceptions import ObjetIntrouvable, PasLeProprietaire, PhotoIntrouvable

router = APIRouter(tags=["items"])

OBJET_INTROUVABLE = "Objet introuvable"
# Identifiant borné à BIGINT : au-delà, la requête SQL échouerait en 500 (AC-6, R3).
IdentifiantObjet = Annotated[int, Path(ge=1, le=2**63 - 1)]
NON_AUTHENTIFIE = {status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE}}


@router.post("/items", status_code=status.HTTP_201_CREATED, response_model=ItemRead, responses=NON_AUTHENTIFIE)
def create_item(donnees: ItemCreate, compte: CompteCourant, session: SessionDep) -> ItemRead:
    """Publication (AC-1 à AC-4) : le propriétaire est le titulaire du jeton, jamais un champ du corps."""
    objet = items.publier(session, compte.id, donnees.title, donnees.description)
    return ItemRead.model_validate(objet)


@router.get("/items", response_model=list[ItemRead], responses=NON_AUTHENTIFIE)
def search_items(
    compte: CompteCourant,
    session: SessionDep,
    q: Annotated[MotCle | None, Query(description="Mot-clé cherché dans le titre ou la description")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> list[ItemRead]:
    """Recherche d'annonces (FEATURE-003) : toujours 200, liste éventuellement vide (AC-4).
    Bornes de limit et offset : aucune valeur ne peut atteindre BIGINT (sinon erreur SQL, 500)."""
    return [ItemRead.model_validate(o) for o in items.rechercher(session, q, limit, offset)]


@router.get(
    "/items/{item_id}",
    response_model=ItemRead,
    responses={**NON_AUTHENTIFIE, status.HTTP_404_NOT_FOUND: {"description": OBJET_INTROUVABLE}},
)
def read_item(item_id: IdentifiantObjet, compte: CompteCourant, session: SessionDep) -> ItemRead:
    """Consultation d'une annonce par tout étudiant connecté (AC-5) ; 404 si elle n'existe pas (AC-6)."""
    objet = items.obtenir(session, item_id)
    if objet is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE)
    return ItemRead.model_validate(objet)


# --- EVOL-003 : photo de l'annonce (AC-1 à AC-10 ; ADR-012) ---
# Ordre des contrôles de PUT (plan, T6) : 401 (jeton, décodé sans base) → 415 → 413 (dépendance, sans base)
# → compte en base (401 s'il a disparu, 403 s'il n'est pas vérifié) → 404 → 403 → 422 (décodage).
# Aucune connexion à la base n'est prise pendant la réception du corps (revue du code, I1).
# Corps d'erreur fixes, reconnus par égalité exacte par le frontend (ADR-009).

PAS_LE_PROPRIETAIRE = "Seul le propriétaire peut modifier la photo"


_INTROUVABLE = {status.HTTP_404_NOT_FOUND: {"description": f"{OBJET_INTROUVABLE} ou {PHOTO_INTROUVABLE}"}}
_INTERDIT = {status.HTTP_403_FORBIDDEN: {"description": PAS_LE_PROPRIETAIRE}}


@router.put(
    "/items/{item_id}/photo",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={
        **NON_AUTHENTIFIE, **_INTERDIT, status.HTTP_404_NOT_FOUND: {"description": OBJET_INTROUVABLE},
        **REPONSES_ENVOI,
    },
)
def put_item_photo(
    item_id: IdentifiantObjet,
    _jeton: JetonValide,  # AVANT le corps : 401 avant 415 et 413 (revue du plan, m1), sans base
    donnees: Annotated[bytes, Depends(corps_de_la_photo)],
    compte: CompteCourant,  # APRÈS le corps : connexion prise une fois le corps reçu (revue du code, I1)
    session: SessionDep,
    maintenant: Maintenant,
) -> Response:
    """Ajoute ou remplace la photo (corps brut : image/jpeg, image/png ou image/webp). Propriétaire seul."""
    try:
        with refus_d_image_en_http():
            items.definir_photo(session, compte.id, item_id, donnees, maintenant)
    except ObjetIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE) from exc
    except PasLeProprietaire as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=PAS_LE_PROPRIETAIRE) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/items/{item_id}/photo",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={**NON_AUTHENTIFIE, **_INTERDIT, **_INTROUVABLE},
)
def delete_item_photo(item_id: IdentifiantObjet, compte: CompteCourant, session: SessionDep) -> Response:
    """Supprime la photo. Propriétaire seul ; 404 s'il n'y en a pas (fiche, 7.3)."""
    try:
        items.supprimer_photo(session, compte.id, item_id)
    except ObjetIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE) from exc
    except PasLeProprietaire as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=PAS_LE_PROPRIETAIRE) from exc
    except PhotoIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=PHOTO_INTROUVABLE) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/items/{item_id}/photo",
    response_class=Response,
    responses={**REPONSE_IMAGE, **NON_AUTHENTIFIE, **_INTROUVABLE},
)
def read_item_photo(item_id: IdentifiantObjet, compte: CompteCourant, session: SessionDep) -> Response:
    """Photo de l'annonce, pour tout étudiant connecté (AC-9). Seuls trois types d'image sont jamais
    servis ; nosniff interdit au navigateur d'en deviner un autre."""
    try:
        contenu, media_type = items.lire_photo(session, item_id)
    except ObjetIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE) from exc
    except PhotoIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=PHOTO_INTROUVABLE) from exc
    return reponse_image(contenu, media_type, CACHE_ANNONCE)
