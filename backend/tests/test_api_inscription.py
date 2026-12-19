"""POST /users : inscription (FEATURE-001, étape 3a ; AC-1, AC-2, AC-3)."""

import pytest
from sqlalchemy import func, select

from app.models import User

MOT_DE_PASSE = "Mot-de-passe-42"


def _nombre_de_comptes(engine) -> int:
    with engine.connect() as connexion:
        return connexion.scalar(select(func.count()).select_from(User))


def test_inscription_renvoie_201_sans_hache(client, engine):
    # Given aucun compte
    # When un visiteur s'inscrit
    reponse = client.post("/users", json={"email": "a@exemple.org", "password": MOT_DE_PASSE})

    # Then 201, l'identifiant et l'e-mail, jamais le mot de passe ni le haché (AC-1)
    assert reponse.status_code == 201
    corps = reponse.json()
    assert set(corps) == {"id", "email", "has_avatar"}  # EVOL-004 : indicateur de photo de profil (revue, I4)
    assert corps["email"] == "a@exemple.org" and corps["has_avatar"] is False
    assert MOT_DE_PASSE not in reponse.text and "argon2" not in reponse.text
    assert _nombre_de_comptes(engine) == 1


@pytest.mark.parametrize("doublon", ["etudiant@exemple.org", "Etudiant@Exemple.ORG"], ids=["meme_casse", "autre_casse"])
def test_inscription_email_deja_utilise_renvoie_409(client, engine, compte, doublon):
    # Given un compte existant (fixture compte)
    # When un visiteur s'inscrit avec la même adresse, quelle que soit la casse
    reponse = client.post("/users", json={"email": doublon, "password": MOT_DE_PASSE})

    # Then 409, et toujours un seul compte (AC-2)
    assert reponse.status_code == 409
    assert reponse.json() == {"detail": "Adresse e-mail déjà utilisée"}
    assert _nombre_de_comptes(engine) == 1


@pytest.mark.parametrize(
    "corps",
    [
        {"password": MOT_DE_PASSE},
        {"email": "a@exemple.org"},
        {"email": "pas-un-email", "password": MOT_DE_PASSE},
        {"email": "Nom <a@exemple.org>", "password": MOT_DE_PASSE},
        {"email": "a@exemple.org", "password": "x" * 7},
        {"email": "a@exemple.org", "password": "x" * 129},
    ],
    ids=["email_absent", "mot_de_passe_absent", "email_mal_forme", "email_avec_nom", "7_caracteres", "129_caracteres"],
)
def test_inscription_invalide_renvoie_422(client, engine, corps):
    # Given des données invalides
    # When un visiteur s'inscrit
    reponse = client.post("/users", json=corps)
    # Then 422 et aucun compte créé (AC-3)
    assert reponse.status_code == 422
    assert _nombre_de_comptes(engine) == 0


@pytest.mark.parametrize("longueur", [8, 128])
def test_inscription_mot_de_passe_aux_limites_est_acceptee(client, longueur):
    # Given un mot de passe de longueur limite (Q4)
    # When / Then l'inscription réussit (AC-3)
    reponse = client.post("/users", json={"email": f"l{longueur}@exemple.org", "password": "x" * longueur})
    assert reponse.status_code == 201
