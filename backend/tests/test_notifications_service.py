"""Service des notifications et repository de l'outbox (EVOL-002, étape 3 ; AC-1, AC-2, AC-4 à AC-8).

Base de test réelle, sans HTTP ni SMTP. L'heure est passée en paramètre (plan, T7) : aucun test ne dort.
Les tests de concurrence ouvrent de vraies sessions concurrentes ; `lock_timeout` borne toute attente,
pour qu'un blocage fasse échouer le test au lieu de le figer.
"""

import logging
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.db import get_session_factory
from app.models import EmailOutbox, Reservation
from app.services import items, notifications, reservations
from app.services.exceptions import CreneauIndisponible, DateDansLePasse, ObjetIntrouvable, PropreObjet
from tests.comptes import inscrire_verifie

JOUR = date(2030, 1, 1)
M = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def donnees(session):
    """(propriétaire, emprunteur, objet), validés : d'autres sessions doivent les voir."""
    proprietaire = inscrire_verifie(session, "proprio@exemple.org", "Mot-de-passe-42")
    emprunteur = inscrire_verifie(session, "emprunteur@exemple.org", "Mot-de-passe-42")
    objet = items.publier(session, proprietaire.id, "Perceuse", "Deux batteries.")
    session.commit()
    return proprietaire.id, emprunteur.id, objet.id


@pytest.fixture
def reservee(session, donnees):
    """Une réservation validée (10 au 12 janvier 2030), donc deux notifications dues à M."""
    _, emprunteur, objet = donnees
    reservation = reservations.reserver(session, emprunteur, objet, date(2030, 1, 10), date(2030, 1, 12), JOUR, M)
    session.commit()
    return reservation.id


def _lignes(session) -> list[EmailOutbox]:
    session.expire_all()
    return list(session.scalars(select(EmailOutbox).order_by(EmailOutbox.id)))


@pytest.fixture
def autre_session(engine, base_vide):
    """Seconde session réelle (autre processus) ; toute attente de verrou échoue après 2 s."""
    ouverte = get_session_factory()()
    ouverte.execute(text("SET lock_timeout = '2s'"))
    try:
        yield ouverte
    finally:
        ouverte.close()


# --- AC-1, AC-2 : prévues avec la réservation, dans la même transaction ---


def test_reserver_prevoit_deux_notifications(session, reservee):
    # Then deux lignes, une par destinataire, en attente, dues tout de suite, sans bail
    lignes = _lignes(session)
    assert sorted(l.kind for l in lignes) == ["confirmation_emprunteur", "confirmation_proprietaire"]
    for ligne in lignes:
        assert (ligne.reservation_id, ligne.status, ligne.attempts) == (reservee, "en_attente", 0)
        assert (ligne.next_attempt_at, ligne.lease_until, ligne.sent_at) == (M, None, None)


def test_reservation_refusee_sans_notification(session, donnees, reservee):
    proprietaire, emprunteur, objet = donnees
    # When un créneau qui chevauche, puis son propre objet
    with pytest.raises(CreneauIndisponible):
        reservations.reserver(session, emprunteur, objet, date(2030, 1, 12), date(2030, 1, 13), JOUR, M)
    with pytest.raises(PropreObjet):
        reservations.reserver(session, proprietaire, objet, date(2030, 2, 1), date(2030, 2, 2), JOUR, M)
    # And un objet inexistant, puis un début dans le passé (revue du code, m4)
    with pytest.raises(ObjetIntrouvable):
        reservations.reserver(session, emprunteur, 999_999, date(2030, 2, 1), date(2030, 2, 2), JOUR, M)
    with pytest.raises(DateDansLePasse):
        reservations.reserver(session, emprunteur, objet, date(2029, 12, 31), date(2030, 2, 2), JOUR, M)
    # Then seules les deux notifications de la première réservation existent
    assert {l.reservation_id for l in _lignes(session)} == {reservee}
    assert len(_lignes(session)) == 2


def test_reserver_sans_instant_utilise_l_heure_courante(session, donnees):
    _, emprunteur, objet = donnees
    avant = datetime.now(UTC)
    reservations.reserver(session, emprunteur, objet, date(2030, 3, 1), date(2030, 3, 2), JOUR)
    assert all(avant <= l.next_attempt_at <= datetime.now(UTC) for l in _lignes(session))


