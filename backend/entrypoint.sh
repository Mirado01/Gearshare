#!/bin/sh
# Démarrage du conteneur backend (S3a ; ADR-004, D5 et D7).
#  1. Vérifie la configuration : en cas d'erreur, message d'une ligne par variable et code 1 (AC-4).
#  2. Applique les migrations UNIQUEMENT si le conteneur lance le serveur (décision D7, option b) :
#     « docker compose run backend pytest » ou « ... alembic ... » ne migrent pas la base de l'application.
#  3. Remplace ce script par la commande demandée (exec : uvicorn reçoit directement les signaux).
set -e

python -m app.check_config

if [ "$1" = "uvicorn" ]; then
    alembic upgrade head
fi

exec "$@"
