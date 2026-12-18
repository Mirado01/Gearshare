"""Repository et service de l'historique (FEATURE-005, étape 1 ; AC-1 à AC-5, AC-8).

Base de test réelle, sans HTTP. « Aujourd'hui » est passé en paramètre. Les réservations passées
sont créées par le service avec un jour de création antérieur : aucune écriture SQL directe
(revue du plan, m6).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import event

from app.repositories import reservations as depot
from app.services import items, reservations, reviews
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

AUJOURD_HUI = date(2030, 6, 15)
JOUR_DE_CREATION = AUJOURD_HUI - timedelta(days=100)


def _j(n: int) -> date:
    return AUJOURD_HUI + timedelta(days=n)


@pytest.fixture
def trio(session):
    """Trois étudiants A, B, C. B possède b1 et b2, A possède a1, C possède c1."""
    comptes = {nom: inscrire_verifie(session, f"{nom}@exemple.org", "Mot-de-passe-42") for nom in "abc"}
    objets = {
        "b1": items.publier(session, comptes["b"].id, "Perceuse", "Deux batteries."),
        "b2": items.publier(session, comptes["b"].id, "Tente", "Quatre places."),
        "a1": items.publier(session, comptes["a"].id, "Vélo", "Taille M."),
        "c1": items.publier(session, comptes["c"].id, "Projecteur", "HDMI."),
    }
    session.commit()
    return {nom: c.id for nom, c in comptes.items()}, {nom: o.id for nom, o in objets.items()}


def _reserver(session, emprunteur: int, objet: int, debut: int, fin: int) -> int:
    reservation = reservations.reserver(session, emprunteur, objet, _j(debut), _j(fin), JOUR_DE_CREATION)
    session.commit()
    return reservation.id


@pytest.mark.parametrize(
    ("debut", "fin", "attendu"),
    [
        pytest.param(1, 3, "a_venir", id="debut_demain"),
        pytest.param(0, 2, "en_cours", id="debut_aujourd_hui"),
        pytest.param(-3, 0, "en_cours", id="fin_aujourd_hui"),
        pytest.param(0, 0, "en_cours", id="un_seul_jour_aujourd_hui"),
        pytest.param(-3, -1, "terminee", id="fin_hier"),
    ],
)
def test_statut_selon_les_dates(debut, fin, attendu):
    # Given une période (jours inclus) ; When on calcule son statut au jour de référence ; Then (AC-3)
    assert reservations.statut(_j(debut), _j(fin), AUJOURD_HUI) == attendu


def test_emprunts_seulement_ceux_du_compte_avec_le_proprietaire(session, trio):
    # Given A emprunte la perceuse de B, et C emprunte le vélo de A
    comptes, objets = trio
    r_a = _reserver(session, comptes["a"], objets["b1"], 2, 4)
    _reserver(session, comptes["c"], objets["a1"], 2, 4)

    # When on lit les emprunts de A
    emprunts = reservations.emprunts(session, comptes["a"], AUJOURD_HUI)

    # Then seule la réservation de A, avec l'objet et l'e-mail du PROPRIÉTAIRE (B)
    assert [(e.id, e.item_id, e.item_title, e.start_date, e.end_date, e.autre_email, e.statut) for e in emprunts] == [
        (r_a, objets["b1"], "Perceuse", _j(2), _j(4), "b@exemple.org", "a_venir")
    ]


def test_prets_seulement_sur_ses_objets_avec_l_emprunteur(session, trio):
    # Given A emprunte la perceuse de B, et C emprunte le vélo de A
    comptes, objets = trio
    r_a = _reserver(session, comptes["a"], objets["b1"], -5, -2)
    r_c = _reserver(session, comptes["c"], objets["a1"], -1, 1)

    # When / Then : les prêts de B montrent A, ceux de A montrent C, ceux de C sont vides
    prets_b = reservations.prets(session, comptes["b"], AUJOURD_HUI)
    assert [(p.id, p.item_title, p.autre_email, p.statut) for p in prets_b] == [(r_a, "Perceuse", "a@exemple.org", "terminee")]
    prets_a = reservations.prets(session, comptes["a"], AUJOURD_HUI)
    assert [(p.id, p.item_title, p.autre_email, p.statut) for p in prets_a] == [(r_c, "Vélo", "c@exemple.org", "en_cours")]
    assert reservations.prets(session, comptes["c"], AUJOURD_HUI) == []


def test_ordre_par_statut_puis_date(session, trio):
    # Given des emprunts de A sur plusieurs objets (revue du plan, I1) :
    comptes, objets = trio
    a = comptes["a"]
    en_cours = _reserver(session, a, objets["b1"], -9, 21)  # en cours, sur b1
    terminee_recente = _reserver(session, a, objets["b2"], -5, -4)  # terminée, sur b2, commence APRÈS en_cours
    a_venir_loin = _reserver(session, a, objets["c1"], 10, 11)
    a_venir_proche = _reserver(session, a, objets["b2"], 2, 3)
    meme_debut_1 = _reserver(session, a, objets["c1"], -20, -20)  # deux terminées, même début,
    meme_debut_2 = _reserver(session, a, objets["b2"], -20, -19)  # sur deux objets : id décroissant
    ancienne = _reserver(session, a, objets["b1"], -30, -29)

    # When on lit ses emprunts
    ordre = [e.id for e in reservations.emprunts(session, a, AUJOURD_HUI)]

    # Then en cours, puis à venir (du plus proche), puis terminées (du plus récent ; à début égal, id décroissant)
    assert ordre == [en_cours, a_venir_proche, a_venir_loin, terminee_recente, meme_debut_2, meme_debut_1, ancienne]


def test_une_seule_requete_par_liste(session, engine, trio):
    # Given A emprunte à B et à C ; B prête à A et à C (deux objets, deux propriétaires, deux emprunteurs)
    comptes, objets = trio
    _reserver(session, comptes["a"], objets["b1"], 1, 2)
    _reserver(session, comptes["a"], objets["c1"], 1, 2)
    _reserver(session, comptes["c"], objets["b2"], 1, 2)
    # And un emprunt terminé de A avec avis (FEATURE-006, AC-8 : la jointure des avis ne coûte aucune requête)
    reviews.deposer(session, comptes["a"], _reserver(session, comptes["a"], objets["b2"], -3, -2), 5, None, AUJOURD_HUI)
    session.commit()
    session.expire_all()  # aucun objet en mémoire : un chargement paresseux serait une requête de plus
    requetes = []

    def compter(*_):
        requetes.append(1)

    event.listen(engine, "before_cursor_execute", compter)
    try:
        # When on lit chaque liste en accédant à tous les champs (revue du plan, I2)
        for lire, compte, nombre in ((depot.emprunts_de, comptes["a"], 3), (depot.prets_de, comptes["b"], 3)):
            requetes.clear()
            lignes = lire(session, compte)
            assert len(lignes) == nombre
            assert all(ligne.item_title and ligne.autre_email for ligne in lignes)
            if lire is depot.emprunts_de:
                assert sorted(ligne.avis_depose for ligne in lignes) == [False, False, True]
            # Then une seule requête SQL, quel que soit le nombre d'objets et d'autres parties (AC-8)
            assert len(requetes) == 1
    finally:
        event.remove(engine, "before_cursor_execute", compter)


def test_historiques_vides(session, trio):
    # Given C n'a rien emprunté et personne n'a réservé son objet ; When / Then : listes vides (AC-5)
    comptes, _ = trio
    assert reservations.emprunts(session, comptes["c"], AUJOURD_HUI) == []
    assert reservations.prets(session, comptes["c"], AUJOURD_HUI) == []


# --- FEATURE-006 : indicateurs d'avis des emprunts (étape 2b ; AC-8) ---


def test_indicateurs_d_avis_des_emprunts(session, trio):
    # Given trois emprunts de A : terminé sans avis, terminé avec avis, en cours ; et un prêt de A à C
    comptes, objets = trio
    sans_avis = _reserver(session, comptes["a"], objets["b1"], -5, -4)
    avec_avis = _reserver(session, comptes["a"], objets["b2"], -5, -4)
    en_cours = _reserver(session, comptes["a"], objets["c1"], -1, 0)
    _reserver(session, comptes["c"], objets["a1"], -5, -4)
    reviews.deposer(session, comptes["a"], avec_avis, 4, None, AUJOURD_HUI)
    session.commit()

    # When on lit les emprunts de A
    emprunts = {e.id: (e.has_review, e.can_review) for e in reservations.emprunts(session, comptes["a"], AUJOURD_HUI)}

    # Then : avis possible seulement pour l'emprunt terminé sans avis ; « déposé » pour celui qui en a un
    assert emprunts == {sans_avis: (False, True), avec_avis: (True, False), en_cours: (False, False)}
    # And les prêts ne portent pas ces indicateurs (revue du plan, m2)
    pret = reservations.prets(session, comptes["a"], AUJOURD_HUI)[0]
    assert not hasattr(pret, "has_review") and not hasattr(pret, "can_review")