# --- Prise, rédaction, succès (AC-4) ---


def test_prendre_pose_le_bail_et_compte_l_essai(session, reservee):
    prise = notifications.prendre(session, M)
    session.commit()
    ligne = session.get(EmailOutbox, prise.id)
    assert prise.essai == 1 and ligne.attempts == 1
    assert ligne.lease_until == M + notifications.BAIL
    # Ordre stable : la plus ancienne échéance, puis le plus petit identifiant
    assert prise.id == min(l.id for l in _lignes(session))


def test_rien_a_prendre(session, donnees):
    # Given aucune ligne ; Then rien
    assert notifications.prendre(session, M) is None


def test_ligne_pas_encore_due_non_prise(session, reservee):
    assert notifications.prendre(session, M - timedelta(seconds=1)) is None


def test_contenu_des_messages(session, reservee):
    # When les deux lignes sont prises et rédigées
    messages = {}
    for _ in range(2):
        prise = notifications.prendre(session, M)
        message = notifications.rediger(session, prise)
        messages[message.destinataire] = message
    # Then un message par partie, sujet fixe, objet, dates incluses, adresse de l'autre partie
    emprunteur, proprietaire = messages["emprunteur@exemple.org"], messages["proprio@exemple.org"]
    for message in (emprunteur, proprietaire):
        assert message.sujet == "Réservation confirmée — GearShare"
        assert "Perceuse" in message.corps and "du 10/01/2030 au 12/01/2030 inclus" in message.corps
    assert "Votre réservation est confirmée" in emprunteur.corps and "proprio@exemple.org" in emprunteur.corps
    assert "a été réservé" in proprietaire.corps and "emprunteur@exemple.org" in proprietaire.corps


def test_succes_marque_envoye(session, reservee):
    prise = notifications.prendre(session, M)
    assert notifications.enregistrer_succes(session, prise, M + timedelta(seconds=3)) is True
    ligne = session.get(EmailOutbox, prise.id)
    assert (ligne.status, ligne.sent_at, ligne.lease_until) == ("envoye", M + timedelta(seconds=3), None)
    # Une ligne envoyée n'est plus jamais reprise, même bien plus tard
    autre = notifications.prendre(session, M + timedelta(days=1))
    assert autre is not None and autre.id != prise.id
    assert notifications.prendre(session, M + timedelta(days=1)) is None


# --- Échecs (AC-5, AC-6) ---


def test_delais_croissants(session, reservee):
    # Given une seule ligne en jeu (l'autre est envoyée)
    notifications.enregistrer_succes(session, notifications.prendre(session, M), M)
    instant = M
    for essai, minutes in enumerate([1, 5, 15, 60], start=1):
        prise = notifications.prendre(session, instant)
        assert prise.essai == essai
        # When l'envoi échoue
        assert notifications.enregistrer_echec(session, prise, instant) is True
        ligne = session.get(EmailOutbox, prise.id)
        # Then en attente, sans bail, nouvel essai plus tard ; pas repris avant l'échéance
        assert (ligne.status, ligne.lease_until) == ("en_attente", None)
        assert ligne.next_attempt_at == instant + timedelta(minutes=minutes)
        assert notifications.prendre(session, ligne.next_attempt_at - timedelta(seconds=1)) is None
        instant = ligne.next_attempt_at


def test_echec_ne_touche_pas_la_reservation(session, reservee):
    prise = notifications.prendre(session, M)
    notifications.enregistrer_echec(session, prise, M)
    session.commit()
    assert session.get(Reservation, reservee) is not None


def test_abandon_apres_cinq_echecs(session, reservee, caplog):
    notifications.enregistrer_succes(session, notifications.prendre(session, M), M)
    instant = M
    for _ in range(4):
        prise = notifications.prendre(session, instant)
        notifications.enregistrer_echec(session, prise, instant)
        instant = session.get(EmailOutbox, prise.id).next_attempt_at
    prise = notifications.prendre(session, instant)
    assert prise.essai == 5
    # When le 5e essai échoue
    with caplog.at_level(logging.WARNING, logger="app.services.notifications"):
        notifications.enregistrer_echec(session, prise, instant)
    # Then abandon, journalisé avec l'identifiant seul (aucune adresse)
    ligne = session.get(EmailOutbox, prise.id)
    assert (ligne.status, ligne.lease_until, ligne.attempts) == ("abandonne", None, 5)
    assert f"notification {prise.id} abandonnée" in caplog.text
    assert "@" not in caplog.text
    assert notifications.prendre(session, instant + timedelta(days=1)) is None


