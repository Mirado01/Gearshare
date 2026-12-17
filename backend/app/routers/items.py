"""Router du domaine « objets » : publication et consultation (FEATURE-002), recherche (FEATURE-003).

Traduit HTTP ↔ métier, sans règle métier ni SQL (CLAUDE.md). Les deux routes exigent un compte
authentifié (CompteCourant, D2) ; le propriétaire publié est TOUJOURS ce compte (AC-1).
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status

from app.db import SessionDep
from app.dependencies import AUTHENTIFICATION_REQUISE, CompteCourant
from app.schemas.items import ItemCreate, ItemRead, MotCle
from app.services import items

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
