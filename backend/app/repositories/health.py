"""Repository de santé : la base répond-elle ? (S3b, EA-3)."""

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session


def database_is_reachable(session: Session) -> bool:
    """Exécute ``SELECT 1`` ; renvoie False si la base est injoignable.

    Seule OperationalError (connexion impossible ou coupée) signifie « indisponible » (S3b-D4) :
    toute autre erreur est une erreur de programmation et remonte telle quelle.
    """
    try:
        session.execute(text("SELECT 1"))
    except OperationalError:
        # Annule la transaction en échec : sinon, si la connexion a été coupée APRÈS le début de la
        # transaction, le commit de get_db lèverait PendingRollbackError (500) (EA-3, revue S3b, I1).
        session.rollback()
        return False
    return True
