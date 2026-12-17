"""Repository des objets : accès aux données de la table items, sans règle métier (FEATURE-002).

creer() fait flush() pour obtenir l'identifiant et la date avant la réponse ; le commit reste dans
get_db (ADR-004). Aucune contrainte de items ne peut être violée par une saisie acceptée par l'API
(revue du plan, I1) : une IntegrityError éventuelle est une erreur de programmation et remonte.
"""

from sqlalchemy.orm import Session

from app.models.item import Item


def creer(session: Session, proprietaire_id: int, titre: str, description: str) -> Item:
    objet = Item(owner_id=proprietaire_id, title=titre, description=description)
    session.add(objet)
    session.flush()
    return objet


def par_id(session: Session, identifiant: int) -> Item | None:
    return session.get(Item, identifiant)
