"""Messages d'erreur précis à l'inscription et à la réservation (2026-12-18).

Le frontend choisit un message d'après les codes structurés de l'API (statut, `loc`, `type`, bornes
`ctx`, corps fixe du 422 « passé ») ; il ne recopie aucune règle : la borne affichée vient de l'API,
et aucun texte ou détail technique de l'API n'est réaffiché.
"""

import httpx2
import pytest
from aides_formulaires import jeton_csrf, repondre
from markupsafe import escape

from app import api_client
from app.api_client import DonneesInvalides, ErreurChamp

EMAIL = "a@exemple.org"
MOT_DE_PASSE = "Mot-de-passe-temoin-42"


def _erreur(loc, type_, ctx=None, msg="message technique de l'API"):
    erreur = {"loc": loc, "type": type_, "msg": msg}
    if ctx is not None:
        erreur["ctx"] = ctx
    return erreur


# --- Client : lecture des erreurs structurées du 422 ---


@pytest.fixture
def api(backend_simule):
    from app.config import get_settings

    get_settings.cache_clear()
    with api_client.construire_client(get_settings(), httpx2.MockTransport(backend_simule)) as client:
        yield client
    get_settings.cache_clear()


def test_client_inscription_422_lit_champ_type_et_bornes(api, backend_simule):
    corps = {"detail": [_erreur(["body", "password"], "string_too_short", {"min_length": 8}),
                        _erreur(["body", "email"], "value_error", msg="Adresse e-mail invalide")]}
    backend_simule.repondre(repondre(422, corps))
    assert api_client.inscrire(api, EMAIL, "court") == DonneesInvalides((
        ErreurChamp("password", "string_too_short", min_length=8),
        ErreurChamp("email", "value_error"),
    ))


@pytest.mark.parametrize(
    ("fabrique", "attendu"),
    [
        (lambda r: httpx2.Response(422, content=b"pas du json"), ()),
        (lambda r: httpx2.Response(422, content=b"null"), ()),
        (repondre(422, [{"loc": ["body", "password"], "type": "t"}]), ()),
        (repondre(422, {"detail": "texte"}), ()),
        (repondre(422, {"detail": [1, "x", {"loc": "body", "type": "t"}, {"loc": [], "type": "t"},
                                   {"loc": ["a"], "type": 3}, {"loc": ["body", 3], "type": "json_invalid"}]}), ()),
        (repondre(422, {"detail": [_erreur(["body", "password"], "string_too_short", {"min_length": "8", "pattern": "x"})]}),
         (ErreurChamp("password", "string_too_short"),)),
        (repondre(422, {"detail": [_erreur(["body", "password"], "string_too_short", {"min_length": True})]}),
         (ErreurChamp("password", "string_too_short"),)),
    ],
    ids=["non_json", "json_null", "racine_liste", "detail_texte", "elements_mal_formes", "borne_non_entiere", "borne_booleenne"],
)
def test_client_422_mal_forme_reste_un_refus_sans_detail(api, backend_simule, fabrique, attendu):
    # Un corps inattendu ne provoque ni erreur ni lecture hasardeuse : les éléments mal formés sont
    # ignorés, une borne qui n'est pas un entier aussi
    backend_simule.repondre(fabrique)
    assert api_client.inscrire(api, EMAIL, MOT_DE_PASSE) == DonneesInvalides(attendu)


# --- Page d'inscription ---


def _inscrire(client, backend_simule, statut, corps, mot_de_passe=MOT_DE_PASSE):
    csrf = jeton_csrf(client, "/inscription")
    backend_simule.repondre(repondre(statut, corps))
    return client.post("/inscription", data={"csrf": csrf, "email": EMAIL, "mot_de_passe": mot_de_passe})


