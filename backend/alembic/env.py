"""Environnement d'exécution des migrations Alembic de GearShare (S3a, ADR-004).

Adapté du modèle généré par « alembic init » (alembic 1.20.1) :
- URL : option sqlalchemy.url si elle est renseignée (tests : URL de test explicite, déjà
  passée au garde-fou), sinon DATABASE_URL lue par la configuration de l'application ;
- journalisation configurée seulement si l'appelant ne l'interdit pas (les tests passent
  configure_logger=False pour ne pas modifier la journalisation de pytest) ;
- NullPool et dispose() : aucune connexion ne reste ouverte après la migration.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import get_settings
from app.models import Base

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or str(get_settings().database_url)


def run_migrations_offline() -> None:
    """Mode hors ligne : produit le SQL sans se connecter (alembic upgrade --sql)."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Mode normal : se connecte à la base et applique les migrations dans une transaction."""
    moteur = create_engine(_url(), poolclass=pool.NullPool)
    try:
        with moteur.connect() as connexion:
            context.configure(connection=connexion, target_metadata=target_metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        moteur.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
