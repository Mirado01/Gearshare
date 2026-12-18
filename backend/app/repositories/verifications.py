"""Repository des codes de vérification d'adresse (EVOL-001). Accès aux données seulement.

flush() et jamais commit() : la frontière transactionnelle reste get_db (ADR-004).
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.email_verification import EmailVerification


def par_compte(session: Session, compte_id: int) -> EmailVerification | None:
    return session.get(EmailVerification, compte_id)


def enregistrer(session: Session, compte_id: int, code_hash: str, envoi: datetime, expiration: datetime) -> None:
    """Remplace le code en cours du compte (ou le crée) ; le compteur repart de zéro."""
    ligne = session.get(EmailVerification, compte_id)
    if ligne is None:
        ligne = EmailVerification(user_id=compte_id)
        session.add(ligne)
    ligne.code_hash, ligne.sent_at, ligne.expires_at, ligne.attempts = code_hash, envoi, expiration, 0
    session.flush()


def compter_tentative(session: Session, ligne: EmailVerification) -> None:
    ligne.attempts += 1
    session.flush()


def supprimer(session: Session, compte_id: int) -> None:
    ligne = session.get(EmailVerification, compte_id)
    if ligne is not None:
        session.delete(ligne)
        session.flush()
