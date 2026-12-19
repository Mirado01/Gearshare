"""Envoi du code par SMTP (EVOL-001, étape 2 ; AC-10, AC-22).

smtplib.SMTP est remplacé par un faux qui enregistre les appels : aucun envoi réel. Ce fichier est le
seul autorisé à appeler le vrai module app.courriel (fixture autouse du conftest, revue du plan, m2).
"""

import smtplib

import pytest

from app import courriel
from app.config import get_settings
from app.courriel import EnvoiImpossible

CODE = "042917"


class FauxSMTP:
    instances: list["FauxSMTP"] = []
    erreur: Exception | None = None

    def __init__(self, hote, port, timeout):
        self.hote, self.port, self.timeout = hote, port, timeout
        self.appels: list = []
        self.message = None
        FauxSMTP.instances.append(self)
        if FauxSMTP.erreur is not None:
            raise FauxSMTP.erreur

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.appels.append("quit")

    def starttls(self, context=None):
        self.appels.append("starttls")

    def login(self, utilisateur, mot_de_passe):
        self.appels.append(("login", utilisateur, mot_de_passe))

    def send_message(self, message):
        self.appels.append("send_message")
        self.message = message


@pytest.fixture
def smtp(monkeypatch, vrai_courriel):
    FauxSMTP.instances, FauxSMTP.erreur = [], None
    monkeypatch.setattr(smtplib, "SMTP", FauxSMTP)
    get_settings.cache_clear()
    yield FauxSMTP
    get_settings.cache_clear()


def test_envoi_par_smtp_avec_starttls_et_authentification(smtp, monkeypatch):
    # Given un serveur SMTP avec STARTTLS et authentification
    monkeypatch.setenv("SMTP_HOST", "smtp.exemple.org")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_STARTTLS", "true")
    monkeypatch.setenv("SMTP_USERNAME", "gearshare")
    monkeypatch.setenv("SMTP_PASSWORD", "mdp-smtp-de-test")
    # When un code est envoyé
    courriel.envoyer_code("etudiant@exemple.org", CODE)
    # Then connexion à l'hôte configuré, STARTTLS AVANT l'authentification, puis envoi
    [serveur] = smtp.instances
    assert (serveur.hote, serveur.port, serveur.timeout) == ("smtp.exemple.org", 587, courriel.DELAI_SMTP_S)
    assert serveur.appels == ["starttls", ("login", "gearshare", "mdp-smtp-de-test"), "send_message", "quit"]


def test_envoi_sans_starttls_ni_authentification(smtp, monkeypatch):
    # Given Mailpit : ni STARTTLS ni identifiants
    monkeypatch.setenv("SMTP_STARTTLS", "false")
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    courriel.envoyer_code("etudiant@exemple.org", CODE)
    assert smtp.instances[0].appels == ["send_message", "quit"]


def test_message_contient_le_code_et_la_duree(smtp, monkeypatch):
    monkeypatch.setenv("SMTP_FROM", "no-reply@gearshare.exemple.org")
    courriel.envoyer_code("etudiant@exemple.org", CODE)
    message = smtp.instances[0].message
    assert message["To"] == "etudiant@exemple.org"
    assert message["From"] == "no-reply@gearshare.exemple.org"
    assert message["Subject"] == "Votre code de vérification GearShare"
    corps = message.get_content()
    assert CODE in corps and "10 minutes" in corps


@pytest.mark.parametrize(
    "erreur",
    [smtplib.SMTPException("refus"), smtplib.SMTPRecipientsRefused({}), OSError("réseau"), TimeoutError("délai")],
    ids=["smtp", "destinataire_refuse", "reseau", "delai"],
)
def test_erreur_smtp_ou_reseau_devient_envoi_impossible(smtp, erreur):
    smtp.erreur = erreur
    with pytest.raises(EnvoiImpossible) as leve:
        courriel.envoyer_code("etudiant@exemple.org", CODE)
    # Le code n'apparaît ni dans le message ni dans la chaîne des causes affichable
    assert CODE not in str(leve.value)


def test_envoi_impossible_ne_contient_pas_le_code(smtp):
    smtp.erreur = smtplib.SMTPDataError(554, f"rejet du message {CODE}".encode())
    with pytest.raises(EnvoiImpossible) as leve:
        courriel.envoyer_code("etudiant@exemple.org", CODE)
    assert CODE not in str(leve.value) and leve.value.__cause__ is None


def test_delai_smtp_court():
    # Given le délai du frontend pour une requête qui envoie un e-mail (15 s, DELAI_ENVOI_SECONDES)
    # Then le délai SMTP, appliqué à CHACUNE des 6 opérations au plus (connexion, EHLO, STARTTLS,
    # login, DATA, QUIT), laisse une marge pour le hachage argon2 (revue de la PR EVOL-001, I1)
    assert courriel.DELAI_SMTP_S * 6 <= 12


# --- EVOL-002, étape 2 : envoi générique des notifications (plan, T8) ---


def test_envoyer_message_utilise_la_meme_connexion(smtp, monkeypatch):
    # Given un serveur avec STARTTLS et authentification
    monkeypatch.setenv("SMTP_HOST", "smtp.exemple.org")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_STARTTLS", "true")
    monkeypatch.setenv("SMTP_USERNAME", "gearshare")
    monkeypatch.setenv("SMTP_PASSWORD", "mdp-smtp-de-test")
    monkeypatch.setenv("SMTP_FROM", "no-reply@gearshare.exemple.org")
    # When une notification est envoyée
    courriel.envoyer_message("proprietaire@exemple.org", "Réservation confirmée — GearShare", "Corps\nsur deux lignes")
    # Then même séquence qu'EVOL-001, avec le sujet et le corps donnés
    [serveur] = smtp.instances
    assert (serveur.hote, serveur.port, serveur.timeout) == ("smtp.exemple.org", 587, courriel.DELAI_SMTP_S)
    assert serveur.appels == ["starttls", ("login", "gearshare", "mdp-smtp-de-test"), "send_message", "quit"]
    message = serveur.message
    assert (message["To"], message["From"]) == ("proprietaire@exemple.org", "no-reply@gearshare.exemple.org")
    assert message["Subject"] == "Réservation confirmée — GearShare"
    assert message.get_content() == "Corps\nsur deux lignes\n"


@pytest.mark.parametrize(
    "erreur", [smtplib.SMTPException("refus"), OSError("réseau")], ids=["smtp", "reseau"]
)
def test_envoyer_message_echec_devient_envoi_impossible(smtp, erreur):
    smtp.erreur = erreur
    with pytest.raises(EnvoiImpossible) as leve:
        courriel.envoyer_message("e@exemple.org", "Sujet", "Corps")
    assert leve.value.__cause__ is None
