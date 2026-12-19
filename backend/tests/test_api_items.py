"""API des objets : publication et consultation (FEATURE-002, étape 3 ; AC-1 à AC-6, AC-8).

Base de test réelle. Cours, séance 5, p. 11 : jeton absent, altéré et expiré, pas seulement le succès.
"""

import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings
from app.db import get_session_factory
from app.main import app
from app.security.tokens import create_access_token
from tests.comptes import inscrire_verifie  # EVOL-001 : compte utilisable = vérifié

TITRE = "Perceuse sans fil"
DESCRIPTION = "Avec deux batteries.\nÀ rendre chargée."
CORPS = {"title": TITRE, "description": DESCRIPTION}
CORPS_401 = {"detail": "Authentification requise"}


def _bearer(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}"}


def _nombre_d_objets(engine) -> int:
    with engine.connect() as connexion:
        return connexion.execute(text("SELECT count(*) FROM items")).scalar_one()


def _autre_compte() -> tuple[int, str]:
    """Second étudiant, validé en base ; renvoie (identifiant, jeton)."""
    session = get_session_factory()()
    try:
        autre = inscrire_verifie(session, "autre@exemple.org", "Mot-de-passe-autre-42")
        session.commit()
        return autre.id, create_access_token(str(autre.id))
    finally:
        session.close()


def _publier(client, jeton, corps=CORPS):
    return client.post("/items", json=corps, headers=_bearer(jeton))


# --- Publication (AC-1, AC-2) ---


def test_publier_renvoie_201_et_l_objet(client, compte, jeton, engine):
    # Given un étudiant authentifié
    # When il publie un objet
    reponse = _publier(client, jeton)

    # Then 201, avec EXACTEMENT les champs d'ItemRead (aucun champ interne ; revue du plan, m7)
    assert reponse.status_code == 201
    corps = reponse.json()
    # EVOL-003 (AC-11) : has_photo, faux à la publication ; jamais les octets de la photo
    assert set(corps) == {"id", "title", "description", "owner_id", "created_at", "has_photo"}
    assert corps["has_photo"] is False
    assert (corps["title"], corps["description"], corps["owner_id"]) == (TITRE, DESCRIPTION, compte[0])
    assert datetime.fromisoformat(corps["created_at"]).tzinfo is not None
    # And l'objet est enregistré une fois
    assert _nombre_d_objets(engine) == 1


def test_le_proprietaire_est_le_titulaire_du_jeton(client, compte, jeton, engine):
    # Given deux étudiants A (fixture compte) et B
    id_b, jeton_b = _autre_compte()

    # When chacun publie un objet
    objet_a = _publier(client, jeton).json()
    objet_b = _publier(client, jeton_b, {"title": "Tente", "description": "Deux places."}).json()

    # Then chaque objet appartient au titulaire du jeton qui l'a publié, en réponse comme en base
    assert (objet_a["owner_id"], objet_b["owner_id"]) == (compte[0], id_b)
    with engine.connect() as connexion:
        proprietaires = dict(connexion.execute(text("SELECT id, owner_id FROM items")).all())
    assert proprietaires == {objet_a["id"]: compte[0], objet_b["id"]: id_b}


@pytest.mark.parametrize("champ", ["owner_id", "id"])
def test_champ_non_prevu_refuse(client, compte, jeton, engine, champ):
    # Given un étudiant authentifié et un autre étudiant B
    id_b, _ = _autre_compte()
    # When il envoie un champ non prévu, par exemple pour publier au nom de B
    reponse = _publier(client, jeton, {**CORPS, champ: id_b})
    # Then 422 (extra="forbid") sur ce champ, et rien n'est enregistré (AC-2)
    assert reponse.status_code == 422
    assert [e["loc"] for e in reponse.json()["detail"]] == [["body", champ]]
    assert _nombre_d_objets(engine) == 0


# --- Authentification (AC-3) ---


