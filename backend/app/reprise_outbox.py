"""Reprise de l'outbox : envoi des notifications dues par une tâche de fond (EVOL-002 ; ADR-011).

Module d'infrastructure, comme app/db.py : il enchaîne, pour chaque ligne, des transactions COURTES
qui passent toutes par db.session_scope (la seule frontière transactionnelle ; revue du plan, m1) :
  1. prendre : bail posé et validé (verrou de ligne, SKIP LOCKED) ;
  2. rédiger : lecture du contenu, sans verrou ;
  3. envoi SMTP, HORS transaction ;
  4. enregistrer le succès ou l'échec (garde par numéro d'essai).
Toute exception pendant 2 ou 3 compte comme un échec (revue du plan, m2) : une ligne défectueuse ne
bloque pas la file. Si 4 échoue (base perdue après l'envoi), la ligne sera renvoyée à l'expiration du
bail : garantie « au moins une fois », décidée par l'équipe.
Les journaux ne citent que l'identifiant de la ligne et le type de l'erreur : jamais une adresse ni
le texte d'une erreur (qui peut citer le message).

La tâche (TacheDeReprise) est un fil démon démarré par le lifespan de app/main.py si OUTBOX_ENABLED.
Plusieurs processus ou instances peuvent tourner en même temps : le bail suffit (plan, T2 et T3).
"""

import contextlib
import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from app import courriel
from app.db import get_session_factory, session_scope
from app.services import notifications

journal = logging.getLogger(__name__)

MAX_PAR_PASSAGE = 50
# Arrêt : un échange SMTP en cours dure au plus 6 × 2 s (app/courriel.py), d'où 15 s (revue du plan, m4).
# Le passage s'interrompt avant la ligne suivante ; Compose accorde 20 s (stop_grace_period, revue du code, m2).
DELAI_ARRET_S = 15
NOM_DU_FIL = "reprise-outbox"

_transaction = contextlib.contextmanager(session_scope)


def _maintenant() -> datetime:
    return datetime.now(UTC)


def traiter_un(factory: sessionmaker[Session], horloge: Callable[[], datetime] = _maintenant) -> bool:
    """Traite la prochaine ligne due ; faux s'il n'y en a aucune."""
    with _transaction(factory) as session:
        prise = notifications.prendre(session, horloge())
    if prise is None:
        return False
    try:
        with _transaction(factory) as session:
            message = notifications.rediger(session, prise)
        courriel.envoyer_message(message.destinataire, message.sujet, message.corps)
    except Exception as erreur:  # EnvoiImpossible attendu ; toute autre erreur compte aussi comme un échec
        journal.warning("notification %d : envoi impossible à l'essai %d (%s)", prise.id, prise.essai, type(erreur).__name__)
        with _transaction(factory) as session:
            notifications.enregistrer_echec(session, prise, horloge())
    else:
        with _transaction(factory) as session:
            notifications.enregistrer_succes(session, prise, horloge())
    return True


def traiter_dus(
    factory: sessionmaker[Session] | None = None,
    horloge: Callable[[], datetime] = _maintenant,
    maximum: int = MAX_PAR_PASSAGE,
    continuer: Callable[[], bool] = lambda: True,
) -> int:
    """Un passage : au plus `maximum` lignes dues ; renvoie le nombre de lignes traitées. `continuer` est
    consulté avant chaque ligne : un arrêt demandé interrompt le passage (revue du code, m2)."""
    factory = factory or get_session_factory()
    traitees = 0
    while traitees < maximum and continuer() and traiter_un(factory, horloge):
        traitees += 1
    return traitees


class TacheDeReprise:
    """Fil de fond : un passage au démarrage, puis toutes les `intervalle_s` secondes (AC-9)."""

    def __init__(self, intervalle_s: float, passage: Callable[[], object] | None = None) -> None:
        self._intervalle_s = intervalle_s
        # Résolu à chaque passage (et non à la définition) : les tests remplacent traiter_dus.
        self._arret = threading.Event()
        self._passage = passage or (lambda: traiter_dus(continuer=lambda: not self._arret.is_set()))
        self._fil = threading.Thread(target=self._boucle, name=NOM_DU_FIL, daemon=True)

    def _boucle(self) -> None:
        while True:
            try:
                self._passage()
            except Exception as erreur:  # base ou SMTP indisponible : on réessaie au passage suivant
                journal.error("passage de la reprise de l'outbox en échec (%s)", type(erreur).__name__)
            if self._arret.wait(self._intervalle_s):
                return

    @property
    def en_cours(self) -> bool:
        return self._fil.is_alive()

    def demarrer(self) -> None:
        self._fil.start()

    def arreter(self, delai_s: float = DELAI_ARRET_S) -> None:
        self._arret.set()
        self._fil.join(delai_s)
