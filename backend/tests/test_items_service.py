"""Repository et service des objets (FEATURE-002, étape 2 ; AC-1 et AC-6, partie métier).

Base de test réelle, sans couche HTTP.
"""

from sqlalchemy import func, select

from app.models import Item
from app.services import accounts, items


def test_publier_enregistre_l_objet_du_proprietaire(session):
    # Given un compte existant
    proprietaire = accounts.inscrire(session, "p@exemple.org", "Mot-de-passe-42")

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
    proprietaire = accounts.inscrire(session, "p@exemple.org", "Mot-de-passe-42")
    objet = items.publier(session, proprietaire.id, "Tente", "Deux places.")

    # When / Then on le retrouve par son identifiant ; un identifiant inconnu donne None
    assert items.obtenir(session, objet.id) is objet
    assert items.obtenir(session, objet.id + 1) is None
