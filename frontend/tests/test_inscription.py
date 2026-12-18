"""Page d'inscription (FEATURE-001, étape 5 ; AC-11 ; plan T10, T11, T12).

Seul le transport vers l'API est simulé (BackendSimule) : le frontend relaie les réponses de l'API
et ne vérifie aucune règle métier.
"""

import json

import pytest
from aides_formulaires import jeton_csrf, repondre

EMAIL = "a@exemple.org"
MOT_DE_PASSE = "Mot-de-passe-temoin-42"


def test_page_inscription_contient_un_jeton_csrf(client, backend_simule):
    # Given un visiteur sans cookie
    # When il affiche la page d'inscription
    page = client.get("/inscription")
    # Then 200, un formulaire POST avec un champ caché égal au cookie anti-CSRF, sans appel à l'API
    assert page.status_code == 200
    assert '<form method="post" action="/inscription">' in page.text
    assert jeton_csrf(client, "/inscription") == client.cookies["gearshare_csrf"]
    assert backend_simule.requetes == []


def test_inscription_reussie_redirige_vers_la_verification(client, backend_simule):
    # Given la page d'inscription affichée, et l'API qui crée le compte
    csrf = jeton_csrf(client, "/inscription")
    backend_simule.repondre(repondre(201, {"id": 1, "email": EMAIL}))

    # When le visiteur soumet le formulaire
    reponse = client.post(
        "/inscription", data={"csrf": csrf, "email": EMAIL, "mot_de_passe": MOT_DE_PASSE}, follow_redirects=False
    )

    # Then 303 (Post/Redirect/Get), après un POST JSON vers /users. EVOL-001 (AC-17) : vers la page de
    # vérification de l'adresse, et non plus vers /connexion?inscrit=1 (seule assertion modifiée)
    assert reponse.status_code == 303
    assert reponse.headers["location"] == "/verification"
    assert len(backend_simule.requetes) == 1
    requete = backend_simule.requetes[0]
    assert (requete.method, requete.url.path) == ("POST", "/users")
    assert json.loads(requete.content) == {"email": EMAIL, "password": MOT_DE_PASSE}


@pytest.mark.parametrize(
    ("statut_api", "message"),
    [(409, "Cette adresse e-mail possède déjà un compte."), (422, "Données invalides : vérifiez les champs du formulaire.")],
    ids=["doublon", "donnees_invalides"],
)
def test_inscription_refusee_reaffiche_le_formulaire(client, backend_simule, statut_api, message):
    # Given l'API qui refuse l'inscription
    csrf = jeton_csrf(client, "/inscription")
    backend_simule.repondre(repondre(statut_api, {"detail": "détail de l'API à ne pas afficher"}))

    # When le visiteur soumet le formulaire
    page = client.post("/inscription", data={"csrf": csrf, "email": EMAIL, "mot_de_passe": MOT_DE_PASSE})

    # Then même statut, message générique fixe, e-mail conservé, mot de passe JAMAIS réaffiché,
    # aucune règle ni aucun détail de l'API recopié, nouveau formulaire utilisable (champ anti-CSRF)
    assert page.status_code == statut_api
    assert message in page.text
    assert f'value="{EMAIL}"' in page.text
    assert MOT_DE_PASSE not in page.text
    assert "détail de l'API" not in page.text
    assert 'name="csrf"' in page.text


def test_inscription_erreur_interne_de_l_api(client, backend_simule):
    # Given une API qui répond hors contrat (500)
    csrf = jeton_csrf(client, "/inscription")
    backend_simule.repondre(repondre(500))
    # When / Then page d'erreur générique, 502 (T12), sans le mot de passe
    page = client.post("/inscription", data={"csrf": csrf, "email": EMAIL, "mot_de_passe": MOT_DE_PASSE})
    assert page.status_code == 502
    assert "Une erreur est survenue" in page.text
    assert MOT_DE_PASSE not in page.text and EMAIL not in page.text
