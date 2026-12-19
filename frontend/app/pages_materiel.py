"""Pages des objets à prêter : formulaire de publication et page de l'annonce (FEATURE-002 ; AC-9 à AC-12).

Mêmes mécanismes que les pages des comptes (pages_comptes.py, ADR-007) : champs Form(""), jeton
anti-CSRF vérifié en premier, Post/Redirect/Get, message fixe par refus de l'API, session jugée par
l'API (le frontend ne décode pas le jeton). Aucune règle de saisie ici : l'API décide (AC-12).
"""

import re
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx2
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import api_client, session
from app.api_client import DonneesInvalides, Refus, get_api_client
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
    photo: UploadFile | None = File(None),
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
    if not _fichier_choisi(photo):
        return RedirectResponse(f"/materiel/{resultat}", status_code=status.HTTP_303_SEE_OTHER)
    # EVOL-003 (AC-13) : l'annonce est publiée ; la photo est envoyée ensuite. Un refus de la photo ne
    # l'annule pas : la page de l'annonce affiche le motif et le propriétaire peut réessayer.
    refus = _relayer_photo(api, jeton, resultat, photo)
    if refus is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    return _vers_l_annonce(resultat, refus.value if refus else "ajoutee")


# --- Page de l'annonce (AC-11) ---


# --- Page de l'annonce (FEATURE-002, AC-11) et réservation (FEATURE-004, AC-10 à AC-13) ---

# Messages choisis d'après les codes de l'API (statut, corps fixe du 422 « passé », type de l'erreur
# de validation) : aucune règle n'est jugée ici, aucun texte de l'API n'est réaffiché (2026-12-18).
MESSAGES_RESERVATION = {
    Refus.CRENEAU_PRIS: (status.HTTP_409_CONFLICT, "Ce créneau chevauche une réservation existante."),
    Refus.PROPRE_OBJET: (status.HTTP_403_FORBIDDEN, "Vous ne pouvez pas réserver votre propre matériel."),
    Refus.DATE_PASSEE: (status.HTTP_422_UNPROCESSABLE_CONTENT, "La date de début doit être aujourd'hui ou ultérieure."),
}
FIN_AVANT_DEBUT = "La date de fin doit être identique ou postérieure à la date de début."
DATES_A_VERIFIER = "Veuillez vérifier les dates saisies."


def _refus_de_reservation(refus: Refus | DonneesInvalides) -> tuple[int, str]:
    if isinstance(refus, DonneesInvalides):
        # Erreur du modèle entier (loc ["body"], value_error) : seul le contrôle « fin avant début »
        # de ReservationCreate la produit ; tout le reste (date absente, mal formée…) : dates à vérifier.
        fin_avant_debut = any(e.champ == "body" and e.type == "value_error" for e in refus.erreurs)
        return status.HTTP_422_UNPROCESSABLE_CONTENT, FIN_AVANT_DEBUT if fin_avant_debut else DATES_A_VERIFIER
    return MESSAGES_RESERVATION[refus]


CONFIRMATION = "Votre réservation est confirmée."

# EVOL-003 : messages de la photo, choisis par le code de la redirection (PRG). Un code inconnu
# n'affiche rien : aucun texte de l'URL n'est réaffiché.
MESSAGES_PHOTO = {
    "ajoutee": "La photo a été enregistrée.",
    "supprimee": "La photo a été supprimée.",
    Refus.PHOTO_TROP_VOLUMINEUSE.value: "La photo est trop volumineuse (2 Mo au plus).",
    Refus.PHOTO_FORMAT_REFUSE.value: "Format non accepté : choisissez une image JPEG, PNG ou WebP.",
    Refus.PHOTO_ILLISIBLE.value: "Le fichier n'est pas une image JPEG, PNG ou WebP lisible.",
    Refus.PHOTO_DIMENSIONS.value: "Les dimensions de l'image ne sont pas acceptées.",
    Refus.PAS_PROPRIETAIRE.value: "Seul le propriétaire de l'annonce peut modifier sa photo.",
    Refus.PHOTO_INTROUVABLE.value: "Cette annonce n'a pas de photo.",
    "aucune": "Choisissez une photo avant d'envoyer.",
}


