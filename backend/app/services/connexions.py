"""Connexion avec limitation des essais (SEC-002 ; ADR-014). Règles métier, sans HTTP ni SQL.

Règle (proposée par l'agent, à valider par l'équipe) : 5 échecs en moins de 15 minutes pour une même
adresse verrouillent la connexion de cette adresse pendant 15 minutes. Pendant le verrou, le mot de
passe n'est PAS examiné, même s'il est bon : sinon l'attaquant continuerait à deviner pendant le verrou.

Même comportement pour une adresse qui n'a pas de compte : le compteur suit la saisie, pas le compte
(aucune énumération de comptes par le verrouillage). Compromis assumé : quelqu'un peut verrouiller la
connexion d'une adresse qu'il connaît (déni de service ciblé, 15 minutes) ; le propriétaire garde la
voie « mot de passe oublié » à construire plus tard (hors périmètre).

tenter() RENVOIE un résultat au lieu de lever : un échec doit être compté ET validé, alors qu'une
exception annulerait la transaction (même principe que verification.verifier, EVOL-001).
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from app.models.login_throttle import ECHECS_MAX
from app.models.user import User
from app.repositories import SessionBD
from app.repositories import login_throttle as depot
from app.repositories import users as depot_comptes
from app.security.passwords import hash_password, verify_password
from app.services import accounts
from app.services.exceptions import CompteNonVerifie, IdentifiantsInvalides

FENETRE = timedelta(minutes=15)
VERROUILLAGE = timedelta(minutes=15)
CONSERVATION = timedelta(days=1)


class Etat(Enum):
    REUSSIE = "reussie"
    REFUSEE = "refusee"  # e-mail inconnu ou mot de passe faux (indiscernables, AC-5 de FEATURE-001)
    BLOQUEE = "bloquee"  # trop d'échecs : verrou en cours
    NON_VERIFIEE = "non_verifiee"  # mot de passe juste, adresse non vérifiée (EVOL-001)


@dataclass(frozen=True)
class Issue:
    etat: Etat
    compte: User | None = None
    attente_secondes: int = 0


def _cle(email: str) -> str:
    return email.strip().lower()


def _attente(verrou: datetime, maintenant: datetime) -> int:
    return max(1, math.ceil((verrou - maintenant).total_seconds()))


def tenter(session: SessionBD, email: str, mot_de_passe: str, maintenant: datetime) -> Issue:
    cle = _cle(email)
    ligne = depot.lire(session, cle)
    if ligne is not None and ligne.locked_until is not None and ligne.locked_until > maintenant:
        return Issue(Etat.BLOQUEE, attente_secondes=_attente(ligne.locked_until, maintenant))
    try:
        compte = accounts.authentifier(session, email, mot_de_passe)
    except IdentifiantsInvalides:
        return _compter_un_echec(session, cle, maintenant)
    except CompteNonVerifie:
        depot.supprimer(session, cle)  # le mot de passe était juste : l'essai ne compte pas contre lui
        return Issue(Etat.NON_VERIFIEE)
    depot.supprimer(session, cle)
    return Issue(Etat.REUSSIE, compte=compte)


def _compter_un_echec(session: SessionBD, cle: str, maintenant: datetime) -> Issue:
    depot.purger(session, maintenant, CONSERVATION)
    ligne = depot.verrouiller(session, cle, maintenant)
    if ligne.locked_until is not None and ligne.locked_until > maintenant:
        # Une autre requête simultanée vient de verrouiller l'adresse : on ne compte pas au-delà de la limite.
        return Issue(Etat.BLOQUEE, attente_secondes=_attente(ligne.locked_until, maintenant))
    echecs, debut = ligne.failures, ligne.window_started_at
    if ligne.locked_until is not None or maintenant - debut > FENETRE:
        echecs, debut = 0, maintenant  # verrou terminé ou fenêtre écoulée : on repart de zéro
    echecs += 1
    verrou = maintenant + VERROUILLAGE if echecs >= ECHECS_MAX else None
    depot.enregistrer(session, ligne, echecs, debut, verrou)
    return Issue(Etat.REFUSEE)


def changer_mot_de_passe(session: SessionBD, compte: User, actuel: str, nouveau: str, maintenant: datetime) -> Issue:
    """EVOL-006 : change le mot de passe d'un compte déjà authentifié. Le mot de passe ACTUEL est exigé : un
    jeton volé ne suffit pas à prendre le compte. Une erreur sur le mot de passe actuel compte comme un échec
    de connexion (même compteur, mêmes seuils, SEC-002) : sinon la route servirait à deviner le mot de passe
    sans limite. Succès : le compteur est supprimé et tous les jetons existants cessent de valoir (ADR-015)."""
    cle = _cle(compte.email)
    ligne = depot.lire(session, cle)
    if ligne is not None and ligne.locked_until is not None and ligne.locked_until > maintenant:
        return Issue(Etat.BLOQUEE, attente_secondes=_attente(ligne.locked_until, maintenant))
    if not verify_password(actuel, compte.password_hash):
        return _compter_un_echec(session, cle, maintenant)
    depot.supprimer(session, cle)
    depot_comptes.remplacer_mot_de_passe(session, compte, hash_password(nouveau))
    return Issue(Etat.REUSSIE, compte=compte)

