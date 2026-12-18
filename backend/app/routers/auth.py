"""Router de l'authentification : connexion par e-mail et mot de passe (FEATURE-001 ; cours, séance 5, §6.4, p. 10)."""

from fastapi import APIRouter, HTTPException, status

from app.db import SessionDep
from app.schemas.auth import LoginRequest, TokenRead
from app.security.tokens import create_access_token
from app.services import accounts
from app.dependencies import ADRESSE_NON_VERIFIEE
from app.services.exceptions import CompteNonVerifie, IdentifiantsInvalides

router = APIRouter(prefix="/auth", tags=["auth"])

# Même corps pour un e-mail inconnu et un mot de passe faux (AC-5).
IDENTIFIANTS_REFUSES = "Adresse e-mail ou mot de passe incorrect"


@router.post(
    "/login",
    response_model=TokenRead,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": IDENTIFIANTS_REFUSES},
        status.HTTP_403_FORBIDDEN: {"description": ADRESSE_NON_VERIFIEE},
    },
)
def login(donnees: LoginRequest, session: SessionDep) -> TokenRead:
    """Connexion (AC-4, AC-5). Le sujet du jeton est str(id) (consigne d'ADR-005)."""
    try:
        compte = accounts.authentifier(session, donnees.email, donnees.password)
    except IdentifiantsInvalides:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail=IDENTIFIANTS_REFUSES,
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except CompteNonVerifie:
        # EVOL-001 (AC-11) : mot de passe juste, adresse non vérifiée → 403, aucun jeton émis.
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=ADRESSE_NON_VERIFIEE) from None
    return TokenRead(access_token=create_access_token(str(compte.id)))
