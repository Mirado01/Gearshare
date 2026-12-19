"""Router du domaine « réservations » (FEATURE-004). Traduit HTTP ↔ métier, sans règle ni SQL.

Exceptions métier → statuts : ObjetIntrouvable 404, PropreObjet 403, DateDansLePasse 422,
CreneauIndisponible 409 (cours, § 2.3 : « conflit avec l'état métier (ex. réservation déjà prise) »).
L'emprunteur est toujours le titulaire du jeton ; « aujourd'hui » vient de la dépendance Aujourdhui.
"""

from fastapi import APIRouter, HTTPException, status

from app.db import SessionDep
from app.dependencies import AUTHENTIFICATION_REQUISE, Aujourdhui, CompteCourant, Maintenant
from app.routers.items import OBJET_INTROUVABLE, IdentifiantObjet
from app.schemas.reservations import EmpruntRead, PeriodeRead, PretRead, ReservationCreate, ReservationRead
from app.services import reservations
from app.services.exceptions import CreneauIndisponible, DateDansLePasse, ObjetIntrouvable, PropreObjet

router = APIRouter(tags=["reservations"])

CRENEAU_DEJA_RESERVE = "Créneau déjà réservé"
PROPRE_OBJET = "Vous ne pouvez pas réserver votre propre objet"
# Corps fixe (FEATURE-004, AC-5) reconnu par égalité exacte par le frontend (api_client.CORPS_DATE_PASSEE).
DATE_DANS_LE_PASSE = "La réservation ne peut pas commencer dans le passé"


@router.post(
    "/reservations",
    status_code=status.HTTP_201_CREATED,
    response_model=ReservationRead,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE},
        status.HTTP_403_FORBIDDEN: {"description": PROPRE_OBJET},
        status.HTTP_404_NOT_FOUND: {"description": OBJET_INTROUVABLE},
        status.HTTP_409_CONFLICT: {"description": CRENEAU_DEJA_RESERVE},
    },
)
def create_reservation(
    donnees: ReservationCreate, compte: CompteCourant, session: SessionDep, jour: Aujourdhui,
    maintenant: Maintenant,
) -> ReservationRead:
    """Réservation confirmée ; ses deux notifications sont prévues dans la même transaction (EVOL-002)."""
    try:
        reservation = reservations.reserver(
            session, compte.id, donnees.item_id, donnees.start_date, donnees.end_date, jour, maintenant
        )
    except ObjetIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE) from exc
    except PropreObjet as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=PROPRE_OBJET) from exc
    except DateDansLePasse as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=DATE_DANS_LE_PASSE) from exc
    except CreneauIndisponible as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=CRENEAU_DEJA_RESERVE) from exc
    return ReservationRead.model_validate(reservation)


@router.get(
    "/items/{item_id}/reservations",
    response_model=list[PeriodeRead],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE},
        status.HTTP_404_NOT_FOUND: {"description": OBJET_INTROUVABLE},
    },
)
def read_item_reservations(
    item_id: IdentifiantObjet, compte: CompteCourant, session: SessionDep, jour: Aujourdhui
) -> list[PeriodeRead]:
    """Périodes réservées non terminées de l'objet, par date de début (AC-7)."""
    try:
        return [PeriodeRead.model_validate(r) for r in reservations.periodes(session, item_id, jour)]
    except ObjetIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE) from exc


@router.get(
    "/items/{item_id}/suggestions",
    response_model=list[PeriodeRead],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE},
        status.HTTP_404_NOT_FOUND: {"description": OBJET_INTROUVABLE},
    },
)
def read_item_suggestions(
    item_id: IdentifiantObjet, compte: CompteCourant, session: SessionDep, jour: Aujourdhui
) -> list[PeriodeRead]:
    """Plages libres de l'objet de J à J+59, les 5 plus proches (EVOL-005). Indicatives : la
    réservation reste vérifiée par POST /reservations (409). Ouvertes à tout étudiant connecté (7.3 a)."""
    try:
        return [PeriodeRead.model_validate(p) for p in reservations.suggestions(session, item_id, jour)]
    except ObjetIntrouvable as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=OBJET_INTROUVABLE) from exc


# --- FEATURE-005 : historique du compte courant (AC-1 à AC-7) ---
# Aucun paramètre d'utilisateur : le compte est TOUJOURS le titulaire du jeton (AC-4), donc ni 403
# ni 404. Routes littérales sous /users/me (aucune route /users/{id} n'existe).


@router.get(
    "/users/me/borrowings",
    response_model=list[EmpruntRead],
    responses={status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE}},
)
def read_my_borrowings(compte: CompteCourant, session: SessionDep, jour: Aujourdhui) -> list[EmpruntRead]:
    """Mes emprunts : en cours, à venir, puis terminés (D5)."""
    return [EmpruntRead.model_validate(e) for e in reservations.emprunts(session, compte.id, jour)]


@router.get(
    "/users/me/loans",
    response_model=list[PretRead],
    responses={status.HTTP_401_UNAUTHORIZED: {"description": AUTHENTIFICATION_REQUISE}},
)
def read_my_loans(compte: CompteCourant, session: SessionDep, jour: Aujourdhui) -> list[PretRead]:
    """Les réservations faites sur mes objets, dans le même ordre (D5)."""
    return [PretRead.model_validate(e) for e in reservations.prets(session, compte.id, jour)]
