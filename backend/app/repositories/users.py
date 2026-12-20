"""Repository des comptes : accès aux données de la table users, sans règle métier (FEATURE-001).

- creer() écrit dans un POINT DE SAUVEGARDE (begin_nested) puis fait flush() (ADR-004) :
  une violation de contrainte apparaît ici, et seule l'insertion fautive est annulée ; la session
  reste utilisable et le commit de get_db peut réussir (revue du plan, I3, constaté par le reviewer).
- Seule la violation de l'index uq_users_email_lower devient EmailDejaPris ; toute autre erreur
  de base remonte telle quelle (plan, T2) : une erreur de programmation ne devient pas un doublon.
- La comparaison sans casse est faite par PostgreSQL (lower = lower), comme l'index (plan, T1).
"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import INDEX_EMAIL_UNIQUE, User
from app.repositories.exceptions import EmailDejaPris


def _contrainte_violee(erreur: IntegrityError) -> str | None:
    """Nom de la contrainte refusée, d'après le diagnostic de PostgreSQL (psycopg 3)."""
    diagnostic = getattr(erreur.orig, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def creer(session: Session, email: str, password_hash: str) -> User:
    compte = User(email=email, password_hash=password_hash)
    try:
        with session.begin_nested():
            session.add(compte)
            session.flush()
    except IntegrityError as erreur:
        if _contrainte_violee(erreur) == INDEX_EMAIL_UNIQUE:
            raise EmailDejaPris() from erreur
        raise
    return compte


def par_email(session: Session, email: str) -> User | None:
    requete = select(User).where(func.lower(User.email) == func.lower(email))
    return session.scalars(requete).one_or_none()


def par_id(session: Session, identifiant: int) -> User | None:
    return session.get(User, identifiant)


# --- EVOL-001 : vérification de l'adresse ---


def par_email_pour_maj(session: Session, email: str) -> User | None:
    """Comme par_email, en VERROUILLANT la ligne du compte jusqu'à la fin de la transaction
    (SELECT … FOR UPDATE) : vérifications et renvois d'un même compte passent l'un après l'autre."""
    requete = select(User).where(func.lower(User.email) == func.lower(email)).with_for_update()
    return session.scalars(requete).one_or_none()


def marquer_verifie(session: Session, compte: User, instant: datetime) -> None:
    compte.email_verified_at = instant
    session.flush()


def remplacer_mot_de_passe(session: Session, compte: User, hache: str) -> None:
    """EVOL-006 : nouveau haché ET token_version + 1, dans la même écriture. L'incrément est fait par la base
    (expression SQL) : deux changements simultanés ne se perdent pas."""
    compte.password_hash = hache
    compte.token_version = User.token_version + 1
    session.flush()
    session.refresh(compte)