@pytest.mark.parametrize(
    ("erreurs", "message"),
    [
        ([_erreur(["body", "password"], "string_too_short", {"min_length": 8})],
         "Le mot de passe doit contenir au moins 8 caractères."),
        # La borne vient de l'API : une autre valeur serait affichée telle quelle (aucune règle recopiée)
        ([_erreur(["body", "password"], "string_too_short", {"min_length": 12})],
         "Le mot de passe doit contenir au moins 12 caractères."),
        ([_erreur(["body", "password"], "string_too_long", {"max_length": 128})],
         "Le mot de passe doit contenir au plus 128 caractères."),
        ([_erreur(["body", "password"], "string_too_short")], "Le mot de passe est trop court."),
        ([_erreur(["body", "email"], "value_error", msg="Adresse e-mail invalide")],
         "L'adresse e-mail n'est pas valide."),
        ([_erreur(["body", "email"], "value_error"), _erreur(["body", "password"], "string_too_short", {"min_length": 8})],
         "L'adresse e-mail n'est pas valide. Le mot de passe doit contenir au moins 8 caractères."),
        ([_erreur(["body", "autre"], "inconnu")], "Données invalides : vérifiez les champs du formulaire."),
    ],
    ids=["mdp_court", "borne_de_l_api", "mdp_long", "mdp_court_sans_borne", "email", "deux_erreurs", "inconnue"],
)
def test_inscription_422_message_precis(client, backend_simule, erreurs, message):
    # Given l'API qui refuse l'inscription avec des erreurs structurées
    # When le visiteur soumet le formulaire
    page = _inscrire(client, backend_simule, 422, {"detail": erreurs})
    # Then 422, message précis en français ; ni le msg technique de l'API, ni le mot de passe ;
    # e-mail conservé, formulaire de nouveau utilisable
    assert page.status_code == 422
    assert str(escape(message)) in page.text
    assert "String should" not in page.text and "Value error" not in page.text
    assert MOT_DE_PASSE not in page.text
    assert f'value="{EMAIL}"' in page.text and 'name="csrf"' in page.text


def test_inscription_409_adresse_deja_inscrite(client, backend_simule):
    page = _inscrire(client, backend_simule, 409, {"detail": "Adresse e-mail déjà utilisée"})
    assert page.status_code == 409
    assert "Cette adresse e-mail possède déjà un compte." in page.text


# --- Page de l'annonce : réservation ---

OBJET = {"id": 5, "owner_id": 7, "has_photo": False, "title": "Perceuse", "description": "Deux batteries.", "created_at": "2026-12-17T10:00:00+00:00"}


def _reserver(client, backend_simule, statut, corps):
    from aides_formulaires import JETON, selon_chemin

    client.cookies.set("gearshare_session", JETON)
    backend_simule.repondre(selon_chemin({
        "/items/5": repondre(200, OBJET),
        "/items/5/reservations": repondre(200, []),
        "/items/5/suggestions": repondre(200, []),  # EVOL-005
        "/items/5/reviews": repondre(200, {"count": 0, "average": None, "reviews": []}),
        "/users/me": repondre(200, {"id": 8, "email": "e@exemple.org", "has_avatar": False}),  # EVOL-003 : pas le propriétaire
        "/reservations": repondre(statut, corps),
    }))
    csrf = jeton_csrf(client, "/materiel/5")
    return client.post("/materiel/5/reservations", data={"csrf": csrf, "debut": "2030-01-20", "fin": "2030-01-21"})


@pytest.mark.parametrize(
    ("statut", "corps", "message"),
    [
        (409, {"detail": "Créneau déjà réservé"}, "Ce créneau chevauche une réservation existante."),
        (403, {"detail": "Vous ne pouvez pas réserver votre propre objet"},
         "Vous ne pouvez pas réserver votre propre matériel."),
        (422, {"detail": "La réservation ne peut pas commencer dans le passé"},
         "La date de début doit être aujourd'hui ou ultérieure."),
        (422, {"detail": [_erreur(["body"], "value_error", msg="Value error, la date de fin précède la date de début")]},
         "La date de fin doit être identique ou postérieure à la date de début."),
        (422, {"detail": [_erreur(["body", "start_date"], "date_from_datetime_parsing", msg="Input should be a valid date")]},
         "Veuillez vérifier les dates saisies."),
        (422, {"detail": "x"}, "Veuillez vérifier les dates saisies."),
    ],
    ids=["chevauchement", "propre_materiel", "date_passee", "fin_avant_debut", "date_mal_formee", "autre_422"],
)
def test_reservation_refusee_message_precis(client, backend_simule, statut, corps, message):
    # Given l'API qui refuse la réservation
    # When l'étudiant réserve
    page = _reserver(client, backend_simule, statut, corps)
    # Then même statut, message précis, sans texte technique de l'API
    assert page.status_code == statut
    assert str(escape(message)) in page.text
    for technique in ("Value error", "Input should", "précède"):
        assert technique not in page.text
