"""Repository de santé : la base répond-elle ? (S3b, EA-3)."""

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolEpuise  # PAS la TimeoutError intégrée à Python
from sqlalchemy.orm import Session

from app.db import est_indisponibilite


def database_is_reachable(session: Session) -> bool:
    """Exécute ``SELECT 1`` ; renvoie False si la base est injoignable.

    Signifient « indisponible » : une OperationalError classée comme telle par
    db.est_indisponibilite (connexion impossible ou perdue) (S3b-D4 ; décision du 2026-12-17) et
    l'épuisement du pool (sqlalchemy.exc.TimeoutError ; revue de la PR FEATURE-001) : la route garde
    ainsi son corps 503 documenté. Toute autre erreur, y compris une OperationalError de
    fonctionnement d'une base disponible, remonte telle quelle : jamais d'état « degraded » pour elle.
    """
    try:
        session.execute(text("SELECT 1"))
    except (OperationalError, PoolEpuise) as erreur:
        if isinstance(erreur, OperationalError) and not est_indisponibilite(erreur):
            raise
        # Annule la transaction en échec : sinon, si la connexion a été coupée APRÈS le début de la
        # transaction, le commit de get_db lèverait PendingRollbackError (500) (EA-3, revue S3b, I1).
        session.rollback()
        return False
    return True