def _afficher_annonce(
    request: Request, api: httpx2.Client, jeton: str, identifiant: int,
    statut: int = status.HTTP_200_OK, message: str | None = None, saisie: dict | None = None,
    message_photo: str | None = None,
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
    # EVOL-005 : plages libres calculées par l'API, mêmes chemins d'erreur que les périodes.
    suggestions = api_client.lire_suggestions(api, jeton, identifiant)
    if suggestions is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if suggestions is Refus.INTROUVABLE:
        return _introuvable(request)
    avis = api_client.lire_avis(api, jeton, identifiant)  # FEATURE-006, AC-15 : mêmes chemins d'erreur
    if avis is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if avis is Refus.INTROUVABLE:
        return _introuvable(request)
    # EVOL-003 (fiche, 7.4) : le formulaire de photo n'est AFFICHÉ qu'au propriétaire ; le backend
    # vérifie seul le droit de modifier (AC-8). Profil illisible : session refusée.
    profil = api_client.lire_profil(api, jeton)
    if profil is None:
        return _vers_la_connexion(effacer=True)
    contexte = {
        "materiel": materiel, "periodes": periodes, "suggestions": suggestions, "message": message, "saisie": saisie or {"debut": "", "fin": ""},
        "avis": avis, "paris": PARIS, "proprietaire": profil.id == materiel.proprietaire_id,
        "message_photo": message_photo,
    }
    reponse = _formulaire(request, "materiel.html", contexte, statut)
    # Annonce réservée aux étudiants connectés : pas de cache (bouton Précédent après déconnexion ; m9).
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@router.get("/materiel/{identifiant}", response_class=HTMLResponse)
def page_annonce(
    request: Request, identifiant: str, reservation: str = "", debut: str = "", fin: str = "", photo: str = "",
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    if not _IDENTIFIANT.fullmatch(identifiant):
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    # Message fixe après la redirection d'une réservation réussie (D9 ; limite : il s'affiche aussi
    # pour qui ouvre ce lien sans avoir réservé, sans rien exposer).
    message = CONFIRMATION if reservation == "confirmee" else None
    # EVOL-005 (AC-12) : préremplissage par le lien d'une suggestion. Valeurs recopiées telles quelles
    # (échappées par Jinja2), sans contrôle : l'API juge les dates à l'envoi.
    return _afficher_annonce(
        request, api, jeton, int(identifiant), message=message, saisie={"debut": debut, "fin": fin},
        message_photo=MESSAGES_PHOTO.get(photo),
    )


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
    statut, message = _refus_de_reservation(resultat)
    return _afficher_annonce(request, api, jeton, int(identifiant), statut, message, {"debut": debut, "fin": fin})


# --- EVOL-003 : photo de l'annonce (AC-13 à AC-17 ; ADR-012) ---
# Le frontend relaie : il ne juge ni le format ni la taille (le backend répond 413, 415 ou 422).
# Il lit au plus LIMITE_RELAIS octets du fichier : un octet de plus que la limite du backend suffit à
# ce que celui-ci réponde 413, sans tout garder en mémoire (la requête est déjà bornée par LimiteCorps).

LIMITE_RELAIS = 2 * 1024 * 1024 + 1


def _fichier_choisi(photo: UploadFile | None) -> bool:
    """Un champ de fichier laissé vide arrive avec un nom vide."""
    return photo is not None and bool(photo.filename)


def _vers_l_annonce(identifiant: int, code: str) -> RedirectResponse:
    return RedirectResponse(f"/materiel/{identifiant}?photo={code}", status_code=status.HTTP_303_SEE_OTHER)


def _relayer_photo(api: httpx2.Client, jeton: str, identifiant: int, photo: UploadFile) -> Refus | None:
    contenu = photo.file.read(LIMITE_RELAIS)
    return api_client.envoyer_photo(api, jeton, identifiant, contenu, photo.content_type or "")


@router.get("/materiel/{identifiant}/photo")
def photo_de_l_annonce(request: Request, identifiant: str, api: httpx2.Client = Depends(get_api_client)) -> Response:
    """Relaie l'image lue avec le jeton de la session (AC-15) : le navigateur ne parle qu'au frontend."""
    if not _IDENTIFIANT.fullmatch(identifiant):
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.lire_photo(api, jeton, int(identifiant))
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.INTROUVABLE:
        return _introuvable(request)
    entetes = {"Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff"}
    return Response(content=resultat.contenu, media_type=resultat.media_type, headers=entetes)


@router.post("/materiel/{identifiant}/photo", response_class=HTMLResponse)
def changer_la_photo(
    request: Request,
    identifiant: str,
    csrf: str = Form(""),
    photo: UploadFile | None = File(None),
    api: httpx2.Client = Depends(get_api_client),
) -> Response:
    """Ajoute ou remplace la photo (AC-16) : CSRF d'abord, puis PRG vers l'annonce avec un code."""
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    if not _IDENTIFIANT.fullmatch(identifiant):
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    if not _fichier_choisi(photo):
        return _vers_l_annonce(int(identifiant), "aucune")
    refus = _relayer_photo(api, jeton, int(identifiant), photo)
    if refus is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if refus is Refus.INTROUVABLE:
        return _introuvable(request)
    return _vers_l_annonce(int(identifiant), refus.value if refus else "ajoutee")


@router.post("/materiel/{identifiant}/photo/suppression", response_class=HTMLResponse)
def supprimer_la_photo(
    request: Request, identifiant: str, csrf: str = Form(""), api: httpx2.Client = Depends(get_api_client)
) -> Response:
    """Supprime la photo (AC-16) ; l'image par défaut s'affiche ensuite."""
    if not session.csrf_valide(request, csrf):
        return _refuse_csrf(request)
    if not _IDENTIFIANT.fullmatch(identifiant):
        return _introuvable(request)
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    resultat = api_client.supprimer_photo(api, jeton, int(identifiant))
    if resultat is None:
        return _vers_l_annonce(int(identifiant), "supprimee")
    if resultat is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    if resultat is Refus.INTROUVABLE:
        return _introuvable(request)
    return _vers_l_annonce(int(identifiant), resultat.value)
