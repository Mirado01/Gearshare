"""Configuration Alembic pour les tests (S3a ; revue du plan, point I7 ; relecture humaine, correction 3).

Toute opération Alembic lancée par la suite passe par alembic_config_pour(url), qui applique
le garde-fou AVANT de construire la configuration : impossible de migrer, et encore moins
de défaire les migrations (downgrade base), sur une base qui n'est pas une base de test.
"""

from pathlib import Path

from alembic.config import Config

from tests.db_guard import ensure_test_database_url, url_application_originale

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def alembic_config_pour(url: str) -> Config:
    url_sure = ensure_test_database_url(url, url_application_originale())
    config = Config(str(ALEMBIC_INI))
    # render_as_string : str(URL) masquerait le mot de passe ; configparser exige de doubler les %.
    config.set_main_option(
        "sqlalchemy.url", url_sure.render_as_string(hide_password=False).replace("%", "%%")
    )
    # Ne pas laisser env.py reconfigurer la journalisation de pytest.
    config.attributes["configure_logger"] = False
    return config
