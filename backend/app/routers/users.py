"""Router du domaine « comptes » : traduit HTTP ↔ métier, sans règle métier ni SQL (CLAUDE.md)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse

from app.db import SessionDep
from app.dependencies import ADRESSE_NON_VERIFIEE, AUTHENTIFICATION_REQUISE, CompteCourant, JetonValide, Maintenant
from app.routers.photos_communs import (
    CACHE_PERSONNEL,
    PHOTO_INTROUVABLE,
    REPONSE_IMAGE,
    REPONSES_ENVOI,
    corps_de_la_photo,
    refus_d_image_en_http,
    reponse_image,
)
from app.schemas.auth import TokenRead
from app.schemas.users import PasswordChange, UserCreate, UserRead
from app.security.tokens import create_access_token
from app.services import accounts, avatars, connexions
from app.services.connexions import Etat
from app.services.exceptions import EmailDejaUtilise, PhotoIntrouvable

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


MOT_DE_PASSE_ACTUEL_INCORRECT = "Mot de passe actuel incorrect"


@router.put(
    "/users/me/password",
    response_model=TokenRead,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE},
        status.HTTP_403_FORBIDDEN: {"description": MOT_DE_PASSE_ACTUEL_INCORRECT},
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Trop d'essais : même verrou que la connexion (SEC-002)"},
    },
)
def change_my_password(donnees: PasswordChange, compte: CompteCourant, session: SessionDep, maintenant: Maintenant):
    """Change son mot de passe (EVOL-006, ADR-015). Renvoie un NOUVEAU jeton : tous les anciens, celui qui
    sert à cette requête compris, sont désormais refusés. Les refus sont renvoyés, jamais levés : l'échec
    compté doit rester validé (comme /auth/login)."""
    issue = connexions.changer_mot_de_passe(
        session, compte, donnees.current_password, donnees.new_password, maintenant
    )
    if issue.etat is Etat.BLOQUEE:
        return JSONResponse(
            {"detail": "Trop de tentatives de connexion : réessayez plus tard"},
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(issue.attente_secondes)},
        )
    if issue.etat is Etat.REFUSEE:
        return JSONResponse({"detail": MOT_DE_PASSE_ACTUEL_INCORRECT}, status_code=status.HTTP_403_FORBIDDEN)
    return TokenRead(access_token=create_access_token(str(compte.id), compte.token_version))


# --- EVOL-004 : photo de profil (AC-1 à AC-7 ; ADR-012) ---
# Toujours la photo du titulaire du jeton : aucun identifiant ne vient du client (fiche, 7.2), donc ni
# IDOR ni contrôle de propriété. Ordre de PUT, comme EVOL-003 : 401 (jeton, sans base) → 415 → 413 →
# compte en base (401 s'il a disparu, 403 s'il n'est pas vérifié) → 422 (décodage) → 503.
# Aucune connexion à la base pendant la réception du corps.

_AUTORISATION = {
    status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE},
    status.HTTP_403_FORBIDDEN: {"description": ADRESSE_NON_VERIFIEE},
}
_SANS_PHOTO = {status.HTTP_404_NOT_FOUND: {"description": PHOTO_INTROUVABLE}}


@router.put(
    "/users/me/avatar",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={**_AUTORISATION, **REPONSES_ENVOI},
)
def put_my_avatar(
    _jeton: JetonValide,  # AVANT le corps : 401 d'abord, sans base
    donnees: Annotated[bytes, Depends(corps_de_la_photo)],
    compte: CompteCourant,  # APRÈS le corps : connexion prise une fois le corps reçu
    session: SessionDep,
    maintenant: Maintenant,
) -> Response:
    """Ajoute ou remplace sa photo de profil (corps brut : image/jpeg, image/png ou image/webp)."""
    with refus_d_image_en_http():
        avatars.definir(session, compte.id, donnees, maintenant)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/users/me/avatar",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses={**_AUTORISATION, **_SANS_PHOTO},
)
def delete_my_avatar(compte: CompteCourant, session: SessionDep) -> Response:
    """Supprime sa photo de profil ; 404 s'il n'y en a pas."""
    try:
        avatars.supprimer(session, compte.id)
    except PhotoIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=PHOTO_INTROUVABLE) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/users/me/avatar",
    response_class=Response,
    responses={**REPONSE_IMAGE, **_AUTORISATION, **_SANS_PHOTO},
)
def read_my_avatar(compte: CompteCourant, session: SessionDep) -> Response:
    """Sa photo de profil. no-store : donnée personnelle, jamais conservée par le navigateur (revue, I5)."""
    try:
        contenu, media_type = avatars.lire(session, compte.id)
    except PhotoIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=PHOTO_INTROUVABLE) from exc
    return reponse_image(contenu, media_type, CACHE_PERSONNEL)
