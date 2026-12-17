"""Une seule exécution des tests à la fois sur la base de test (correctif fix/tests-execution-unique).

Deux sessions pytest simultanées sur ``gearshare_test`` se vident mutuellement les tables :
faux ``EmailDejaUtilise``, 401 et résultats incorrects (constaté le 2026-12-17, voir le journal).
La session prend donc un verrou consultatif PostgreSQL (fixture ``execution_unique``) ; ce test
vérifie qu'une seconde connexion ne peut pas l'obtenir tant que la session le détient. Aucun mock.
"""

import os

from tests.execution_unique import prendre_le_verrou


def test_une_seconde_connexion_n_obtient_pas_le_verrou(execution_unique):
    # Given la session de tests en cours, qui détient le verrou sur sa propre connexion
    assert not execution_unique.closed

    # When une seconde connexion tente de le prendre (comme le ferait une seconde exécution)
    seconde = prendre_le_verrou(os.environ["TEST_DATABASE_URL"])

    # Then elle ne l'obtient pas : la seconde exécution s'arrêterait aussitôt
    assert seconde is None
