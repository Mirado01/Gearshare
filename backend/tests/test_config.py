"""Configuration explicite (AC-4, parties DATABASE_URL et JWT_SECRET ; SOCLE-S3a et SOCLE-S5).

Les tests construisent Settings() directement, et vident le cache de get_settings()
avant et après chaque test : une valeur posée ici ne doit jamais fuir vers les tests
qui utilisent la base (revue du plan S3a, point C2).
"""

import pytest
from pydantic import ValidationError

from app import check_config
from app.config import Settings, exiger_32_octets, get_settings

URL_VALIDE = "postgresql+psycopg://demo:demo@db:5432/gearshare_test"


@pytest.fixture(autouse=True)
def caches_vides():
    # Seul get_settings : ces tests ne créent jamais d'engine. Vider aussi get_engine ferait naître
    # un second engine, jamais libéré, à côté de la fixture « engine » (revue PR S3a, I1).
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _variables_en_erreur(erreur: ValidationError) -> set:
    return {e["loc"][0] for e in erreur.errors()}


def test_config_database_url_absente_est_signalee(monkeypatch):
    # Given aucune variable DATABASE_URL
    monkeypatch.delenv("DATABASE_URL", raising=False)

    # When la configuration est construite
    with pytest.raises(ValidationError) as erreur:
        Settings()

    # Then l'erreur nomme la variable
    assert _variables_en_erreur(erreur.value) == {"DATABASE_URL"}


@pytest.mark.parametrize(
    "url",
    [
        "pas-une-url",  # pas une URL du tout
        "postgresql+psycopg://demo:demo@db:5432",  # aucun nom de base (revue PR S3a, M5)
    ],
)
def test_config_database_url_invalide_est_signalee(monkeypatch, url):
    # Given une DATABASE_URL inutilisable
    monkeypatch.setenv("DATABASE_URL", url)

    # When / Then
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {"DATABASE_URL"}


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://demo:demo@db:5432/gearshare",  # pilote par défaut : psycopg2, non installé
        "postgresql+psycopg2://demo:demo@db:5432/gearshare",  # psycopg2 explicite
    ],
)
def test_config_database_url_mauvais_pilote_est_signalee(monkeypatch, url):
    # Given une URL PostgreSQL bien formée, mais pour un pilote que l'application n'a pas
    monkeypatch.setenv("DATABASE_URL", url)

    # When / Then elle est refusée comme mal formée
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {"DATABASE_URL"}


def test_check_config_affiche_la_variable_sans_trace_de_pile(monkeypatch, capsys):
    # Given aucune variable DATABASE_URL
    monkeypatch.delenv("DATABASE_URL", raising=False)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 1, une ligne qui nomme la variable, pas de trace de pile
    sortie = capsys.readouterr()
    lignes = sortie.err.strip().splitlines()
    assert code == 1
    assert lignes == ["Configuration invalide : DATABASE_URL — champ obligatoire"]
    assert "Traceback" not in sortie.out + sortie.err


@pytest.mark.parametrize(
    "url",
    [
        # branche « value_error » : notre validateur (mauvais pilote)
        "postgresql+psycopg2://demo:temoin-secret@db:5432/gearshare",
        # branche « value_error », autre message : nom de base absent
        "postgresql+psycopg://demo:temoin-secret@db:5432",
        # branche générique : URL mal formée (port invalide) — 2e revue, I-b
        "postgresql+psycopg://demo:temoin-secret@db:abc/gearshare",
    ],
    ids=["mauvais_pilote", "sans_nom_de_base", "mal_formee"],
)
def test_check_config_n_affiche_pas_la_valeur_recue(monkeypatch, capsys, url):
    # Given une URL refusée qui contient un mot de passe témoin
    monkeypatch.setenv("DATABASE_URL", url)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then la variable est nommée, mais ni le mot de passe ni l'URL n'apparaissent
    sortie = capsys.readouterr()
    assert code == 1
    assert "DATABASE_URL" in sortie.err
    assert "temoin-secret" not in sortie.out + sortie.err
    assert "@db" not in sortie.out + sortie.err


def test_check_config_accepte_une_configuration_valide(monkeypatch, capsys):
    # Given une DATABASE_URL valide
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 0 et rien sur la sortie d'erreur
    assert code == 0
    assert capsys.readouterr().err == ""


# --- S5, étape 1 : JWT_SECRET obligatoire (AC-4), durée du jeton, valeurs jamais affichées ---

CLE_VALIDE = "k" * 64  # S5-D2 : 64 caractères


@pytest.mark.parametrize("cle", [None, "k" * 63], ids=["absente", "longueur_minimale_moins_un"])
def test_settings_jwt_secret_absent_ou_trop_court(monkeypatch, cle):
    # Given une DATABASE_URL valide et une JWT_SECRET absente ou trop courte
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    if cle is None:
        monkeypatch.delenv("JWT_SECRET", raising=False)
    else:
        monkeypatch.setenv("JWT_SECRET", cle)

    # When / Then la configuration est refusée, et l'erreur nomme la variable
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {"JWT_SECRET"}


