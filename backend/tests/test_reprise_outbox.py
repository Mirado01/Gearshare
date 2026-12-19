"""Reprise de l'outbox et tâche périodique (EVOL-002, étape 4 ; AC-4, AC-5, AC-9).

traiter_dus() est exercé de bout en bout sur la base de test, avec la vraie frontière transactionnelle
(session_scope) ; seul l'envoi SMTP est remplacé (fixture `messages`). L'heure est fixée.
"""

import logging
import threading
import time
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import courriel, reprise_outbox
from app.config import get_settings
from app.db import get_session_factory
from app.main import app
from app.models import EmailOutbox, Reservation
from app.services import items, reservations
from tests.comptes import inscrire_verifie

JOUR = date(2030, 1, 1)
M = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def reservee(session):
    proprietaire = inscrire_verifie(session, "proprio@exemple.org", "Mot-de-passe-42")
    emprunteur = inscrire_verifie(session, "emprunteur@exemple.org", "Mot-de-passe-42")
    objet = items.publier(session, proprietaire.id, "Perceuse", "Deux batteries.")
    reservation = reservations.reserver(session, emprunteur.id, objet.id, date(2030, 1, 10), date(2030, 1, 12), JOUR, M)
    session.commit()
    return reservation.id


def _etats(session) -> list[tuple[str, int, datetime]]:
    session.expire_all()
    return [(l.status, l.attempts, l.next_attempt_at) for l in session.scalars(select(EmailOutbox).order_by(EmailOutbox.id))]


def test_traiter_dus_envoie_et_marque(session, reservee, messages):
    # When la reprise passe
    traitees = reprise_outbox.traiter_dus(horloge=lambda: M)
    # Then deux e-mails, un par partie, et deux lignes envoyées
    assert traitees == 2
    assert sorted(m[0] for m in messages) == ["emprunteur@exemple.org", "proprio@exemple.org"]
    assert [e[:2] for e in _etats(session)] == [("envoye", 1), ("envoye", 1)]
    # Un second passage n'envoie rien de plus (pas de doublon)
    assert reprise_outbox.traiter_dus(horloge=lambda: M + timedelta(hours=1)) == 0
    assert len(messages) == 2


def test_echec_d_envoi_replanifie_sans_toucher_la_reservation(session, reservee, messages):
    # Given un serveur SMTP injoignable
    messages.echec = True
    # When la reprise passe ; Then la réservation est intacte, les lignes attendent 1 minute
    assert reprise_outbox.traiter_dus(horloge=lambda: M) == 2
    assert session.get(Reservation, reservee) is not None
    assert _etats(session) == [("en_attente", 1, M + timedelta(minutes=1))] * 2
    assert reprise_outbox.traiter_dus(horloge=lambda: M + timedelta(seconds=59)) == 0
    # When le serveur revient, à l'échéance ; Then les deux partent
    messages.echec = False
    assert reprise_outbox.traiter_dus(horloge=lambda: M + timedelta(minutes=1)) == 2
    assert [e[:2] for e in _etats(session)] == [("envoye", 2), ("envoye", 2)]


def test_exception_inattendue_comptee_comme_echec(session, reservee, monkeypatch, caplog):
    """Revue du plan, m2 : une erreur autre qu'EnvoiImpossible ne bloque pas la file."""
    def en_panne(destinataire, sujet, corps):
        raise RuntimeError(f"panne en écrivant à {destinataire}")

    monkeypatch.setattr(courriel, "envoyer_message", en_panne)
    with caplog.at_level(logging.WARNING):
        assert reprise_outbox.traiter_dus(horloge=lambda: M) == 2
    assert _etats(session) == [("en_attente", 1, M + timedelta(minutes=1))] * 2
    assert "RuntimeError" in caplog.text and "@" not in caplog.text


def test_maximum_par_passage(session, reservee, messages):
    assert reprise_outbox.traiter_dus(horloge=lambda: M, maximum=1) == 1
    assert len(messages) == 1


def test_passage_interrompu_quand_l_arret_est_demande(session, reservee, messages):
    """Revue du code, m2 : l'arrêt est consulté avant chaque ligne, pas seulement entre deux passages."""
    demandes = iter([True, False])
    assert reprise_outbox.traiter_dus(horloge=lambda: M, continuer=lambda: next(demandes)) == 1
    assert len(messages) == 1


# --- Tâche périodique (AC-9) ---


def test_tache_passe_au_demarrage_puis_periodiquement_et_s_arrete():
    appels = []
    trois = threading.Event()

    def passage():
        appels.append(1)
        if len(appels) >= 3:
            trois.set()

    tache = reprise_outbox.TacheDeReprise(0.01, passage)
    tache.demarrer()
    assert trois.wait(2)
    tache.arreter()
    assert not tache.en_cours
    nombre = len(appels)
    time.sleep(0.05)  # 5 intervalles : aucun passage après l'arrêt
    assert len(appels) == nombre


def test_tache_continue_apres_une_erreur(caplog):
    appels = []
    deux = threading.Event()

    def passage():
        appels.append(1)
        if len(appels) == 1:
            raise RuntimeError("base indisponible")
        deux.set()

    tache = reprise_outbox.TacheDeReprise(0.01, passage)
    with caplog.at_level(logging.ERROR, logger="app.reprise_outbox"):
        tache.demarrer()
        assert deux.wait(2)
        tache.arreter()
    assert "RuntimeError" in caplog.text


@pytest.fixture
def configuration_relue():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _fils_de_reprise() -> list[threading.Thread]:
    return [f for f in threading.enumerate() if f.name == reprise_outbox.NOM_DU_FIL]


def test_application_demarre_et_arrete_la_tache(monkeypatch, configuration_relue):
    # Given la tâche activée, avec un passage témoin
    monkeypatch.setenv("OUTBOX_ENABLED", "true")
    passe = threading.Event()
    monkeypatch.setattr(reprise_outbox, "traiter_dus", lambda **_: passe.set())
    # When l'application démarre ; Then la tâche passe aussitôt ; à l'arrêt, le fil est terminé
    with TestClient(app):
        assert passe.wait(2)
        assert len(_fils_de_reprise()) == 1
    assert _fils_de_reprise() == []


def test_application_sans_tache_si_desactivee(monkeypatch, configuration_relue):
    monkeypatch.setenv("OUTBOX_ENABLED", "false")
    with TestClient(app):
        assert _fils_de_reprise() == []
