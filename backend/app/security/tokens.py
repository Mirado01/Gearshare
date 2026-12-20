"""Jetons d'accès JWT (AC-14, AC-15 ; cours séance 5, §6.3, p. 10).

Un JWT signé n'est PAS chiffré : sa charge utile ne contient que sub, iat et exp (S5-D3).
La signature prouve que le jeton vient de nous et n'a pas été modifié ; elle ne donne aucun droit :
l'autorisation reste vérifiée par le backend sur la ressource (FEATURE-001 et suivantes).
Clé et durée : get_settings() (JWT_SECRET, JWT_EXPIRE_MINUTES), jamais en dur.
"""

from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings

ALGORITHME = "HS256"
# Claims exigés au décodage : sans « require », PyJWT accepterait un jeton sans exp (revue du plan S5).
CLAIMS_OBLIGATOIRES = ["exp", "iat", "sub"]


class InvalidAccessToken(Exception):
    """Jeton refusé (expiré, altéré, autre clé, malformé, algorithme non accepté, claim manquant).

    La cause précise est conservée dans __cause__ ; le message est fixe.
    """

    def __init__(self) -> None:
        super().__init__("jeton d'accès invalide")


def create_access_token(sujet: str, version: int = 0) -> str:
    """Crée un jeton signé pour le sujet (une chaîne non vide : PyJWT refuse un sub entier au décodage).

    EVOL-006 : `version` est le token_version du compte. Le claim « tv » n'est écrit que s'il est > 0 : un
    jeton sans « tv » vaut version 0, ce qui garde valides les jetons émis avant EVOL-006 (ADR-015)."""
    if not isinstance(sujet, str):
        raise TypeError("le sujet du jeton doit être une chaîne")
    if not sujet:
        raise ValueError("le sujet du jeton ne doit pas être vide")
    if type(version) is not int or version < 0:
        raise ValueError("la version du jeton doit être un entier positif ou nul")
    settings = get_settings()
    maintenant = datetime.now(UTC)
    charge = {
        "sub": sujet,
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=settings.jwt_expire_minutes),
    }
    if version > 0:
        charge["tv"] = version
    return jwt.encode(charge, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHME)


def decode_access_token(jeton: str) -> str:
    """Vérifie le jeton et renvoie son sujet ; lève InvalidAccessToken sinon (version ignorée)."""
    return decode_access_claims(jeton)[0]


def decode_access_claims(jeton: str) -> tuple[str, int]:
    """Vérifie le jeton et renvoie (sujet, version) ; lève InvalidAccessToken sinon (EVOL-006).
    Un claim « tv » qui n'est pas un entier positif ou nul (booléen compris) rend le jeton invalide.

    Seul HS256 est accepté (refuse « none » et tout autre algorithme). Aucune tolérance d'horloge :
    un jeton dont exp vaut l'instant présent est déjà refusé.
    """
    try:
        charge = jwt.decode(
            jeton,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHME],
            options={"require": CLAIMS_OBLIGATOIRES},
        )
    except jwt.PyJWTError as erreur:
        raise InvalidAccessToken() from erreur
    version = charge.get("tv", 0)
    if type(version) is not int or version < 0:
        raise InvalidAccessToken()
    return charge["sub"], version
