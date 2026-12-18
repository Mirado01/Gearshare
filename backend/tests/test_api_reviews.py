"""API des avis (FEATURE-006, étape 3 ; AC-1 à AC-7, AC-9, AC-11).

« Aujourd'hui » est fixé par app.dependency_overrides. Les réservations sont créées par
POST /reservations au jour JOUR_DE_CREATION, puis les avis déposés à AUJOURD_HUI : aucune écriture
SQL directe, la règle « pas dans le passé » reste active (revue du plan, I3).
"""

import logging
from datetime import UTC, date, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings
from app.db import get_session_factory
from app.dependencies import get_aujourd_hui
from app.main import app
from app.security.tokens import create_access_token
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

AUJOURD_HUI = date(2030, 6, 15)
JOUR_DE_CREATION = AUJOURD_HUI - timedelta(days=100)
CORPS_401 = {"detail": "Authentification requise"}
CHAMPS_AVIS_PUBLIC = {"id", "rating", "comment", "created_at"}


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
        compte = inscrire_verifie(session, f"{nom}@exemple.org", "Mot-de-passe-avis-42")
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


def _deposer(client, etudiant, corps):
    return client.post("/reviews", json=corps, headers=_bearer(etudiant["jeton"]))


def _nombre_d_avis(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM reviews")).scalar_one()


@pytest.fixture
def scene(client):
    """A emprunte la perceuse de B (terminé hier) ; C est un tiers ; B possède aussi une tente."""
    a, b, c = _etudiant("a"), _etudiant("b"), _etudiant("c")
    perceuse, tente = _publier(client, b, "Perceuse"), _publier(client, b, "Tente")
    termine = _reserver(client, a, perceuse, -3, -1)
    return {"a": a, "b": b, "c": c, "perceuse": perceuse, "tente": tente, "termine": termine}


# --- Dépôt (AC-1) ---


def test_deposer_avis_201(client, scene):
    # Given l'emprunt terminé de A ; When A dépose un avis
    reponse = _deposer(client, scene["a"], {"reservation_id": scene["termine"], "rating": 5, "comment": "Parfait."})
    # Then 201, avis rattaché à la réservation et à son objet ; aucun champ d'auteur
    assert reponse.status_code == 201
    corps = reponse.json()
    assert set(corps) == {"id", "reservation_id", "item_id", "rating", "comment", "created_at"}
    assert (corps["reservation_id"], corps["item_id"], corps["rating"], corps["comment"]) == (
        scene["termine"], scene["perceuse"], 5, "Parfait.")


@pytest.mark.parametrize("corps", [{}, {"comment": None}], ids=["commentaire_absent", "commentaire_null"])
def test_deposer_avis_sans_commentaire_201(client, scene, corps):
    reponse = _deposer(client, scene["a"], {"reservation_id": scene["termine"], "rating": 3, **corps})
    assert (reponse.status_code, reponse.json()["comment"]) == (201, None)


def test_commentaire_de_1000_caracteres_accepte(client, scene, engine):
    # Given 1 000 caractères entourés d'espaces (revue du plan, I2) ; When / Then 201, stocké rogné
    reponse = _deposer(client, scene["a"], {"reservation_id": scene["termine"], "rating": 4, "comment": "  " + "é" * 1000 + "\n "})
    assert reponse.status_code == 201
    assert reponse.json()["comment"] == "é" * 1000
    with engine.connect() as c:
        assert c.execute(text("SELECT comment FROM reviews")).scalar_one() == "é" * 1000


# --- Seul l'emprunteur (AC-2) ---


@pytest.mark.parametrize("auteur", ["b", "c"], ids=["proprietaire", "tiers"])
def test_deposer_avis_pas_l_emprunteur_403(client, scene, engine, auteur):
    reponse = _deposer(client, scene[auteur], {"reservation_id": scene["termine"], "rating": 1})
    assert (reponse.status_code, reponse.json()) == (403, {"detail": "Seul l'emprunteur peut laisser un avis sur cet emprunt"})
    assert _nombre_d_avis(engine) == 0


# --- Emprunt non terminé (AC-3) ---


@pytest.mark.parametrize(("debut", "fin"), [(-2, 0), (1, 2)], ids=["fin_aujourd_hui", "a_venir"])
def test_deposer_avis_non_termine_409(client, scene, engine, debut, fin):
    reservation = _reserver(client, scene["a"], scene["tente"], debut, fin)
    reponse = _deposer(client, scene["a"], {"reservation_id": reservation, "rating": 4})
    assert (reponse.status_code, reponse.json()) == (409, {"detail": "L'emprunt n'est pas terminé"})
    assert _nombre_d_avis(engine) == 0


# --- Doublon (AC-4) ---


def test_deposer_avis_doublon_409(client, scene, engine):
    # Given un premier avis ; When un second ; Then 409 et le premier est inchangé
    assert _deposer(client, scene["a"], {"reservation_id": scene["termine"], "rating": 5, "comment": "Premier."}).status_code == 201
    reponse = _deposer(client, scene["a"], {"reservation_id": scene["termine"], "rating": 1, "comment": "Second."})
    assert (reponse.status_code, reponse.json()) == (409, {"detail": "Un avis a déjà été déposé pour cet emprunt"})
    with engine.connect() as c:
        assert [tuple(l) for l in c.execute(text("SELECT rating, comment FROM reviews"))] == [(5, "Premier.")]


# --- Réservation inexistante (AC-6) ---


def test_deposer_avis_reservation_absente_404(client, scene):
    reponse = _deposer(client, scene["a"], {"reservation_id": 999_999, "rating": 4})
    assert (reponse.status_code, reponse.json()) == (404, {"detail": "Réservation introuvable"})


# --- Données invalides (AC-5) ---


@pytest.mark.parametrize(
    "modification",
    [
        {"rating": None}, {"rating": 0}, {"rating": 6}, {"rating": 4.5}, {"rating": 4.0}, {"rating": "4"}, {"rating": True},
        {"comment": ""}, {"comment": "   \t\n"}, {"comment": "\u00a0\u3000"}, {"comment": "é" * 1001},
        {"comment": "a\x00b"}, {"comment": 12},
        {"reservation_id": 0}, {"reservation_id": "un"}, {"reservation_id": 2**63}, {"reservation_id": None},
        {"reservation_id": "RESERVATION_TEXTE"}, {"reservation_id": "RESERVATION_FLOTTANTE"}, {"reservation_id": True},
        {"author_id": 1}, {"borrower_id": 1}, {"item_id": 1},
    ],
    ids=[
        "note_null", "note_zero", "note_six", "note_decimale", "note_flottante_entiere", "note_texte", "note_booleen",
        "commentaire_vide", "commentaire_espaces", "commentaire_espaces_unicode", "commentaire_trop_long",
        "commentaire_nul", "commentaire_non_texte",
        "reservation_zero", "reservation_texte", "reservation_au_dela_de_bigint", "reservation_null",
        "reservation_entier_en_texte", "reservation_flottante_entiere", "reservation_booleen",
        "champ_auteur", "champ_emprunteur", "champ_objet",
    ],
)
def test_deposer_avis_donnees_invalides_422(client, scene, engine, modification):
    corps = {"reservation_id": scene["termine"], "rating": 4, "comment": "Bien.", **modification}
    # Identifiant valide écrit autrement qu'en entier JSON (revue de la PR, I1) : refusé, pas converti.
    corps["reservation_id"] = {"RESERVATION_TEXTE": str(scene["termine"]),
                               "RESERVATION_FLOTTANTE": float(scene["termine"])}.get(corps["reservation_id"], corps["reservation_id"])
    reponse = _deposer(client, scene["a"], corps)
    assert reponse.status_code == 422
    assert _nombre_d_avis(engine) == 0


@pytest.mark.parametrize("champ", ["rating", "reservation_id"])
def test_deposer_avis_champ_obligatoire_absent_422(client, scene, champ):
    corps = {"reservation_id": scene["termine"], "rating": 4}
    del corps[champ]
    assert _deposer(client, scene["a"], corps).status_code == 422


# --- Authentification (AC-9) ---


def _jeton_expire(id_compte):
    maintenant = datetime.now(UTC)
    charge = {"sub": str(id_compte), "iat": maintenant - timedelta(minutes=10), "exp": maintenant - timedelta(seconds=1)}
    return jwt.encode(charge, get_settings().jwt_secret.get_secret_value(), algorithm="HS256")


ENTETES_REFUSES = pytest.mark.parametrize("entetes", [
    lambda c: {},
    lambda c: _bearer(c["jeton"][:-2] + ("aa" if not c["jeton"].endswith("aa") else "bb")),
    lambda c: _bearer(_jeton_expire(c["id"])),
    lambda c: _bearer(create_access_token(str(c["id"] + 1000))),
], ids=["sans_jeton", "signature_alteree", "expire", "compte_inexistant"])


@ENTETES_REFUSES
def test_deposer_avis_sans_authentification_401(client, scene, engine, entetes):
    reponse = client.post("/reviews", json={"reservation_id": scene["termine"], "rating": 4}, headers=entetes(scene["a"]))
    assert (reponse.status_code, reponse.json()) == (401, CORPS_401)
    assert reponse.headers["www-authenticate"] == "Bearer"
    assert _nombre_d_avis(engine) == 0


@ENTETES_REFUSES
def test_lire_avis_sans_authentification_401(client, scene, entetes):
    reponse = client.get(f"/items/{scene['perceuse']}/reviews", headers=entetes(scene["a"]))
    assert (reponse.status_code, reponse.json()) == (401, CORPS_401)
    assert reponse.headers["www-authenticate"] == "Bearer"


# --- Avis d'un objet (AC-7) ---


def test_lire_avis_objet_200_anonymes_et_ordonnes(client, scene):
    # Given deux avis sur la perceuse : A (4, commentaire) puis C (5, sans commentaire)
    _deposer(client, scene["a"], {"reservation_id": scene["termine"], "rating": 4, "comment": "Bien."})
    r_c = _reserver(client, scene["c"], scene["perceuse"], -10, -8)
    _deposer(client, scene["c"], {"reservation_id": r_c, "rating": 5})
    # When un tiers (B, le propriétaire) lit les avis
    reponse = client.get(f"/items/{scene['perceuse']}/reviews", headers=_bearer(scene["b"]["jeton"]))
    # Then 200, du plus récent au plus ancien, moyenne au dixième, aucune identité
    assert reponse.status_code == 200
    corps = reponse.json()
    assert set(corps) == {"count", "average", "reviews"}
    assert (corps["count"], corps["average"]) == (2, 4.5)
    assert [(a["rating"], a["comment"]) for a in corps["reviews"]] == [(5, None), (4, "Bien.")]
    assert all(set(a) == CHAMPS_AVIS_PUBLIC for a in corps["reviews"])
    for identite in ("a@exemple.org", "c@exemple.org", "reservation_id", "author", "borrower"):
        assert identite not in reponse.text


def test_lire_avis_objet_isolation(client, scene):
    # Given un avis sur la perceuse ; When on lit les avis de la tente ; Then ils n'y sont pas
    _deposer(client, scene["a"], {"reservation_id": scene["termine"], "rating": 4})
    reponse = client.get(f"/items/{scene['tente']}/reviews", headers=_bearer(scene["a"]["jeton"]))
    assert reponse.json() == {"count": 0, "average": None, "reviews": []}


def test_lire_avis_objet_vide(client, scene):
    reponse = client.get(f"/items/{scene['perceuse']}/reviews", headers=_bearer(scene["c"]["jeton"]))
    assert (reponse.status_code, reponse.json()) == (200, {"count": 0, "average": None, "reviews": []})


def test_lire_avis_objet_absent_404(client, scene):
    reponse = client.get("/items/999999/reviews", headers=_bearer(scene["a"]["jeton"]))
    assert (reponse.status_code, reponse.json()) == (404, {"detail": "Objet introuvable"})


@pytest.mark.parametrize("identifiant", ["0", "abc", str(2**63)])
def test_lire_avis_objet_identifiant_invalide_422(client, scene, identifiant):
    assert client.get(f"/items/{identifiant}/reviews", headers=_bearer(scene["a"]["jeton"])).status_code == 422


# --- Base indisponible (AC-11) ---


@pytest.mark.parametrize(("methode", "chemin", "corps"), [
    ("POST", "/reviews", {"reservation_id": 1, "rating": 4}),
    ("GET", "/items/1/reviews", None),
], ids=["deposer", "lire"])
def test_avis_base_indisponible_503(base_injoignable, caplog, methode, chemin, corps):
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.request(methode, chemin, json=corps, headers=_bearer(create_access_token("1")))
    assert (reponse.status_code, reponse.json()) == (503, {"detail": "Service indisponible"})