def _jeton_expire(compte):
    maintenant = datetime.now(UTC)
    charge = {"sub": str(compte[0]), "iat": maintenant - timedelta(minutes=10), "exp": maintenant - timedelta(seconds=1)}
    return jwt.encode(charge, get_settings().jwt_secret.get_secret_value(), algorithm="HS256")


@pytest.mark.parametrize(
    "entetes",
    [
        lambda compte, jeton: {},
        lambda compte, jeton: _bearer(jeton[:-2] + ("aa" if not jeton.endswith("aa") else "bb")),
        lambda compte, jeton: _bearer(_jeton_expire(compte)),
    ],
    ids=["sans_jeton", "signature_alteree", "expire"],
)
def test_publier_sans_authentification_refuse(client, compte, jeton, engine, entetes):
    # Given un corps JSON bien formé (un JSON malformé donne 422 avant l'authentification ; m5)
    # When il est envoyé sans jeton valide
    reponse = client.post("/items", json=CORPS, headers=entetes(compte, jeton))
    # Then 401 avec WWW-Authenticate et le corps fixe ; rien n'est enregistré (AC-3)
    assert reponse.status_code == 401
    assert reponse.headers["www-authenticate"] == "Bearer"
    assert reponse.json() == CORPS_401
    assert _nombre_d_objets(engine) == 0


# --- Données invalides et limites (AC-4) ---


@pytest.mark.parametrize(
    "corps",
    [
        {"description": DESCRIPTION},
        {"title": "", "description": DESCRIPTION},
        {"title": " \t\n ", "description": DESCRIPTION},
        {"title": "t" * 101, "description": DESCRIPTION},
        {"title": 42, "description": DESCRIPTION},
        {"title": "Per\u0000ceuse", "description": DESCRIPTION},
        {"title": TITRE},
        {"title": TITRE, "description": "   "},
        {"title": TITRE, "description": "d" * 2001},
        {"title": TITRE, "description": "Avec\u0000NUL"},
    ],
    ids=[
        "titre_absent", "titre_vide", "titre_blanc", "titre_trop_long", "titre_entier", "titre_avec_nul",
        "description_absente", "description_blanche", "description_trop_longue", "description_avec_nul",
    ],
)
def test_publier_donnees_invalides(client, compte, jeton, engine, corps):
    # Given un étudiant authentifié
    # When les données sont invalides (dont le caractère NUL, que PostgreSQL refuserait en 500 ; C1)
    reponse = _publier(client, jeton, corps)
    # Then 422 sans la saisie (format de FEATURE-001), et rien n'est enregistré
    assert reponse.status_code == 422
    # (un NUL est échappé en \\u0000 dans le JSON : on cherche des fragments de la saisie, pas la chaîne
    # brute, qui ne pourrait jamais apparaître ; revue de la PR, m1)
    for erreur in reponse.json()["detail"]:
        assert set(erreur) - {"ctx"} == {"loc", "type", "msg"}  # ctx : bornes de longueur seulement
        assert set(erreur.get("ctx", {})) <= {"min_length", "max_length"}
        for valeur in corps.values():
            if isinstance(valeur, str) and valeur.strip():
                for fragment in valeur.split("\x00"):
                    if len(fragment.strip()) >= 4:  # « NUL » seul figure dans notre message fixe
                        assert fragment[:20] not in erreur["msg"]
    assert "ceuse" not in reponse.text
    assert _nombre_d_objets(engine) == 0


def test_limites_acceptees(client, compte, jeton):
    # Given un titre de 100 caractères et une description de 2 000 (une fois les espaces retirés)
    corps = {"title": "  " + "t" * 100 + "  ", "description": "d" * 2000}
    # When / Then 201 : les bornes sont incluses
    reponse = _publier(client, jeton, corps)
    assert reponse.status_code == 201
    assert (len(reponse.json()["title"]), len(reponse.json()["description"])) == (100, 2000)


