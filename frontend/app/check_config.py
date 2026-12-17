"""Vérifie la configuration au démarrage du conteneur (S4-D5 : validation au démarrage).

Usage : python -m app.check_config
Code 0 si la configuration est valide ; sinon code 1 et une ligne par variable en défaut,
sans trace de pile et SANS la valeur reçue (comme le backend).
"""

import sys

from pydantic import ValidationError

from app.config import Settings


def _ligne(erreur: dict) -> str:
    variable = erreur["loc"][0] if erreur["loc"] else "configuration"
    if erreur["type"] == "missing":
        motif = "champ obligatoire"
    elif variable == "COOKIE_SECURE":
        motif = "booléen attendu (true ou false)"
    elif erreur["type"] == "value_error":
        # Message de notre propre validateur, qui ne reprend pas la valeur.
        motif = str(erreur["ctx"]["error"])
    else:
        motif = "valeur mal formée (URL http ou https attendue)"
    return f"Configuration invalide : {variable} — {motif}"


def main() -> int:
    try:
        Settings()
    except ValidationError as exc:
        for erreur in exc.errors():
            print(_ligne(erreur), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
