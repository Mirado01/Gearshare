"""Repository et service des objets (FEATURE-002, étape 2 ; AC-1 et AC-6, partie métier ;
FEATURE-003, étape 1 : recherche).

Base de test réelle, sans couche HTTP.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.models import Item
from app.services import items
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié


def test_publier_enregistre_l_objet_du_proprietaire(session):
    # Given un compte existant
    proprietaire = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")

    # When il publie un objet
    objet = items.publier(session, proprietaire.id, "Perceuse", "Avec deux batteries.")
    session.commit()

    # Then l'objet est enregistré, avec un identifiant, une date et ce propriétaire
    assert objet.id is not None and objet.created_at is not None
    relu = session.get(Item, objet.id)
    assert (relu.owner_id, relu.title, relu.description) == (proprietaire.id, "Perceuse", "Avec deux batteries.")
    assert session.scalar(select(func.count()).select_from(Item)) == 1


def test_obtenir_renvoie_l_objet_ou_none(session):
    # Given un objet publié
    proprietaire = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")
    objet = items.publier(session, proprietaire.id, "Tente", "Deux places.")

    # When / Then on le retrouve par son identifiant ; un identifiant inconnu donne None
    assert items.obtenir(session, objet.id) is objet
    assert items.obtenir(session, objet.id + 1) is None


# --- Recherche (FEATURE-003, étape 1 ; AC-1, AC-2, AC-3, AC-5) ---

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def _objet(session, proprietaire_id, titre, description="Sans détail.", jours=0):
    """Objet inséré avec une date EXPLICITE : dans une même transaction, now() est constant et ne
    distinguerait pas le tri par date du tri par identifiant (revue du plan, I1)."""
    objet = Item(owner_id=proprietaire_id, title=titre, description=description, created_at=T0 + timedelta(days=jours))
    session.add(objet)
    session.flush()
    return objet


def _titres(objets):
    return [o.title for o in objets]


def test_rechercher_par_titre_ou_description_sans_casse(session):
    # Given des objets dont le mot cherché est dans le titre, dans la description, ou absent
    p = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")
    _objet(session, p.id, "Perceuse sans fil", jours=1)
    _objet(session, p.id, "Caisse à outils", "Contient une PERCEUSE.", jours=2)
    _objet(session, p.id, "Tente", "Deux places.", jours=3)
    # When / Then la recherche trouve le titre et la description, sans tenir compte de la casse
    assert _titres(items.rechercher(session, "perceuse", 20, 0)) == ["Caisse à outils", "Perceuse sans fil"]


def test_rechercher_sans_texte_renvoie_tout_du_plus_recent(session):
    # Given des objets dont l'ordre des dates CONTREDIT l'ordre d'insertion (donc des id),
    # et deux objets de même date
    p = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")
    _objet(session, p.id, "le plus récent", jours=10)
    _objet(session, p.id, "le plus ancien", jours=1)
    _objet(session, p.id, "même date, id plus petit", jours=5)
    _objet(session, p.id, "même date, id plus grand", jours=5)
    attendu = ["le plus récent", "même date, id plus grand", "même date, id plus petit", "le plus ancien"]
    # When / Then sans texte (None ou vide), tout, du plus récent au plus ancien, id décroissant à date égale
    assert _titres(items.rechercher(session, None, 20, 0)) == attendu
    assert _titres(items.rechercher(session, "", 20, 0)) == attendu
    # And limite et décalage découpent ce même ordre
    assert _titres(items.rechercher(session, None, 2, 1)) == attendu[1:3]


def test_rechercher_jokers_pris_litteralement(session):
    # Given des objets dont un seul contient « 50% » et un seul « a_b »
    p = inscrire_verifie(session, "p@exemple.org", "Mot-de-passe-42")
    _objet(session, p.id, "Remise 50% sur la caution", jours=1)
    _objet(session, p.id, "Rallonge 500 W", jours=2)
    _objet(session, p.id, "Câble a_b", jours=3)
    _objet(session, p.id, "Câble axb", jours=4)
    # When / Then % et _ sont des caractères ordinaires, pas des jokers SQL (AC-5)
    assert _titres(items.rechercher(session, "50%", 20, 0)) == ["Remise 50% sur la caution"]
    assert _titres(items.rechercher(session, "a_b", 20, 0)) == ["Câble a_b"]
    assert _titres(items.rechercher(session, "%", 20, 0)) == ["Remise 50% sur la caution"]
