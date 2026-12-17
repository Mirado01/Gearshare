"""Règles communes aux formulaires d'inscription et de connexion (FEATURE-001, étape 5 ; AC-10, AC-16 ;
plan T9, T10). Cours, séance 5, §6.6, p. 11 : CSRF."""

import logging

import httpx2
import pytest
from aides_formulaires import jeton_csrf, repondre, set_cookies

FORMULAIRES = ["/inscription", "/connexion"]
CHAMPS = {"email": "a@exemple.org", "mot_de_passe": "Mot-de-passe-temoin-42"}


@pytest.mark.parametrize("chemin", FORMULAIRES)
@pytest.mark.parametrize(
    "cas", ["jeton_absent", "jeton_different", "tout_absent", "cookie_absent"]
)
def test_post_sans_csrf_renvoie_403_sans_appel_au_backend(client, backend_simule, chemin, cas):
    # Given un formulaire affiché (cookie anti-CSRF posé), puis une soumission sans jeton valide
    csrf = jeton_csrf(client, chemin)
    if cas == "jeton_absent":
        donnees = dict(CHAMPS)
    elif cas == "jeton_different":
        donnees = {**CHAMPS, "csrf": csrf[:-1] + ("A" if csrf[-1] != "A" else "B")}
    elif cas == "tout_absent":
        donnees = {}
    else:  # requête venue d'ailleurs : le champ est recopié, mais le navigateur n'a pas le cookie
        client.cookies.clear()
        donnees = {**CHAMPS, "csrf": csrf}
    backend_simule.repondre(repondre(201, {"id": 1, "email": "a@exemple.org"}))

    # When le POST arrive au frontend
    reponse = client.post(chemin, data=donnees, follow_redirects=False)

    # Then 403 (jamais 422 : la vérification passe avant les autres champs), aucun appel à l'API,
    # aucun cookie de session posé ni supprimé (AC-10)
    assert reponse.status_code == 403
    assert "Requête refusée" in reponse.text
    assert backend_simule.requetes == []
    assert set_cookies(reponse, "gearshare_session") == []


@pytest.mark.parametrize("chemin", FORMULAIRES)
@pytest.mark.parametrize(
    "panne",
    [repondre(503), lambda requete: (_ for _ in ()).throw(httpx2.ConnectError("refus"))],
    ids=["api_503", "reseau"],
)
def test_post_api_indisponible_renvoie_503(client, backend_simule, chemin, panne):
    # Given une API qui répond 503 (base injoignable, AC-16) ou un backend injoignable
    csrf = jeton_csrf(client, chemin)
    backend_simule.repondre(panne)
    # When le formulaire est soumis
    page = client.post(chemin, data={**CHAMPS, "csrf": csrf}, follow_redirects=False)
    # Then la page 503 de S4, sans cookie de session
    assert page.status_code == 503
    assert "service momentanément indisponible" in page.text
    assert set_cookies(page, "gearshare_session") == []


@pytest.mark.parametrize("chemin", FORMULAIRES)
def test_formulaires_sans_validation_html(client, chemin):
    # Given / When la page du formulaire
    page = client.get(chemin).text
    # Then aucun attribut de validation : l'API seule décide (T10) ; mot de passe masqué
    for attribut in ("required", "minlength", "maxlength", "pattern", 'type="email"'):
        assert attribut not in page, attribut
    assert 'type="password" name="mot_de_passe"' in page


@pytest.mark.parametrize("chemin", FORMULAIRES)
def test_email_reaffiche_est_echappe(client, backend_simule, chemin):
    # Given une saisie qui contient du HTML, refusée par l'API (422)
    csrf = jeton_csrf(client, chemin)
    backend_simule.repondre(repondre(422))
    saisie = '"><script>alert(1)</script>'
    # When la page est réaffichée avec l'e-mail conservé
    page = client.post(chemin, data={"csrf": csrf, "email": saisie, "mot_de_passe": "x"})
    # Then la saisie est échappée (autoescape de Jinja2), jamais interprétée
    assert page.status_code == 422
    assert "<script>alert(1)</script>" not in page.text
    assert "&lt;script&gt;" in page.text


@pytest.mark.parametrize("chemin", FORMULAIRES)
def test_mot_de_passe_jamais_journalise(client, backend_simule, chemin, caplog):
    # Given une soumission refusée par l'API, puis une API hors contrat
    csrf = jeton_csrf(client, chemin)
    with caplog.at_level(logging.DEBUG):
        for statut in (422, 500):
            backend_simule.repondre(repondre(statut))
            client.post(chemin, data={**CHAMPS, "csrf": csrf})
    # Then ni le mot de passe ni l'e-mail dans les journaux du frontend
    assert CHAMPS["mot_de_passe"] not in caplog.text
    assert CHAMPS["email"] not in caplog.text
