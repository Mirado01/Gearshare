"""Repository des objets : accès aux données de la table items, sans règle métier (FEATURE-002).

creer() fait flush() pour obtenir l'identifiant et la date avant la réponse ; le commit reste dans
get_db (ADR-004). Aucune contrainte de items ne peut être violée par une saisie acceptée par l'API
(revue du plan, I1) : une IntegrityError éventuelle est une erreur de programmation et remonte.
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.item import Item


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
