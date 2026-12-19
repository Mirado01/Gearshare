"""Service de la photo de profil (EVOL-004 ; ADR-012).

Le compte est TOUJOURS celui du jeton, fourni par le router : aucun identifiant ne vient du client,
donc aucun contrôle de propriété ni de 404 « compte » (fiche, 7.2). Aucun import de SQLAlchemy ni de FastAPI.
"""

from datetime import datetime

from app.repositories import SessionBD
from app.repositories import avatars as depot
from app.services import photos
from app.services.exceptions import PhotoIntrouvable


def definir(session: SessionBD, compte_id: int, donnees: bytes, maintenant: datetime) -> None:
    """Ajoute ou remplace la photo (AC-1, AC-2). Seuls les pixels ré-encodés sont stockés."""
    image = photos.normaliser(donnees)
    depot.enregistrer(session, compte_id, image.contenu, image.media_type, image.largeur, image.hauteur, maintenant)


def supprimer(session: SessionBD, compte_id: int) -> None:
    """AC-6 : PhotoIntrouvable s'il n'y en a pas."""
    if not depot.supprimer(session, compte_id):
        raise PhotoIntrouvable()


def lire(session: SessionBD, compte_id: int) -> tuple[bytes, str]:
    """(octets, type) de la photo du compte ; PhotoIntrouvable sinon (AC-5)."""
    trouvee = depot.lire(session, compte_id)
    if trouvee is None:
        raise PhotoIntrouvable()
    return trouvee
