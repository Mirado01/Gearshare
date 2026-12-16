#!/bin/sh
# Démarrage du conteneur frontend (PLAN-SOCLE-S4, étape 2 ; S4-D5 : validation au démarrage).
#  1. Vérifie la configuration : en cas d'erreur, une ligne par variable et code 1.
#  2. Remplace ce script par la commande demandée (exec : uvicorn reçoit directement les signaux).
set -e

python -m app.check_config

exec "$@"
