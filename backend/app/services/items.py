"""Service des objets à prêter : publication et consultation (FEATURE-002).

Règle métier : le propriétaire d'un objet est TOUJOURS le compte authentifié qui le publie ; il est
fourni par la couche HTTP (CompteCourant), jamais par le corps de la requête (AC-1, AC-2).
Aucun import de SQLAlchemy ni de FastAPI (CLAUDE.md, vérifié par tests/test_architecture.py).
"""

from app.models.item import Item
from app.repositories import SessionBD
from app.repositories import items as depot


def publier(session: SessionBD, proprietaire_id: int, titre: str, description: str) -> Item:
    """Enregistre l'objet de ce propriétaire. Titre et description sont déjà validés par le schéma."""
    return depot.creer(session, proprietaire_id, titre, description)


def obtenir(session: SessionBD, identifiant: int) -> Item | None:
    """Objet d'identifiant donné, ou None s'il n'existe pas (la couche HTTP en fera un 404, AC-6)."""
    return depot.par_id(session, identifiant)


def rechercher(session: SessionBD, texte: str | None, limite: int, decalage: int) -> list[Item]:
    """Recherche d'annonces (FEATURE-003). Règle : un texte absent ou vide ne filtre pas, toutes les
    annonces sont renvoyées (AC-2). Les espaces de bord sont déjà retirés par le schéma (MotCle).

    « Disponible » (D1 de la fiche, décision métier à valider) : tant que les réservations n'existent
    pas, toute annonce publiée est disponible ; FEATURE-004 décidera d'un éventuel filtre par créneau.
    """
    return depot.rechercher(session, texte or None, limite, decalage)
