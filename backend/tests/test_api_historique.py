"""API de l'historique (FEATURE-005, étape 2 ; AC-1 à AC-7).

« Aujourd'hui » est fixé par app.dependency_overrides. Les réservations passées sont créées par
POST /reservations avec un jour de création antérieur, puis lues au jour de référence : aucune
écriture SQL directe, la règle « pas dans le passé » reste active (revue du plan, m6).
"""

import logging
from datetime import UTC, date, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import get_session_factory
from app.dependencies import get_aujourd_hui
from app.main import app
from app.security.tokens import create_access_token
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

AUJOURD_HUI = date(2030, 6, 15)
JOUR_DE_CREATION = AUJOURD_HUI - timedelta(days=100)
CORPS_401 = {"detail": "Authentification requise"}
ROUTES = ("/users/me/borrowings", "/users/me/loans")


def _au_jour(jour: date) -> None:
    app.dependency_overrides[get_aujourd_hui] = lambda: jour


@pytest.fixture(autouse=True)
def jour_fixe():
    _au_jour(AUJOURD_HUI)
    yield
    app.dependency_overrides.pop(get_aujourd_hui, None)


def _j(n: int) -> str:
    return (AUJOURD_HUI + timedelta(days=n)).isoformat()


def _bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def _etudiant(nom: str) -> dict:
    session = get_session_factory()()
    try:
        compte = inscrire_verifie(session, f"{nom}@exemple.org", "Mot-de-passe-histo-42")
        session.commit()
        return {"id": compte.id, "email": f"{nom}@exemple.org", "jeton": create_access_token(str(compte.id))}
    finally:
        session.close()


def _publier(client, etudiant, titre) -> int:
    reponse = client.post("/items", json={"title": titre, "description": "Description."}, headers=_bearer(etudiant["jeton"]))
    assert reponse.status_code == 201
    return reponse.json()["id"]


def _reserver(client, etudiant, objet, debut, fin) -> int:
    _au_jour(JOUR_DE_CREATION)
    try:
        reponse = client.post("/reservations", json={"item_id": objet, "start_date": _j(debut), "end_date": _j(fin)},
                              headers=_bearer(etudiant["jeton"]))
    finally:
        _au_jour(AUJOURD_HUI)
    assert reponse.status_code == 201
    return reponse.json()["id"]


@pytest.fixture
def scene(client):
    """A, B, C. B possède la perceuse et la tente, A possède le vélo.
    r1, r2, r3 : A emprunte à B ; r4 : C emprunte à A ; r5 : C emprunte à B."""
    a, b, c = _etudiant("a"), _etudiant("b"), _etudiant("c")
    perceuse, tente, velo = _publier(client, b, "Perceuse"), _publier(client, b, "Tente"), _publier(client, a, "Vélo")
    r = {
        "r1": _reserver(client, a, perceuse, -9, 21),  # en cours
        "r2": _reserver(client, a, tente, -5, -4),  # terminée
        "r3": _reserver(client, a, tente, 2, 3),  # à venir
        "r4": _reserver(client, c, velo, -1, 1),  # en cours
        "r5": _reserver(client, c, tente, 10, 11),  # à venir
    }
    return {"a": a, "b": b, "c": c, "perceuse": perceuse, "tente": tente, "velo": velo, **r}


def _lire(client, chemin, etudiant, **params):
    return client.get(chemin, params=params, headers=_bearer(etudiant["jeton"]))


def _emprunt(s, cle, objet, titre, debut, fin, statut, proprietaire, has_review=False, can_review=False):
    # FEATURE-006 (AC-8) : indicateurs d'avis, valeurs attendues écrites par le test (revue de la PR, m2).
    return {"id": s[cle], "item_id": s[objet], "item_title": titre, "start_date": _j(debut), "end_date": _j(fin),
            "status": statut, "owner_email": s[proprietaire]["email"],
            "has_review": has_review, "can_review": can_review}


def _pret(s, cle, objet, titre, debut, fin, statut, emprunteur):
    return {"id": s[cle], "item_id": s[objet], "item_title": titre, "start_date": _j(debut), "end_date": _j(fin),
            "status": statut, "borrower_email": s[emprunteur]["email"]}


