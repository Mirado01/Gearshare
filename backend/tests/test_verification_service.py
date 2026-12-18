"""Service de vérification de l'adresse e-mail (EVOL-001, étape 3 ; AC-1 à AC-11, AC-14).

Base de test réelle, sans HTTP. « Maintenant » est passé en paramètre : aucun test ne dépend de
l'horloge ni n'attend. Les envois sont capturés par la fixture autouse `courriels`.
"""

import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.courriel import EnvoiImpossible
from app.db import get_session_factory
from app.models import EmailVerification, User
from app.security.passwords import verify_password
from app.services import accounts, verification
from app.services.exceptions import CompteNonVerifie, IdentifiantsInvalides, RenvoiTropRapide
from app.services.verification import Resultat
from tests.comptes import inscrire_verifie

T0 = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
EMAIL = "nouveau@exemple.org"
MDP = "Mot-de-passe-nouveau-42"


def _s(secondes: int) -> datetime:
    return T0 + timedelta(seconds=secondes)


@pytest.fixture
def inscrit(session, courriels):
    """Un compte inscrit à T0 (non vérifié) ; renvoie (compte, code reçu par e-mail)."""
    compte = accounts.inscrire(session, EMAIL, MDP, maintenant=T0)
    session.commit()
    [(destinataire, code)] = courriels
    assert destinataire == EMAIL
    return compte, code


def _ligne(session, compte) -> EmailVerification | None:
    session.expire_all()
    return session.get(EmailVerification, compte.id)


def _autre_code(code: str) -> str:
    return f"{(int(code) + 1) % 10**6:06d}"


# --- AC-1 : inscription ---


def test_inscription_cree_un_compte_non_verifie_et_envoie_un_code(session, inscrit):
    compte, code = inscrit
    assert len(code) == 6 and code.isdigit()
    assert compte.email_verified_at is None
    ligne = _ligne(session, compte)
    # Le code n'est stocké que haché
    assert ligne.code_hash != code and code not in ligne.code_hash
    assert verify_password(code, ligne.code_hash)
    assert (ligne.attempts, ligne.sent_at, ligne.expires_at) == (0, T0, T0 + timedelta(minutes=10))


# --- AC-2 : vérification réussie ---


def test_verification_reussie_marque_verifie_et_supprime_le_code(session, inscrit):
    compte, code = inscrit
    assert verification.verifier(session, EMAIL, code, _s(30)) is Resultat.REUSSIE
    session.commit()
    session.expire_all()
    assert session.get(User, compte.id).email_verified_at == _s(30)
    assert _ligne(session, compte) is None


def test_verification_insensible_a_la_casse_de_l_adresse(session, inscrit):
    _, code = inscrit
    assert verification.verifier(session, EMAIL.upper(), code, _s(1)) is Resultat.REUSSIE


# --- AC-3, AC-4 : tentatives ---


def test_code_incorrect_incremente(session, inscrit):
    compte, code = inscrit
    assert verification.verifier(session, EMAIL, _autre_code(code), _s(1)) is Resultat.INCORRECT
    session.commit()
    assert _ligne(session, compte).attempts == 1
    assert session.get(User, compte.id).email_verified_at is None


def test_cinquieme_tentative_fausse_bloque_meme_le_bon_code(session, inscrit):
    compte, code = inscrit
    faux = _autre_code(code)
    resultats = [verification.verifier(session, EMAIL, faux, _s(i)) for i in range(1, 6)]
    assert resultats == [Resultat.INCORRECT] * 4 + [Resultat.TROP_DE_TENTATIVES]
    # Then même le bon code est refusé ; le compteur reste à 5
    assert verification.verifier(session, EMAIL, code, _s(10)) is Resultat.TROP_DE_TENTATIVES
    session.commit()
    assert _ligne(session, compte).attempts == 5
    assert session.get(User, compte.id).email_verified_at is None


def test_cinquieme_tentative_juste_reussit(session, inscrit):
    _, code = inscrit
    for i in range(1, 5):
        assert verification.verifier(session, EMAIL, _autre_code(code), _s(i)) is Resultat.INCORRECT
    assert verification.verifier(session, EMAIL, code, _s(5)) is Resultat.REUSSIE


# --- AC-5 : expiration ---


def test_code_expire_refuse(session, inscrit):
    compte, code = inscrit
    assert verification.verifier(session, EMAIL, code, _s(600 + 1)) is Resultat.EXPIREE
    session.commit()
    assert _ligne(session, compte).attempts == 0  # un code expiré n'est pas une tentative fausse


def test_code_accepte_a_exactement_dix_minutes(session, inscrit):
    _, code = inscrit
    assert verification.verifier(session, EMAIL, code, _s(600)) is Resultat.REUSSIE


# --- AC-6, AC-7 ---


def test_code_reutilise_deja_verifie(session, inscrit):
    _, code = inscrit
    assert verification.verifier(session, EMAIL, code, _s(1)) is Resultat.REUSSIE
    assert verification.verifier(session, EMAIL, code, _s(2)) is Resultat.DEJA_VERIFIEE


def test_compte_existant_deja_verifie(session):
    inscrire_verifie(session, "ancien@exemple.org", MDP)
    assert verification.verifier(session, "ancien@exemple.org", "123456", T0) is Resultat.DEJA_VERIFIEE


def test_adresse_inconnue_code_incorrect(session):
    assert verification.verifier(session, "inconnu@exemple.org", "123456", T0) is Resultat.INCORRECT


# --- AC-8, AC-9 : renvoi ---


