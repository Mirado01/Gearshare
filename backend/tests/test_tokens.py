"""Jetons d'accès JWT (AC-14, AC-15 ; SOCLE-S5, étape 3 ; cours séance 5, §6.3, p. 10).

Clé et durée : celles fixées par conftest.py (T7), jamais celles du .env du poste.
Chaque refus vérifie aussi la CAUSE (revue du plan S5, I3) : un jeton de test mal fabriqué ne peut
pas faire passer le test pour une autre raison que celle annoncée.
"""

import base64
import json
import time
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import get_settings
from app.security.tokens import InvalidAccessToken, create_access_token, decode_access_token

SUJET = "42"
AUTRE_CLE = "autre-cle-de-test-" + "z" * 46  # 64 caractères, différente de la clé de test


@pytest.fixture(autouse=True)
def configuration_neuve():
    """Configuration relue depuis l'environnement fixé par conftest.py, avant et après chaque test (T7)."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _cle() -> str:
    return get_settings().jwt_secret.get_secret_value()


def _charge_utile(jeton: str) -> dict:
    """Lit la charge utile signée, avec la même clé et le seul algorithme accepté (AC-14)."""
    return jwt.decode(jeton, _cle(), algorithms=["HS256"])


def _b64(donnees: bytes) -> str:
    return base64.urlsafe_b64encode(donnees).rstrip(b"=").decode()


# --- Fabrication des jetons refusés ---
# Signature altérée et charge utile modifiée partent d'un jeton témoin accepté, puis n'altèrent qu'un
# élément. Expiré, autre clé et none sont fabriqués directement par jwt.encode (T4) ; malformé est une
# chaîne fixe (revue PR S5, m8).


def _temoin() -> str:
    jeton = create_access_token(SUJET)
    assert decode_access_token(jeton) == SUJET  # le témoin est accepté avant altération
    return jeton


def _expire() -> str:
    # T4 : fabriqué dans le test, avec la même clé ; aucun paramètre spécial en production
    maintenant = datetime.now(UTC)
    charge = {"sub": SUJET, "iat": maintenant - timedelta(hours=1), "exp": maintenant - timedelta(seconds=1)}
    return jwt.encode(charge, _cle(), algorithm="HS256")


def _signature_alteree() -> str:
    entete, charge, signature = _temoin().split(".")
    # Un caractère AU MILIEU : changer le dernier donnerait « Invalid crypto padding » (revue, m2)
    milieu = len(signature) // 2
    autre = "A" if signature[milieu] != "A" else "B"
    return f"{entete}.{charge}.{signature[:milieu]}{autre}{signature[milieu + 1 :]}"


def _charge_utile_modifiee() -> str:
    # Attaque réaliste : on change le sujet et on garde la signature d'origine
    jeton = _temoin()
    entete, _, signature = jeton.split(".")
    charge = _charge_utile(jeton) | {"sub": "1"}
    return f"{entete}.{_b64(json.dumps(charge).encode())}.{signature}"


def _expire_a_l_instant_present() -> str:
    # Cas limite (revue PR S5, m9) : exp vaut l'instant présent, déjà refusé sans tolérance d'horloge
    maintenant = int(time.time())
    charge = {"sub": SUJET, "iat": maintenant - 60, "exp": maintenant}
    return jwt.encode(charge, _cle(), algorithm="HS256")


def _autre_cle() -> str:
    maintenant = datetime.now(UTC)
    charge = {"sub": SUJET, "iat": maintenant, "exp": maintenant + timedelta(minutes=5)}
    return jwt.encode(charge, AUTRE_CLE, algorithm="HS256")


def _alg_none() -> str:
    maintenant = datetime.now(UTC)
    charge = {"sub": SUJET, "iat": maintenant, "exp": maintenant + timedelta(minutes=5)}
    return jwt.encode(charge, None, algorithm="none")


def test_jeton_valide_redonne_le_sujet_et_contient_exp():
    # Given un jeton créé pour un sujet
    jeton = create_access_token(SUJET)

    # When on le vérifie
    sujet = decode_access_token(jeton)

    # Then on retrouve le sujet ; la charge utile porte exp et iat, séparés de la durée configurée
    assert sujet == SUJET
    charge = _charge_utile(jeton)
    assert charge["exp"] - charge["iat"] == get_settings().jwt_expire_minutes * 60


def test_duree_du_jeton_suit_jwt_expire_minutes(monkeypatch):
    """S5-D3 : la durée est lue dans JWT_EXPIRE_MINUTES, et non figée à 30 (revue PR S5, I1)."""
    # Given JWT_EXPIRE_MINUTES=5, différente de la valeur par défaut
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "5")
    get_settings.cache_clear()

    # When un jeton est créé
    charge = _charge_utile(create_access_token(SUJET))

    # Then exp - iat vaut 300 secondes
    assert charge["exp"] - charge["iat"] == 300


@pytest.mark.parametrize(
    ("fabriquer", "cause_attendue"),
    [
        (_expire, jwt.ExpiredSignatureError),
        (_expire_a_l_instant_present, jwt.ExpiredSignatureError),
        (_signature_alteree, jwt.InvalidSignatureError),
        (_charge_utile_modifiee, jwt.InvalidSignatureError),
        (_autre_cle, jwt.InvalidSignatureError),
        (lambda: "pas.un.jeton", jwt.DecodeError),
        (lambda: "sansaucunpoint", jwt.DecodeError),
        (_alg_none, jwt.InvalidAlgorithmError),
    ],
    ids=[
        "expire",
        "expire_a_l_instant_present",
        "signature_alteree",
        "charge_utile_modifiee",
        "autre_cle",
        "malforme_trois_segments",
        "malforme_sans_point",
        "alg_none",
    ],
)
def test_jeton_refuse(fabriquer, cause_attendue):
    # Given un jeton expiré, altéré, signé par une autre clé, malformé ou sans signature
    jeton = fabriquer()

    # When on le vérifie
    with pytest.raises(InvalidAccessToken) as exc:
        decode_access_token(jeton)

    # Then une exception du projet, dont la cause est bien celle du cas annoncé
    assert isinstance(exc.value.__cause__, cause_attendue)


@pytest.mark.parametrize("claim", ["sub", "exp", "iat"])
def test_jeton_sans_claim_obligatoire_est_refuse(claim):
    # Given un jeton bien signé auquel il manque un claim obligatoire (T5)
    maintenant = datetime.now(UTC)
    charge = {"sub": SUJET, "iat": maintenant, "exp": maintenant + timedelta(minutes=5)}
    del charge[claim]
    jeton = jwt.encode(charge, _cle(), algorithm="HS256")

    # When / Then il est refusé pour cette raison
    with pytest.raises(InvalidAccessToken) as exc:
        decode_access_token(jeton)
    assert isinstance(exc.value.__cause__, jwt.MissingRequiredClaimError)


def test_jeton_ne_contient_que_sub_exp_iat():
    # Given / When un jeton créé
    # Then sa charge utile (lisible par tous : signé, pas chiffré) ne contient rien d'autre (S5-D3)
    assert set(_charge_utile(create_access_token(SUJET))) == {"sub", "exp", "iat"}


@pytest.mark.parametrize(
    ("sujet", "erreur"), [(42, TypeError), ("", ValueError)], ids=["entier", "chaine_vide"]
)
def test_create_access_token_refuse_un_sujet_qui_n_est_pas_une_chaine_non_vide(sujet, erreur):
    # Given un sujet entier (PyJWT le refuserait au décodage) ou vide (T6)
    # When / Then la création est refusée tout de suite
    with pytest.raises(erreur):
        create_access_token(sujet)


# --- EVOL-006 : version du jeton (AC-8) ---


def test_version_zero_sans_claim_et_version_positive_avec_claim():
    # Given un jeton de version 0 et un de version 3, Then seul le second porte « tv » (ADR-015)
    from app.config import get_settings
    from app.security.tokens import decode_access_claims

    cle = get_settings().jwt_secret.get_secret_value()
    zero, trois = create_access_token(SUJET), create_access_token(SUJET, 3)
    assert "tv" not in jwt.decode(zero, cle, algorithms=["HS256"])
    assert jwt.decode(trois, cle, algorithms=["HS256"])["tv"] == 3
    assert decode_access_claims(zero) == (SUJET, 0) and decode_access_claims(trois) == (SUJET, 3)


@pytest.mark.parametrize("version", [-1, 1.5, True, "2", None], ids=["negative", "decimale", "booleen", "texte", "none"])
def test_version_invalide_refusee_a_l_emission(version):
    with pytest.raises((ValueError, TypeError)):
        create_access_token(SUJET, version)


@pytest.mark.parametrize("valeur", [-1, 1.5, True, "2", None, [1]], ids=["negative", "decimale", "booleen", "texte", "none", "liste"])
def test_claim_tv_invalide_refuse_au_decodage(valeur):
    # Given un jeton signé avec la bonne clé mais un « tv » qui n'est pas un entier >= 0, Then InvalidAccessToken
    from app.config import get_settings

    maintenant = datetime.now(UTC)
    jeton = jwt.encode({"sub": SUJET, "iat": maintenant, "exp": maintenant + timedelta(minutes=5), "tv": valeur},
                       get_settings().jwt_secret.get_secret_value(), algorithm="HS256")
    with pytest.raises(InvalidAccessToken):
        decode_access_token(jeton)

