"""Vérifie la configuration au démarrage du conteneur (AC-4).

Usage : python -m app.check_config
Code 0 si la configuration est valide ; sinon code 1 et une ligne par variable en défaut,
sans trace de pile et SANS la valeur reçue (une URL de base contient un mot de passe,
JWT_SECRET est une clé) : le champ « input » des erreurs n'est jamais lu.
"""

import sys

from pydantic import ValidationError

from app.config import JWT_EXPIRE_MINUTES_MAX, JWT_SECRET_LONGUEUR_MIN, OUTBOX_POLL_SECONDS_MAX, Settings

# Motif propre à chaque variable, quand l'erreur ne vient pas de nos validateurs (S5, T2).
_MOTIFS = {
    "DATABASE_URL": "valeur mal formée (URL PostgreSQL attendue)",
    "JWT_SECRET": f"trop courte (au moins {JWT_SECRET_LONGUEUR_MIN} caractères)",
    "JWT_EXPIRE_MINUTES": f"entier entre 1 et {JWT_EXPIRE_MINUTES_MAX} attendu (minutes)",
    # EVOL-001 (AC-22)
    "SMTP_HOST": "nom d'hôte du serveur SMTP attendu",
    "SMTP_PORT": "entier entre 1 et 65535 attendu",
    "SMTP_FROM": "adresse e-mail d'expéditeur attendue",
    "SMTP_STARTTLS": "true ou false attendu",
    # EVOL-002 (AC-10)
    "OUTBOX_ENABLED": "true ou false attendu",
    "OUTBOX_POLL_SECONDS": f"entier entre 1 et {OUTBOX_POLL_SECONDS_MAX} attendu (secondes)",
}


def _ligne(erreur: dict) -> str:
    variable = erreur["loc"][0] if erreur["loc"] else "configuration"
    if erreur["type"] == "missing":
        motif = "champ obligatoire"
    elif erreur["type"] == "value_error":
        # Message de notre propre validateur, qui ne reprend pas la valeur.
        motif = str(erreur["ctx"]["error"])
    else:
        motif = _MOTIFS.get(variable, "valeur invalide")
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
