"""Identité visuelle (feature/identite-visuelle) : la présentation change, pas le comportement.

La feuille de style est un fichier statique du frontend seul (aucun appel à l'API, aucune session) ;
toutes les pages la chargent, sont adaptées au mobile et gardent les mêmes liens de navigation.
"""

import re

from aides_formulaires import repondre

LIENS_NAVIGATION = ("/", "/materiel", "/historique", "/profil", "/materiel/nouveau")


def test_feuille_de_style_servie_sans_appel(client, backend_simule):
    # Given / When la feuille de style est demandée, sans session
    reponse = client.get("/static/gearshare.css")
    # Then 200 en text/css, sans appel au backend
    assert reponse.status_code == 200
    assert reponse.headers["content-type"].startswith("text/css")
    assert ":root" in reponse.text and "@media" in reponse.text
    assert backend_simule.requetes == []


def test_feuille_de_style_sans_ressource_externe(client):
    # Aucune police ni ressource tierce : rien n'est chargé hors du frontend (pas d'appel réseau tiers)
    css = client.get("/static/gearshare.css").text
    assert "@import" not in css and not re.search(r"url\(\s*['\"]?https?:", css)


def test_fichier_statique_absent_404(client):
    assert client.get("/static/absent.css").status_code == 404


def test_traversee_de_chemin_refusee(client):
    # « .. » encodé : httpx normaliserait un « .. » littéral avant l'envoi (revue de la PR, 11)
    for chemin in ("/static/%2e%2e/main.py", "/static/..%2fmain.py", "/static/%2e%2e/%2e%2e/requirements.txt"):
        assert client.get(chemin).status_code == 404, chemin


def test_pages_chargent_le_style_et_sont_adaptees_au_mobile(client, backend_simule):
    # Given une page de formulaire (sans appel) et l'accueil (backend disponible)
    backend_simule.repondre(repondre(200, {"status": "ok", "database": "ok"}))
    for chemin in ("/connexion", "/inscription", "/"):
        page = client.get(chemin).text
        # Then la feuille de style, le viewport mobile et tous les liens de navigation existants
        assert 'href="/static/gearshare.css?v=1"' in page
        # Aucune ressource tierce dans les pages : ni script, ni feuille, ni police externes
        assert "<script" not in page and not re.search(r'(src|href)="(https?:)?//', page)
        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in page
        for lien in LIENS_NAVIGATION:
            assert f'href="{lien}"' in page, (chemin, lien)
        assert 'href="#contenu"' in page and 'id="contenu"' in page  # lien d'évitement (accessibilité)


# --- Navigation simplifiée (2026-12-18) : un seul lien « Mon profil » pour le compte ---


def _entete(page: str) -> str:
    return page[page.index("<header"):page.index("</header>")]


def test_entete_un_seul_lien_de_compte(client):
    # Given / When une page quelconque, sans session
    entete = _entete(client.get("/inscription").text)
    # Then l'en-tête propose « Mon profil », mais ni la connexion ni l'inscription
    assert '<a href="/profil">Mon profil</a>' in entete
    for absent in ('href="/connexion"', 'href="/inscription"', "Se connecter", "Créer un compte", "Pas encore de compte"):
        assert absent not in entete


def test_mon_profil_sans_session_mene_a_la_connexion_qui_propose_l_inscription(client, backend_simule):
    # Given un visiteur non connecté
    # When il suit « Mon profil »
    reponse = client.get("/profil", follow_redirects=False)
    # Then il est redirigé vers la connexion, sans appel à l'API ...
    assert (reponse.status_code, reponse.headers["location"]) == (303, "/connexion")
    assert backend_simule.requetes == []
    # ... dont le formulaire est suivi du lien vers l'inscription
    page = client.get("/connexion").text
    contenu = page[page.index("</header>"):]
    formulaire = contenu.index('<form method="post" action="/connexion">')
    lien = contenu.index('Pas encore de compte ? <a href="/inscription">Créer un compte</a>')
    assert formulaire < lien