def test_espaces_retires(client, compte, jeton, engine):
    # Given un titre et une description entourés d'espaces et de sauts de ligne
    reponse = _publier(client, jeton, {"title": "  Tente \n", "description": "\n Deux places. \t"})
    # When / Then ils sont enregistrés sans ces espaces ; ceux de l'intérieur sont conservés
    assert (reponse.json()["title"], reponse.json()["description"]) == ("Tente", "Deux places.")
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT title FROM items")).scalar_one() == "Tente"


# --- Consultation (AC-5, AC-6) ---


def test_consulter_l_objet_d_un_autre(client, compte, jeton):
    # Given un objet publié par A, et un étudiant B authentifié
    objet = _publier(client, jeton).json()
    _, jeton_b = _autre_compte()
    # When B consulte l'annonce
    reponse = client.get(f"/items/{objet['id']}", headers=_bearer(jeton_b))
    # Then 200, avec le même objet (AC-5)
    assert reponse.status_code == 200
    assert reponse.json() == objet
    # And le propriétaire la consulte aussi (AC-5 : « propriétaire ou non » ; revue de la PR, m6)
    assert client.get(f"/items/{objet['id']}", headers=_bearer(jeton)).json() == objet


@pytest.mark.parametrize("entetes", [{}, _bearer("a.b.c")], ids=["sans_jeton", "jeton_malforme"])
def test_consulter_sans_authentification_refuse(client, compte, jeton, entetes):
    # Given un objet publié
    objet = _publier(client, jeton).json()
    # When il est demandé sans jeton valide
    reponse = client.get(f"/items/{objet['id']}", headers=entetes)
    # Then 401 (D2 : annonce réservée aux étudiants connectés)
    assert reponse.status_code == 401
    assert reponse.json() == CORPS_401


def test_objet_absent_404(client, compte, jeton):
    # Given aucun objet d'identifiant 999
    # When / Then 404 au corps fixe (AC-6)
    reponse = client.get("/items/999", headers=_bearer(jeton))
    assert reponse.status_code == 404
    assert reponse.json() == {"detail": "Objet introuvable"}


@pytest.mark.parametrize("identifiant", ["0", "-1", str(2**63), "abc"])
def test_identifiant_invalide_422(client, compte, jeton, identifiant):
    # Given un identifiant hors de 1..2^63-1 ou non entier
    # When / Then 422, jamais 500 (au-delà de BIGINT, la requête SQL échouerait ; AC-6)
    reponse = client.get(f"/items/{identifiant}", headers=_bearer(jeton))
    assert reponse.status_code == 422
    assert reponse.json()["detail"][0]["loc"] == ["path", "item_id"]


# --- Base indisponible (AC-8) ---


@pytest.mark.parametrize(("methode", "chemin"), [("POST", "/items"), ("GET", "/items/1")])
def test_base_injoignable_503(base_injoignable, caplog, methode, chemin):
    # Given un jeton valide et une base injoignable. Le 503 vient de get_current_user, qui lit la base
    # en premier : ce test vérifie que le gestionnaire global vaut aussi pour cette route (m3).
    jeton = create_access_token("1")
    with caplog.at_level(logging.DEBUG, logger="gearshare"), TestClient(app) as client:
        reponse = client.request(methode, chemin, json=CORPS if methode == "POST" else None, headers=_bearer(jeton))
    # Then 503 pour les deux routes (AC-8 ; revue de la PR, m2) au corps fixe
    assert reponse.status_code == 503
    assert reponse.json() == {"detail": "Service indisponible"}


# --- Contrat OpenAPI ---


def test_openapi_documente_les_routes_items(client):
    chemins = client.get("/openapi.json").json()["paths"]
    assert set(chemins["/items"]["post"]["responses"]) >= {"201", "401", "422"}
    assert set(chemins["/items/{item_id}"]["get"]["responses"]) >= {"200", "401", "404", "422"}