# --- Contenu et ordre (AC-1, AC-2) ---


def test_mes_emprunts_200_contenu_et_tri(client, scene):
    # Given A a emprunté trois fois à B ; When A lit ses emprunts
    reponse = _lire(client, "/users/me/borrowings", scene["a"])
    # Then les siens, avec l'e-mail du propriétaire, en cours puis à venir puis terminés (D5)
    assert reponse.status_code == 200
    assert reponse.json() == [
        _emprunt(scene, "r1", "perceuse", "Perceuse", -9, 21, "en_cours", "b"),
        _emprunt(scene, "r3", "tente", "Tente", 2, 3, "a_venir", "b"),
        _emprunt(scene, "r2", "tente", "Tente", -5, -4, "terminee", "b", can_review=True),
    ]
    # And l'e-mail montré est celui de l'AUTRE partie (revue du plan, m2)
    assert all(e["owner_email"] != scene["a"]["email"] for e in reponse.json())


def test_mes_prets_200_contenu_et_tri(client, scene):
    # Given les objets de B réservés par A et par C ; When B lit ses prêts
    reponse = _lire(client, "/users/me/loans", scene["b"])
    # Then les réservations de ses objets, avec l'e-mail de l'emprunteur, dans l'ordre D5
    assert reponse.status_code == 200
    assert reponse.json() == [
        _pret(scene, "r1", "perceuse", "Perceuse", -9, 21, "en_cours", "a"),
        _pret(scene, "r3", "tente", "Tente", 2, 3, "a_venir", "a"),
        _pret(scene, "r5", "tente", "Tente", 10, 11, "a_venir", "c"),
        _pret(scene, "r2", "tente", "Tente", -5, -4, "terminee", "a"),
    ]
    assert all(p["borrower_email"] != scene["b"]["email"] for p in reponse.json())


def test_statuts_avec_jour_fixe(client, scene):
    # Given les mêmes réservations ; When on les lit 30 jours plus tard (AC-3, jour fourni par la dépendance)
    _au_jour(AUJOURD_HUI + timedelta(days=30))
    corps = _lire(client, "/users/me/borrowings", scene["a"]).json()
    # Then toutes sont terminées, de la plus récente à la plus ancienne
    assert [(e["id"], e["status"]) for e in corps] == [
        (scene["r3"], "terminee"), (scene["r2"], "terminee"), (scene["r1"], "terminee")
    ]


# --- Isolation (AC-4) ---


def test_isolation_entre_trois_etudiants(client, scene):
    # Given A emprunte à B, C emprunte à A et à B ; When chacun lit ses deux listes ; Then il ne voit que les siennes
    attendus = {
        ("a", "/users/me/borrowings"): {"r1", "r2", "r3"},
        ("a", "/users/me/loans"): {"r4"},
        ("b", "/users/me/borrowings"): set(),
        ("b", "/users/me/loans"): {"r1", "r2", "r3", "r5"},
        ("c", "/users/me/borrowings"): {"r4", "r5"},
        ("c", "/users/me/loans"): set(),
    }
    for (nom, chemin), cles in attendus.items():
        ids = {e["id"] for e in _lire(client, chemin, scene[nom]).json()}
        assert ids == {scene[cle] for cle in cles}, (nom, chemin)


def test_parametre_utilisateur_ignore(client, scene):
    # Given A et C ont chacun un historique non vide et différent (revue du plan, m1)
    for chemin in ROUTES:
        sans = _lire(client, chemin, scene["a"]).json()
        assert sans and isinstance(sans, list)
        # When A ajoute l'identifiant de C (ou de B) en paramètre ; Then la réponse est strictement la sienne
        for autre in ("b", "c"):
            assert _lire(client, chemin, scene["a"], user_id=scene[autre]["id"]).json() == sans


