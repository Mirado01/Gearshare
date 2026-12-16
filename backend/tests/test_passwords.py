"""Hachage des mots de passe (AC-13 ; SOCLE-S5, étape 2 ; cours séance 5, §6.2, p. 10).

T3 (décision de l'équipe, 2026-12-16) : un mot de passe faux donne False ; un haché illisible
lève HacheIllisible, exception du projet, dont le message ne contient jamais le haché.
"""

import pytest
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.security.passwords import HacheIllisible, hash_password, verify_password

MOT_DE_PASSE = "Mot-de-passe-temoin-42"


def test_hash_differe_du_mot_de_passe_et_est_argon2():
    # Given un mot de passe en clair
    # When on le hache
    hache = hash_password(MOT_DE_PASSE)
    # Then le haché est au format argon2id et ne contient pas le mot de passe
    assert hache.startswith("$argon2id$")
    assert MOT_DE_PASSE not in hache


def test_deux_hachages_du_meme_mot_de_passe_different():
    # Given le même mot de passe haché deux fois
    # When / Then les hachés diffèrent (sel aléatoire)
    assert hash_password(MOT_DE_PASSE) != hash_password(MOT_DE_PASSE)


def test_verify_accepte_le_bon_mot_de_passe():
    # Given un haché du mot de passe
    hache = hash_password(MOT_DE_PASSE)
    # When / Then le bon mot de passe est accepté
    assert verify_password(MOT_DE_PASSE, hache) is True


def test_verify_refuse_un_mauvais_mot_de_passe():
    # Given un haché du mot de passe
    hache = hash_password(MOT_DE_PASSE)
    # When / Then un autre mot de passe est refusé, sans exception
    assert verify_password("Autre-mot-de-passe", hache) is False


@pytest.mark.parametrize(
    ("hache", "cause_attendue"),
    [
        ("pas-un-hache", InvalidHashError),
        # Aspect argon2 mais sel et empreinte inutilisables (constaté par le reviewer : VerificationError).
        ("$argon2id$v=19$m=65536,t=3,p=4$abc$def", VerificationError),
    ],
    ids=["pas_argon2", "argon2_corrompu"],
)
def test_verify_hache_illisible_leve_hache_illisible(hache, cause_attendue):
    # Given un haché illisible
    # When on vérifie un mot de passe contre lui
    with pytest.raises(HacheIllisible) as exc:
        verify_password(MOT_DE_PASSE, hache)

    # Then l'exception du projet, avec la cause d'argon2 (et non un simple mot de passe faux)
    assert isinstance(exc.value.__cause__, cause_attendue)
    assert not isinstance(exc.value.__cause__, VerifyMismatchError)
    # Le haché n'apparaît jamais dans le message
    assert hache not in str(exc.value)
