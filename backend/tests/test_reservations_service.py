"""Repository et service des réservations (FEATURE-004, étape 2 ; AC-1 à AC-5, AC-7).

Base de test réelle, sans HTTP. « Aujourd'hui » est passé en paramètre : aucune date ne dépend de
l'horloge réelle (revue du plan, I1).
"""

import threading
import time
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.db import get_session_factory
from app.models import Reservation
from app.repositories import reservations as depot
from app.services import items, reservations
from app.services.exceptions import CreneauIndisponible, DateDansLePasse, ObjetIntrouvable, PropreObjet
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

AUJOURD_HUI = date(2030, 1, 1)


def _j(n: int) -> date:
    return AUJOURD_HUI + timedelta(days=n)


@pytest.fixture
def donnees(session):
    """(propriétaire, emprunteur, objet), validés : les tests de concurrence ouvrent d'autres sessions."""
    proprietaire = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")
    emprunteur = inscrire_verifie(session, "e@exemple.org", "Mot-de-passe-42")
    objet = items.publier(session, proprietaire.id, "Perceuse", "Deux batteries.")
    session.commit()
    return proprietaire.id, emprunteur.id, objet.id


def _nombre(session) -> int:
    return session.scalar(select(func.count()).select_from(Reservation))


def test_aujourd_hui_est_la_date_de_paris():
    # Given 23 h 30 UTC le 31 décembre, soit 0 h 30 le 1er janvier à Paris (D4 ; revue du plan, I1)
    assert reservations.aujourd_hui(datetime(2026, 12, 31, 23, 30, tzinfo=UTC)) == date(2027, 1, 1)
    # And en été (UTC+2) : 22 h 30 UTC le 30 juin = 0 h 30 le 1er juillet
    assert reservations.aujourd_hui(datetime(2027, 6, 30, 22, 30, tzinfo=UTC)) == date(2027, 7, 1)


def test_reserver_enregistre_la_reservation(session, donnees):
    _, emprunteur, objet = donnees
    reservation = reservations.reserver(session, emprunteur, objet, _j(10), _j(12), AUJOURD_HUI)
    session.commit()
    relue = session.get(Reservation, reservation.id)
    assert (relue.item_id, relue.borrower_id, relue.start_date, relue.end_date) == (objet, emprunteur, _j(10), _j(12))
    assert relue.created_at is not None


def test_reserver_conflit_leve_creneau_indisponible_et_session_utilisable(session, donnees):
    # Given l'objet réservé du jour 10 au jour 12
    _, emprunteur, objet = donnees
    reservations.reserver(session, emprunteur, objet, _j(10), _j(12), AUJOURD_HUI)
    # When une réservation partage le jour 12
    with pytest.raises(CreneauIndisponible):
        reservations.reserver(session, emprunteur, objet, _j(12), _j(14), AUJOURD_HUI)
    # Then la session reste utilisable (point de sauvegarde) : la première réservation est validée
    session.commit()
    assert _nombre(session) == 1


def test_reserver_son_propre_objet_refuse(session, donnees):
    proprietaire, _, objet = donnees
    with pytest.raises(PropreObjet):
        reservations.reserver(session, proprietaire, objet, _j(1), _j(2), AUJOURD_HUI)
    assert _nombre(session) == 0


def test_reserver_objet_absent(session, donnees):
    _, emprunteur, objet = donnees
    with pytest.raises(ObjetIntrouvable):
        reservations.reserver(session, emprunteur, objet + 1000, _j(1), _j(2), AUJOURD_HUI)


def test_reserver_dans_le_passe_refuse_aujourd_hui_accepte(session, donnees):
    _, emprunteur, objet = donnees
    # Hier : refusé
    with pytest.raises(DateDansLePasse):
        reservations.reserver(session, emprunteur, objet, _j(-1), _j(3), AUJOURD_HUI)
    # Aujourd'hui, sur un seul jour : accepté
    reservations.reserver(session, emprunteur, objet, AUJOURD_HUI, AUJOURD_HUI, AUJOURD_HUI)
    assert _nombre(session) == 1


def test_periodes_a_venir_triees_sans_les_terminees(session, donnees):
    # Given des réservations terminée hier, se terminant aujourd'hui, et à venir (insérées dans le désordre)
    _, emprunteur, objet = donnees
    for debut, fin in [(_j(20), _j(21)), (_j(-6), _j(-4)), (_j(5), _j(6)), (_j(-2), _j(0))]:
        depot.creer(session, objet, emprunteur, debut, fin)
    # When / Then seules celles qui ne sont pas terminées (fin >= aujourd'hui), par date de début
    periodes = reservations.periodes(session, objet, AUJOURD_HUI)
    assert [(p.start_date, p.end_date) for p in periodes] == [(_j(-2), _j(0)), (_j(5), _j(6)), (_j(20), _j(21))]
    # And un objet absent lève ObjetIntrouvable ; un objet sans réservation donne une liste vide
    with pytest.raises(ObjetIntrouvable):
        reservations.periodes(session, objet + 1000, AUJOURD_HUI)
    autre = items.publier(session, donnees[0], "Tente", "Deux places.")
    assert reservations.periodes(session, autre.id, AUJOURD_HUI) == []


def test_cle_etrangere_violee_remonte_telle_quelle(session, donnees):
    # Une violation qui n'est PAS celle du créneau n'est pas déguisée en CreneauDejaPris (revue du plan, m6)
    _, _, objet = donnees
    with pytest.raises(IntegrityError) as erreur:
        depot.creer(session, objet, 999_999, _j(1), _j(2))
    assert erreur.value.orig.sqlstate == "23503"


def test_reservations_simultanees_une_seule_reussit(donnees, engine):
    """Deux transactions concurrentes sur le même créneau (AC-2 ; revue du plan, I2).

    A réserve et garde sa transaction ouverte ; B demande les mêmes jours et attend sur l'index de la
    contrainte d'exclusion ; A valide ; B reçoit alors CreneauIndisponible, et sa session reste utilisable.
    """
    _, emprunteur, objet = donnees
    fabrique = get_session_factory()
    session_a, session_b = fabrique(), fabrique()
    resultat: dict = {}

    def demande_b():
        try:
            reservations.reserver(session_b, emprunteur, objet, _j(11), _j(13), AUJOURD_HUI)
            resultat["b"] = "réservée"
        except CreneauIndisponible:
            resultat["b"] = "créneau indisponible"
            session_b.commit()  # la session reste utilisable après le refus
        except Exception as exc:  # noqa: BLE001 - rapporté par l'assertion ci-dessous
            resultat["b"] = repr(exc)

    try:
        reservations.reserver(session_a, emprunteur, objet, _j(10), _j(12), AUJOURD_HUI)
        fil = threading.Thread(target=demande_b)
        fil.start()
        # B attend bien un verrou tenu par A (condition OBSERVÉE, pas une durée : revue de la PR, m1).
        # Une lecture par transaction : dans une même transaction, pg_stat_activity est figé.
        attente_observee = False
        limite = time.monotonic() + 5
        while time.monotonic() < limite and not attente_observee:
            with engine.connect() as observateur:
                attente_observee = observateur.execute(text(
                    "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()"
                )).scalar_one() == 1
            if not attente_observee:
                time.sleep(0.05)
        assert attente_observee, f"B n'a pas attendu le verrou de A : {resultat}"
        session_a.commit()
        fil.join(timeout=10)
        assert not fil.is_alive(), "B est resté bloqué"
        assert resultat["b"] == "créneau indisponible"
        with fabrique() as lecture:
            assert _nombre(lecture) == 1
    finally:
        session_a.close()
        session_b.close()
