"""Repository et service des comptes (FEATURE-001, étape 2 ; AC-1, 2, 4, 5, 6 partie métier ; AC-9).

Base de test réelle (pas de mock de ce qu'on vérifie) ; aucune couche HTTP.
Domaines ordinaires (exemple.org) : email-validator refuse les domaines réservés (revue du plan, m14).
"""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DataError, IntegrityError

from app.models import User
from app.repositories import users as depot
from app.repositories.exceptions import EmailDejaPris
from app.security.passwords import HacheIllisible, verify_password
from app.services import accounts
from app.services.exceptions import EmailDejaUtilise, IdentifiantsInvalides
from tests.comptes import inscrire_verifie  # EVOL-001 : authentification = compte vérifié

EMAIL = "a@exemple.org"
MOT_DE_PASSE = "Mot-de-passe-42"


def _nombre_de_comptes(session) -> int:
    return session.scalar(select(func.count()).select_from(User))


# --- Inscription (AC-1, AC-2) ---


def test_inscrire_cree_un_compte_avec_hache_argon2(session):
    # Given aucun compte
    # When un étudiant s'inscrit
    compte = accounts.inscrire(session, EMAIL, MOT_DE_PASSE)

    # Then un compte avec un identifiant, et un haché argon2 qui n'est pas le mot de passe (AC-1)
    assert compte.id is not None
    assert compte.email == EMAIL
    assert compte.password_hash.startswith("$argon2id$")
    assert MOT_DE_PASSE not in compte.password_hash
    assert verify_password(MOT_DE_PASSE, compte.password_hash) is True


@pytest.mark.parametrize("doublon", ["a@exemple.org", "A@Exemple.ORG"], ids=["meme_casse", "autre_casse"])
def test_inscrire_email_deja_utilise_sans_casse(session, doublon):
    # Given un compte existant
    premier = accounts.inscrire(session, EMAIL, MOT_DE_PASSE)

    # When une seconde inscription utilise la même adresse, quelle que soit la casse
    with pytest.raises(EmailDejaUtilise) as erreur:
        accounts.inscrire(session, doublon, "Autre-mot-de-passe")

    # Then l'exception métier, issue de l'exception neutre du repository (revue du plan, I2)
    assert isinstance(erreur.value.__cause__, EmailDejaPris)
    # Then la session reste utilisable, le premier compte est conservé, et la transaction se valide
    # (point de sauvegarde ; revue du plan, I3 : sans lui, commit lèverait PendingRollbackError)
    session.commit()
    assert _nombre_de_comptes(session) == 1
    assert depot.par_id(session, premier.id).email == EMAIL


@pytest.mark.parametrize(
    ("email", "hache", "erreur_attendue"),
    [
        ("b@exemple.org", None, IntegrityError),  # NOT NULL : autre contrainte que l'unicité
        ("x" * 250 + "@exemple.org", "haché", DataError),  # trop long pour VARCHAR(254)
    ],
    ids=["haché_absent", "email_trop_long"],
)
def test_creer_autre_erreur_de_persistance_n_est_pas_un_doublon(session, email, hache, erreur_attendue):
    # Given une écriture refusée par la base pour une autre raison qu'un doublon
    # When le repository crée le compte
    with pytest.raises(erreur_attendue) as erreur:
        depot.creer(session, email, hache)

    # Then l'erreur remonte telle quelle (T2 : une erreur de programmation ne devient pas un 409)
    assert not isinstance(erreur.value, EmailDejaPris)
    # Then la session reste utilisable : une écriture correcte se valide ensuite
    depot.creer(session, EMAIL, "haché")
    session.commit()
    assert _nombre_de_comptes(session) == 1


def test_par_email_ignore_la_casse(session):
    # Given un compte « a@exemple.org »
    depot.creer(session, EMAIL, "haché")
    # When / Then la recherche le trouve quelle que soit la casse, et ne trouve rien d'autre
    assert depot.par_email(session, "A@EXEMPLE.org").email == EMAIL
    assert depot.par_email(session, "inconnu@exemple.org") is None


# --- Authentification (AC-4, AC-5, AC-6) ---


def test_authentifier_renvoie_le_compte_casse_indifferente(session):
    # Given un compte inscrit
    inscrit = inscrire_verifie(session, EMAIL, MOT_DE_PASSE)
    # When il s'authentifie avec une autre casse
    compte = accounts.authentifier(session, "A@Exemple.ORG", MOT_DE_PASSE)
    # Then c'est son compte (AC-4)
    assert compte.id == inscrit.id


@pytest.mark.parametrize(
    ("email", "mot_de_passe"),
    [("inconnu@exemple.org", MOT_DE_PASSE), (EMAIL, "Mauvais-mot-de-passe")],
    ids=["email_inconnu", "mauvais_mot_de_passe"],
)
def test_authentifier_refuse_email_inconnu_et_mauvais_mot_de_passe(session, email, mot_de_passe):
    # Given un compte inscrit
    inscrire_verifie(session, EMAIL, MOT_DE_PASSE)
    # When / Then la même exception dans les deux cas : rien ne dit si l'adresse a un compte (AC-5)
    with pytest.raises(IdentifiantsInvalides):
        accounts.authentifier(session, email, mot_de_passe)


def test_authentifier_hache_illisible_leve_hache_illisible(session):
    # Given un compte dont le haché stocké est illisible (donnée corrompue)
    depot.creer(session, EMAIL, "pas-un-hache")
    # When / Then l'exception de S5, distincte d'un mot de passe faux (AC-6, Q5, décision S5-T3)
    with pytest.raises(HacheIllisible):
        accounts.authentifier(session, EMAIL, MOT_DE_PASSE)


# --- Compte courant (AC-7, AC-9) ---


def test_obtenir_compte_existant(session):
    # Given un compte inscrit
    inscrit = inscrire_verifie(session, EMAIL, MOT_DE_PASSE)
    # When / Then il est retrouvé par son identifiant
    assert accounts.obtenir_compte(session, inscrit.id).email == EMAIL


def test_obtenir_compte_absent_renvoie_none(session):
    # Given aucun compte d'identifiant 999
    # When / Then None : la couche HTTP en fera un 401 (AC-9), jamais un 404 ni un 500
    assert accounts.obtenir_compte(session, 999) is None
