---
description: Construit le socle technique GearShare depuis un dépôt vide (Docker, API, tests, base, frontend, sécurité), sans fonctionnalité métier
argument-hint: <étape du plan socle, ex. S1>
---
Contexte : nous partons d'un dépôt vide (décision consignée dans `doc/adr/ADR-000-depart-de-zero.md`). Le socle est décrit par `doc/features/SOCLE-001-socle-technique.md` et planifié dans `doc/implementation-plans/PLAN-SOCLE-001.md`. Objectif : un socle conforme à @doc/cahier-des-charges.md (sections 3 à 5), sans aucune règle métier.

Si la fiche ou le plan SOCLE-001 n'existent pas ou ne sont pas validés : rédige-les (même format que `/fiche` et `/plan`, sans signal/hypothèse/métrique, qui n'ont pas de sens pour de l'infrastructure), fais-les critiquer par le sous-agent `reviewer`, recopie sa critique dans `doc/reviews/`, puis STOP.

Sinon, réalise l'étape $ARGUMENTS du plan validé selon `/implementer` : branche `chore/socle-sN` depuis `main`, test avant le code dès qu'il y a du code Python, vérification par commande réelle pour l'infrastructure (sortie collée), un commit par lot, doc mise à jour (`doc/runbook.md`, `doc/architecture/`), journal, critique du reviewer sur le diff, PR sans merger. STOP à la fin de l'étape.

À chaque étape, indique la notion du cours appliquée (`doc/sources/synthese_cours_developpement_gearshare.pdf`, séances 0 à 5) et son utilité dans le projet.

Exigences de fin de socle : `git clone` + `cp .env.example .env` + `docker compose up` démarre les 3 services sains (healthchecks, `depends_on: service_healthy`), volume nommé pour PostgreSQL, DNS Compose, migrations Alembic appliquées automatiquement, erreurs de configuration explicites, suite pytest verte sur une base PostgreSQL de test isolée. Complète la section « Commandes du dépôt » de CLAUDE.md.

La matrice d'autorisation (`doc/architecture/matrice-autorisation.md`) n'est pas construite ici : elle naît avec FEATURE-001 et s'enrichit à chaque fonctionnalité, une ligne = un test.
