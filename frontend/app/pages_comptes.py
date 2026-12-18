"""Pages des comptes : inscription, connexion (étape 5), profil et déconnexion (étape 6)
(FEATURE-001 ; AC-10 à AC-14, AC-16).

Le frontend relaie l'API, il ne décide de rien (CLAUDE.md, architecture) :
- tous les champs sont déclarés Form("") : jamais de 422 du frontend, aucune validation à la place
  de l'API (plan T10 ; revue du plan, I4) ;
- chaque POST vérifie d'abord le jeton anti-CSRF (T9, AC-10) : refus → 403, sans appel à l'API ;
- un refus de l'API est traduit en message FIXE choisi d'après ses codes (statut ; pour un 422 de
  l'inscription, champ, type et borne fournie par l'API) : aucune règle n'est recopiée, la borne
  affichée vient de l'API, et aucun texte de l'API n'est réaffiché (T10, révisé le 2026-12-18) ;
- après un POST réussi : 303 (Post/Redirect/Get, cours séance 4).
BackendIndisponible (503 de l'API, réseau) et ReponseInattendue (502) sont traitées par les
gestionnaires de app/main.py.
"""

import httpx2
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, session
from app.api_client import DonneesInvalides, ErreurChamp, Refus, get_api_client

router = APIRouter()

MESSAGES = {
    Refus.EMAIL_DEJA_UTILISE: "Cette adresse e-mail possède déjà un compte.",
    Refus.DONNEES_INVALIDES: "Données invalides : vérifiez les champs du formulaire.",
    Refus.IDENTIFIANTS_REFUSES: "Adresse e-mail ou mot de passe incorrect.",
}
STATUTS = {
    Refus.EMAIL_DEJA_UTILISE: status.HTTP_409_CONFLICT,
    Refus.DONNEES_INVALIDES: status.HTTP_422_UNPROCESSABLE_CONTENT,
    # 400 et non 401 : un 401 exigerait WWW-Authenticate (fiche AC-12 ; revue du plan, m1).
    Refus.IDENTIFIANTS_REFUSES: status.HTTP_400_BAD_REQUEST,
}


def _phrase_inscription(erreur: ErreurChamp) -> str | None:
    """Phrase d'une erreur de validation de l'inscription ; None si elle n'est pas reconnue."""
    if erreur.champ == "email":
        return "L'adresse e-mail n'est pas valide."
    if erreur.champ == "password" and erreur.type == "string_too_short":
        if erreur.min_length is None:
            return "Le mot de passe est trop court."
        return f"Le mot de passe doit contenir au moins {erreur.min_length} caractères."
    if erreur.champ == "password" and erreur.type == "string_too_long":
        if erreur.max_length is None:
            return "Le mot de passe est trop long."
        return f"Le mot de passe doit contenir au plus {erreur.max_length} caractères."
    return None


def message_inscription(refus: DonneesInvalides) -> str:
    """Message d'un 422 de l'inscription : une phrase par erreur reconnue, sinon le message général.
    Une erreur non reconnue accompagnant une erreur reconnue n'est pas signalée à part : le formulaire
    n'envoie que l'adresse et le mot de passe, tous deux reconnus."""
    phrases = []
    for erreur in refus.erreurs:
        phrase = _phrase_inscription(erreur)
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    return " ".join(phrases) or MESSAGES[Refus.DONNEES_INVALIDES]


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
        # EVOL-001 (AC-17) : le compte n'est pas encore vérifié ; direction la saisie du code. L'adresse,
        # validée par l'API (201), préremplit le formulaire par un cookie, jamais par l'URL.
        reponse = RedirectResponse("/verification", status_code=status.HTTP_303_SEE_OTHER)
        session.poser_adresse(reponse, email)
        return reponse
    if isinstance(refus, DonneesInvalides):
        message, statut = message_inscription(refus), status.HTTP_422_UNPROCESSABLE_CONTENT
    else:
        message, statut = MESSAGES[refus], STATUTS[refus]
    # E-mail conservé (échappé par Jinja2), mot de passe JAMAIS réaffiché (AC-11).
    return _formulaire(request, "inscription.html", {"email": email, "message": message}, statut)


# --- Connexion (AC-12) ---


@router.get("/connexion", response_class=HTMLResponse)
def page_connexion(request: Request, inscrit: str = "", verifie: str = "") -> HTMLResponse:
    # Seule la valeur « 1 » affiche la confirmation fixe ; rien de la requête n'est réaffiché (T11).
    # EVOL-001 : « verifie=1 » après une vérification réussie (AC-18).
    contexte = {"email": "", "message": None, "inscrit": inscrit == "1", "verifie": verifie == "1"}
    return _formulaire(request, "connexion.html", contexte)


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
    if resultat is Refus.NON_VERIFIE:
        # EVOL-001 (AC-19) : mot de passe juste, adresse non vérifiée ; aucune session posée.
        reponse = RedirectResponse("/verification?non_verifie=1", status_code=status.HTTP_303_SEE_OTHER)
        session.poser_adresse(reponse, email)
        return reponse
    if isinstance(resultat, Refus):
        contexte = {"email": email, "message": MESSAGES[resultat], "inscrit": False}
        return _formulaire(request, "connexion.html", contexte, STATUTS[resultat])
    reponse = RedirectResponse("/profil", status_code=status.HTTP_303_SEE_OTHER)
    session.poser_session(reponse, resultat)
    # Renouvelé à la connexion (I7 ; revue du plan, m12) : un jeton connu avant ne vaut plus.
    session.renouveler_csrf(reponse)
    return reponse


# --- Profil (AC-13) ---


def _vers_la_connexion(effacer: bool) -> RedirectResponse:
    reponse = RedirectResponse("/connexion", status_code=status.HTTP_303_SEE_OTHER)
    if effacer:
        # Jeton refusé (ou cookie qui n'a pas la forme d'un jeton) : supprimé du navigateur (AC-13).
        session.effacer_session(reponse)
    return reponse


@router.get("/profil", response_class=HTMLResponse)
def page_profil(request: Request, api: httpx2.Client = Depends(get_api_client)) -> Response:
    """Profil du titulaire de la session. La validité de la session est décidée par l'API
    (GET /users/me) : le frontend ne décode pas le jeton. API indisponible → 503 (cookie conservé)."""
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    profil = api_client.lire_profil(api, jeton)
    if profil is None:
        return _vers_la_connexion(effacer=True)
    # Seuls l'identifiant et l'e-mail sont transmis au gabarit (décision de l'équipe, étape 6).
    reponse = _formulaire(request, "profil.html", {"identifiant": profil.id, "email": profil.email})
    # Données personnelles : ni cache du navigateur ni cache partagé (bouton Précédent après déconnexion).
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


# --- Déconnexion (AC-14) ---


@router.post("/deconnexion")
def deconnexion(request: Request, csrf: str = Form("")) -> Response:
    """POST seulement (un GET reçoit 405 de FastAPI). Jeton anti-CSRF d'abord : sans lui, 403 et la
    session est conservée (contre la déconnexion forcée depuis un autre site, AC-10).

    Idempotente : sans session, même réponse. L'API n'est pas appelée : le jeton n'est pas révocable
    (ADR-005) ; il reste valide auprès de l'API jusqu'à son expiration s'il a été copié avant.
    """
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    reponse = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    session.effacer_session(reponse)
    # Renouvelé à la déconnexion (I7 ; revue du plan, m12).
    session.renouveler_csrf(reponse)
    return reponse