def test_aucun_champ_interne(client, scene):
    # When A lit ses deux listes ; Then seuls les champs prévus, aucun champ interne
    attendus = {
        "/users/me/borrowings": {"id", "item_id", "item_title", "start_date", "end_date", "status", "owner_email",
                                 "has_review", "can_review"},
        "/users/me/loans": {"id", "item_id", "item_title", "start_date", "end_date", "status", "borrower_email"},
    }
    for chemin, champs in attendus.items():
        reponse = _lire(client, chemin, scene["a"])
        assert reponse.json() and all(set(e) == champs for e in reponse.json())
        for interne in ("password_hash", "borrower_id", "owner_id", "$argon2"):
            assert interne not in reponse.text


# --- Historique vide (AC-5) ---


def test_historiques_vides_200(client, jeton):
    # Given un compte sans emprunt ni prêt ; When / Then : 200 et []
    for chemin in ROUTES:
        reponse = client.get(chemin, headers=_bearer(jeton))
        assert (reponse.status_code, reponse.json()) == (200, [])


# --- Authentification (AC-6) ---


def _jeton_expire(id_compte):
    maintenant = datetime.now(UTC)
    charge = {"sub": str(id_compte), "iat": maintenant - timedelta(minutes=10), "exp": maintenant - timedelta(seconds=1)}
    return jwt.encode(charge, get_settings().jwt_secret.get_secret_value(), algorithm="HS256")


@pytest.mark.parametrize("entetes", [
    lambda c: {},
    lambda c: _bearer(c["jeton"][:-2] + ("aa" if not c["jeton"].endswith("aa") else "bb")),
    lambda c: _bearer(_jeton_expire(c["id"])),
    lambda c: _bearer(create_access_token(str(c["id"] + 1000))),
], ids=["sans_jeton", "signature_alteree", "expire", "compte_inexistant"])
def test_historique_sans_authentification_401(client, entetes):
    # Given un étudiant inscrit ; When on appelle l'historique sans jeton valide ; Then 401
    etudiant = _etudiant("x")
    for chemin in ROUTES:
        reponse = client.get(chemin, headers=entetes(etudiant))
        assert reponse.status_code == 401
        assert reponse.headers["www-authenticate"] == "Bearer"
        assert reponse.json() == CORPS_401


# --- Base indisponible (AC-7) ---


@pytest.mark.parametrize("chemin", ROUTES)
def test_historique_base_indisponible_503(base_injoignable, caplog, chemin):
    # Le 503 vient de la lecture du compte courant, avant la requête de l'historique : c'est le
    # mécanisme commun de errors.py (revue du plan, m4).
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.get(chemin, headers=_bearer(create_access_token("1")))
    assert (reponse.status_code, reponse.json()) == (503, {"detail": "Service indisponible"})


# --- FEATURE-006 : indicateurs d'avis (AC-8) ---


def test_emprunts_indicateurs_d_avis(client, scene):
    # Given r2 (terminé) sans avis : avis possible
    corps = {e["id"]: (e["has_review"], e["can_review"]) for e in _lire(client, "/users/me/borrowings", scene["a"]).json()}
    assert corps == {scene["r1"]: (False, False), scene["r3"]: (False, False), scene["r2"]: (False, True)}
    # When A dépose un avis sur r2 ; Then « déposé », plus possible
    assert client.post("/reviews", json={"reservation_id": scene["r2"], "rating": 4},
                       headers=_bearer(scene["a"]["jeton"])).status_code == 201
    corps = {e["id"]: (e["has_review"], e["can_review"]) for e in _lire(client, "/users/me/borrowings", scene["a"]).json()}
    assert corps[scene["r2"]] == (True, False)


def test_prets_inchanges(client, scene):
    # Given un avis déposé sur r2 ; When B lit ses prêts ; Then exactement les champs de FEATURE-005 (revue du plan, m2)
    depot = client.post("/reviews", json={"reservation_id": scene["r2"], "rating": 4}, headers=_bearer(scene["a"]["jeton"]))
    assert depot.status_code == 201  # le « Given » est réel (revue de la PR, m3)
    corps = _lire(client, "/users/me/loans", scene["b"]).json()
    assert corps and all(
        set(p) == {"id", "item_id", "item_title", "start_date", "end_date", "status", "borrower_email"} for p in corps
    )