def test_settings_jwt_secret_de_longueur_minimale_est_accepte(monkeypatch):
    # Given une clé d'exactement 64 caractères (cas limite)
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    monkeypatch.setenv("JWT_SECRET", CLE_VALIDE)

    # When / Then elle est acceptée et reste masquée dans repr
    settings = Settings()
    assert settings.jwt_secret.get_secret_value() == CLE_VALIDE
    assert CLE_VALIDE not in repr(settings)


def test_settings_jwt_secret_fait_d_espaces_est_refusee(monkeypatch, capsys):
    """Revue PR S5, m4 (décision de l'équipe du 2026-12-17) : une clé faite uniquement d'espaces."""
    # Given une clé de 68 espaces, assez longue mais vide de sens
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    monkeypatch.setenv("JWT_SECRET", " " * 68)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 1, une ligne qui nomme la variable et le motif
    assert code == 1
    assert capsys.readouterr().err.strip().splitlines() == [
        "Configuration invalide : JWT_SECRET — composée uniquement d'espaces"
    ]


def test_controle_des_32_octets_utf8():
    """S5-D2 : seuil de PyJWT en octets. Avec 64 caractères minimum, il ne peut pas échouer
    par la configuration : sa fonction est donc testée directement."""
    # 16 « é » = 32 octets UTF-8 : accepté ; 31 octets : refusé
    assert exiger_32_octets("é" * 16) == "é" * 16
    with pytest.raises(ValueError):
        exiger_32_octets("k" * 31)


@pytest.mark.parametrize(
    ("cle", "motif"),
    [(None, "champ obligatoire"), ("temoin-cle-courte", "trop courte (au moins 64 caractères)")],
    ids=["absente", "trop_courte"],
)
def test_check_config_signale_jwt_secret_sans_afficher_la_valeur(monkeypatch, capsys, cle, motif):
    # Given une DATABASE_URL valide et une JWT_SECRET absente ou trop courte
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    if cle is None:
        monkeypatch.delenv("JWT_SECRET", raising=False)
    else:
        monkeypatch.setenv("JWT_SECRET", cle)

    # When la vérification de démarrage s'exécute
    code = check_config.main()

    # Then code 1, une ligne qui nomme la variable, sans la valeur ni trace de pile
    sortie = capsys.readouterr()
    assert code == 1
    assert sortie.err.strip().splitlines() == [f"Configuration invalide : JWT_SECRET — {motif}"]
    assert "temoin-cle-courte" not in sortie.out + sortie.err
    assert "Traceback" not in sortie.out + sortie.err


def test_erreur_de_configuration_ne_contient_pas_la_valeur(monkeypatch):
    # Given une URL refusée qui contient un mot de passe témoin, et une clé refusée témoin
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://demo:temoin-mdp@db:5432/gearshare")
    monkeypatch.setenv("JWT_SECRET", "temoin-cle-courte")

    # When la configuration est construite
    with pytest.raises(ValidationError) as erreur:
        Settings()

    # Then le texte de l'erreur (qui finirait dans une trace) ne contient aucune des deux valeurs
    texte = str(erreur.value)
    assert "temoin-mdp" not in texte
    assert "temoin-cle-courte" not in texte


def test_settings_jwt_expire_minutes_par_defaut(monkeypatch):
    # Given aucune JWT_EXPIRE_MINUTES
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    monkeypatch.delenv("JWT_EXPIRE_MINUTES", raising=False)
    # When / Then 30 minutes (S5-D3)
    assert Settings().jwt_expire_minutes == 30


def test_settings_jwt_expire_minutes_maximale_est_acceptee(monkeypatch):
    # Given la durée maximale, 1440 minutes (24 h, décision de l'équipe du 2026-12-17, revue PR S5, m1)
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "1440")
    # When / Then elle est acceptée (cas limite)
    assert Settings().jwt_expire_minutes == 1440


@pytest.mark.parametrize(
    "valeur",
    ["0", "-5", "abc", "1441", "999999999999"],
    ids=["zero", "negatif", "pas_un_entier", "maximum_plus_un", "depassement_de_date"],
)
def test_settings_jwt_expire_minutes_invalide_est_signalee(monkeypatch, valeur):
    # Given une durée qui n'est pas un entier strictement positif
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", valeur)
    # When / Then
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {"JWT_EXPIRE_MINUTES"}


@pytest.mark.parametrize("valeur", ["0", "abc", "1441"], ids=["zero", "pas_un_entier", "trop_grande"])
def test_check_config_signale_jwt_expire_minutes(monkeypatch, capsys, valeur):
    # Given une durée invalide
    monkeypatch.setenv("DATABASE_URL", URL_VALIDE)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", valeur)
    # When la vérification de démarrage s'exécute
    code = check_config.main()
    # Then un motif propre à la variable, sans parler d'URL
    assert code == 1
    assert capsys.readouterr().err.strip().splitlines() == [
        "Configuration invalide : JWT_EXPIRE_MINUTES — entier entre 1 et 1440 attendu (minutes)"
    ]


