"""Page « Mon historique » (FEATURE-005, étape 4 ; AC-9 à AC-12) et dépôt d'un avis (FEATURE-006,
étape 5 ; AC-12 à AC-14).

Mêmes mécanismes que /profil et la page de l'annonce : session jugée par l'API (401 → cookie effacé
et connexion), jeton anti-CSRF vérifié en premier sur le formulaire, Post/Redirect/Get, message fixe
par refus. Le statut et les indicateurs d'avis viennent de l'API : le frontend ne compare aucune date
et ne décide pas si un avis est possible (FEATURE-005 AC-12 ; FEATURE-006 AC-12).
"""

import re

import httpx2
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, session
from app.api_client import Refus, get_api_client
from app.pages_comptes import _formulaire, _refuse_csrf, _vers_la_connexion
from app.pages_materiel import _IDENTIFIANT, _introuvable

router = APIRouter()

LIBELLES = {"a_venir": "À venir", "en_cours": "En cours", "terminee": "Terminée"}
AVIS_ENREGISTRE = "Merci : votre avis est enregistré."
MESSAGES_AVIS = {
    Refus.AVIS_IMPOSSIBLE: (
        status.HTTP_409_CONFLICT,
        "Impossible de déposer cet avis : l'emprunt n'est pas terminé ou un avis a déjà été déposé.",
    ),
    Refus.DONNEES_INVALIDES: (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "Avis invalide : choisissez une note de 1 à 5 et vérifiez le commentaire.",
    ),
    Refus.PAS_VOTRE_EMPRUNT: (status.HTTP_403_FORBIDDEN, "Vous ne pouvez évaluer que vos propres emprunts."),
}


def _afficher_historique(
    request: Request, api: httpx2.Client, jeton: str,
    statut: int = status.HTTP_200_OK, message: str | None = None, saisie: dict | None = None,
) -> Response:
    """Lit les deux listes et rend la page. Utilisée par l'affichage ET après un refus d'avis : une
    relecture « session refusée » donne la connexion ; 503 et 502 suivent le chemin commun (revue du
    plan F6, I6). `saisie` ne revient que dans le formulaire de sa réservation."""
    emprunts = api_client.lire_emprunts(api, jeton)
    if emprunts is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    prets = api_client.lire_prets(api, jeton)
    if prets is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    contexte = {"emprunts": emprunts, "prets": prets, "libelles": LIBELLES, "message": message, "saisie": saisie}
    reponse = _formulaire(request, "historique.html", contexte, statut)
    reponse.headers["Cache-Control"] = "no-store"  # données personnelles
    return reponse


@router.get("/historique", response_class=HTMLResponse)
def page_historique(request: Request, avis: str = "", api: httpx2.Client = Depends(get_api_client)) -> Response:
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    # Message fixe après la redirection d'un dépôt réussi (même principe que FEATURE-004, D9).
    return _afficher_historique(request, api, jeton, message=AVIS_ENREGISTRE if avis == "depose" else None)


@router.post("/historique/emprunts/{reservation_id}/avis", response_class=HTMLResponse)
def deposer_avis(
    request: Request,
    reservation_id: str,
    csrf: str = Form(""),
    note: str = Form(""),
    commentaire: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    """Dépôt d'un avis (AC-13, AC-14) : CSRF d'abord ; note et commentaire transmis à l'API, qui juge."""
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    if not _IDENTIFIANT.fullmatch(reservation_id):  # forme d'une adresse, pas une règle métier
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.deposer_avis(api, jeton, int(reservation_id), note, commentaire)
    if resultat is None:
        return RedirectResponse("/historique?avis=depose", status_code=status.HTTP_303_SEE_OTHER)
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.INTROUVABLE:
        return _introuvable(request)
    statut, message = MESSAGES_AVIS[resultat]
    saisie = {"reservation_id": int(reservation_id), "note": note, "commentaire": commentaire}
    return _afficher_historique(request, api, jeton, statut, message, saisie)
