"""Repository de santé : la base répond-elle ? (S3b, EA-3)."""

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolEpuise  # PAS la TimeoutError intégrée à Python
from sqlalchemy.orm import Session


def database_is_reachable(session: Session) -> bool:
    """Exécute ``SELECT 1`` ; renvoie False si la base est injoignable.

    Seules OperationalError (connexion impossible ou coupée) (S3b-D4) et l'épuisement du pool
    (sqlalchemy.exc.TimeoutError : aucune connexion libre ; revue de la PR FEATURE-001) signifient
    « indisponible » : la route garde ainsi son corps 503 documenté. Toute autre erreur est une
    erreur de programmation et remonte telle quelle.
    """
    try:
        session.execute(text("SELECT 1"))
    except (OperationalError, PoolEpuise):
        # Annule la transaction en échec : sinon, si la connexion a été coupée APRÈS le début de la
        # transaction, le commit de get_db lèverait PendingRollbackError (500) (EA-3, revue S3b, I1).
        session.rollback()
        return False
    return True
