---
description: Analyse du dépôt, stabilisation du socle (Docker, sécurité, tests) et documentation de base
---
Objectif : amener le socle GearShare à un état conforme à @doc/cahier-des-charges.md, sans ajouter de fonctionnalité. Travaille sur une branche `chore/stabilisation-socle`.

Phase A — Analyse en lecture seule. Décris : arborescence, services Compose, couches du backend, tables et migrations, frontend et appels API, authentification, tests existants (lance-les). Liste les écarts avec le cahier des charges et la stack (secrets en dur, accès DB depuis le frontend, règles métier mal placées, N+1, SQL concaténé, statuts incorrects, démarrage non reproductible), classés par gravité. Écris `doc/agent/analyse-initiale.md`. STOP : attends notre validation de la liste des écarts.

Phase B — Démarrage reproductible. Fais fonctionner du premier coup `git clone` + `cp .env.example .env` + `docker compose up` : `.env.example` complet, Dockerfiles, 3 services, DNS interne, volume nommé pour PostgreSQL, healthchecks et `depends_on: service_healthy`, migrations Alembic automatiques, erreurs de config explicites. Prouve-le avec `docker compose down -v` puis `up --build` et des appels réels. Mets à jour `doc/runbook.md`. Commit.

Phase C — Audit sécurité (mots de passe, JWT, routes protégées, propriété des ressources, 401/403, champs exposés, injection SQL, secrets, cookie/CSRF). Écris `doc/agent/audit-securite-socle.md`. STOP : attends notre validation, puis corrige uniquement les constats validés, un commit et un test par correction.

Phase D — Matrice d'autorisation (rôle × action × ressource → statut) dans `doc/architecture/matrice-autorisation.md`, puis un test par ligne (Given/When/Then) plus les cas token absent/invalide/expiré, 404, 422, 409, créneaux adjacents et chevauchants. Lance toute la suite avec couverture.

Phase E — Documentation : `doc/architecture/` (diagrammes Mermaid, modèle de données), `doc/user-flows/` (les 5 parcours, en indiquant ce qui est implémenté et testé), `doc/README.md`. Ouvre la PR sans merger. Complète la section « Commandes du dépôt » de CLAUDE.md. Journalise dans `doc/agent/journal.md`.
