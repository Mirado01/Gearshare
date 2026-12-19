"""API des réservations (FEATURE-004, étape 3 ; AC-1 à AC-7, AC-9).

« Aujourd'hui » est FIXÉ par app.dependency_overrides (revue du plan, I1) : les dates des tests ne
dépendent pas de l'horloge réelle. Base de test réelle.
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

AUJOURD_HUI = date(2030, 1, 1)
CORPS_401 = {"detail": "Authentification requise"}
ABSENT = object()  # champ retiré du corps


@pytest.fixture(autouse=True)
def jour_fixe():
    app.dependency_overrides[get_aujourd_hui] = lambda: AUJOURD_HUI
    yield
    app.dependency_overrides.pop(get_aujourd_hui, None)


def _j(n: int) -> str:
    return (AUJOURD_HUI + timedelta(days=n)).isoformat()


def _bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def _emprunteur() -> tuple[int, str]:
    session = get_session_factory()()
    try:
        compte = inscrire_verifie(session, "emprunteur@exemple.org", "Mot-de-passe-emprunt-42")
        session.commit()
        return compte.id, create_access_token(str(compte.id))
    finally:
        session.close()


@pytest.fixture
def scene(client, compte, jeton):
    """Un objet publié par le compte de test (propriétaire), et un emprunteur avec son jeton."""
    objet = client.post("/items", json={"title": "Perceuse", "description": "Deux batteries."}, headers=_bearer(jeton)).json()
    id_emprunteur, jeton_emprunteur = _emprunteur()
    return {"objet": objet["id"], "proprietaire": jeton, "emprunteur": id_emprunteur, "jeton": jeton_emprunteur}


def _reserver(client, jeton, item_id, debut, fin, **extra):
    return client.post(
        "/reservations", json={"item_id": item_id, "start_date": debut, "end_date": fin, **extra}, headers=_bearer(jeton)
    )


def _nombre(engine) -> int:
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM reservations")).scalar_one()


# --- Réservation nominale (AC-1) ---


def test_reserver_renvoie_201_et_la_reservation(client, scene, engine):
    reponse = _reserver(client, scene["jeton"], scene["objet"], _j(10), _j(12))
    assert reponse.status_code == 201
    corps = reponse.json()
    assert set(corps) == {"id", "item_id", "borrower_id", "start_date", "end_date", "created_at"}
    # L'emprunteur est le titulaire du jeton
    assert (corps["item_id"], corps["borrower_id"], corps["start_date"], corps["end_date"]) == (
        scene["objet"], scene["emprunteur"], _j(10), _j(12))
    assert _nombre(engine) == 1


@pytest.mark.parametrize(("debut", "fin"), [(_j(0), _j(0)), (_j(5), _j(5)), ("9999-12-31", "9999-12-31")],
                         ids=["aujourd_hui_un_jour", "un_seul_jour", "date_extreme"])
def test_reserver_cas_limites_acceptes(client, scene, debut, fin):
    # Aujourd'hui, un seul jour, et la plus grande date (revue du plan, m6) : acceptés
    assert _reserver(client, scene["jeton"], scene["objet"], debut, fin).status_code == 201


# --- Conflits (AC-2) ---


@pytest.mark.parametrize(("debut", "fin"), [(12, 14), (8, 10), (11, 11), (9, 13), (10, 12)],
                         ids=["dernier_jour_commun", "premier_jour_commun", "inclus", "englobant", "identique"])
def test_reserver_creneau_pris_409(client, scene, engine, debut, fin):
    # Given l'objet réservé du jour 10 au jour 12
    assert _reserver(client, scene["jeton"], scene["objet"], _j(10), _j(12)).status_code == 201
    # When une demande partage au moins un jour
    reponse = _reserver(client, scene["jeton"], scene["objet"], _j(debut), _j(fin))
    # Then 409 au corps fixe, et rien de plus n'est enregistré
    assert reponse.status_code == 409
    assert reponse.json() == {"detail": "Créneau déjà réservé"}
    assert _nombre(engine) == 1


def test_reserver_adjacent_et_autre_objet_acceptes(client, scene, engine):
    assert _reserver(client, scene["jeton"], scene["objet"], _j(10), _j(12)).status_code == 201
    assert _reserver(client, scene["jeton"], scene["objet"], _j(13), _j(15)).status_code == 201
    assert _reserver(client, scene["jeton"], scene["objet"], _j(7), _j(9)).status_code == 201
    autre = client.post("/items", json={"title": "Tente", "description": "x"}, headers=_bearer(scene["proprietaire"])).json()
    assert _reserver(client, scene["jeton"], autre["id"], _j(10), _j(12)).status_code == 201
    assert _nombre(engine) == 4


# --- Autorisation et existence (AC-3, AC-4) ---


def test_reserver_son_propre_objet_403(client, scene, engine):
    reponse = _reserver(client, scene["proprietaire"], scene["objet"], _j(1), _j(2))
    assert reponse.status_code == 403
    assert reponse.json() == {"detail": "Vous ne pouvez pas réserver votre propre objet"}
    assert _nombre(engine) == 0


def test_reserver_objet_absent_404(client, scene):
    reponse = _reserver(client, scene["jeton"], scene["objet"] + 1000, _j(1), _j(2))
    assert (reponse.status_code, reponse.json()) == (404, {"detail": "Objet introuvable"})


# --- Données invalides (AC-5) ---


def test_reserver_dans_le_passe_422_corps_fixe(client, scene, engine):
    reponse = _reserver(client, scene["jeton"], scene["objet"], _j(-1), _j(2))
    assert reponse.status_code == 422
    assert reponse.json() == {"detail": "La réservation ne peut pas commencer dans le passé"}
    assert _nombre(engine) == 0


@pytest.mark.parametrize(
    "corps",
    [
        {"start_date": _j(5), "end_date": _j(4)},
        {"start_date": None, "end_date": _j(4)},
        {"start_date": ABSENT},
        {"start_date": "2031-02-30", "end_date": "2031-03-01"},
        {"start_date": "demain", "end_date": _j(4)},
        {"item_id": 0},
        {"item_id": 2**63},
        {"item_id": "abc"},
        {"item_id": None},
        {"item_id": ABSENT},
        {"borrower_id": 1},
    ],
    ids=["fin_avant_debut", "debut_null", "debut_absent", "date_impossible", "date_texte",
         "item_0", "item_au_dela_de_bigint", "item_texte", "item_null", "item_absent", "emprunteur_impose"],
)
def test_reserver_donnees_invalides_422(client, scene, engine, corps):
    complet = {k: v for k, v in {"item_id": scene["objet"], "start_date": _j(1), "end_date": _j(2), **corps}.items() if v is not ABSENT}
    reponse = client.post("/reservations", json=complet, headers=_bearer(scene["jeton"]))
    assert reponse.status_code == 422
    for erreur in reponse.json()["detail"]:
        assert set(erreur) == {"loc", "type", "msg"}  # aucune borne de longueur ici, donc jamais de ctx
    assert "demain" not in reponse.text and "2031-02-30" not in reponse.text
    assert _nombre(engine) == 0


def test_reserver_fin_avant_debut_seule_erreur_du_modele_entier(client, scene):
    # Contrat lu par le frontend (messages précis, 2026-12-18) : « fin avant début » est la SEULE
    # erreur de loc ["body"] et de type value_error ; un autre validateur de modèle casserait ce test.
    reponse = _reserver(client, scene["jeton"], scene["objet"], _j(5), _j(4))
    assert reponse.status_code == 422
    assert [(e["loc"], e["type"]) for e in reponse.json()["detail"]] == [(["body"], "value_error")]


# --- Authentification (AC-6) ---


def _jeton_expire(id_compte):
    maintenant = datetime.now(UTC)
    charge = {"sub": str(id_compte), "iat": maintenant - timedelta(minutes=10), "exp": maintenant - timedelta(seconds=1)}
    return jwt.encode(charge, get_settings().jwt_secret.get_secret_value(), algorithm="HS256")


@pytest.mark.parametrize("entetes", [
    lambda s: {},
    lambda s: _bearer(s["jeton"][:-2] + ("aa" if not s["jeton"].endswith("aa") else "bb")),
    lambda s: _bearer(_jeton_expire(s["emprunteur"])),
], ids=["sans_jeton", "signature_alteree", "expire"])
def test_reserver_sans_authentification_401(client, scene, engine, entetes):
    reponse = client.post("/reservations", json={"item_id": scene["objet"], "start_date": _j(1), "end_date": _j(2)},
                          headers=entetes(scene))
    assert reponse.status_code == 401
    assert reponse.headers["www-authenticate"] == "Bearer"
    assert reponse.json() == CORPS_401
    assert _nombre(engine) == 0


# --- Périodes réservées d'un objet (AC-7) ---


def test_periodes_d_un_objet(client, scene, engine):
    # Given des réservations à venir (dans le désordre), une se terminant aujourd'hui et une terminée,
    # insérées en SQL (une réservation passée ne peut pas être créée par l'API)
    with engine.begin() as c:
        for debut, fin in [(20, 21), (-6, -4), (5, 6), (-2, 0)]:
            c.execute(text("INSERT INTO reservations (item_id, borrower_id, start_date, end_date) VALUES (:i, :b, :d, :f)"),
                      {"i": scene["objet"], "b": scene["emprunteur"], "d": _j(debut), "f": _j(fin)})
    reponse = client.get(f"/items/{scene['objet']}/reservations", headers=_bearer(scene["proprietaire"]))
    # Then les non terminées, par date de début, sans identité d'emprunteur (D7)
    assert reponse.status_code == 200
    assert reponse.json() == [
        {"start_date": _j(-2), "end_date": _j(0)},
        {"start_date": _j(5), "end_date": _j(6)},
        {"start_date": _j(20), "end_date": _j(21)},
    ]


def test_periodes_liste_vide_et_refus(client, scene):
    chemin = f"/items/{scene['objet']}/reservations"
    assert client.get(chemin, headers=_bearer(scene["jeton"])).json() == []
    absent = client.get(f"/items/{scene['objet'] + 1000}/reservations", headers=_bearer(scene["jeton"]))
    assert (absent.status_code, absent.json()) == (404, {"detail": "Objet introuvable"})
    for invalide in ("0", str(2**63), "abc"):
        assert client.get(f"/items/{invalide}/reservations", headers=_bearer(scene["jeton"])).status_code == 422
    sans = client.get(chemin)
    assert (sans.status_code, sans.json()) == (401, CORPS_401)


# --- Base indisponible (AC-9) ---


@pytest.mark.parametrize(("methode", "chemin"), [
    ("POST", "/reservations"), ("GET", "/items/1/reservations"),
    ("GET", "/items/1/suggestions"),  # EVOL-005, AC-8
])
def test_base_injoignable_503(base_injoignable, caplog, methode, chemin):
    jeton = create_access_token("1")
    corps = {"item_id": 1, "start_date": "2030-01-02", "end_date": "2030-01-03"} if methode == "POST" else None
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.request(methode, chemin, json=corps, headers=_bearer(jeton))
    assert (reponse.status_code, reponse.json()) == (503, {"detail": "Service indisponible"})


# --- EVOL-002 : notifications prévues avec la réservation (AC-1, AC-2) ---

MAINTENANT = datetime(2030, 1, 1, 8, 0, tzinfo=UTC)


@pytest.fixture
def maintenant_fixe():
    from app.dependencies import get_maintenant

    app.dependency_overrides[get_maintenant] = lambda: MAINTENANT
    yield
    app.dependency_overrides.pop(get_maintenant, None)


def _outbox(engine) -> list[tuple]:
    with engine.connect() as c:
        return [tuple(l) for l in c.execute(text(
            "SELECT reservation_id, kind, status, attempts, next_attempt_at FROM email_outbox ORDER BY kind"))]


def test_reservation_prevoit_les_notifications(client, scene, engine, maintenant_fixe):
    # When une réservation est confirmée
    reponse = _reserver(client, scene["jeton"], scene["objet"], _j(10), _j(12))
    # Then 201 inchangé, et deux notifications en attente, dues à l'instant de la requête
    assert reponse.status_code == 201
    identifiant = reponse.json()["id"]
    assert _outbox(engine) == [
        (identifiant, "confirmation_emprunteur", "en_attente", 0, MAINTENANT),
        (identifiant, "confirmation_proprietaire", "en_attente", 0, MAINTENANT),
    ]


def test_conflit_ne_prevoit_aucune_notification(client, scene, engine):
    assert _reserver(client, scene["jeton"], scene["objet"], _j(10), _j(12)).status_code == 201
    assert _reserver(client, scene["jeton"], scene["objet"], _j(11), _j(11)).status_code == 409
    assert _reserver(client, scene["proprietaire"], scene["objet"], _j(20), _j(21)).status_code == 403
    assert len(_outbox(engine)) == 2


def test_echec_de_l_outbox_annule_la_reservation(scene, engine, monkeypatch):
    """Revue du plan, I2 : même transaction, vérifiée par une connexion neuve après la réponse."""
    from app.repositories import outbox

    vraie = outbox.ajouter
    appels = []

    def ajouter_puis_echouer(*args, **kwargs):
        appels.append(1)
        if len(appels) == 2:
            raise RuntimeError("écriture de l'outbox impossible")
        return vraie(*args, **kwargs)

    monkeypatch.setattr(outbox, "ajouter", ajouter_puis_echouer)
    # When la seconde notification ne peut pas être écrite
    with TestClient(app, raise_server_exceptions=False) as autre_client:
        reponse = _reserver(autre_client, scene["jeton"], scene["objet"], _j(10), _j(12))
    # Then pas de succès, ni réservation ni notification enregistrée
    assert reponse.status_code == 500
    assert _nombre(engine) == 0
    assert _outbox(engine) == []
