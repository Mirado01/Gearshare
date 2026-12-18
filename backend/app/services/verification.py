"""Service de vérification de l'adresse e-mail par code (EVOL-001). Règles métier, sans HTTP ni SQL.

Règles décidées par l'équipe le 2026-12-18 : code de 6 chiffres (générateur cryptographique), stocké
haché (argon2id, primitive S5), valable 10 minutes, 5 tentatives, renvoi au plus toutes les 60 s qui
remplace l'ancien code ; envoi SMTP direct, sans outbox.

« Maintenant » est un paramètre (la couche HTTP l'obtient par une dépendance que les tests fixent).
Le compte est verrouillé (FOR UPDATE) avant toute lecture du code : deux requêtes simultanées pour une
même adresse sont traitées l'une après l'autre (AC-14).

verifier() RENVOIE un résultat au lieu de lever une exception : une tentative fausse doit être
comptée ET validée, alors qu'une exception annulerait la transaction (revue du plan, C1).

Confidentialité : le code n'est jamais journalisé ni renvoyé ; seul l'e-mail le contient.
"""

import logging
import math
import secrets
from datetime import datetime, timedelta
from enum import Enum

from app import courriel
from app.courriel import EnvoiImpossible
from app.models.email_verification import TENTATIVES_MAX
from app.models.user import User
from app.repositories import SessionBD
from app.repositories import users as depot_comptes
from app.repositories import verifications as depot
from app.security.passwords import hash_password, verify_password
from app.services.exceptions import RenvoiTropRapide

VALIDITE = timedelta(minutes=courriel.VALIDITE_MINUTES)
DELAI_RENVOI = timedelta(seconds=60)

journal = logging.getLogger("gearshare.verification")


class Resultat(Enum):
    REUSSIE = "reussie"
    INCORRECT = "incorrect"
    TROP_DE_TENTATIVES = "trop_de_tentatives"
    EXPIREE = "expiree"
    DEJA_VERIFIEE = "deja_verifiee"


def _nouveau_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def _emettre(session: SessionBD, compte: User, maintenant: datetime) -> str:
    """Tire un code, enregistre son haché (remplace l'ancien) ; renvoie le code en clair à envoyer."""
    code = _nouveau_code()
    depot.enregistrer(session, compte.id, hash_password(code), maintenant, maintenant + VALIDITE)
    return code


def demarrer(session: SessionBD, compte: User, maintenant: datetime) -> None:
    """Après l'inscription : émet et envoie un code. Un échec d'envoi n'annule pas l'inscription ; le
    code non envoyé est supprimé pour que le renvoi soit permis tout de suite (revue du plan, I2)."""
    code = _emettre(session, compte, maintenant)
    try:
        courriel.envoyer_code(compte.email, code)
    except EnvoiImpossible:
        # Ni le code ni l'adresse dans le journal : l'identifiant suffit pour diagnostiquer.
        journal.warning("envoi du code de vérification impossible (compte %d)", compte.id)
        depot.supprimer(session, compte.id)


def verifier(session: SessionBD, email: str, code: str, maintenant: datetime) -> Resultat:
    compte = depot_comptes.par_email_pour_maj(session, email)
    if compte is None:
        return Resultat.INCORRECT  # adresse inconnue : même réponse qu'un code faux (AC-7)
    if compte.email_verified_at is not None:
        return Resultat.DEJA_VERIFIEE
    ligne = depot.par_compte(session, compte.id)
    if ligne is None:
        return Resultat.INCORRECT  # aucun code en cours (envoi échoué) : il faut en demander un
    if ligne.attempts >= TENTATIVES_MAX:
        return Resultat.TROP_DE_TENTATIVES
    if maintenant > ligne.expires_at:
        return Resultat.EXPIREE
    if verify_password(code, ligne.code_hash):  # comparaison à temps constant (argon2)
        depot_comptes.marquer_verifie(session, compte, maintenant)
        depot.supprimer(session, compte.id)  # usage unique
        return Resultat.REUSSIE
    depot.compter_tentative(session, ligne)
    return Resultat.TROP_DE_TENTATIVES if ligne.attempts >= TENTATIVES_MAX else Resultat.INCORRECT


def renvoyer(session: SessionBD, email: str, maintenant: datetime) -> None:
    """Émet et envoie un nouveau code qui remplace l'ancien. Rien pour une adresse inconnue ou déjà
    vérifiée (la couche HTTP répond pareil). RenvoiTropRapide avant 60 s. EnvoiImpossible remonte :
    la transaction est alors annulée, l'ancien code et le délai restent intacts (AC-10)."""
    compte = depot_comptes.par_email_pour_maj(session, email)
    if compte is None or compte.email_verified_at is not None:
        return
    ligne = depot.par_compte(session, compte.id)
    if ligne is not None and maintenant < ligne.sent_at + DELAI_RENVOI:
        restant = (ligne.sent_at + DELAI_RENVOI - maintenant).total_seconds()
        raise RenvoiTropRapide(max(1, math.ceil(restant)))
    code = _emettre(session, compte, maintenant)
    courriel.envoyer_code(compte.email, code)
