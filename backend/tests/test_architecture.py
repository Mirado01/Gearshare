"""Règle d'architecture : toute route reçoit la session par SessionDep, jamais par get_db directement.

Revue PR S3a, points C1 et m2 : avec la portée par défaut, le commit de get_db s'exécuterait APRÈS
l'envoi de la réponse. SessionDep (portée « function ») est donc la seule porte d'accès autorisée.

Règle vérifiée : dans le code de l'application (backend/app), aucun module autre que app/db.py ne fait
référence à get_db (import, appel, Depends, alias). Les tests, eux, peuvent remplacer get_db.
Vérification par analyse syntaxique (module ast de la bibliothèque standard), qui ne dépend ni de la
mise en forme du code ni du fonctionnement interne de FastAPI.
"""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def _noms(noeud: ast.AST) -> str | None:
    """Nom porté par un nœud : identifiant, attribut (base.get_db) ou nom importé."""
    if isinstance(noeud, ast.Name):
        return noeud.id
    if isinstance(noeud, ast.Attribute):
        return noeud.attr
    if isinstance(noeud, ast.alias):
        return noeud.name
    return None


def references_a_get_db(racine: Path) -> list[str]:
    """Liste « chemin:ligne » de chaque référence à get_db hors de <racine>/db.py."""
    trouvees = []
    for fichier in sorted(racine.rglob("*.py")):
        if fichier == racine / "db.py":
            continue
        arbre = ast.parse(fichier.read_text(encoding="utf-8"), filename=str(fichier))
        lignes = sorted({n.lineno for n in ast.walk(arbre) if _noms(n) == "get_db"})
        trouvees += [f"{fichier.relative_to(racine).as_posix()}:{ligne}" for ligne in lignes]
    return trouvees


def test_le_detecteur_trouve_get_db_hors_de_db_py(tmp_path):
    # Given un petit paquet avec db.py, un module correct et trois usages fautifs
    (tmp_path / "db.py").write_text("def get_db():\n    yield\nSessionDep = object()\n")
    (tmp_path / "correct.py").write_text(
        "from app.db import SessionDep\n\ndef route(session: SessionDep):\n    return session  # get_db\n"
    )
    (tmp_path / "routers").mkdir()
    (tmp_path / "routers" / "direct.py").write_text(
        "from fastapi import Depends\nfrom app.db import get_db\n\ndef route(s=Depends(get_db)):\n    return s\n"
    )
    (tmp_path / "alias.py").write_text("from app.db import get_db as session\n")
    (tmp_path / "attribut.py").write_text("import app.db as base\n\nDEP = base.get_db\n")

    # When le détecteur parcourt le paquet
    trouvees = references_a_get_db(tmp_path)

    # Then les usages fautifs sont signalés (fichier:ligne), ni db.py ni le commentaire ne le sont
    assert trouvees == [
        "alias.py:1",
        "attribut.py:3",
        "routers/direct.py:2",
        "routers/direct.py:4",
    ]


def test_le_code_de_l_application_n_utilise_get_db_que_dans_db_py():
    # Given le code réel de l'application
    # When le détecteur le parcourt
    # Then get_db n'apparaît nulle part ailleurs que dans app/db.py
    assert references_a_get_db(APP) == []
