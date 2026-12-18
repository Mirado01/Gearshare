"""Router du domaine « comptes » : traduit HTTP ↔ métier, sans règle métier ni SQL (CLAUDE.md)."""

from fastapi import APIRouter, HTTPException, status

from app.db import SessionDep
from app.dependencies import AUTHENTIFICATION_REQUISE, CompteCourant, Maintenant
from app.schemas.users import UserCreate, UserRead
from app.services import accounts
from app.services.exceptions import EmailDejaUtilise

router = APIRouter(tags=["users"])


@router.post(
    "/users",
    status_code=status.HTTP_201_CREATED,
    response_model=UserRead,
    responses={status.HTTP_409_CONFLICT: {"description": "Adresse e-mail déjà utilisée"}},
)
def create_user(donnees: UserCreate, session: SessionDep, maintenant: Maintenant) -> UserRead:
    """Inscription (AC-1 à AC-3). L'exception métier est LEVÉE, jamais renvoyée (plan, T4)."""
    try:
        # EVOL-001 : compte non vérifié, code envoyé ; même horloge que la vérification (revue du plan, I1).
        compte = accounts.inscrire(session, donnees.email, donnees.password, maintenant)
    except EmailDejaUtilise:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Adresse e-mail déjà utilisée") from None
    return UserRead.model_validate(compte)


@router.get(
    "/users/me",
    response_model=UserRead,
    responses={status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE}},
)
def read_current_user(compte: CompteCourant) -> UserRead:
    """Profil du titulaire du jeton, et de lui seul (AC-7). Route littérale : aucune route
    paramétrée « /users/{id} » n'existe dans ce MVP (fiche, § 4)."""
    return UserRead.model_validate(compte)
