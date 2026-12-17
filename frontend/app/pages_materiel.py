"""Pages des objets à prêter : formulaire de publication et page de l'annonce (FEATURE-002 ; AC-9 à AC-12).

Mêmes mécanismes que les pages des comptes (pages_comptes.py, ADR-007) : champs Form(""), jeton
anti-CSRF vérifié en premier, Post/Redirect/Get, message fixe par refus de l'API, session jugée par
l'API (le frontend ne décode pas le jeton). Aucune règle de saisie ici : l'API décide (AC-12).
"""

import re

import httpx2
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, session
from app.api_client import Refus, get_api_client
from app.pages_comptes import MESSAGES, _formulaire, _refuse_csrf, _templates, _vers_la_connexion

router = APIRouter()

# Forme d'un identifiant d'annonce dans l'URL : entier ASCII de 1 à 19 chiffres, sans zéro initial.
# Ce n'est pas une règle métier mais la forme d'une adresse : toute autre forme donne 404 sans appel.
# Les valeurs de 19 chiffres au-delà de BIGINT sont refusées par l'API en 422 → INTROUVABLE (I2).
_IDENTIFIANT = re.compile(r"[1-9][0-9]{0,18}")


def _introuvable(request: Request) -> HTMLResponse:
    return _templates().TemplateResponse(request, "introuvable.html", {}, status_code=status.HTTP_404_NOT_FOUND)


# --- Formulaire de publication (AC-9, AC-10) ---
# Route littérale déclarée AVANT la route paramétrée /materiel/{identifiant}.


@router.get("/materiel/nouveau", response_class=HTMLResponse)
def page_publier(request: Request, api: httpx2.Client = Depends(get_api_client)) -> Response:
    """Formulaire réservé aux étudiants connectés : la session est vérifiée par GET /users/me, la
    seule route qui valide une session sans rien créer (revue du plan, I3)."""
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    if api_client.lire_profil(api, jeton) is None:
        return _vers_la_connexion(effacer=True)
    return _formulaire(request, "publier.html", {"titre": "", "description": "", "message": None})


@router.post("/materiel", response_class=HTMLResponse)
def publier(
    request: Request,
    csrf: str = Form(""),
    titre: str = Form(""),
    description: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.publier(api, jeton, titre, description)
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.DONNEES_INVALIDES:
        # Saisie conservée (échappée par Jinja2) ; message fixe, sans recopier les règles de l'API.
        contexte = {"titre": titre, "description": description, "message": MESSAGES[Refus.DONNEES_INVALIDES]}
        return _formulaire(request, "publier.html", contexte, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return RedirectResponse(f"/materiel/{resultat}", status_code=status.HTTP_303_SEE_OTHER)


# --- Page de l'annonce (AC-11) ---


@router.get("/materiel/{identifiant}", response_class=HTMLResponse)
def page_annonce(request: Request, identifiant: str, api: httpx2.Client = Depends(get_api_client)) -> Response:
    if not _IDENTIFIANT.fullmatch(identifiant):
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.lire_materiel(api, jeton, int(identifiant))
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.INTROUVABLE:
        return _introuvable(request)
    reponse = _templates().TemplateResponse(request, "materiel.html", {"materiel": resultat})
    # Annonce réservée aux étudiants connectés : pas de cache (bouton Précédent après déconnexion ; m9).
    reponse.headers["Cache-Control"] = "no-store"
    return reponse
