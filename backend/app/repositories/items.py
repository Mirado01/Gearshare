"""Repository des objets : accès aux données de la table items, sans règle métier (FEATURE-002).

creer() fait flush() pour obtenir l'identifiant et la date avant la réponse ; le commit reste dans
get_db (ADR-004). Aucune contrainte de items ne peut être violée par une saisie acceptée par l'API
(revue du plan, I1) : une IntegrityError éventuelle est une erreur de programmation et remonte.
"""

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.item import Item
from app.models.item_photo import ItemPhoto


def creer(session: Session, proprietaire_id: int, titre: str, description: str) -> Item:
    objet = Item(owner_id=proprietaire_id, title=titre, description=description)
    session.add(objet)
    session.flush()
    return objet


def par_id(session: Session, identifiant: int) -> Item | None:
    return session.get(Item, identifiant)


def rechercher(session: Session, texte: str | None, limite: int, decalage: int) -> list[Item]:
    """Objets dont le titre ou la description contient `texte` (sans casse), du plus récent au plus
    ancien (FEATURE-003). Une seule requête, paramètres liés : jamais de SQL concaténé.

    autoescape=True : `%` et `_` du texte sont cherchés littéralement, pas comme jokers (AC-5).
    L'identifiant départage deux objets de même date, pour un ordre stable entre deux pages.
    """
    requete = select(Item)
    if texte:
        requete = requete.where(
            or_(Item.title.icontains(texte, autoescape=True), Item.description.icontains(texte, autoescape=True))
        )
    requete = requete.order_by(Item.created_at.desc(), Item.id.desc()).limit(limite).offset(decalage)
    return list(session.scalars(requete))


# --- EVOL-003 : photo de l'annonce ---


def enregistrer_photo(
    session: Session, item_id: int, contenu: bytes, media_type: str, largeur: int, hauteur: int, instant
) -> None:
    """Ajoute ou remplace la photo en une instruction (INSERT … ON CONFLICT DO UPDATE) : deux envois
    simultanés se suivent, sans violation de clé (revue du plan, m2)."""
    valeurs = {"content": contenu, "media_type": media_type, "width": largeur, "height": hauteur, "updated_at": instant}
    requete = insert(ItemPhoto).values(item_id=item_id, **valeurs)
    session.execute(requete.on_conflict_do_update(index_elements=[ItemPhoto.item_id], set_=valeurs))
    session.flush()


def photo(session: Session, item_id: int) -> tuple[bytes, str] | None:
    """(octets, type) de la photo, ou None."""
    ligne = session.execute(
        select(ItemPhoto.content, ItemPhoto.media_type).where(ItemPhoto.item_id == item_id)
    ).one_or_none()
    return (ligne.content, ligne.media_type) if ligne is not None else None


def supprimer_photo(session: Session, item_id: int) -> bool:
    """Vrai si une photo a été supprimée."""
    return session.execute(delete(ItemPhoto).where(ItemPhoto.item_id == item_id)).rowcount == 1
