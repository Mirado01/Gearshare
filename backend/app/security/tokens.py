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


def create_access_token(sujet: str) -> str:
    """Crée un jeton signé pour le sujet (une chaîne non vide : PyJWT refuse un sub entier au décodage)."""
    if not isinstance(sujet, str):
        raise TypeError("le sujet du jeton doit être une chaîne")
    if not sujet:
        raise ValueError("le sujet du jeton ne doit pas être vide")
    settings = get_settings()
    maintenant = datetime.now(UTC)
    charge = {
        "sub": sujet,
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(charge, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHME)


def decode_access_token(jeton: str) -> str:
    """Vérifie le jeton et renvoie son sujet ; lève InvalidAccessToken sinon.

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
    return charge["sub"]
