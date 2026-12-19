"""Accès aux photos de profil (EVOL-004). Accès aux données uniquement (CLAUDE.md)."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.user_avatar import UserAvatar


def enregistrer(
    session: Session, user_id: int, contenu: bytes, media_type: str, largeur: int, hauteur: int, instant: datetime
) -> None:
    """Ajoute ou remplace la photo en une instruction (INSERT … ON CONFLICT DO UPDATE), comme EVOL-003 :
    deux envois simultanés se suivent sans violation de clé."""
    valeurs = {"content": contenu, "media_type": media_type, "width": largeur, "height": hauteur, "updated_at": instant}
    requete = insert(UserAvatar).values(user_id=user_id, **valeurs)
    session.execute(requete.on_conflict_do_update(index_elements=[UserAvatar.user_id], set_=valeurs))
    session.flush()


def lire(session: Session, user_id: int) -> tuple[bytes, str] | None:
    ligne = session.execute(
        select(UserAvatar.content, UserAvatar.media_type).where(UserAvatar.user_id == user_id)
    ).one_or_none()
    return (ligne.content, ligne.media_type) if ligne is not None else None


def supprimer(session: Session, user_id: int) -> bool:
    """Vrai si une photo a été supprimée."""
    return session.execute(delete(UserAvatar).where(UserAvatar.user_id == user_id)).rowcount == 1