def test_renvoi_invalide_l_ancien_code_et_remet_a_zero(session, inscrit, courriels):
    compte, ancien = inscrit
    verification.verifier(session, EMAIL, _autre_code(ancien), _s(5))  # une tentative fausse
    verification.renvoyer(session, EMAIL, _s(60))
    session.commit()
    [_, (destinataire, nouveau)] = courriels
    assert destinataire == EMAIL
    ligne = _ligne(session, compte)
    assert (ligne.attempts, ligne.sent_at, ligne.expires_at) == (0, _s(60), _s(60) + timedelta(minutes=10))
    if nouveau != ancien:  # 1 chance sur 10^6 que le tirage redonne le même code
        assert verification.verifier(session, EMAIL, ancien, _s(61)) is Resultat.INCORRECT
    assert verification.verifier(session, EMAIL, nouveau, _s(62)) is Resultat.REUSSIE


def test_renvoi_adresse_inconnue_ou_verifiee_sans_envoi(session, courriels):
    inscrire_verifie(session, "ancien@exemple.org", MDP)
    courriels.clear()
    verification.renvoyer(session, "inconnu@exemple.org", T0)
    verification.renvoyer(session, "ancien@exemple.org", T0)
    assert courriels == []


def test_renvoi_avant_60_s_refuse_avec_delai(session, inscrit, courriels):
    compte, code = inscrit
    with pytest.raises(RenvoiTropRapide) as refus:
        verification.renvoyer(session, EMAIL, _s(59))
    assert refus.value.secondes_restantes == 1
    assert len(courriels) == 1
    # Le code en cours reste valable
    assert verification.verifier(session, EMAIL, code, _s(59)) is Resultat.REUSSIE


def test_renvoi_a_exactement_60_s_accepte(session, inscrit, courriels):
    verification.renvoyer(session, EMAIL, _s(60))
    assert len(courriels) == 2


# --- AC-10 : échec SMTP ---


def _envoi_en_panne(monkeypatch):
    from app import courriel

    def panne(destinataire, code):
        raise EnvoiImpossible()

    monkeypatch.setattr(courriel, "envoyer_code", panne)


def test_echec_smtp_a_l_inscription_compte_cree_et_journal_sans_code(session, monkeypatch, caplog):
    _envoi_en_panne(monkeypatch)
    monkeypatch.setattr(verification, "_nouveau_code", lambda: "424242")  # code connu (revue PR, m4)
    with caplog.at_level(logging.DEBUG):
        compte = accounts.inscrire(session, EMAIL, MDP, maintenant=T0)
    session.commit()
    assert session.get(User, compte.id) is not None and compte.email_verified_at is None
    # Aucun code conservé : il n'a pas été envoyé (revue du plan, I2)
    assert _ligne(session, compte) is None
    journal = caplog.text
    assert "envoi du code de vérification impossible" in journal
    assert EMAIL not in journal and "424242" not in journal


def test_echec_smtp_a_l_inscription_puis_renvoi_immediat(session, monkeypatch, courriels):
    from app import courriel

    original = courriel.envoyer_code
    _envoi_en_panne(monkeypatch)
    accounts.inscrire(session, EMAIL, MDP, maintenant=T0)
    session.commit()
    monkeypatch.setattr(courriel, "envoyer_code", original)
    # When le renvoi est demandé AU MÊME INSTANT ; Then accepté, un e-mail part
    verification.renvoyer(session, EMAIL, T0)
    [(_, code)] = courriels
    assert verification.verifier(session, EMAIL, code, _s(1)) is Resultat.REUSSIE


def test_echec_smtp_au_renvoi_leve_envoi_impossible(session, inscrit, monkeypatch):
    _envoi_en_panne(monkeypatch)
    with pytest.raises(EnvoiImpossible):
        verification.renvoyer(session, EMAIL, _s(60))


# --- AC-11 : connexion ---


def test_authentifier_non_verifie_leve_compte_non_verifie(session, inscrit):
    with pytest.raises(CompteNonVerifie):
        accounts.authentifier(session, EMAIL, MDP)


def test_authentifier_mauvais_mot_de_passe_reste_identifiants_invalides(session, inscrit):
    with pytest.raises(IdentifiantsInvalides):
        accounts.authentifier(session, EMAIL, "Mauvais-mot-de-passe")


def test_exiger_verifie(session, inscrit):
    compte, _ = inscrit
    with pytest.raises(CompteNonVerifie):
        accounts.exiger_verifie(compte)
    accounts.exiger_verifie(inscrire_verifie(session, "ancien@exemple.org", MDP))


# --- AC-14 : concurrence ---


def test_tentatives_simultanees_comptees_sans_depasser_cinq(session, inscrit):
    # Given un code avec 3 tentatives fausses déjà comptées
    compte, code = inscrit
    faux = _autre_code(code)
    for i in range(3):
        verification.verifier(session, EMAIL, faux, _s(i))
    session.commit()
    # When deux vérifications fausses partent en même temps, dans deux sessions (deux threads)
    depart = threading.Barrier(2)
    resultats = []

    def essayer():
        autre = get_session_factory()()
        try:
            depart.wait()
            resultats.append(verification.verifier(autre, EMAIL, faux, _s(10)))
            autre.commit()
        finally:
            autre.close()

    fils = [threading.Thread(target=essayer) for _ in range(2)]
    for f in fils:
        f.start()
    for f in fils:
        f.join(timeout=30)
    # Then les deux sont comptées, l'une après l'autre (verrou) : 4 puis 5
    assert sorted(r.name for r in resultats) == ["INCORRECT", "TROP_DE_TENTATIVES"]
    assert _ligne(session, compte).attempts == 5
    session.execute(select(1))
