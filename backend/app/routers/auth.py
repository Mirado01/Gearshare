"""Router de l'authentification : connexion par e-mail et mot de passe (FEATURE-001 ; cours, séance 5, §6.4, p. 10).

SEC-002 : la connexion est limitée (5 échecs / 15 min par adresse → 429 + Retry-After). Les refus sont
RENVOYÉS (JSONResponse), jamais levés : une exception annulerait la transaction et effacerait l'échec compté.
"""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.db import SessionDep
from app.dependencies import ADRESSE_NON_VERIFIEE, Maintenant
from app.schemas.auth import LoginRequest, TokenRead
from app.security.tokens import create_access_token
from app.services import connexions
from app.services.connexions import Etat

router = APIRouter(prefix="/auth", tags=["auth"])

# Même corps pour un e-mail inconnu et un mot de passe faux (AC-5).
IDENTIFIANTS_REFUSES = "Adresse e-mail ou mot de passe incorrect"
# SEC-002 (AC-1) : corps fixe, identique pour une adresse connue ou inconnue.
CONNEXION_BLOQUEE = "Trop de tentatives de connexion : réessayez plus tard"


@router.post(
    "/login",
    response_model=TokenRead,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": IDENTIFIANTS_REFUSES},
        status.HTTP_403_FORBIDDEN: {"description": ADRESSE_NON_VERIFIEE},
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": CONNEXION_BLOQUEE},
    },
)
def login(donnees: LoginRequest, session: SessionDep, maintenant: Maintenant):
    """Connexion (AC-4, AC-5). Le sujet du jeton est str(id) (consigne d'ADR-005)."""
    issue = connexions.tenter(session, donnees.email, donnees.password, maintenant)
    if issue.etat is Etat.BLOQUEE:
        return JSONResponse(
            {"detail": CONNEXION_BLOQUEE},
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(issue.attente_secondes)},
        )
    if issue.etat is Etat.REFUSEE:
        return JSONResponse(
            {"detail": IDENTIFIANTS_REFUSES},
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if issue.etat is Etat.NON_VERIFIEE:
        # EVOL-001 (AC-11) : mot de passe juste, adresse non vérifiée → 403, aucun jeton émis.
        return JSONResponse({"detail": ADRESSE_NON_VERIFIEE}, status_code=status.HTTP_403_FORBIDDEN)
    return TokenRead(access_token=create_access_token(str(issue.compte.id)))