def test_bail_expire_au_cinquieme_essai_abandonne(session, reservee, caplog):
    # Given une ligne à son 5e essai, dont le processus est mort (bail expiré, jamais enregistré)
    notifications.enregistrer_succes(session, notifications.prendre(session, M), M)
    [ligne] = [l for l in _lignes(session) if l.status == "en_attente"]
    ligne.attempts, ligne.lease_until = 5, M
    session.flush()
    # When la reprise cherche du travail ; Then la ligne est abandonnée, pas reprise une 6e fois
    with caplog.at_level(logging.WARNING, logger="app.services.notifications"):
        assert notifications.prendre(session, M + timedelta(seconds=1)) is None
    assert session.get(EmailOutbox, ligne.id).status == "abandonne"
    assert f"notification {ligne.id} abandonnée" in caplog.text


# --- Concurrence : bail durable, garde, SKIP LOCKED (AC-7, AC-8) ---


def test_bail_valide_empeche_une_seconde_prise(session, autre_session, reservee):
    # Given A a pris les deux lignes et validé ses baux (il envoie hors transaction)
    notifications.prendre(session, M)
    notifications.prendre(session, M)
    session.commit()
    # When B cherche du travail avant l'expiration ; Then rien
    assert notifications.prendre(autre_session, M + notifications.BAIL - timedelta(seconds=1)) is None


def test_bail_expire_reprise_et_garde(session, autre_session, reservee):
    # Given A a pris une ligne puis s'est figé (bail validé, jamais enregistré)
    prise_a = notifications.prendre(session, M)
    session.commit()
    # When le bail expire : B reprend la même ligne, essai suivant
    apres = M + notifications.BAIL
    prise_b = notifications.prendre(autre_session, apres)
    autre_session.commit()
    assert (prise_b.id, prise_b.essai) == (prise_a.id, 2)
    # Then A, réveillé, ne peut plus écrire son résultat (garde par numéro d'essai)
    assert notifications.enregistrer_succes(session, prise_a, apres) is False
    assert notifications.enregistrer_echec(session, prise_a, apres) is False
    session.commit()
    assert notifications.enregistrer_succes(autre_session, prise_b, apres) is True
    autre_session.commit()
    session.expire_all()
    ligne = session.get(EmailOutbox, prise_a.id)
    assert (ligne.status, ligne.attempts) == ("envoye", 2)


def test_ligne_verrouillee_sautee(session, autre_session, reservee):
    # Given A prend une ligne dans une transaction NON validée (verrou de ligne posé)
    prise_a = notifications.prendre(session, M)
    # When B cherche du travail ; Then il n'attend pas et prend l'autre ligne
    prise_b = notifications.prendre(autre_session, M)
    assert prise_b is not None and prise_b.id != prise_a.id
    # Et une troisième recherche ne trouve plus rien
    assert notifications.prendre(autre_session, M) is None


def test_prise_et_reservation_ne_se_bloquent_pas(session, autre_session, donnees, reservee):
    """Revue du plan, I1 : seule la ligne d'outbox est verrouillée, jamais l'objet ni la réservation."""
    _, emprunteur, objet = donnees
    # Given A réserve un autre créneau du même objet sans valider (réservation et outbox verrouillées)
    reservations.reserver(session, emprunteur, objet, date(2030, 2, 1), date(2030, 2, 2), JOUR, M)
    # When B prend une ligne de la réservation précédente ; Then sans attendre
    prise_b = notifications.prendre(autre_session, M)
    assert prise_b is not None
    # And A peut encore réserver le même objet pendant que la prise de B n'est pas validée
    reservations.reserver(session, emprunteur, objet, date(2030, 3, 1), date(2030, 3, 2), JOUR, M)
    session.commit()
    autre_session.commit()
