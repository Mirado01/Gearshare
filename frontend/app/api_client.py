"""Client de l'API REST du backend (PLAN-SOCLE-S4 : T1, T3, T9 ; ADR-006).

Le frontend n'obtient ses informations que par HTTP auprès du backend ; il ne lit
jamais la base (cours, séance 4, §5.1, p. 8). Seul le transport est injectable,
pour les tests (T1) : le client lui-même est toujours construit ici.
"""

import logging
import re
from datetime import date, datetime
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum

import httpx2
from fastapi import Depends

from app.config import Settings, get_settings

# T8 : cause d'indisponibilité écrite dans les journaux du conteneur, jamais dans la page.
journal = logging.getLogger("gearshare.frontend.api")

# S4-D4 Q1 : délai d'attente de 5 secondes (par phase : connexion, lecture, écriture, pool).
DELAI_SECONDES = 5
# EVOL-001 (revue de la PR, I1) : les requêtes pendant lesquelles l'API envoie un e-mail (inscription,
# renvoi du code) attendent plus longtemps : délai SMTP du backend 2 s par opération, 6 opérations au
# plus, plus le hachage argon2. Sinon une inscription réussie s'afficherait comme un échec.
DELAI_ENVOI_SECONDES = 15


def get_transport() -> httpx2.BaseTransport | None:
    """Transport HTTP du client ; None = transport réseau par défaut de httpx2."""
    return None


def construire_client(settings: Settings, transport: httpx2.BaseTransport | None = None) -> httpx2.Client:
    """Client synchrone (T9) vers le backend : adresse de la configuration, délai, pas de redirection."""
    return httpx2.Client(
        base_url=str(settings.backend_url),
        timeout=DELAI_SECONDES,
        follow_redirects=False,
        transport=transport,
    )


def get_api_client(transport: httpx2.BaseTransport | None = Depends(get_transport)) -> Iterator[httpx2.Client]:
    """Dépendance FastAPI : un client créé puis fermé à chaque requête (T9)."""
    with construire_client(get_settings(), transport) as client:
        yield client


class BackendIndisponible(Exception):
    """Le backend ne peut pas servir la page : le frontend affiche la page 503 (T3, AC-12)."""


def _indisponible(cause: str) -> BackendIndisponible:
    # Une ligne, sans corps de réponse ni message d'exception reçu (T8).
    journal.warning("backend indisponible : %s", cause)
    return BackendIndisponible()


def verifier_api(client: httpx2.Client) -> None:
    """Interroge GET /health du backend (sur base_url, sans concaténation [rS4, I2]).

    Seule une réponse 200 dont le corps est un objet JSON avec status == "ok" signifie
    « disponible » (S4-D4 Q2 a, S4-D3 a). Toute autre issue lève BackendIndisponible.
    Interception limitée : erreurs de l'échange HTTP (httpx2.RequestError : transport, délai,
    décodage du corps) et décodage JSON seulement ; une erreur de programmation du frontend
    n'est jamais déguisée en indisponibilité.
    """
    try:
        reponse = client.get("/health")
    except httpx2.RequestError as exc:  # réseau, délai dépassé, corps illisible (revue PR S4, I1)
        raise _indisponible(type(exc).__name__) from exc
    if reponse.status_code != 200:
        raise _indisponible(f"statut {reponse.status_code}")
    try:
        corps = reponse.json()
    except ValueError as exc:  # corps non JSON (JSONDecodeError, ou encodage invalide)
        raise _indisponible("réponse non JSON") from exc
    if not isinstance(corps, dict) or corps.get("status") != "ok":
        raise _indisponible("réponse inattendue")


# --- FEATURE-001 : comptes (étape 4 ; plan T12) ---
# Le frontend relaie les réponses de l'API : il ne vérifie aucune règle métier (taille du mot de
# passe, format de l'e-mail, doublon) ; c'est l'API qui décide (CLAUDE.md, architecture).


class ReponseInattendue(Exception):
    """Réponse que le contrat de l'API ne prévoit pas (500, statut inconnu, corps illisible) :
    le frontend affichera une page d'erreur générique en 502 (T12)."""


