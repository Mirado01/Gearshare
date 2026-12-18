"""Service des réservations (FEATURE-004). Règles métier, sans HTTP ni SQL.

Ordre des contrôles de reserver() : objet existant (404) → pas son propre objet (403) → pas dans le
passé (422) → insertion, dont le conflit de créneau est tranché par la base (409). La fin avant le
début est refusée plus tôt par le schéma, et aussi par un CHECK en base.

« Aujourd'hui » est la date de Paris (D4) ; il est passé en paramètre (la couche HTTP l'obtient par
une dépendance que les tests fixent : revue du plan, I1).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from app.models.reservation import Reservation
from app.repositories import SessionBD
from app.repositories import items as depot_objets
from app.repositories import reservations as depot
from app.repositories.exceptions import CreneauDejaPris
from app.services.exceptions import CreneauIndisponible, DateDansLePasse, ObjetIntrouvable, PropreObjet

PARIS = ZoneInfo("Europe/Paris")


def aujourd_hui(instant: datetime | None = None) -> date:
    """Date du jour à Paris pour l'instant donné (maintenant par défaut)."""
    return (instant or datetime.now(UTC)).astimezone(PARIS).date()


def reserver(
    session: SessionBD, emprunteur_id: int, item_id: int, debut: date, fin: date, jour: date
) -> Reservation:
    objet = depot_objets.par_id(session, item_id)
    if objet is None:
        raise ObjetIntrouvable()
    if objet.owner_id == emprunteur_id:
        raise PropreObjet()
    if debut < jour:
        raise DateDansLePasse()
    try:
        return depot.creer(session, item_id, emprunteur_id, debut, fin)
    except CreneauDejaPris as erreur:
        raise CreneauIndisponible() from erreur


def periodes(session: SessionBD, item_id: int, jour: date) -> list[Reservation]:
    """Réservations non terminées de l'objet (AC-7) ; ObjetIntrouvable si l'objet n'existe pas."""
    if depot_objets.par_id(session, item_id) is None:
        raise ObjetIntrouvable()
    return depot.periodes_non_terminees(session, item_id, jour)


# --- FEATURE-005 : historique (étape 1) ---
# Statut calculé par dates (D2), jours de début et de fin inclus ; « aujourd'hui » = date de Paris.

Statut = Literal["a_venir", "en_cours", "terminee"]
_RANG: dict[str, int] = {"en_cours": 0, "a_venir": 1, "terminee": 2}


def statut(debut: date, fin: date, jour: date) -> Statut:
    """À venir si elle commence après aujourd'hui, terminée si elle a fini avant, sinon en cours (AC-3)."""
    if debut > jour:
        return "a_venir"
    if fin < jour:
        return "terminee"
    return "en_cours"


@dataclass(frozen=True)
class EntreeHistorique:
    id: int
    item_id: int
    item_title: str
    start_date: date
    end_date: date
    autre_email: str
    statut: Statut


@dataclass(frozen=True)
class EntreeEmprunt(EntreeHistorique):
    """Emprunt avec ses indicateurs d'avis (FEATURE-006, AC-8) : un avis est possible si l'emprunt est
    terminé et sans avis. Les prêts restent des EntreeHistorique (revue du plan, m2)."""

    has_review: bool
    can_review: bool


def _entree(l: depot.LigneHistorique, jour: date) -> EntreeHistorique:
    s = statut(l.start_date, l.end_date, jour)
    champs = (l.id, l.item_id, l.item_title, l.start_date, l.end_date, l.autre_email, s)
    if isinstance(l, depot.LigneEmprunt):
        return EntreeEmprunt(*champs, has_review=l.avis_depose, can_review=s == "terminee" and not l.avis_depose)
    return EntreeHistorique(*champs)


def _historique(lignes: list[depot.LigneHistorique], jour: date) -> list:
    """Ordre D5 : en cours, puis à venir (du plus proche), puis terminées (du plus récent) ;
    à début égal, id décroissant (revue du plan, I1)."""
    entrees = [_entree(l, jour) for l in lignes]

    def cle(e: EntreeHistorique) -> tuple[int, int, int]:
        debut = e.start_date.toordinal()
        return _RANG[e.statut], debut if e.statut == "a_venir" else -debut, -e.id

    return sorted(entrees, key=cle)


def emprunts(session: SessionBD, compte_id: int, jour: date) -> list[EntreeEmprunt]:
    """Emprunts du compte (AC-1), avec l'e-mail du propriétaire (D3) et les indicateurs d'avis (F6)."""
    return _historique(depot.emprunts_de(session, compte_id), jour)


def prets(session: SessionBD, compte_id: int, jour: date) -> list[EntreeHistorique]:
    """Réservations faites sur les objets du compte (AC-2), avec l'e-mail de l'emprunteur (D3)."""
    return _historique(depot.prets_de(session, compte_id), jour)
