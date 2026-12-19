"""Dépendances HTTP partagées : compte courant à partir du jeton (FEATURE-001 ; cours, séance 5, §6.4, p. 10).

get_current_user est la SEULE porte des routes protégées : le compte vient du jeton, jamais d'un
identifiant envoyé par le client. Tous les refus donnent le même 401, avec WWW-Authenticate: Bearer
et un corps fixe qui ne dit pas pourquoi (plan, T5) :
- en-tête absent, schéma autre que Bearer, ou Bearer vide (HTTPBearer(auto_error=False) → None) ;
- jeton refusé par decode_access_token (S5 : expiré, altéré, autre clé, malformé, claim manquant) ;
- sujet qui n'est pas un entier ASCII de 1 à la valeur maximale de BIGINT (revue du plan, m2 :
  int() accepterait "+1", " 1", "1_0" ou des chiffres non ASCII ; au-delà de BIGINT, la requête
  SQL échouerait en 500) ;
- compte inexistant (supprimé depuis l'émission du jeton).
Une base injoignable pendant la lecture du compte donne 503 (gestionnaire global, AC-16).
"""

import re
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db import SessionDep
from app.models.user import User
from app.security.tokens import InvalidAccessToken, decode_access_token
from app.services import accounts, reservations
from app.services.exceptions import CompteNonVerifie

_bearer = HTTPBearer(auto_error=False)
_SUJET_VALIDE = re.compile(r"[1-9][0-9]{0,18}")  # classe explicite : chiffres ASCII seulement
_BIGINT_MAX = 2**63 - 1
AUTHENTIFICATION_REQUISE = "Authentification requise"
# EVOL-001 : compte authentifié mais adresse non vérifiée → 403 (interdit), pas 401 (fiche, option 7.2 a).
ADRESSE_NON_VERIFIEE = "Adresse e-mail non vérifiée"


def _non_authentifie() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail=AUTHENTIFICATION_REQUISE,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_sujet_du_jeton(
    identifiants: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> int:
    """Identifiant du compte lu dans un jeton valide, SANS accès à la base (EVOL-003, revue du code I1).
    Une route qui lit un corps long la déclare avant le corps : 401 d'abord, mais aucune connexion à la
    base n'est prise tant que le corps n'est pas reçu."""
    if identifiants is None:
        raise _non_authentifie()
    try:
        sujet = decode_access_token(identifiants.credentials)
    except InvalidAccessToken:
        raise _non_authentifie() from None
    if not _SUJET_VALIDE.fullmatch(sujet) or int(sujet) > _BIGINT_MAX:
        raise _non_authentifie()
    return int(sujet)


JetonValide = Annotated[int, Depends(get_sujet_du_jeton)]


def get_current_user(session: SessionDep, sujet: JetonValide) -> User:
    compte = accounts.obtenir_compte(session, sujet)
    if compte is None:
        raise _non_authentifie()
    try:
        accounts.exiger_verifie(compte)  # EVOL-001 (AC-12) : aucune route protégée sans vérification
    except CompteNonVerifie:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=ADRESSE_NON_VERIFIEE) from None
    return compte


# À utiliser dans toute route protégée : `def route(compte: CompteCourant): ...`
CompteCourant = Annotated[User, Depends(get_current_user)]


# --- Date du jour (FEATURE-004, D4) ---


def get_aujourd_hui() -> date:
    """Date du jour à Paris. Dépendance distincte pour que les tests de l'API la fixent par
    app.dependency_overrides : aucune date de test ne dépend de l'horloge réelle (revue du plan F4, I1)."""
    return reservations.aujourd_hui()


Aujourdhui = Annotated[date, Depends(get_aujourd_hui)]


# --- Instant présent (EVOL-001) ---


def get_maintenant() -> datetime:
    """Instant présent en UTC. Dépendance distincte pour que les tests la fixent : les bornes de
    10 minutes et de 60 s ne dépendent jamais de l'horloge réelle (comme get_aujourd_hui)."""
    return datetime.now(UTC)


Maintenant = Annotated[datetime, Depends(get_maintenant)]