class Refus(Enum):
    """Refus prévus par le contrat de l'API, que les pages traduiront en messages fixes (étape 5)."""

    EMAIL_DEJA_UTILISE = "email_deja_utilise"  # 409
    DONNEES_INVALIDES = "donnees_invalides"  # 422
    IDENTIFIANTS_REFUSES = "identifiants_refuses"  # 401 à la connexion
    CONNEXION_BLOQUEE = "connexion_bloquee"  # 429 à la connexion : trop d'échecs (SEC-002)
    MOT_DE_PASSE_ACTUEL_INCORRECT = "mot_de_passe_actuel_incorrect"  # 403, corps exact (EVOL-006)
    SESSION_REFUSEE = "session_refusee"  # 401 sur une route protégée (FEATURE-002)
    INTROUVABLE = "introuvable"  # 404, ou 422 sur un identifiant que l'API refuse (FEATURE-002)
    PROPRE_OBJET = "propre_objet"  # 403 à la réservation de son propre objet (FEATURE-004)
    CRENEAU_PRIS = "creneau_pris"  # 409 à la réservation (FEATURE-004)
    PAS_VOTRE_EMPRUNT = "pas_votre_emprunt"  # 403 au dépôt d'un avis (FEATURE-006)
    AVIS_IMPOSSIBLE = "avis_impossible"  # 409 au dépôt d'un avis : non terminé ou déjà déposé (FEATURE-006)
    DATE_PASSEE = "date_passee"  # 422 à la réservation, corps fixe de FEATURE-004 AC-5 (messages précis)
    # EVOL-001 : vérification de l'adresse (corps fixes reconnus par égalité exacte, ADR-009)
    NON_VERIFIE = "non_verifie"  # 403 à la connexion : mot de passe juste, adresse non vérifiée
    CODE_INCORRECT = "code_incorrect"  # 400
    TROP_DE_TENTATIVES = "trop_de_tentatives"  # 400
    CODE_EXPIRE = "code_expire"  # 400
    CODE_REFUSE = "code_refuse"  # autre 400 : message de secours
    DEJA_VERIFIEE = "deja_verifiee"  # 409
    RENVOI_TROP_RAPIDE = "renvoi_trop_rapide"  # 429
    ENVOI_IMPOSSIBLE = "envoi_impossible"  # 503 de l'envoi du code (corps exact), pas de la base
    # EVOL-003 : photo d'une annonce (corps exacts des 422 et du 404, ADR-009)
    PAS_PROPRIETAIRE = "pas_proprietaire"  # 403 : seul le propriétaire modifie la photo
    PHOTO_TROP_VOLUMINEUSE = "trop_volumineuse"  # 413
    PHOTO_FORMAT_REFUSE = "format_refuse"  # 415 : type annoncé non accepté
    PHOTO_ILLISIBLE = "illisible"  # 422, corps exact
    PHOTO_DIMENSIONS = "dimensions"  # 422, corps exact
    PHOTO_INTROUVABLE = "photo_introuvable"  # 404, corps exact, à la suppression


class CompteNonVerifie(Exception):
    """EVOL-001 (AC-20) : l'API refuse la session car l'adresse n'est pas vérifiée (403, corps exact).
    Levée par _envoyer pour toute requête AUTHENTIFIÉE ; traitée centralement par app/main.py."""


CORPS_NON_VERIFIE = {"detail": "Adresse e-mail non vérifiée"}
CORPS_ENVOI_IMPOSSIBLE = {"detail": "Envoi du code impossible, réessayez plus tard"}
CODES_400 = {
    "Code incorrect": Refus.CODE_INCORRECT,
    "Trop de tentatives : demandez un nouveau code": Refus.TROP_DE_TENTATIVES,
    "Code expiré : demandez un nouveau code": Refus.CODE_EXPIRE,
}


# --- Erreurs structurées d'un 422 (messages précis, 2026-12-18) ---
# L'API décrit chaque erreur de validation par loc, type et, pour une longueur, la borne (ctx). Le
# client n'en garde que des codes : le champ (dernier élément de loc), le type et les bornes entières.
# Le msg de l'API (technique, en anglais) n'est jamais relayé. Un corps mal formé donne un refus sans
# détail, jamais une erreur : c'est la page qui choisira alors un message général.


@dataclass(frozen=True)
class ErreurChamp:
    champ: str
    type: str
    min_length: int | None = None
    max_length: int | None = None


@dataclass(frozen=True)
class DonneesInvalides:
    erreurs: tuple[ErreurChamp, ...]


def _borne(ctx: object, cle: str) -> int | None:
    valeur = ctx.get(cle) if isinstance(ctx, dict) else None
    return valeur if type(valeur) is int else None


def _donnees_invalides(reponse: httpx2.Response) -> DonneesInvalides:
    try:
        detail = reponse.json().get("detail")
    except (ValueError, AttributeError):
        return DonneesInvalides(())
    if not isinstance(detail, list):
        return DonneesInvalides(())
    erreurs = []
    for e in detail:
        if not isinstance(e, dict):
            continue
        loc, type_ = e.get("loc"), e.get("type")
        if not (isinstance(loc, list) and loc and isinstance(loc[-1], str) and isinstance(type_, str)):
            continue
        ctx = e.get("ctx")
        erreurs.append(ErreurChamp(loc[-1], type_, _borne(ctx, "min_length"), _borne(ctx, "max_length")))
    return DonneesInvalides(tuple(erreurs))


@dataclass(frozen=True)
class Profil:
    id: int
    email: str
    a_une_photo: bool  # EVOL-004 : présence d'une photo de profil (has_avatar)


# Forme d'un JWT compact (trois segments base64url). Le cookie vient du navigateur : une autre forme
# n'est jamais placée dans un en-tête HTTP, elle vaut « pas de session ».
_FORME_JETON = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


def _inattendue(cause: str) -> ReponseInattendue:
    # Une ligne fixe : jamais le corps reçu, le mot de passe ou le jeton.
    journal.warning("réponse inattendue de l'API : %s", cause)
    return ReponseInattendue()


