"""Page de recherche /materiel (FEATURE-003, étape 4 ; AC-9 à AC-14)."""

import re

import httpx2
import pytest
from aides_formulaires import JETON, repondre, set_cookies


def _objet(n: int, titre: str | None = None, description: str = "Description.") -> dict:
    return {"id": n, "owner_id": 7, "has_photo": False, "title": titre or f"Objet {n}", "description": description,
            "created_at": "2026-12-17T10:00:00+00:00"}


LIEN_ANNONCE = re.compile(r'href="/materiel/[0-9]+"')  # pas le lien /materiel/nouveau de la navigation


def _avec_session(client):
    client.cookies.set("gearshare_session", JETON)


def _page(client, backend_simule, corps, url="/materiel"):
    _avec_session(client)
    backend_simule.repondre(repondre(200, corps))
    return client.get(url)


# --- Session (AC-12) ---


def test_recherche_sans_session_redirige(client, backend_simule):
    reponse = client.get("/materiel?q=x", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []


def test_recherche_session_refusee_efface_le_cookie(client, backend_simule):
    _avec_session(client)
    backend_simule.repondre(repondre(401))
    reponse = client.get("/materiel", follow_redirects=False)
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    [efface] = set_cookies(reponse, "gearshare_session")
    assert "max-age=0" in efface.lower()


# --- Résultats (AC-9, AC-10) ---


def test_recherche_affiche_les_resultats_echappes(client, backend_simule):
    # Given une annonce dont le titre contient du HTML, et un mot-clé qui en contient aussi
    page = _page(client, backend_simule, [_objet(5, "<script>x</script>", "Desc & co")], '/materiel?q="><b>')
    # Then 200 ; titre en lien vers l'annonce, titre, description et mot-clé échappés ; pas de cache (m7)
    assert page.status_code == 200
    assert 'href="/materiel/5"' in page.text
    assert "&lt;script&gt;x&lt;/script&gt;" in page.text and "<script>x" not in page.text
    assert "Desc &amp; co" in page.text
    assert 'value="&#34;&gt;&lt;b&gt;"' in page.text and '"><b>' not in page.text
    assert page.headers["cache-control"] == "no-store"
    # And la page ne promet pas une « disponibilité » que rien ne vérifie (revue du plan, I4)
    assert "disponible" not in page.text.lower()


def test_recherche_affiche_le_debut_de_la_description(client, backend_simule):
    # Given une annonce à la description de 2 000 caractères, dont la fin est repérable (revue de la PR, m2)
    description = "mot " * 499 + "FINREPERABLE"
    page = _page(client, backend_simule, [_objet(5, "Long", description)])
    # Then seul le début est affiché, terminé par « ... »
    assert "FINREPERABLE" not in page.text
    assert "mot mot mot..." in page.text


def test_recherche_transmet_mot_cle_et_page(client, backend_simule):
    _page(client, backend_simule, [], "/materiel?q=++perceuse++&page=2")
    [requete] = backend_simule.requetes
    assert (requete.url.path, requete.headers["authorization"]) == ("/items", f"Bearer {JETON}")
    # Le mot-clé est transmis tel quel : retirer les espaces est l'affaire de l'API
    assert dict(requete.url.params) == {"q": "  perceuse  ", "limit": "21", "offset": "20"}


def test_recherche_liste_vide(client, backend_simule):
    page = _page(client, backend_simule, [], "/materiel?q=rien")
    assert page.status_code == 200
    assert "Aucune annonce ne correspond à votre recherche." in page.text
    assert "Résultats suivants" not in page.text and "Résultats précédents" not in page.text


# --- Pagination (AC-11) ---


def test_recherche_liens_de_pagination(client, backend_simule):
    # Given 21 annonces reçues pour la page 2 : 20 affichées, une suite existe
    page = _page(client, backend_simule, [_objet(n) for n in range(1, 22)], "/materiel?q=x&page=2")
    assert len(LIEN_ANNONCE.findall(page.text)) == 20
    assert 'href="/materiel?q=x&amp;page=3">Résultats suivants' in page.text
    assert 'href="/materiel?q=x&amp;page=1">Résultats précédents' in page.text


def test_recherche_sans_suite_ni_precedent(client, backend_simule):
    page = _page(client, backend_simule, [_objet(n) for n in range(1, 21)])
    assert len(LIEN_ANNONCE.findall(page.text)) == 20
    assert "Résultats suivants" not in page.text and "Résultats précédents" not in page.text


def test_recherche_mot_cle_encode_dans_les_liens(client, backend_simule):
    # Given un mot-clé qui contient &, =, #, ", < et é (revue du plan, I3)
    page = _page(client, backend_simule, [_objet(n) for n in range(1, 22)],
                 "/materiel?" + httpx2.QueryParams({"q": 'a&page=9 #"<é'}).__str__())
    # Then l'API a reçu exactement ce mot-clé, et le lien suivant l'encode pour l'URL
    assert dict(backend_simule.requetes[0].url.params)["q"] == 'a&page=9 #"<é'
    assert 'href="/materiel?q=a%26page%3D9+%23%22%3C%C3%A9&amp;page=2">Résultats suivants' in page.text


@pytest.mark.parametrize("valeur", ["0", "-1", "abc", "501", "1000", "01", "1.5"])
def test_recherche_page_invalide_vaut_1(client, backend_simule, valeur):
    _page(client, backend_simule, [], f"/materiel?page={valeur}")
    assert dict(backend_simule.requetes[0].url.params)["offset"] == "0"


# --- Erreurs (AC-13) et absence de règle (AC-14) ---


def test_recherche_422_reaffiche_la_saisie(client, backend_simule):
    _avec_session(client)
    backend_simule.repondre(repondre(422))
    page = client.get("/materiel?q=<i>trop</i>")
    assert page.status_code == 422
    assert 'value="&lt;i&gt;trop&lt;/i&gt;"' in page.text
    assert "Recherche refusée" in page.text
    assert "Aucune annonce" not in page.text


@pytest.mark.parametrize(
    ("fabrique", "statut"),
    [(repondre(503), 503), (lambda r: (_ for _ in ()).throw(httpx2.ConnectError("x")), 503), (repondre(500), 502)],
    ids=["api_503", "reseau", "api_500"],
)
def test_recherche_erreurs_de_l_api(client, backend_simule, fabrique, statut):
    _avec_session(client)
    backend_simule.repondre(fabrique)
    page = client.get("/materiel?q=x")
    assert page.status_code == statut
    assert set_cookies(page, "gearshare_session") == []


def test_recherche_sans_attribut_de_validation(client, backend_simule):
    page = _page(client, backend_simule, []).text
    assert '<form method="get" action="/materiel">' in page
    for attribut in ("required", "maxlength", "minlength", "pattern"):
        assert attribut not in page


def test_navigation_propose_la_recherche(client, backend_simule):
    backend_simule.repondre(repondre(200, {"status": "ok", "database": "ok"}))
    assert 'href="/materiel">Rechercher du matériel</a>' in client.get("/").text
