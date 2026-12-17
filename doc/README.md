# Documentation GearShare

Ce dossier explique ce que nous construisons, pourquoi, comment nous l'avons fait et comment nous l'avons vérifié (cahier de cadrage, p. 19).

## Chemin de lecture conseillé

1. [`cahier-des-charges.md`](cahier-des-charges.md) : le besoin et les exigences officielles.
2. [`agent/cadrage-initial.md`](agent/cadrage-initial.md) : notre cadrage, les incohérences relevées et la feuille de route.
3. [`adr/`](adr/) : nos décisions structurantes.
   - [ADR-000](adr/ADR-000-depart-de-zero.md) : socle construit depuis zéro.
   - [ADR-001](adr/ADR-001-architecture-trois-services.md) : architecture à trois services et backend en couches.
   - [ADR-002](adr/ADR-002-frontiere-socle-authentification.md) : frontière entre socle et authentification.
   - [ADR-003](adr/ADR-003-client-de-test-httpx2.md) : `httpx2` comme client du TestClient.
   - [ADR-004](adr/ADR-004-acces-aux-donnees-et-migrations.md) : accès aux données, configuration et migrations.
   - [ADR-005](adr/ADR-005-hachage-et-jwt.md) : hachage argon2 des mots de passe et jetons JWT (S5).
   - [ADR-006](adr/ADR-006-client-http-frontend-httpx2.md) : `httpx2` seul comme client HTTP du frontend (S4-D2).
4. [`features/`](features/) : fiches (PRD) du socle et des fonctionnalités.
5. [`implementation-plans/`](implementation-plans/) : plans d'implémentation validés.
6. [`reviews/`](reviews/) : critiques du reviewer et reviews de PR, recopiées telles quelles.
7. [`runbook.md`](runbook.md) : installation, démarrage, tests, migrations, dépannage.
8. [`architecture/`](architecture/) : [les trois services, page d'accueil et page 503](architecture/architecture.md) (S4) ; [backend, accès aux données et migrations](architecture/backend-donnees.md).
9. [`agent/`](agent/) : journal de travail avec l'agent ([`journal.md`](agent/journal.md)) et prompts significatifs ([`prompts/`](agent/prompts/)).

## À venir

- `architecture/` : modèle de données, matrice d'autorisation.
- `user-flows/` : parcours utilisateurs.
- `retour-experience.md` : bilan honnête de l'usage de l'agent.

## Source pédagogique

[`sources/synthese_cours_developpement_gearshare.pdf`](sources/synthese_cours_developpement_gearshare.pdf) : synthèse du cours (séances 0 à 6) et cahier de cadrage du professeur.
