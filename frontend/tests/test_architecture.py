"""Le frontend n'accède jamais à la base (CLAUDE.md ; ADR-001 ; cours, séance 4, §5.1, p. 8).

FEATURE-001, étape 4 : vérifié dans le code (aucun import d'accès aux données), dans les
dépendances installables, et dans la configuration (aucune variable de base de données).
"""

import ast
from pathlib import Path

from app.config import Settings

RACINE = Path(__file__).resolve().parents[1]
INTERDITES = {"sqlalchemy", "psycopg", "psycopg2", "asyncpg", "alembic"}


def test_le_code_du_frontend_n_importe_aucun_acces_aux_donnees():
    trouves = []
    for fichier in sorted((RACINE / "app").rglob("*.py")):
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(noeud, ast.Import):
                modules = [alias.name for alias in noeud.names]
            elif isinstance(noeud, ast.ImportFrom) and noeud.level == 0 and noeud.module:
                modules = [noeud.module]
            else:
                continue
            trouves += [f"{fichier.name}:{m}" for m in modules if m.split(".")[0] in INTERDITES]
    assert trouves == []


def test_les_dependances_du_frontend_n_ont_aucun_pilote_de_base():
    for nom in ("requirements.txt", "requirements-dev.txt"):
        lignes = (RACINE / nom).read_text(encoding="utf-8").lower().splitlines()
        paquets = {l.split("==")[0].split("[")[0].strip() for l in lignes if l.strip() and not l.startswith(("#", "-r"))}
        assert paquets.isdisjoint(INTERDITES | {"psycopg-binary"}), nom


def test_la_configuration_du_frontend_n_a_aucune_variable_de_base():
    champs = {nom.lower() for nom in Settings.model_fields} | {
        (champ.alias or "").lower() for champ in Settings.model_fields.values()
    }
    assert not any("database" in c or "postgres" in c for c in champs)
