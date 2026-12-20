"""Repository du compteur d'échecs de connexion (SEC-002). Accès aux données seulement.

flush() et jamais commit() : la frontière transactionnelle reste get_db (ADR-004).
"""

from datetime import datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.login_throttle import LoginThrottle


def lire(session: Session, cle: str) -> LoginThrottle | None:
    return session.get(LoginThrottle, cle)


def verrouiller(session: Session, cle: str, maintenant: datetime) -> LoginThrottle:
    """Ligne de l'adresse, créée si besoin puis verrouillée (FOR UPDATE) jusqu'à la fin de la transaction :
    deux échecs simultanés pour une même adresse sont comptés l'un après l'autre, sans perte.
    INSERT ... ON CONFLICT DO NOTHING couvre la création simultanée par deux requêtes."""
    session.execute(
        insert(LoginThrottle)
        .values(email_key=cle, failures=0, window_started_at=maintenant)
        .on_conflict_do_nothing(index_elements=["email_key"])
    )
    ligne = session.get(LoginThrottle, cle, with_for_update=True, populate_existing=True)
    assert ligne is not None  # créée juste au-dessus
    return ligne


def enregistrer(session: Session, ligne: LoginThrottle, echecs: int, debut: datetime, verrou: datetime | None) -> None:
    ligne.failures, ligne.window_started_at, ligne.locked_until = echecs, debut, verrou
    session.flush()


def supprimer(session: Session, cle: str) -> None:
    session.execute(delete(LoginThrottle).where(LoginThrottle.email_key == cle))


def purger(session: Session, maintenant: datetime, conservation: timedelta) -> None:
    """Supprime les compteurs anciens et non verrouillés : la table ne grossit pas indéfiniment sous des
    adresses inventées (un attaquant peut en essayer autant qu'il veut)."""
    session.execute(
        delete(LoginThrottle).where(
            LoginThrottle.window_started_at < maintenant - conservation,
            (LoginThrottle.locked_until.is_(None)) | (LoginThrottle.locked_until < maintenant),
        )
    )
