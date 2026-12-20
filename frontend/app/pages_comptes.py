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
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, photos, session
from app.api_client import DonneesInvalides, ErreurChamp, Refus, get_api_client

router = APIRouter()

MESSAGES = {
    Refus.EMAIL_DEJA_UTILISE: "Cette adresse e-mail possède déjà un compte.",
    Refus.DONNEES_INVALIDES: "Données invalides : vérifiez les champs du formulaire.",
    Refus.IDENTIFIANTS_REFUSES: "Adresse e-mail ou mot de passe incorrect.",
    Refus.CONNEXION_BLOQUEE: "Trop de tentatives de connexion. Patientez 15 minutes avant de réessayer.",  # SEC-002
}
STATUTS = {
    Refus.EMAIL_DEJA_UTILISE: status.HTTP_409_CONFLICT,
    Refus.DONNEES_INVALIDES: status.HTTP_422_UNPROCESSABLE_CONTENT,
    # 400 et non 401 : un 401 exigerait WWW-Authenticate (fiche AC-12 ; revue du plan, m1).
    Refus.IDENTIFIANTS_REFUSES: status.HTTP_400_BAD_REQUEST,
    Refus.CONNEXION_BLOQUEE: status.HTTP_429_TOO_MANY_REQUESTS,  # SEC-002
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


# EVOL-004 : messages de la photo de profil (communs aux refus d'image + propres au profil ; revue du
# plan, I2). Aucun code « pas_proprietaire » ici ; un code inconnu n'affiche rien.
MESSAGES_PHOTO_PROFIL = {
    **photos.MESSAGES_REFUS_IMAGE,
    "ajoutee": "Votre photo de profil a été enregistrée.",
    "supprimee": "Votre photo de profil a été supprimée.",
    Refus.PHOTO_INTROUVABLE.value: "Vous n'avez pas de photo de profil.",
}


@router.get("/profil", response_class=HTMLResponse)
def page_profil(request: Request, photo: str = "", mdp: str = "", api: httpx2.Client = Depends(get_api_client)) -> Response:
    """Profil du titulaire de la session. La validité de la session est décidée par l'API
    (GET /users/me) : le frontend ne décode pas le jeton. API indisponible → 503 (cookie conservé)."""
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    profil = api_client.lire_profil(api, jeton)
    if profil is None:
        return _vers_la_connexion(effacer=True)
    # Seuls l'identifiant et l'e-mail sont transmis au gabarit (décision de l'équipe, étape 6), plus
    # (EVOL-004, fiche 7.4) la présence d'une photo de profil et le message de la redirection.
    contexte = {
        "identifiant": profil.id, "email": profil.email, "a_une_photo": profil.a_une_photo,
        "message_photo": MESSAGES_PHOTO_PROFIL.get(photo),
        # EVOL-006 : seule la valeur « change » affiche la confirmation fixe ; rien de la requête n'est réaffiché.
        "mot_de_passe_change": mdp == "change",
    }
    reponse = _formulaire(request, "profil.html", contexte)
    # Données personnelles : ni cache du navigateur ni cache partagé (bouton Précédent après déconnexion).
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


# --- EVOL-006 : changer son mot de passe (AC-10 à AC-14 ; ADR-015) ---

MESSAGES_MOT_DE_PASSE = {
    Refus.MOT_DE_PASSE_ACTUEL_INCORRECT: "Le mot de passe actuel est incorrect.",
    Refus.CONNEXION_BLOQUEE: MESSAGES[Refus.CONNEXION_BLOQUEE],
    Refus.DONNEES_INVALIDES: MESSAGES[Refus.DONNEES_INVALIDES],
}
STATUTS_MOT_DE_PASSE = {
    Refus.MOT_DE_PASSE_ACTUEL_INCORRECT: status.HTTP_400_BAD_REQUEST,  # comme IDENTIFIANTS_REFUSES (revue F1, m1)
    Refus.CONNEXION_BLOQUEE: status.HTTP_429_TOO_MANY_REQUESTS,
    Refus.DONNEES_INVALIDES: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def _phrase_mot_de_passe(erreur: ErreurChamp) -> str | None:
    if erreur.champ == "new_password" and erreur.type == "string_too_short":
        if erreur.min_length is None:
            return "Le nouveau mot de passe est trop court."
        return f"Le nouveau mot de passe doit contenir au moins {erreur.min_length} caractères."
    if erreur.champ == "new_password" and erreur.type == "string_too_long":
        if erreur.max_length is None:
            return "Le nouveau mot de passe est trop long."
        return f"Le nouveau mot de passe doit contenir au plus {erreur.max_length} caractères."
    if erreur.champ == "new_password" and erreur.type == "value_error":
        return "Le nouveau mot de passe doit être différent de l'actuel."
    if erreur.champ == "current_password":
        return "Saisissez votre mot de passe actuel."
    return None


@router.get("/profil/mot-de-passe", response_class=HTMLResponse)
def page_mot_de_passe(request: Request) -> Response:
    """Formulaire de changement. La validité de la session est décidée par l'API à l'envoi."""
    if session.lire_session(request) is None:
        return _vers_la_connexion(effacer=False)
    reponse = _formulaire(request, "mot_de_passe.html", {"message": None})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@router.post("/profil/mot-de-passe", response_class=HTMLResponse)
def changer_mot_de_passe(
    request: Request,
    csrf: str = Form(""),
    mot_de_passe_actuel: str = Form(""),
    nouveau_mot_de_passe: str = Form(""),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    """CSRF d'abord, puis l'API décide. Succès : le NOUVEAU jeton remplace le cookie de session (l'ancien est
    révoqué par l'API), jeton anti-CSRF renouvelé, puis PRG vers le profil. Aucun mot de passe n'est réaffiché."""
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.changer_mot_de_passe(api, jeton, mot_de_passe_actuel, nouveau_mot_de_passe)
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if isinstance(resultat, str):
        reponse = RedirectResponse("/profil?mdp=change", status_code=status.HTTP_303_SEE_OTHER)
        session.poser_session(reponse, resultat)
        session.renouveler_csrf(reponse)
        return reponse
    if isinstance(resultat, DonneesInvalides):
        phrases = []
        for erreur in resultat.erreurs:
            phrase = _phrase_mot_de_passe(erreur)
            if phrase and phrase not in phrases:
                phrases.append(phrase)
        message = " ".join(phrases) or MESSAGES_MOT_DE_PASSE[Refus.DONNEES_INVALIDES]
        statut = STATUTS_MOT_DE_PASSE[Refus.DONNEES_INVALIDES]
    else:
        message, statut = MESSAGES_MOT_DE_PASSE[resultat], STATUTS_MOT_DE_PASSE[resultat]
    reponse = _formulaire(request, "mot_de_passe.html", {"message": message}, statut)
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


# --- Déconnexion (AC-14) ---


@router.post("/deconnexion")
def deconnexion(request: Request, csrf: str = Form("")) -> Response:
    """POST seulement (un GET reçoit 405 de FastAPI). Jeton anti-CSRF d'abord : sans lui, 403 et la
    session est conservée (contre la déconnexion forcée depuis un autre site, AC-10).

    Idempotente : sans session, même réponse. L'API n'est pas appelée : la déconnexion n'efface que le cookie ;
    le jeton reste valide auprès de l'API jusqu'à son expiration s'il a été copié avant (ADR-005). Seul un
    changement de mot de passe le révoque (EVOL-006, ADR-015).
    """
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    reponse = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    session.effacer_session(reponse)
    # Renouvelé à la déconnexion (I7 ; revue du plan, m12).
    session.renouveler_csrf(reponse)
    return reponse


# --- EVOL-004 : photo de profil (AC-9 à AC-12 ; ADR-012) ---
# Toujours la photo du titulaire de la session (/users/me/avatar) : aucun identifiant dans l'URL.


def _vers_le_profil(code: str) -> RedirectResponse:
    return RedirectResponse(f"/profil?photo={code}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/profil/photo")
def photo_de_profil(request: Request, api: httpx2.Client = Depends(get_api_client)) -> Response:
    """Relaie sa photo de profil, lue avec le jeton de la session (AC-10). no-store : donnée personnelle."""
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.lire_avatar(api, jeton)
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.PHOTO_INTROUVABLE:
        return _templates().TemplateResponse(request, "introuvable.html", {}, status_code=status.HTTP_404_NOT_FOUND)
    return photos.reponse_image(resultat, photos.CACHE_PERSONNEL)


@router.post("/profil/photo", response_class=HTMLResponse)
def changer_photo_de_profil(
    request: Request,
    csrf: str = Form(""),
    photo: UploadFile | None = File(None),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    """Ajoute ou remplace sa photo de profil (AC-11) : CSRF d'abord, puis PRG vers le profil avec un code."""
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    if not photos.fichier_choisi(photo):
        return _vers_le_profil("aucune")
    contenu, type_annonce = photos.lire_fichier(photo)
    refus = api_client.envoyer_avatar(api, jeton, contenu, type_annonce)
    if refus is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    return _vers_le_profil(refus.value if refus else "ajoutee")


@router.post("/profil/photo/suppression", response_class=HTMLResponse)
def supprimer_photo_de_profil(
    request: Request, csrf: str = Form(""), api: httpx2.Client = Depends(get_api_client)
) -> Response:
    """Supprime sa photo de profil (AC-11) ; l'image par défaut s'affiche ensuite."""
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    refus = api_client.supprimer_avatar(api, jeton)
    if refus is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    return _vers_le_profil(refus.value if refus else "supprimee")
