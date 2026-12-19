"""Service des notifications par e-mail (EVOL-002 ; ADR-011). Règles métier, sans HTTP ni SQL.

- prevoir_confirmation() : deux notifications (emprunteur, propriétaire), écrites dans la transaction
  de la réservation (outbox transactionnelle).
- prendre() / rediger() / enregistrer_succes() / enregistrer_echec() : étapes de l'envoi, chacune
  appelée par app/reprise_outbox.py dans sa propre transaction (plan, T5). Ce service ne valide rien.
- Nouvel essai après 1, 5, 15 puis 60 minutes ; abandon au 5e échec, journalisé (identifiant seul).
- Garantie « au moins une fois » : un arrêt entre l'envoi SMTP et enregistrer_succes() produit un
  second envoi après l'expiration du bail.
L'heure est toujours passée en paramètre (plan, T7).
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.models.email_outbox import CONFIRMATION_EMPRUNTEUR, CONFIRMATION_PROPRIETAIRE, ESSAIS_MAX
from app.repositories import SessionBD
from app.repositories import outbox as depot

journal = logging.getLogger(__name__)

# Durée du bail : bien plus qu'un envoi SMTP au pire (6 opérations × 2 s, app/courriel.py).
BAIL = timedelta(seconds=60)
# Délai avant l'essai suivant, après le 1er, 2e, 3e et 4e échec (le 5e abandonne).
DELAIS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15), timedelta(minutes=60))
SUJET_CONFIRMATION = "Réservation confirmée — GearShare"


class NotificationIntrouvable(Exception):
    """La ligne prise ne correspond plus à aucune réservation lisible (cas anormal)."""

    def __init__(self) -> None:
        super().__init__("notification sans réservation")


def prevoir_confirmation(session: SessionBD, reservation_id: int, maintenant: datetime) -> None:
    """AC-1 : une notification à l'emprunteur et une au propriétaire, dues tout de suite."""
    depot.ajouter(session, CONFIRMATION_EMPRUNTEUR, reservation_id, maintenant)
    depot.ajouter(session, CONFIRMATION_PROPRIETAIRE, reservation_id, maintenant)


@dataclass(frozen=True)
class Prise:
    """Ligne louée par ce processus ; `essai` sert de garde pour écrire le résultat."""

    id: int
    essai: int


@dataclass(frozen=True)
class Message:
    destinataire: str
    sujet: str
    corps: str


def prendre(session: SessionBD, maintenant: datetime) -> Prise | None:
    """Abandonne les lignes dont le dernier essai n'a jamais abouti, puis loue la prochaine ligne due."""
    for identifiant in depot.abandonner_baux_epuises(session, maintenant):
        journal.warning("notification %d abandonnée après %d essais (bail expiré)", identifiant, ESSAIS_MAX)
    trouvee = depot.prendre(session, maintenant, maintenant + BAIL)
    return Prise(*trouvee) if trouvee is not None else None


def _date(jour: date) -> str:
    return jour.strftime("%d/%m/%Y")


def rediger(session: SessionBD, prise: Prise) -> Message:
    """Texte du message, construit à l'envoi : l'outbox ne stocke aucune donnée personnelle."""
    c = depot.contexte(session, prise.id)
    if c is None:
        raise NotificationIntrouvable()
    periode = f"du {_date(c.start_date)} au {_date(c.end_date)} inclus"
    if c.kind == CONFIRMATION_EMPRUNTEUR:
        destinataire = c.emprunteur_email
        corps = (
            "Bonjour,\n\n"
            "Votre réservation est confirmée.\n\n"
            f"Objet : {c.item_title}\n"
            f"Période : {periode}\n"
            f"Propriétaire : {c.proprietaire_email}\n\n"
            "Retrouvez-la dans « Mes emprunts » sur GearShare.\n"
        )
    else:
        destinataire = c.proprietaire_email
        corps = (
            "Bonjour,\n\n"
            "Un de vos objets a été réservé.\n\n"
            f"Objet : {c.item_title}\n"
            f"Période : {periode}\n"
            f"Emprunteur : {c.emprunteur_email}\n\n"
            "Retrouvez-la dans « Mes prêts » sur GearShare.\n"
        )
    return Message(destinataire, SUJET_CONFIRMATION, corps)


def enregistrer_succes(session: SessionBD, prise: Prise, maintenant: datetime) -> bool:
    """Faux si la ligne a été reprise par un autre processus entre-temps (rien n'est écrit)."""
    if depot.marquer_envoye(session, prise.id, prise.essai, maintenant):
        return True
    journal.warning("notification %d : résultat de l'essai %d ignoré (bail repris)", prise.id, prise.essai)
    return False


def enregistrer_echec(session: SessionBD, prise: Prise, maintenant: datetime) -> bool:
    """Nouvel essai plus tard, ou abandon au dernier essai (AC-5, AC-6). La réservation n'est jamais touchée."""
    if prise.essai >= ESSAIS_MAX:
        ecrit = depot.abandonner(session, prise.id, prise.essai)
        if ecrit:
            journal.warning("notification %d abandonnée après %d essais", prise.id, prise.essai)
    else:
        ecrit = depot.replanifier(session, prise.id, prise.essai, maintenant + DELAIS[prise.essai - 1])
    if not ecrit:
        journal.warning("notification %d : résultat de l'essai %d ignoré (bail repris)", prise.id, prise.essai)
    return ecrit