def _corps_egal(reponse: httpx2.Response, attendu: dict) -> bool:
    try:
        return reponse.json() == attendu
    except ValueError:
        return False


def _envoyer(
    client: httpx2.Client, methode: str, chemin: str, corps_503_accepte: dict | None = None, **options
) -> httpx2.Response:
    """Envoie la requête ; erreur de transport ou 503 de l'API → BackendIndisponible (AC-16, T12).

    EVOL-001 : un 503 dont le corps vaut exactement `corps_503_accepte` est rendu à l'appelant (échec
    de l'envoi du code, pas de la base) ; un 403 « adresse non vérifiée » sur une requête authentifiée
    lève CompteNonVerifie (AC-20 ; revue du plan, I3 : la connexion, sans jeton, le traite elle-même)."""
    try:
        reponse = client.request(methode, chemin, **options)
    except httpx2.RequestError as exc:
        raise _indisponible(type(exc).__name__) from exc
    if reponse.status_code == 503:
        if corps_503_accepte is not None and _corps_egal(reponse, corps_503_accepte):
            return reponse
        raise _indisponible("statut 503")
    if reponse.status_code == 403 and "Authorization" in (options.get("headers") or {}) and _corps_egal(
        reponse, CORPS_NON_VERIFIE
    ):
        raise CompteNonVerifie()
    return reponse


def _corps_json(reponse: httpx2.Response) -> dict:
    try:
        corps = reponse.json()
    except ValueError as exc:
        raise _inattendue(f"corps non JSON (statut {reponse.status_code})") from exc
    if not isinstance(corps, dict):
        raise _inattendue(f"corps inattendu (statut {reponse.status_code})")
    return corps


def inscrire(client: httpx2.Client, email: str, mot_de_passe: str) -> Refus | DonneesInvalides | None:
    """POST /users. None si le compte est créé (201) ; sinon le refus prévu (409, ou 422 détaillé)."""
    reponse = _envoyer(
        client, "POST", "/users", json={"email": email, "password": mot_de_passe}, timeout=DELAI_ENVOI_SECONDES
    )
    if reponse.status_code == 201:
        return None
    if reponse.status_code == 409:
        return Refus.EMAIL_DEJA_UTILISE
    if reponse.status_code == 422:
        return _donnees_invalides(reponse)
    raise _inattendue(f"statut {reponse.status_code}")


def se_connecter(client: httpx2.Client, email: str, mot_de_passe: str) -> str | Refus:
    """POST /auth/login. Le jeton d'accès (200) ; sinon le refus prévu (401, 422)."""
    reponse = _envoyer(client, "POST", "/auth/login", json={"email": email, "password": mot_de_passe})
    if reponse.status_code == 401:
        return Refus.IDENTIFIANTS_REFUSES
    if reponse.status_code == 429:
        return Refus.CONNEXION_BLOQUEE  # SEC-002 (AC-12) : le frontend ne compte rien, l'API décide
    if reponse.status_code == 403 and _corps_egal(reponse, CORPS_NON_VERIFIE):
        return Refus.NON_VERIFIE  # EVOL-001 (AC-19)
    if reponse.status_code == 422:
        return Refus.DONNEES_INVALIDES
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    corps = _corps_json(reponse)
    jeton = corps.get("access_token")
    if corps.get("token_type") != "bearer" or not isinstance(jeton, str) or not _FORME_JETON.fullmatch(jeton):
        raise _inattendue("corps inattendu (statut 200)")
    return jeton


CORPS_ACTUEL_INCORRECT = {"detail": "Mot de passe actuel incorrect"}


def changer_mot_de_passe(
    client: httpx2.Client, jeton: str, actuel: str, nouveau: str
) -> str | Refus | DonneesInvalides:
    """PUT /users/me/password (EVOL-006). Le NOUVEAU jeton (200) : l'ancien ne vaut plus rien ; sinon le refus
    prévu (401 session refusée, 403 mot de passe actuel incorrect, 429 verrou, 422 détaillé). Le frontend ne
    vérifie aucune règle : ni la longueur, ni l'égalité des deux mots de passe (ADR-001)."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(
        client, "PUT", "/users/me/password", headers=_entetes(jeton),
        json={"current_password": actuel, "new_password": nouveau}, timeout=DELAI_ENVOI_SECONDES,
    )
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code == 403 and _corps_egal(reponse, CORPS_ACTUEL_INCORRECT):
        return Refus.MOT_DE_PASSE_ACTUEL_INCORRECT
    if reponse.status_code == 429:
        return Refus.CONNEXION_BLOQUEE
    if reponse.status_code == 422:
        return _donnees_invalides(reponse)
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    corps = _corps_json(reponse)
    nouveau_jeton = corps.get("access_token")
    if corps.get("token_type") != "bearer" or not isinstance(nouveau_jeton, str) or not _FORME_JETON.fullmatch(nouveau_jeton):
        raise _inattendue("corps inattendu (statut 200)")
    return nouveau_jeton


def lire_profil(client: httpx2.Client, jeton: str) -> Profil | None:
    """GET /users/me avec Authorization: Bearer. Le profil (200) ; None si la session ne vaut rien :
    jeton refusé par l'API (401) ou cookie qui n'a pas la forme d'un jeton (sans appel)."""
    if not _FORME_JETON.fullmatch(jeton):
        return None
    reponse = _envoyer(client, "GET", "/users/me", headers={"Authorization": f"Bearer {jeton}"})
    if reponse.status_code == 401:
        return None
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    corps = _corps_json(reponse)
    identifiant, email, photo = corps.get("id"), corps.get("email"), corps.get("has_avatar")
    if type(identifiant) is not int or not isinstance(email, str) or type(photo) is not bool:
        raise _inattendue("corps inattendu (statut 200)")
    return Profil(id=identifiant, email=email, a_une_photo=photo)


