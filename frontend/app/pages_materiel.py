"""Pages des objets à prêter : formulaire de publication et page de l'annonce (FEATURE-002 ; AC-9 à AC-12).

Mêmes mécanismes que les pages des comptes (pages_comptes.py, ADR-007) : champs Form(""), jeton
anti-CSRF vérifié en premier, Post/Redirect/Get, message fixe par refus de l'API, session jugée par
l'API (le frontend ne décode pas le jeton). Aucune règle de saisie ici : l'API décide (AC-12).
"""

import re
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx2
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, session
from app.api_client import Refus, get_api_client
from app.pages_comptes import MESSAGES, _formulaire, _refuse_csrf, _templates, _vers_la_connexion

router = APIRouter()

# Fuseau d'affichage de la date d'un avis (présentation : l'API envoie un instant UTC ; revue du plan F6, m4).
PARIS = ZoneInfo("Europe/Paris")

# Forme d'un identifiant d'annonce dans l'URL : entier ASCII de 1 à 19 chiffres, sans zéro initial.
# Ce n'est pas une règle métier mais la forme d'une adresse : toute autre forme donne 404 sans appel.
# Les valeurs de 19 chiffres au-delà de BIGINT sont refusées par l'API en 422 → INTROUVABLE (I2).
_IDENTIFIANT = re.compile(r"[1-9][0-9]{0,18}")


def _introuvable(request: Request) -> HTMLResponse:
    return _templates().TemplateResponse(request, "introuvable.html", {}, status_code=status.HTTP_404_NOT_FOUND)


# --- Recherche (FEATURE-003 ; AC-9 à AC-14) ---
# Formulaire GET sans CSRF : il ne modifie rien. Aucune règle sur le mot-clé ici : l'API décide.

# Forme du numéro de page dans l'URL (présentation) : 1 à 500, sans zéro initial ; sinon page 1.
_PAGE = re.compile(r"[1-9][0-9]{0,2}")
PAGE_MAX = 500
RECHERCHE_REFUSEE = "Recherche refusée : modifiez le mot-clé puis réessayez."


def _numero_de_page(valeur: str) -> int:
    return int(valeur) if _PAGE.fullmatch(valeur) and int(valeur) <= PAGE_MAX else 1


def _lien(q: str, page: int) -> str:
    """Lien de pagination : le mot-clé est encodé pour l'URL, il ne peut pas ajouter de paramètre
    (revue du plan, I3). Jinja2 échappe ensuite le & pour l'attribut HTML."""
    return "/materiel?" + urlencode({"q": q, "page": page})


@router.get("/materiel", response_class=HTMLResponse)
def page_recherche(
    request: Request, q: str = "", page: str = "1", api: httpx2.Client = Depends(get_api_client)
) -> Response:
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    numero = _numero_de_page(page)
    resultat = api_client.rechercher(api, jeton, q, numero)
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.DONNEES_INVALIDES:
        contexte = {"q": q, "resultats": None, "message": RECHERCHE_REFUSEE}
        return _templates().TemplateResponse(
            request, "recherche.html", contexte, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
        )
    contexte = {
        "q": q,
        "resultats": resultat.materiels,
        "message": None,
        "lien_suivant": _lien(q, numero + 1) if resultat.suivants and numero < PAGE_MAX else None,
        "lien_precedent": _lien(q, numero - 1) if numero > 1 else None,
    }
    reponse = _templates().TemplateResponse(request, "recherche.html", contexte)
    reponse.headers["Cache-Control"] = "no-store"  # annonces réservées aux étudiants connectés
    return reponse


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


# --- Page de l'annonce (FEATURE-002, AC-11) et réservation (FEATURE-004, AC-10 à AC-13) ---

MESSAGES_RESERVATION = {
    Refus.CRENEAU_PRIS: (status.HTTP_409_CONFLICT, "Ce créneau est déjà réservé : choisissez d'autres dates."),
    Refus.DONNEES_INVALIDES: (status.HTTP_422_UNPROCESSABLE_CONTENT, "Dates invalides : vérifiez-les puis réessayez."),
    Refus.PROPRE_OBJET: (status.HTTP_403_FORBIDDEN, "Vous ne pouvez pas réserver votre propre objet."),
}
CONFIRMATION = "Votre réservation est confirmée."


def _afficher_annonce(
    request: Request, api: httpx2.Client, jeton: str, identifiant: int,
    statut: int = status.HTTP_200_OK, message: str | None = None, saisie: dict | None = None,
) -> Response:
    """Lit l'annonce puis ses périodes réservées et rend la page, formulaire de réservation compris.
    Utilisée par l'affichage ET après un refus de réservation : une relecture « introuvable » donne la
    page 404, « session refusée » la connexion ; 503 et 502 suivent le chemin commun (revue du plan, m4)."""
    materiel = api_client.lire_materiel(api, jeton, identifiant)
    if materiel is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if materiel is Refus.INTROUVABLE:
        return _introuvable(request)
    periodes = api_client.lire_periodes(api, jeton, identifiant)
    if periodes is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if periodes is Refus.INTROUVABLE:
        return _introuvable(request)
    avis = api_client.lire_avis(api, jeton, identifiant)  # FEATURE-006, AC-15 : mêmes chemins d'erreur
    if avis is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if avis is Refus.INTROUVABLE:
        return _introuvable(request)
    contexte = {
        "materiel": materiel, "periodes": periodes, "message": message, "saisie": saisie or {"debut": "", "fin": ""},
        "avis": avis, "paris": PARIS,
    }
    reponse = _formulaire(request, "materiel.html", contexte, statut)
    # Annonce réservée aux étudiants connectés : pas de cache (bouton Précédent après déconnexion ; m9).
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@router.get("/materiel/{identifiant}", response_class=HTMLResponse)
def page_annonce(
    request: Request, identifiant: str, reservation: str = "", api: httpx2.Client = Depends(get_api_client)
) -> Response:
    if not _IDENTIFIANT.fullmatch(identifiant):
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    # Message fixe après la redirection d'une réservation réussie (D9 ; limite : il s'affiche aussi
    # pour qui ouvre ce lien sans avoir réservé, sans rien exposer).
    message = CONFIRMATION if reservation == "confirmee" else None
    return _afficher_annonce(request, api, jeton, int(identifiant), message=message)


@router.post("/materiel/{identifiant}/reservations", response_class=HTMLResponse)
def reserver(
    request: Request,
    identifiant: str,
    csrf: str = Form(""),
    debut: str = Form(""),
    fin: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    """Réservation (AC-11, AC-12) : CSRF d'abord ; les dates saisies vont telles quelles à l'API, qui
    juge seule leur validité et la disponibilité (AC-13)."""
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    if not _IDENTIFIANT.fullmatch(identifiant):
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.reserver(api, jeton, int(identifiant), debut, fin)
    if resultat is None:
        return RedirectResponse(f"/materiel/{identifiant}?reservation=confirmee", status_code=status.HTTP_303_SEE_OTHER)
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.INTROUVABLE:
        return _introuvable(request)
    statut, message = MESSAGES_RESERVATION[resultat]
    return _afficher_annonce(request, api, jeton, int(identifiant), statut, message, {"debut": debut, "fin": fin})
