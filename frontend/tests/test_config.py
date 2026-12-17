"""Configuration du frontend : BACKEND_URL obligatoire et validée (PLAN-SOCLE-S4, étape 2 ; S4-D5).

Les tests construisent Settings() directement et vident le cache de get_settings()
avant et après chaque test, comme ceux du backend (S4-R10).
"""

import pytest
from pydantic import ValidationError

from app import check_config
from app.config import Settings, get_settings


@pytest.fixture(autouse=True)
def cache_vide():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _variables_en_erreur(erreur: ValidationError) -> set:
    return {e["loc"][0] for e in erreur.errors()}


def test_config_backend_url_absente_est_signalee(monkeypatch):
    # Given aucune variable BACKEND_URL
    monkeypatch.delenv("BACKEND_URL", raising=False)

    # When la configuration est construite
    with pytest.raises(ValidationError) as erreur:
        Settings()

    # Then l'erreur nomme la variable
    assert _variables_en_erreur(erreur.value) == {"BACKEND_URL"}


@pytest.mark.parametrize(
    "url",
    [
        "ftp://backend:8000",  # schéma autre que http ou https
        "backend:8000",  # sans schéma
        "http://u:p@backend:8000",  # identifiants dans l'URL
        "http://backend:8000/api?x=1",  # chemin et requête
        "http://backend:8000/?",  # requête vide : appellerait « /?/health » (revue PR S4, m1)
        "http://backend:8000#",  # fragment vide (revue PR S4, m1)
    ],
    ids=["schema_ftp", "sans_schema", "identifiants", "chemin_et_requete", "requete_vide", "fragment_vide"],
)
def test_config_backend_url_invalide_est_signalee(monkeypatch, url):
    # Given une BACKEND_URL contraire à la règle de l'étape 2
    monkeypatch.setenv("BACKEND_URL", url)

    # When / Then elle est refusée, et l'erreur nomme la variable
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {"BACKEND_URL"}


def test_config_backend_url_valide_est_lue(monkeypatch):
    # Given l'adresse du backend par son nom DNS Compose
    monkeypatch.setenv("BACKEND_URL", "http://backend:8000")

    # When la configuration est lue par get_settings()
    settings = get_settings()

    # Then l'URL est retenue
    assert settings.backend_url.scheme == "http"
    assert settings.backend_url.host == "backend"
    assert settings.backend_url.port == 8000


@pytest.mark.parametrize(
    "absente",
    [True, False],
    ids=["variable_absente", "valeur_vide"],  # deux erreurs différentes de pydantic-settings
)
def test_check_config_affiche_la_variable_sans_trace_de_pile(monkeypatch, capsys, absente):
    # Given BACKEND_URL absente, ou présente mais vide
    if absente:
        monkeypatch.delenv("BACKEND_URL", raising=False)
    else:
        monkeypatch.setenv("BACKEND_URL", "")

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 1, une seule ligne qui nomme la variable, pas de trace de pile
    sortie = capsys.readouterr()
    lignes = sortie.err.strip().splitlines()
    assert code == 1
    assert len(lignes) == 1
    assert lignes[0].startswith("Configuration invalide : BACKEND_URL — ")
    assert "Traceback" not in sortie.out + sortie.err


def test_check_config_n_affiche_pas_la_valeur_recue(monkeypatch, capsys):
    # Given une URL refusée qui contient un mot de passe témoin
    monkeypatch.setenv("BACKEND_URL", "http://demo:temoin-secret@backend:8000")

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then la variable est nommée, mais ni le mot de passe ni l'URL n'apparaissent
    sortie = capsys.readouterr()
    assert code == 1
    assert "BACKEND_URL" in sortie.err
    assert "temoin-secret" not in sortie.out + sortie.err
    assert "@backend" not in sortie.out + sortie.err


def test_check_config_accepte_une_configuration_valide(monkeypatch, capsys):
    # Given une BACKEND_URL valide
    monkeypatch.setenv("BACKEND_URL", "http://backend:8000")

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 0 et rien sur la sortie d'erreur
    assert code == 0
    assert capsys.readouterr().err == ""


# --- FEATURE-001, étape 4 : COOKIE_SECURE (plan T8) ---


def test_cookie_secure_vrai_par_defaut(monkeypatch):
    # Given BACKEND_URL valide et aucune variable COOKIE_SECURE (oubli en production)
    monkeypatch.setenv("BACKEND_URL", "http://backend:8000")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    # When / Then les cookies sont marqués Secure par défaut
    assert Settings().cookie_secure is True


@pytest.mark.parametrize(("valeur", "attendu"), [("false", False), ("true", True)])
def test_cookie_secure_est_lue(monkeypatch, valeur, attendu):
    # Given COOKIE_SECURE renseignée (false : poste de développement en HTTP)
    monkeypatch.setenv("BACKEND_URL", "http://backend:8000")
    monkeypatch.setenv("COOKIE_SECURE", valeur)
    # When / Then la valeur est retenue
    assert Settings().cookie_secure is attendu


def test_check_config_signale_cookie_secure_invalide(monkeypatch, capsys):
    # Given une valeur qui n'est pas un booléen
    monkeypatch.setenv("BACKEND_URL", "http://backend:8000")
    monkeypatch.setenv("COOKIE_SECURE", "peut-etre")
    # When la vérification de démarrage s'exécute
    code = check_config.main()
    # Then code 1, un motif propre à la variable (pas celui des URL), sans la valeur reçue
    sortie = capsys.readouterr()
    assert code == 1
    assert sortie.err.strip().splitlines() == [
        "Configuration invalide : COOKIE_SECURE — booléen attendu (true ou false)"
    ]
    assert "peut-etre" not in sortie.err
