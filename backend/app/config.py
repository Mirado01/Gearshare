"""Configuration du backend, lue dans l'environnement (cours p. 9 : 12-factor, aucun secret en dur).

La configuration n'est JAMAIS lue à l'import (point de vigilance de notre relecture S2) :
get_settings() la construit au premier appel, puis la garde en cache.
Seules les variables d'environnement du processus sont lues : c'est Compose qui lit .env.
"""

from functools import lru_cache

from pydantic import EmailStr, Field, PostgresDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Seul pilote installé (ADR-004, D2) : une URL « postgresql:// » chargerait psycopg2.
SCHEMA_ATTENDU = "postgresql+psycopg"

# S5-D2 (décision de l'équipe) : 64 caractères au moins pour la clé de signature des JWT.
JWT_SECRET_LONGUEUR_MIN = 64
# Seuil de PyJWT pour HS256 (RFC 7518, § 3.2), compté en octets : vérifié en plus (S5-D2).
JWT_SECRET_OCTETS_MIN = 32
# Durée maximale d'un jeton : 1440 minutes, soit 24 h (décision de l'équipe du 2026-12-17, revue PR S5, m1).
# Sans borne, une durée énorme passait check_config puis faisait échouer create_access_token (OverflowError).
JWT_EXPIRE_MINUTES_MAX = 1440
# EVOL-002 : intervalle de la tâche de reprise de l'outbox, en secondes (1 s à 1 h).
OUTBOX_POLL_SECONDS_MAX = 3600


def exiger_32_octets(cle: str) -> str:
    """Refuse une clé de moins de 32 octets UTF-8 (sinon PyJWT émet InsecureKeyLengthWarning)."""
    if len(cle.encode("utf-8")) < JWT_SECRET_OCTETS_MIN:
        raise ValueError(f"trop courte (au moins {JWT_SECRET_OCTETS_MIN} octets UTF-8)")
    return cle


class ReglagesOutbox(BaseSettings):
    """EVOL-002 (AC-9, AC-10) : tâche périodique d'envoi des notifications ; désactivée par les tests.

    Classe à part : le lifespan de app/main.py ne lit QUE ces deux variables au démarrage. Entrer dans
    TestClient(app) ne lit toujours pas la configuration complète (configuration paresseuse, EA-2 ;
    test_creation_du_client_de_test_sans_configuration). Settings en hérite : check_config les valide.
    """

    model_config = SettingsConfigDict(hide_input_in_errors=True)

    outbox_enabled: bool = Field(default=True, alias="OUTBOX_ENABLED")
    outbox_poll_seconds: int = Field(default=10, alias="OUTBOX_POLL_SECONDS", ge=1, le=OUTBOX_POLL_SECONDS_MAX)


class Settings(ReglagesOutbox):
    # S5, T1 : aucune valeur reçue dans le texte d'une erreur de validation (mot de passe, clé).
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    database_url: PostgresDsn = Field(alias="DATABASE_URL")
    # SecretStr : masquée dans repr ; lue en clair seulement par app/security/tokens.py.
    jwt_secret: SecretStr = Field(alias="JWT_SECRET", min_length=JWT_SECRET_LONGUEUR_MIN)
    # S5-D3 : durée de validité des jetons, 30 minutes par défaut, 24 h au plus.
    jwt_expire_minutes: int = Field(
        default=30, alias="JWT_EXPIRE_MINUTES", gt=0, le=JWT_EXPIRE_MINUTES_MAX
    )

    # EVOL-001 (AC-22) : serveur SMTP de l'envoi des codes. Hôte et expéditeur obligatoires ; STARTTLS
    # vrai par défaut (sûr) ; la pile de développement vise Mailpit, sans TLS, par .env / Compose.
    smtp_host: str = Field(alias="SMTP_HOST", min_length=1)
    smtp_port: int = Field(default=587, alias="SMTP_PORT", ge=1, le=65535)
    smtp_from: EmailStr = Field(alias="SMTP_FROM")
    smtp_starttls: bool = Field(default=True, alias="SMTP_STARTTLS")
    smtp_username: str | None = Field(default=None, alias="SMTP_USERNAME")
    smtp_password: SecretStr | None = Field(default=None, alias="SMTP_PASSWORD")

    @field_validator("smtp_username", "smtp_password", mode="before")
    @classmethod
    def vide_vaut_absent(cls, valeur: object) -> object:
        """Compose transmet "" quand la variable n'est pas définie dans .env : équivaut à absente."""
        return None if valeur == "" else valeur

    @model_validator(mode="after")
    def identifiants_smtp_ensemble(self) -> "Settings":
        if (self.smtp_username is None) != (self.smtp_password is None):
            raise ValueError("SMTP_USERNAME et SMTP_PASSWORD vont ensemble (les deux ou aucun)")
        # Revue de la PR EVOL-001 (m2) : des identifiants sans STARTTLS partiraient en clair.
        if self.smtp_username is not None and not self.smtp_starttls:
            raise ValueError("SMTP_USERNAME et SMTP_PASSWORD exigent SMTP_STARTTLS=true")
        return self

    @field_validator("database_url")
    @classmethod
    def pilote_psycopg(cls, valeur: PostgresDsn) -> PostgresDsn:
        if valeur.scheme != SCHEMA_ATTENDU:
            raise ValueError(f"le schéma doit être {SCHEMA_ATTENDU}://")
        # Sans nom de base, psycopg se connecterait à la base du nom de l'utilisateur (revue PR S3a, M5).
        if not (valeur.path or "").strip("/"):
            raise ValueError("le nom de la base est absent")
        return valeur

    @field_validator("jwt_secret")
    @classmethod
    def cle_utilisable(cls, valeur: SecretStr) -> SecretStr:
        cle = valeur.get_secret_value()
        # Revue PR S5, m4 (décision de l'équipe du 2026-12-17) : 64 espaces ne sont pas une clé.
        if not cle.strip():
            raise ValueError("composée uniquement d'espaces")
        # Ne peut pas échouer tant que le minimum est de 64 caractères : garde-fou si ce minimum
        # baisse un jour (S5-D2 ; revue PR S5, m3).
        exiger_32_octets(cle)
        return valeur


@lru_cache
def get_settings() -> Settings:
    return Settings()
