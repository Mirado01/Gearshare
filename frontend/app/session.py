"""Cookie de session et jeton anti-CSRF du frontend (FEATURE-001 ; plan T8 et T9 ; décision O2 b).

Cours, séance 5, §6.6, p. 11 : le cookie porte le jeton d'accès ; HttpOnly le cache au JavaScript,
SameSite=Lax limite son envoi depuis un autre site, Secure le réserve à HTTPS. Le jeton est opaque
pour le frontend : il ne le décode pas et ne vérifie rien (règle : le backend décide).

CSRF par double soumission : la même valeur aléatoire est dans un cookie et dans un champ caché du
formulaire. Un autre site peut faire envoyer le cookie, mais ne peut pas le lire pour remplir le champ.
Limite (doc/adr/ADR-007-session-frontend-et-csrf.md, rédigé à l'étape 7) : sans signature, un attaquant capable d'ÉCRIRE un cookie
pour notre domaine contournerait la protection.
"""

import re
import secrets

from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings

COOKIE_SESSION = "gearshare_session"
COOKIE_CSRF = "gearshare_csrf"
CHAMP_CSRF = "csrf"  # nom du champ caché des formulaires (étapes 5 et 6)

# secrets.token_urlsafe(32) : 43 caractères de l'alphabet base64url.
_CSRF_FORME = re.compile(r"[A-Za-z0-9_-]{43,128}")


def _poser(reponse: Response, nom: str, valeur: str) -> None:
    # Ni max_age ni expires : cookie de session du navigateur (T8). L'expiration réelle de la
    # session est celle du jeton ; un 401 de l'API efface le cookie (étape 6).
    reponse.set_cookie(
        nom,
        valeur,
        path="/",
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
    )


# --- Session ---


def poser_session(reponse: Response, jeton: str) -> None:
    """Après une connexion réussie : le jeton d'accès devient le cookie de session."""
    _poser(reponse, COOKIE_SESSION, jeton)


def effacer_session(reponse: Response) -> None:
    """Déconnexion, ou jeton refusé par l'API : même nom et même Path, expiration immédiate."""
    reponse.delete_cookie(
        COOKIE_SESSION, path="/", httponly=True, samesite="lax", secure=get_settings().cookie_secure
    )


def lire_session(requete: Request) -> str | None:
    """Jeton du cookie de session ; absent ou vide → None. Sa validité est décidée par l'API."""
    return requete.cookies.get(COOKIE_SESSION) or None


# --- Anti-CSRF ---


def renouveler_csrf(reponse: Response) -> str:
    """Nouveau jeton aléatoire, posé en cookie ; à la connexion et à la déconnexion (I7, m12)."""
    jeton = secrets.token_urlsafe(32)
    _poser(reponse, COOKIE_CSRF, jeton)
    return jeton


def assurer_csrf(requete: Request, reponse: Response) -> str:
    """Pour une page qui contient un formulaire : réutilise le jeton du navigateur s'il a la forme
    attendue (plusieurs onglets restent valides), sinon en crée un. Renvoie la valeur du champ caché."""
    existant = requete.cookies.get(COOKIE_CSRF, "")
    if _CSRF_FORME.fullmatch(existant):
        return existant
    return renouveler_csrf(reponse)


def csrf_valide(requete: Request, champ: str | None) -> bool:
    """Vrai seulement si le cookie et le champ sont présents, non vides et égaux.

    Comparaison en temps constant (secrets.compare_digest) sur des octets : un champ non ASCII est
    refusé sans lever d'exception. Appelée EN PREMIER par chaque POST (T9 ; revue du plan, I4).
    """
    cookie = requete.cookies.get(COOKIE_CSRF, "")
    if not cookie or not champ:
        return False
    return secrets.compare_digest(cookie.encode(), champ.encode())


# --- Préremplissage de la vérification (EVOL-001, AC-17 et AC-19 ; fiche, option 7.5 a) ---
# L'adresse passe par un cookie HttpOnly de 30 min, jamais par l'URL (journaux d'accès, historique).
# Il ne sert qu'à préremplir le formulaire : l'API juge l'adresse et le code.

COOKIE_ADRESSE = "gearshare_verif_email"
DUREE_ADRESSE_S = 30 * 60


def poser_adresse(reponse: Response, email: str) -> None:
    reponse.set_cookie(
        COOKIE_ADRESSE, email, max_age=DUREE_ADRESSE_S, path="/", httponly=True, samesite="lax",
        secure=get_settings().cookie_secure,
    )


def effacer_adresse(reponse: Response) -> None:
    reponse.delete_cookie(COOKIE_ADRESSE, path="/", httponly=True, samesite="lax", secure=get_settings().cookie_secure)


def lire_adresse(requete: Request) -> str:
    return requete.cookies.get(COOKIE_ADRESSE, "")
