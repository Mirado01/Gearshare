"""Router de la vérification de l'adresse e-mail (EVOL-001). Traduit HTTP ↔ métier, sans règle ni SQL.

Routes PUBLIQUES : l'étudiant non vérifié n'a pas de jeton (la connexion lui est refusée).
- POST /email-verifications : soumet un code → 204 ; 400 (incorrect, trop de tentatives, expiré) ;
  409 (déjà vérifiée) ; 422.
- POST /verification-codes : demande un nouveau code → 202 (corps identique quelle que soit l'adresse) ;
  429 + Retry-After ; 503 si l'envoi échoue ; 422.

Les refus 400 de la vérification sont RENVOYÉS (JSONResponse), jamais levés : session_scope annule la
transaction sur toute exception, HTTPException comprise, ce qui effacerait la tentative comptée
(revue du plan, C1 ; test_tentatives_comptees_en_base_par_http).
"""

from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import JSONResponse

from app.courriel import EnvoiImpossible
from app.db import SessionDep
from app.dependencies import Maintenant
from app.schemas.verification import EmailVerificationCreate, MessageRead, VerificationCodeCreate
from app.services import verification
from app.services.exceptions import RenvoiTropRapide
from app.services.verification import Resultat

router = APIRouter(tags=["verification"])

REFUS_400 = {
    Resultat.INCORRECT: "Code incorrect",
    Resultat.TROP_DE_TENTATIVES: "Trop de tentatives : demandez un nouveau code",
    Resultat.EXPIREE: "Code expiré : demandez un nouveau code",
}
DEJA_VERIFIEE = "Adresse e-mail déjà vérifiée"
RENVOI_ACCEPTE = "Si un compte non vérifié existe, un nouveau code a été envoyé"
RENVOI_TROP_RAPIDE = "Patientez avant de demander un nouveau code"
ENVOI_IMPOSSIBLE = "Envoi du code impossible, réessayez plus tard"


@router.post(
    "/email-verifications",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": MessageRead, "description": "Code incorrect, épuisé ou expiré"},
        status.HTTP_409_CONFLICT: {"model": MessageRead, "description": DEJA_VERIFIEE},
    },
)
def verify_email(donnees: EmailVerificationCreate, session: SessionDep, maintenant: Maintenant) -> Response:
    resultat = verification.verifier(session, donnees.email, donnees.code, maintenant)
    if resultat is Resultat.REUSSIE:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    if resultat is Resultat.DEJA_VERIFIEE:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=DEJA_VERIFIEE)  # rien d'écrit : lever est sans effet
    return JSONResponse({"detail": REFUS_400[resultat]}, status_code=status.HTTP_400_BAD_REQUEST)


@router.post(
    "/verification-codes",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MessageRead,
    responses={
        status.HTTP_429_TOO_MANY_REQUESTS: {"model": MessageRead, "description": RENVOI_TROP_RAPIDE},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": MessageRead, "description": ENVOI_IMPOSSIBLE},
    },
)
def request_verification_code(donnees: VerificationCodeCreate, session: SessionDep, maintenant: Maintenant) -> MessageRead:
    try:
        verification.renvoyer(session, donnees.email, maintenant)
    except RenvoiTropRapide as refus:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, detail=RENVOI_TROP_RAPIDE,
            headers={"Retry-After": str(refus.secondes_restantes)},
        ) from None
    except EnvoiImpossible:
        # Exception levée : la transaction est annulée, l'ancien code et le délai restent intacts (AC-10).
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=ENVOI_IMPOSSIBLE) from None
    return MessageRead(detail=RENVOI_ACCEPTE)
