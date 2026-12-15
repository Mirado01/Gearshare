---
description: Test final de démarrage depuis un clone propre et revue globale de conformité
---
Simule un nouvel arrivant : clone le dépôt dans un dossier vide et applique exactement la procédure du runbook (`git clone`, `cp .env.example .env`, `docker compose up`) sans rien configurer d'autre. Vérifie que les 3 services sont sains, que les migrations sont appliquées, que l'application répond, puis exécute les 5 parcours essentiels. Note chaque friction et corrige le runbook ou la configuration (un commit par correction).
Fais ensuite la revue globale en lecture seule, point par point (conforme / non conforme / à vérifier, avec preuves) sur la checklist de l'annexe de @doc/cahier-des-charges.md et la section 16. Écris `doc/agent/revue-globale.md` et finalise l'index `doc/README.md`. Vérifie qu'aucun secret ni donnée personnelle ne figure dans le dépôt ou la doc.
