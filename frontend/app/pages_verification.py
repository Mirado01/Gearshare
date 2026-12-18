"""Pages de la vérification de l'adresse e-mail (EVOL-001 ; AC-17 à AC-21).

Le frontend relaie l'API (CLAUDE.md) : il ne juge ni le format du code ni l'adresse. Chaque POST
vérifie d'abord le jeton anti-CSRF ; après un succès, 303 (Post/Redirect/Get). Le code saisi n'est
jamais réaffiché. Les messages sont fixes, choisis d'après le refus reconnu par le client (ADR-009).
"""

import httpx2
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, session
from app.api_client import DonneesInvalides, Refus, get_api_client
from app.pages_comptes import _formulaire, _refuse_csrf

router = APIRouter()

INVITATION = "Saisissez le code de vérification reçu par e-mail. S'il n'arrive pas, demandez-en un nouveau."
NON_VERIFIEE = "Votre adresse n'est pas encore vérifiée. Saisissez le code reçu par e-mail ou demandez-en un nouveau."
RENVOYE = "Si un compte non vérifié correspond à cette adresse, un nouveau code a été envoyé."
MESSAGES = {
    Refus.CODE_INCORRECT: "Code incorrect : vérifiez-le et réessayez.",
    Refus.TROP_DE_TENTATIVES: "Trop de tentatives : demandez un nouveau code.",
    Refus.CODE_EXPIRE: "Ce code a expiré : demandez un nouveau code.",
    Refus.CODE_REFUSE: "Code refusé : vérifiez-le ou demandez un nouveau code.",
    Refus.DEJA_VERIFIEE: "Cette adresse est déjà vérifiée : vous pouvez vous connecter.",
    Refus.RENVOI_TROP_RAPIDE: "Patientez une minute avant de demander un nouveau code.",
    Refus.ENVOI_IMPOSSIBLE: "L'envoi du code a échoué : réessayez dans quelques instants.",
}
STATUTS = {
    Refus.CODE_INCORRECT: status.HTTP_400_BAD_REQUEST,
    Refus.TROP_DE_TENTATIVES: status.HTTP_400_BAD_REQUEST,
    Refus.CODE_EXPIRE: status.HTTP_400_BAD_REQUEST,
    Refus.CODE_REFUSE: status.HTTP_400_BAD_REQUEST,
    Refus.DEJA_VERIFIEE: status.HTTP_409_CONFLICT,
    Refus.RENVOI_TROP_RAPIDE: status.HTTP_429_TOO_MANY_REQUESTS,
    Refus.ENVOI_IMPOSSIBLE: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def _message_422(refus: DonneesInvalides) -> str:
    """Message d'après le champ fautif (revue du plan, m4) ; le motif de l'API n'est pas recopié."""
    champs = {e.champ for e in refus.erreurs}
    if "email" in champs:
        return "L'adresse e-mail n'est pas valide."
    if "code" in champs:
        return "Le code doit contenir 6 chiffres."
    return "Données invalides : vérifiez l'adresse et le code."


def _page(request: Request, email: str, message: str | None, info: str, statut: int = 200) -> HTMLResponse:
    return _formulaire(request, "verification.html", {"email": email, "message": message, "info": info}, statut)


@router.get("/verification", response_class=HTMLResponse)
def page_verification(request: Request, non_verifie: str = "", renvoye: str = "") -> HTMLResponse:
    # Valeurs « 1 » seulement : rien de la requête n'est réaffiché (comme T11 de FEATURE-001).
    info = RENVOYE if renvoye == "1" else NON_VERIFIEE if non_verifie == "1" else INVITATION
    return _page(request, session.lire_adresse(request), None, info)


@router.post("/verification", response_class=HTMLResponse)
def verifier(
    request: Request,
    csrf: str = Form(""),
    email: str = Form(""),
    code: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    refus = api_client.verifier_email(api, email, code)
    if refus is None:
        reponse = RedirectResponse("/connexion?verifie=1", status_code=status.HTTP_303_SEE_OTHER)
        session.effacer_adresse(reponse)  # l'adresse ne sert plus (revue du plan, m6)
        return reponse
    if isinstance(refus, DonneesInvalides):
        return _page(request, email, _message_422(refus), INVITATION, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return _page(request, email, MESSAGES[refus], INVITATION, STATUTS[refus])


@router.post("/verification/renvoi", response_class=HTMLResponse)
def renvoyer(
    request: Request,
    csrf: str = Form(""),
    email: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    refus = api_client.renvoyer_code(api, email)
    if refus is None:
        reponse = RedirectResponse("/verification?renvoye=1", status_code=status.HTTP_303_SEE_OTHER)
        session.poser_adresse(reponse, email)
        return reponse
    if isinstance(refus, DonneesInvalides):
        return _page(request, email, _message_422(refus), INVITATION, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return _page(request, email, MESSAGES[refus], INVITATION, STATUTS[refus])
