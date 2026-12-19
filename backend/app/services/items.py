"""Service des objets à prêter : publication et consultation (FEATURE-002).

Règle métier : le propriétaire d'un objet est TOUJOURS le compte authentifié qui le publie ; il est
fourni par la couche HTTP (CompteCourant), jamais par le corps de la requête (AC-1, AC-2).
Aucun import de SQLAlchemy ni de FastAPI (CLAUDE.md, vérifié par tests/test_architecture.py).
"""

from datetime import datetime

from app import images
from app.models.item import Item
from app.repositories import SessionBD
from app.repositories import items as depot
from app.services.exceptions import (
    DimensionsRefusees,
    ObjetIntrouvable,
    PasLeProprietaire,
    PhotoIntrouvable,
    PhotoInvalide,
    PhotoServiceOccupe,
    PhotoTropVolumineuse,
)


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


# --- EVOL-003 : photo de l'annonce (ADR-012) ---
# Ordre : objet existant (404) → propriétaire (403) → contenu (images.normaliser). Le propriétaire est
# vérifié AVANT le décodage : un autre étudiant ne fait jamais travailler Pillow (plan, T4).


def _objet_du_proprietaire(session: SessionBD, compte_id: int, item_id: int) -> Item:
    objet = depot.par_id(session, item_id)
    if objet is None:
        raise ObjetIntrouvable()
    if objet.owner_id != compte_id:
        raise PasLeProprietaire()
    return objet


def definir_photo(session: SessionBD, compte_id: int, item_id: int, donnees: bytes, maintenant: datetime) -> None:
    """Ajoute ou remplace la photo (AC-1, AC-2). Seuls les pixels ré-encodés sont stockés."""
    _objet_du_proprietaire(session, compte_id, item_id)
    try:
        image = images.normaliser(donnees)
    except images.ImageTropVolumineuse:
        raise PhotoTropVolumineuse() from None
    except images.ImageDimensionsRefusees:
        raise DimensionsRefusees() from None
    except images.ImageInvalide:
        raise PhotoInvalide() from None
    except images.ServiceOccupe:
        raise PhotoServiceOccupe() from None
    depot.enregistrer_photo(session, item_id, image.contenu, image.media_type, image.largeur, image.hauteur, maintenant)


def supprimer_photo(session: SessionBD, compte_id: int, item_id: int) -> None:
    """AC-10 : PhotoIntrouvable s'il n'y en a pas."""
    _objet_du_proprietaire(session, compte_id, item_id)
    if not depot.supprimer_photo(session, item_id):
        raise PhotoIntrouvable()


def lire_photo(session: SessionBD, item_id: int) -> tuple[bytes, str]:
    """(octets, type) ; lisible par tout étudiant connecté (AC-9)."""
    if depot.par_id(session, item_id) is None:
        raise ObjetIntrouvable()
    trouvee = depot.photo(session, item_id)
    if trouvee is None:
        raise PhotoIntrouvable()
    return trouvee
