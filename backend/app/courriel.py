"""Envoi des e-mails par SMTP (EVOL-001 ; décisions de l'équipe A1 et A2 du 2026-12-18 ; EVOL-002).

EVOL-002 : envoyer_message (notifications de l'outbox) partage la connexion SMTP d'envoyer_code
(_envoyer) ; le comportement d'envoyer_code est inchangé.

Module d'infrastructure, comme app/db.py : le service l'appelle par `courriel.envoyer_code(...)`
(jamais par un nom importé : les tests le remplacent, revue du plan, m2). Bibliothèque standard
seulement (smtplib, email) : aucune dépendance ajoutée.

Confidentialité : le code n'apparaît que dans le corps du message. EnvoiImpossible a un message fixe
et ne garde PAS l'exception d'origine comme cause : une réponse SMTP peut citer le message envoyé.
"""

import smtplib
import ssl
from email.message import EmailMessage

from app.config import get_settings

# Délai de connexion et d'échange avec le serveur SMTP : au-delà, l'envoi est considéré comme impossible.
# Il s'applique à CHAQUE opération (connexion, EHLO, STARTTLS, login, DATA, QUIT) : 6 × 2 s au pire, sous
# le délai de 15 s que le frontend accorde aux requêtes qui envoient un e-mail (revue de la PR, I1).
DELAI_SMTP_S = 2
VALIDITE_MINUTES = 10
SUJET = "Votre code de vérification GearShare"


class EnvoiImpossible(Exception):
    """Le serveur SMTP est injoignable, trop lent, ou a refusé le message. Message fixe."""

    def __init__(self) -> None:
        super().__init__("envoi de l'e-mail impossible")


def _message(destinataire: str, code: str, expediteur: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = expediteur
    message["To"] = destinataire
    message["Subject"] = SUJET
    message.set_content(
        f"Votre code de vérification GearShare : {code}.\n"
        f"Il est valable {VALIDITE_MINUTES} minutes.\n\n"
        "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message.\n"
    )
    return message


def envoyer_code(destinataire: str, code: str) -> None:
    """Envoie le code de vérification ; EnvoiImpossible en cas d'échec SMTP ou réseau."""
    reglages = get_settings()
    _envoyer(_message(destinataire, code, str(reglages.smtp_from)))


def envoyer_message(destinataire: str, sujet: str, corps: str) -> None:
    """Envoie une notification en texte brut (EVOL-002) ; EnvoiImpossible en cas d'échec SMTP ou réseau.
    Le sujet est un texte fixe du service, jamais une saisie d'utilisateur (plan, T8)."""
    message = EmailMessage()
    message["From"] = str(get_settings().smtp_from)
    message["To"] = destinataire
    message["Subject"] = sujet
    message.set_content(corps)
    _envoyer(message)


def _envoyer(message: EmailMessage) -> None:
    """Connexion au serveur configuré (STARTTLS et authentification si demandés), puis envoi."""
    reglages = get_settings()
    try:
        with smtplib.SMTP(reglages.smtp_host, reglages.smtp_port, timeout=DELAI_SMTP_S) as serveur:
            if reglages.smtp_starttls:
                serveur.starttls(context=ssl.create_default_context())
            if reglages.smtp_username is not None and reglages.smtp_password is not None:
                serveur.login(reglages.smtp_username, reglages.smtp_password.get_secret_value())
            serveur.send_message(message)
    except (smtplib.SMTPException, OSError):
        # « from None » : la cause d'origine (qui peut citer le message) n'est pas chaînée.
        raise EnvoiImpossible() from None
