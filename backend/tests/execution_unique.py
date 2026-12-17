"""Verrou d'exécution unique des tests sur la base de test (correctif fix/tests-execution-unique).

Toutes les sessions pytest partagent ``gearshare_test``, que chaque test vide (TRUNCATE ... RESTART
IDENTITY). Deux sessions simultanées se détruisent donc mutuellement leurs données. Chaque session
prend un verrou consultatif PostgreSQL de niveau SESSION, sur une connexion dédiée gardée ouverte
jusqu'à la fin : une seconde session ne l'obtient pas et s'arrête avant le premier test.

Libération : à la fermeture de la connexion (fin normale, échec, Ctrl-C) ; si le processus est tué,
PostgreSQL ferme la connexion perdue et libère le verrou lui-même. Aucun verrou ne peut rester.
"""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection
from sqlalchemy.pool import NullPool

# Clé fixe, propre aux tests de GearShare (aucun autre usage des verrous consultatifs dans le projet).
CLE_VERROU_TESTS = 4_717_001

MESSAGE_VERROU_PRIS = (
    "Une autre exécution des tests utilise déjà la base de test : attendez qu'elle se termine, "
    "puis relancez (une seule exécution à la fois, voir doc/runbook.md)."
)


def prendre_le_verrou(url_test: str) -> Connection | None:
    """Connexion qui détient le verrou, ou None si une autre session le détient déjà."""
    # NullPool : fermer la connexion ferme vraiment la session PostgreSQL, donc libère le verrou.
    # AUTOCOMMIT : la connexion ne reste pas « idle in transaction » pendant toute la suite.
    moteur = create_engine(url_test, poolclass=NullPool, isolation_level="AUTOCOMMIT")
    connexion = moteur.connect()
    try:
        obtenu = connexion.execute(
            text("SELECT pg_try_advisory_lock(:cle)"), {"cle": CLE_VERROU_TESTS}
        ).scalar_one()
    except Exception:
        connexion.close()
        raise
    if not obtenu:
        connexion.close()
        return None
    return connexion