# --- EVOL-001, étape 2 : configuration SMTP (AC-22) ---
# Les autres variables (base, clé) viennent de l'environnement de la suite (conftest).


@pytest.mark.parametrize(
    ("variable", "valeur"),
    [("SMTP_HOST", None), ("SMTP_FROM", None), ("SMTP_PORT", "0"), ("SMTP_PORT", "70000"),
     ("SMTP_FROM", "pas une adresse"), ("SMTP_STARTTLS", "peut-etre")],
    ids=["hote_absent", "expediteur_absent", "port_0", "port_70000", "expediteur_invalide", "starttls_invalide"],
)
def test_config_smtp_obligatoire_et_bornee(monkeypatch, variable, valeur):
    if valeur is None:
        monkeypatch.delenv(variable, raising=False)
    else:
        monkeypatch.setenv(variable, valeur)
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {variable}


@pytest.mark.parametrize("present", ["SMTP_USERNAME", "SMTP_PASSWORD"])
def test_config_smtp_identifiant_et_mot_de_passe_ensemble(monkeypatch, present):
    # Given un seul des deux identifiants SMTP ; Then refus (tous les deux, ou aucun)
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.setenv(present, "temoin-secret-smtp")
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert "temoin-secret-smtp" not in str(erreur.value)


def test_config_smtp_valeurs_par_defaut(monkeypatch):
    for variable in ("SMTP_PORT", "SMTP_STARTTLS", "SMTP_USERNAME", "SMTP_PASSWORD"):
        monkeypatch.delenv(variable, raising=False)
    reglages = Settings()
    assert (reglages.smtp_port, reglages.smtp_starttls, reglages.smtp_username, reglages.smtp_password) == (587, True, None, None)


def test_check_config_smtp_sans_valeur(monkeypatch, capsys):
    # Given un mot de passe SMTP sans identifiant ; Then une ligne, sans la valeur reçue
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.setenv("SMTP_PASSWORD", "temoin-secret-smtp")
    monkeypatch.setenv("SMTP_PORT", "0")
    code = check_config.main()
    sortie = capsys.readouterr().err
    assert code == 1
    assert "SMTP_PORT" in sortie and "temoin-secret-smtp" not in sortie


def test_config_smtp_identifiants_vides_valent_absents(monkeypatch):
    # Compose transmet "" quand .env ne définit pas la variable : pas d'authentification SMTP
    monkeypatch.setenv("SMTP_USERNAME", "")
    monkeypatch.setenv("SMTP_PASSWORD", "")
    reglages = Settings()
    assert (reglages.smtp_username, reglages.smtp_password) == (None, None)


def test_config_smtp_identifiants_sans_starttls_refuses(monkeypatch):
    # Given des identifiants SMTP avec STARTTLS désactivé (revue de la PR EVOL-001, m2)
    monkeypatch.setenv("SMTP_STARTTLS", "false")
    monkeypatch.setenv("SMTP_USERNAME", "gearshare")
    monkeypatch.setenv("SMTP_PASSWORD", "temoin-secret-smtp")
    # When la configuration est lue ; Then refus : le mot de passe SMTP partirait en clair
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert "temoin-secret-smtp" not in str(erreur.value)


# --- EVOL-002, étape 2 : tâche de reprise de l'outbox (AC-10) ---


def test_config_outbox_valeurs_par_defaut(monkeypatch):
    # Given aucune variable OUTBOX_* ; Then tâche active, toutes les 10 s
    monkeypatch.delenv("OUTBOX_ENABLED", raising=False)
    monkeypatch.delenv("OUTBOX_POLL_SECONDS", raising=False)
    reglages = Settings()
    assert (reglages.outbox_enabled, reglages.outbox_poll_seconds) == (True, 10)


@pytest.mark.parametrize("valeur", ["1", "3600"], ids=["minimum", "maximum"])
def test_config_outbox_intervalle_limites_acceptees(monkeypatch, valeur):
    monkeypatch.setenv("OUTBOX_POLL_SECONDS", valeur)
    assert Settings().outbox_poll_seconds == int(valeur)


@pytest.mark.parametrize(
    ("variable", "valeur"),
    [("OUTBOX_POLL_SECONDS", "0"), ("OUTBOX_POLL_SECONDS", "3601"), ("OUTBOX_POLL_SECONDS", "dix"),
     ("OUTBOX_ENABLED", "peut-etre")],
    ids=["intervalle_0", "intervalle_3601", "intervalle_non_entier", "activation_invalide"],
)
def test_config_outbox_invalide_est_signalee(monkeypatch, variable, valeur):
    monkeypatch.setenv(variable, valeur)
    with pytest.raises(ValidationError) as erreur:
        Settings()
    assert _variables_en_erreur(erreur.value) == {variable}


def test_check_config_signale_l_intervalle_de_l_outbox(monkeypatch, capsys):
    monkeypatch.setenv("OUTBOX_POLL_SECONDS", "0")
    code = check_config.main()
    sortie = capsys.readouterr().err
    assert code == 1
    assert "OUTBOX_POLL_SECONDS — entier entre 1 et 3600 attendu (secondes)" in sortie
