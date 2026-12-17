"""Pages d'inscription et de connexion (FEATURE-001, étape 5 ; AC-10, AC-11, AC-12, AC-16).

Le frontend relaie l'API, il ne décide de rien (CLAUDE.md, architecture) :
- tous les champs sont déclarés Form("") : jamais de 422 du frontend, aucune validation à la place
  de l'API (plan T10 ; revue du plan, I4) ;
- chaque POST vérifie d'abord le jeton anti-CSRF (T9, AC-10) : refus → 403, sans appel à l'API ;
- un refus de l'API est traduit en message générique FIXE par statut, sans recopier ses règles (T10) ;
- après un POST réussi : 303 (Post/Redirect/Get, cours séance 4).
BackendIndisponible (503 de l'API, réseau) et ReponseInattendue (502) sont traitées par les
gestionnaires de app/main.py.
"""

import httpx2
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, session
from app.api_client import Refus, get_api_client

router = APIRouter()

MESSAGES = {
    Refus.EMAIL_DEJA_UTILISE: "Cette adresse est déjà utilisée.",
    Refus.DONNEES_INVALIDES: "Données invalides : vérifiez les champs du formulaire.",
    Refus.IDENTIFIANTS_REFUSES: "Adresse e-mail ou mot de passe incorrect.",
}
STATUTS = {
    Refus.EMAIL_DEJA_UTILISE: status.HTTP_409_CONFLICT,
    Refus.DONNEES_INVALIDES: status.HTTP_422_UNPROCESSABLE_CONTENT,
    # 400 et non 401 : un 401 exigerait WWW-Authenticate (fiche AC-12 ; revue du plan, m1).
    Refus.IDENTIFIANTS_REFUSES: status.HTTP_400_BAD_REQUEST,
}


def _templates():
    from app.main import templates  # même environnement Jinja2 (autoescape) que les autres pages

    return templates


def _formulaire(request: Request, gabarit: str, contexte: dict, statut: int = 200) -> HTMLResponse:
    """Rend une page de formulaire avec le jeton anti-CSRF du navigateur (créé s'il manque).

    Le jeton doit être connu AVANT le rendu (champ caché), et le cookie posé sur la réponse rendue :
    les Set-Cookie sont donc préparés sur une réponse vide, puis recopiés.
    """
    cookies = Response()
    jeton = session.assurer_csrf(request, cookies)
    reponse = _templates().TemplateResponse(
        request, gabarit, {**contexte, "csrf": jeton, "champ_csrf": session.CHAMP_CSRF}, status_code=statut
    )
    reponse.raw_headers.extend(h for h in cookies.raw_headers if h[0] == b"set-cookie")
    return reponse


def _refuse_csrf(request: Request) -> HTMLResponse:
    """403 au contenu fixe : aucun cookie posé ni supprimé (AC-10)."""
    return _templates().TemplateResponse(request, "interdit.html", {}, status_code=status.HTTP_403_FORBIDDEN)


# --- Inscription (AC-11) ---


@router.get("/inscription", response_class=HTMLResponse)
def page_inscription(request: Request) -> HTMLResponse:
    return _formulaire(request, "inscription.html", {"email": "", "message": None})


@router.post("/inscription", response_class=HTMLResponse)
def inscription(
    request: Request,
    csrf: str = Form(""),
    email: str = Form(""),
    mot_de_passe: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    refus = api_client.inscrire(api, email, mot_de_passe)
    if refus is None:
        # T11 : confirmation par un paramètre fixe, jamais par un contenu fourni par l'utilisateur.
        return RedirectResponse("/connexion?inscrit=1", status_code=status.HTTP_303_SEE_OTHER)
    # E-mail conservé (échappé par Jinja2), mot de passe JAMAIS réaffiché (AC-11).
    return _formulaire(request, "inscription.html", {"email": email, "message": MESSAGES[refus]}, STATUTS[refus])


# --- Connexion (AC-12) ---


@router.get("/connexion", response_class=HTMLResponse)
def page_connexion(request: Request, inscrit: str = "") -> HTMLResponse:
    # Seule la valeur « 1 » affiche la confirmation fixe ; rien de la requête n'est réaffiché (T11).
    return _formulaire(request, "connexion.html", {"email": "", "message": None, "inscrit": inscrit == "1"})


@router.post("/connexion", response_class=HTMLResponse)
def connexion(
    request: Request,
    csrf: str = Form(""),
    email: str = Form(""),
    mot_de_passe: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    resultat = api_client.se_connecter(api, email, mot_de_passe)
    if isinstance(resultat, Refus):
        contexte = {"email": email, "message": MESSAGES[resultat], "inscrit": False}
        return _formulaire(request, "connexion.html", contexte, STATUTS[resultat])
    reponse = RedirectResponse("/profil", status_code=status.HTTP_303_SEE_OTHER)
    session.poser_session(reponse, resultat)
    # Renouvelé à la connexion (I7 ; revue du plan, m12) : un jeton connu avant ne vaut plus.
    session.renouveler_csrf(reponse)
    return reponse