# --- FEATURE-002 : objets à prêter (étape 4) ---
# Même principe : le frontend relaie l'API, sans vérifier lui-même le titre ou la description.


@dataclass(frozen=True)
class Materiel:
    id: int
    titre: str
    description: str
    # EVOL-003 : propriétaire (affichage du formulaire de photo seulement : le backend décide) et
    # présence d'une photo.
    proprietaire_id: int
    a_une_photo: bool


def _entetes(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def publier(client: httpx2.Client, jeton: str, titre: str, description: str) -> int | Refus:
    """POST /items. L'identifiant de l'objet créé (201) ; sinon le refus prévu (401, 422).
    Un cookie qui n'a pas la forme d'un jeton vaut SESSION_REFUSEE, sans appel."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(
        client, "POST", "/items", json={"title": titre, "description": description}, headers=_entetes(jeton)
    )
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code == 422:
        return Refus.DONNEES_INVALIDES
    if reponse.status_code != 201:
        raise _inattendue(f"statut {reponse.status_code}")
    identifiant = _corps_json(reponse).get("id")
    if type(identifiant) is not int:
        raise _inattendue("corps inattendu (statut 201)")
    return identifiant


def lire_materiel(client: httpx2.Client, jeton: str, identifiant: int) -> Materiel | Refus:
    """GET /items/{id}. L'annonce (200) ; SESSION_REFUSEE (401) ; INTROUVABLE (404, ou 422 : identifiant
    que l'API refuse, par exemple au-delà de BIGINT ; revue du plan, I2)."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(client, "GET", f"/items/{identifiant}", headers=_entetes(jeton))
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code in (404, 422):
        return Refus.INTROUVABLE
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    return _materiel(_corps_json(reponse))


def _materiel(corps: object) -> Materiel:
    """Un ItemRead reçu de l'API → Materiel ; tout autre forme → ReponseInattendue."""
    if not isinstance(corps, dict):
        raise _inattendue("corps inattendu (statut 200)")
    ident, titre, description = corps.get("id"), corps.get("title"), corps.get("description")
    proprietaire, photo = corps.get("owner_id"), corps.get("has_photo")
    if type(ident) is not int or not isinstance(titre, str) or not isinstance(description, str):
        raise _inattendue("corps inattendu (statut 200)")
    if type(proprietaire) is not int or type(photo) is not bool:  # EVOL-003
        raise _inattendue("corps inattendu (statut 200)")
    return Materiel(id=ident, titre=titre, description=description, proprietaire_id=proprietaire, a_une_photo=photo)


# --- FEATURE-003 : recherche d'annonces (étape 3) ---

PAR_PAGE = 20  # annonces affichées par page (présentation, pas une règle métier)


@dataclass(frozen=True)
class Resultats:
    materiels: list[Materiel]
    suivants: bool  # au moins une annonce de plus après cette page


def rechercher(client: httpx2.Client, jeton: str, texte: str, page: int) -> Resultats | Refus:
    """GET /items. Demande PAR_PAGE + 1 annonces pour savoir s'il existe une page suivante, sans
    changer le contrat de l'API (revue du plan, m6). Paramètres passés par `params=` : httpx les
    encode, un mot-clé contenant & ou # ne peut pas ajouter de paramètre (revue du plan, I3).
    SESSION_REFUSEE (401, ou cookie mal formé sans appel) ; DONNEES_INVALIDES (422)."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    params: dict[str, str | int] = {"limit": PAR_PAGE + 1, "offset": (page - 1) * PAR_PAGE}
    if texte:
        params = {"q": texte, **params}
    reponse = _envoyer(client, "GET", "/items", params=params, headers=_entetes(jeton))
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code == 422:
        return Refus.DONNEES_INVALIDES
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    try:
        corps = reponse.json()
    except ValueError as exc:
        raise _inattendue("corps non JSON (statut 200)") from exc
    if not isinstance(corps, list) or len(corps) > PAR_PAGE + 1:
        raise _inattendue("corps inattendu (statut 200)")
    materiels = [_materiel(element) for element in corps]
    return Resultats(materiels=materiels[:PAR_PAGE], suivants=len(materiels) > PAR_PAGE)


# --- FEATURE-004 : réservations (étape 4) ---
# Les dates saisies sont transmises TELLES QUELLES : le frontend ne les convertit ni ne les juge (AC-13).


@dataclass(frozen=True)
class Periode:
    debut: date
    fin: date


_REFUS_RESERVATION = {
    401: Refus.SESSION_REFUSEE,
    403: Refus.PROPRE_OBJET,
    404: Refus.INTROUVABLE,
    409: Refus.CRENEAU_PRIS,
}
# Corps fixe du 422 « commence dans le passé », figé par le contrat (FEATURE-004, AC-5, testé mot pour
# mot côté backend ; backend/app/routers/reservations.py, DATE_DANS_LE_PASSE). Seule une égalité exacte le reconnaît : tout autre 422 reste « dates à vérifier ».
CORPS_DATE_PASSEE = {"detail": "La réservation ne peut pas commencer dans le passé"}


def reserver(client: httpx2.Client, jeton: str, item_id: int, debut: str, fin: str) -> Refus | DonneesInvalides | None:
    """POST /reservations. None si la réservation est confirmée (201) ; sinon le refus prévu."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    corps = {"item_id": item_id, "start_date": debut, "end_date": fin}
    reponse = _envoyer(client, "POST", "/reservations", json=corps, headers=_entetes(jeton))
    if reponse.status_code in _REFUS_RESERVATION:
        return _REFUS_RESERVATION[reponse.status_code]
    if reponse.status_code == 422:
        try:
            date_passee = reponse.json() == CORPS_DATE_PASSEE
        except ValueError:
            date_passee = False
        return Refus.DATE_PASSEE if date_passee else _donnees_invalides(reponse)
    if reponse.status_code != 201:
        raise _inattendue(f"statut {reponse.status_code}")
    return None


def lire_periodes(client: httpx2.Client, jeton: str, item_id: int) -> list[Periode] | Refus:
    """GET /items/{id}/reservations. Périodes réservées à venir ; SESSION_REFUSEE (401) ;
    INTROUVABLE (404, ou 422 : identifiant que l'API refuse)."""
    return _lire_des_periodes(client, jeton, f"/items/{item_id}/reservations")


def lire_suggestions(client: httpx2.Client, jeton: str, item_id: int) -> list[Periode] | Refus:
    """GET /items/{id}/suggestions (EVOL-005). Plages libres calculées par l'API, mêmes refus que
    lire_periodes. Le frontend ne calcule aucune date."""
    return _lire_des_periodes(client, jeton, f"/items/{item_id}/suggestions")


def _lire_des_periodes(client: httpx2.Client, jeton: str, chemin: str) -> list[Periode] | Refus:
    """Lecture commune d'une liste [{start_date, end_date}] (EVOL-005 : extraite de lire_periodes)."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(client, "GET", chemin, headers=_entetes(jeton))
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code in (404, 422):
        return Refus.INTROUVABLE
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    try:
        corps = reponse.json()
    except ValueError as exc:
        raise _inattendue("corps non JSON (statut 200)") from exc
    if not isinstance(corps, list):
        raise _inattendue("corps inattendu (statut 200)")
    try:
        return [Periode(debut=date.fromisoformat(e["start_date"]), fin=date.fromisoformat(e["end_date"])) for e in corps]
    except (KeyError, TypeError, ValueError) as exc:
        raise _inattendue("corps inattendu (statut 200)") from exc


# --- FEATURE-005 : historique (étape 3) ---
# Le statut vient de l'API (AC-12) : le frontend ne compare aucune date. Un statut inconnu est une
# réponse hors contrat (502), jamais un libellé deviné.

STATUTS = ("a_venir", "en_cours", "terminee")


@dataclass(frozen=True)
class EntreeHistorique:
    id: int
    item_id: int
    titre: str
    debut: date
    fin: date
    statut: str
    contact: str  # e-mail de l'autre partie (D3)
    # FEATURE-006 (AC-12) : indicateurs reçus de l'API pour les emprunts ; toujours faux pour les prêts.
    avis_depose: bool = False
    avis_possible: bool = False


def _entier(valeur: object) -> int:
    if not isinstance(valeur, int) or isinstance(valeur, bool):
        raise TypeError("entier attendu")
    return valeur


def _texte(valeur: object) -> str:
    if not isinstance(valeur, str):
        raise TypeError("texte attendu")
    return valeur


def _booleen(valeur: object) -> bool:
    if not isinstance(valeur, bool):
        raise TypeError("booléen attendu")
    return valeur


def _entree(element: object, champ_contact: str) -> EntreeHistorique:
    if not isinstance(element, dict) or element.get("status") not in STATUTS:
        raise ValueError("entrée hors contrat")
    indicateurs = {}
    if champ_contact == "owner_email":  # emprunts : indicateurs d'avis obligatoires (FEATURE-006)
        indicateurs = {"avis_depose": _booleen(element["has_review"]), "avis_possible": _booleen(element["can_review"])}
    return EntreeHistorique(
        **indicateurs,
        id=_entier(element["id"]),
        item_id=_entier(element["item_id"]),
        titre=_texte(element["item_title"]),
        debut=date.fromisoformat(_texte(element["start_date"])),
        fin=date.fromisoformat(_texte(element["end_date"])),
        statut=element["status"],
        contact=_texte(element[champ_contact]),
    )


def _lire_historique(client: httpx2.Client, jeton: str, chemin: str, champ_contact: str) -> list[EntreeHistorique] | Refus:
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(client, "GET", chemin, headers=_entetes(jeton))
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    try:
        corps = reponse.json()
    except ValueError as exc:
        raise _inattendue("corps non JSON (statut 200)") from exc
    if not isinstance(corps, list):
        raise _inattendue("corps inattendu (statut 200)")
    try:
        return [_entree(element, champ_contact) for element in corps]
    except (KeyError, TypeError, ValueError) as exc:
        raise _inattendue("corps inattendu (statut 200)") from exc


def lire_emprunts(client: httpx2.Client, jeton: str) -> list[EntreeHistorique] | Refus:
    """GET /users/me/borrowings : mes emprunts, contact = propriétaire ; SESSION_REFUSEE (401)."""
    return _lire_historique(client, jeton, "/users/me/borrowings", "owner_email")


def lire_prets(client: httpx2.Client, jeton: str) -> list[EntreeHistorique] | Refus:
    """GET /users/me/loans : réservations sur mes objets, contact = emprunteur ; SESSION_REFUSEE (401)."""
    return _lire_historique(client, jeton, "/users/me/loans", "borrower_email")


# --- FEATURE-006 : avis (étape 4) ---
# Le frontend ne juge ni la note ni le commentaire : il traduit seulement leur format (AC-13).

# Forme d'une note à convertir en entier JSON : chiffres ASCII, longueur bornée (revue du plan, I5).
# Toute autre valeur est transmise telle quelle : l'API la refuse en 422, sans exception ici.
_NOTE = re.compile(r"-?[0-9]{1,3}")

_REFUS_AVIS = {
    401: Refus.SESSION_REFUSEE,
    403: Refus.PAS_VOTRE_EMPRUNT,
    404: Refus.INTROUVABLE,
    409: Refus.AVIS_IMPOSSIBLE,
    422: Refus.DONNEES_INVALIDES,
}


def deposer_avis(client: httpx2.Client, jeton: str, reservation_id: int, note: str, commentaire: str) -> Refus | None:
    """POST /reviews. None si l'avis est enregistré (201) ; sinon le refus prévu.
    Sauts de ligne CRLF du textarea → LF ; commentaire vide → non transmis (revue du plan, m6)."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    corps: dict = {"reservation_id": reservation_id, "rating": int(note) if _NOTE.fullmatch(note) else note}
    commentaire = commentaire.replace("\r\n", "\n")
    if commentaire:
        corps["comment"] = commentaire
    reponse = _envoyer(client, "POST", "/reviews", json=corps, headers=_entetes(jeton))
    if reponse.status_code in _REFUS_AVIS:
        return _REFUS_AVIS[reponse.status_code]
    if reponse.status_code != 201:
        raise _inattendue(f"statut {reponse.status_code}")
    return None


@dataclass(frozen=True)
class Avis:
    id: int
    note: int
    commentaire: str | None
    date: datetime  # instant du dépôt, avec fuseau (affiché à Paris par la page)


@dataclass(frozen=True)
class AvisObjet:
    nombre: int
    moyenne: float | None
    avis: list[Avis]


def _avis(element: object) -> Avis:
    if not isinstance(element, dict):
        raise TypeError("avis hors contrat")
    commentaire = element["comment"]
    if commentaire is not None and not isinstance(commentaire, str):
        raise TypeError("commentaire hors contrat")
    instant = datetime.fromisoformat(_texte(element["created_at"]))
    if instant.tzinfo is None:
        raise ValueError("date sans fuseau")
    return Avis(id=_entier(element["id"]), note=_entier(element["rating"]), commentaire=commentaire, date=instant)


def lire_avis(client: httpx2.Client, jeton: str, item_id: int) -> AvisObjet | Refus:
    """GET /items/{id}/reviews. Avis de l'objet ; SESSION_REFUSEE (401) ; INTROUVABLE (404, ou 422 :
    identifiant que l'API refuse). Nombre incohérent avec la liste → hors contrat (revue du plan, m9)."""
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(client, "GET", f"/items/{item_id}/reviews", headers=_entetes(jeton))
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code in (404, 422):
        return Refus.INTROUVABLE
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    corps = _corps_json(reponse)
    try:
        moyenne, elements = corps["average"], corps["reviews"]
        if moyenne is not None and (isinstance(moyenne, bool) or not isinstance(moyenne, (int, float))):
            raise TypeError("moyenne hors contrat")
        if not isinstance(elements, list):
            raise TypeError("avis hors contrat")
        avis = [_avis(element) for element in elements]
        nombre = _entier(corps["count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise _inattendue("corps inattendu (statut 200)") from exc
    # Nombre cohérent avec la liste, moyenne présente si et seulement s'il y a des avis : sinon le
    # gabarit formaterait None (500) au lieu de la page 502 prévue (revue de la PR, I2).
    if nombre != len(avis) or (nombre == 0) != (moyenne is None):
        raise _inattendue("corps inattendu (statut 200)")
    return AvisObjet(nombre=nombre, moyenne=None if moyenne is None else float(moyenne), avis=avis)


# --- EVOL-001 : vérification de l'adresse (étape 6) ---
# Routes publiques : aucun jeton. Le code saisi est transmis tel quel ; l'API seule le juge.


def verifier_email(client: httpx2.Client, email: str, code: str) -> Refus | DonneesInvalides | None:
    """POST /email-verifications. None si l'adresse est vérifiée (204) ; sinon le refus prévu."""
    reponse = _envoyer(client, "POST", "/email-verifications", json={"email": email, "code": code})
    if reponse.status_code == 204:
        return None
    if reponse.status_code == 400:
        detail = _corps_json(reponse).get("detail")
        return CODES_400.get(detail, Refus.CODE_REFUSE) if isinstance(detail, str) else Refus.CODE_REFUSE
    if reponse.status_code == 409:
        return Refus.DEJA_VERIFIEE
    if reponse.status_code == 422:
        return _donnees_invalides(reponse)
    raise _inattendue(f"statut {reponse.status_code}")


def renvoyer_code(client: httpx2.Client, email: str) -> Refus | DonneesInvalides | None:
    """POST /verification-codes. None si la demande est acceptée (202, même réponse pour toute adresse)."""
    reponse = _envoyer(
        client, "POST", "/verification-codes", corps_503_accepte=CORPS_ENVOI_IMPOSSIBLE, json={"email": email},
        timeout=DELAI_ENVOI_SECONDES,
    )
    if reponse.status_code == 202:
        return None
    if reponse.status_code == 429:
        return Refus.RENVOI_TROP_RAPIDE
    if reponse.status_code == 503:
        return Refus.ENVOI_IMPOSSIBLE
    if reponse.status_code == 422:
        return _donnees_invalides(reponse)
    raise _inattendue(f"statut {reponse.status_code}")


# --- EVOL-003 et EVOL-004 : photo d'une annonce et photo de profil (ADR-012) ---
# Le client relaie les octets et le type annoncé par le navigateur, sans juger ni l'un ni l'autre
# (EVOL-003, AC-17) : le backend décide (413, 415, 422). Seuls trois types sont relayés au navigateur.
# Les deux usages partagent le même code, paramétré par une _Cible : le chemin, les statuts du contrat de
# CETTE route et la présence d'un identifiant dans le chemin (revue du plan EVOL-004, I1). Un statut
# hors de ce contrat est toujours une réponse inattendue.

TYPES_IMAGE = ("image/jpeg", "image/png", "image/webp")
CORPS_PHOTO_ILLISIBLE = {"detail": "Image illisible ou format non accepté"}
CORPS_PHOTO_DIMENSIONS = {"detail": "Dimensions de l'image non acceptées"}
CORPS_PHOTO_INTROUVABLE = {"detail": "Photo introuvable"}


@dataclass(frozen=True)
class _Cible:
    chemin: str
    refus: dict[int, Refus]  # statuts du contrat, reconnus sans examen du corps
    identifiant_dans_le_chemin: bool  # 422 de validation de cet identifiant → INTROUVABLE


def _cible_annonce(item_id: int) -> _Cible:
    refus = {
        401: Refus.SESSION_REFUSEE,
        403: Refus.PAS_PROPRIETAIRE,
        404: Refus.INTROUVABLE,
        413: Refus.PHOTO_TROP_VOLUMINEUSE,
        415: Refus.PHOTO_FORMAT_REFUSE,
    }
    return _Cible(f"/items/{item_id}/photo", refus, identifiant_dans_le_chemin=True)


# Profil : pas d'identifiant, pas de propriétaire (le compte est celui du jeton). Un 403 « non vérifié »
# est traité par _envoyer (CompteNonVerifie) ; tout autre 403, ou un 404 sans le corps exact, est hors contrat.
_CIBLE_AVATAR = _Cible(
    "/users/me/avatar",
    {401: Refus.SESSION_REFUSEE, 413: Refus.PHOTO_TROP_VOLUMINEUSE, 415: Refus.PHOTO_FORMAT_REFUSE},
    identifiant_dans_le_chemin=False,
)


def _identifiant_refuse(reponse: httpx2.Response) -> bool:
    """422 de validation de l'identifiant du chemin (au-delà de BIGINT) : seul 422 qui vaut « introuvable »
    pour la photo (revue du code, m3). Tout autre 422 est hors contrat."""
    erreurs = _donnees_invalides(reponse).erreurs
    return bool(erreurs) and all(e.champ == "item_id" for e in erreurs)


@dataclass(frozen=True)
class Photo:
    contenu: bytes
    media_type: str


def _envoyer_image(client: httpx2.Client, jeton: str, cible: _Cible, contenu: bytes, type_annonce: str) -> Refus | None:
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    entetes = {**_entetes(jeton), "Content-Type": type_annonce or "application/octet-stream"}
    reponse = _envoyer(client, "PUT", cible.chemin, content=contenu, headers=entetes, timeout=DELAI_ENVOI_SECONDES)
    if reponse.status_code == 204:
        return None
    if reponse.status_code in cible.refus:
        return cible.refus[reponse.status_code]
    if reponse.status_code == 422:
        if _corps_egal(reponse, CORPS_PHOTO_ILLISIBLE):
            return Refus.PHOTO_ILLISIBLE
        if _corps_egal(reponse, CORPS_PHOTO_DIMENSIONS):
            return Refus.PHOTO_DIMENSIONS
        if cible.identifiant_dans_le_chemin and _identifiant_refuse(reponse):
            return Refus.INTROUVABLE
    raise _inattendue(f"statut {reponse.status_code}")


def _supprimer_image(client: httpx2.Client, jeton: str, cible: _Cible) -> Refus | None:
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(client, "DELETE", cible.chemin, headers=_entetes(jeton))
    if reponse.status_code == 204:
        return None
    if reponse.status_code == 404 and _corps_egal(reponse, CORPS_PHOTO_INTROUVABLE):
        return Refus.PHOTO_INTROUVABLE
    if reponse.status_code in (401, 403, 404) and reponse.status_code in cible.refus:
        return cible.refus[reponse.status_code]
    if reponse.status_code == 422 and cible.identifiant_dans_le_chemin and _identifiant_refuse(reponse):
        return Refus.INTROUVABLE
    raise _inattendue(f"statut {reponse.status_code}")


def _lire_image(client: httpx2.Client, jeton: str, cible: _Cible, introuvable: Refus) -> Photo | Refus:
    if not _FORME_JETON.fullmatch(jeton):
        return Refus.SESSION_REFUSEE
    reponse = _envoyer(client, "GET", cible.chemin, headers=_entetes(jeton))
    if reponse.status_code == 401:
        return Refus.SESSION_REFUSEE
    if reponse.status_code == 404 and (cible.identifiant_dans_le_chemin or _corps_egal(reponse, CORPS_PHOTO_INTROUVABLE)):
        return introuvable
    if reponse.status_code == 422 and cible.identifiant_dans_le_chemin and _identifiant_refuse(reponse):
        return introuvable
    if reponse.status_code != 200:
        raise _inattendue(f"statut {reponse.status_code}")
    media_type = reponse.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type not in TYPES_IMAGE:
        raise _inattendue("type d'image inattendu (statut 200)")
    return Photo(contenu=reponse.content, media_type=media_type)


def envoyer_photo(client: httpx2.Client, jeton: str, item_id: int, contenu: bytes, type_annonce: str) -> Refus | None:
    """PUT /items/{id}/photo, corps brut. None si la photo est enregistrée (204) ; sinon le refus prévu.
    Délai allongé : le backend décode et ré-encode l'image."""
    return _envoyer_image(client, jeton, _cible_annonce(item_id), contenu, type_annonce)


def supprimer_photo(client: httpx2.Client, jeton: str, item_id: int) -> Refus | None:
    """DELETE /items/{id}/photo. None (204) ; PHOTO_INTROUVABLE si l'annonce n'a pas de photo."""
    return _supprimer_image(client, jeton, _cible_annonce(item_id))


def lire_photo(client: httpx2.Client, jeton: str, item_id: int) -> Photo | Refus:
    """GET /items/{id}/photo. La photo (200, type parmi TYPES_IMAGE) ; sinon SESSION_REFUSEE ou INTROUVABLE.
    Tout autre type reçu est hors contrat : jamais relayé au navigateur."""
    return _lire_image(client, jeton, _cible_annonce(item_id), Refus.INTROUVABLE)


def envoyer_avatar(client: httpx2.Client, jeton: str, contenu: bytes, type_annonce: str) -> Refus | None:
    """PUT /users/me/avatar (EVOL-004) : None (204) ; sinon SESSION_REFUSEE, PHOTO_TROP_VOLUMINEUSE,
    PHOTO_FORMAT_REFUSE, PHOTO_ILLISIBLE ou PHOTO_DIMENSIONS."""
    return _envoyer_image(client, jeton, _CIBLE_AVATAR, contenu, type_annonce)


def supprimer_avatar(client: httpx2.Client, jeton: str) -> Refus | None:
    """DELETE /users/me/avatar (EVOL-004) : None (204) ; SESSION_REFUSEE ; PHOTO_INTROUVABLE."""
    return _supprimer_image(client, jeton, _CIBLE_AVATAR)


def lire_avatar(client: httpx2.Client, jeton: str) -> Photo | Refus:
    """GET /users/me/avatar (EVOL-004) : la photo ; SESSION_REFUSEE ; PHOTO_INTROUVABLE (corps exact)."""
    return _lire_image(client, jeton, _CIBLE_AVATAR, Refus.PHOTO_INTROUVABLE)
