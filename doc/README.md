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
   - [ADR-007](adr/ADR-007-session-frontend-et-csrf.md) : session du frontend par cookie et protection CSRF (FEATURE-001).
   - [ADR-008](adr/ADR-008-isolation-reseau-de-la-base.md) : isolation de la base au niveau réseau (FEATURE-001).
   - [ADR-009](adr/ADR-009-messages-d-erreur-precis.md) : messages d'erreur précis à partir des erreurs structurées de l'API (accepté le 2026-12-18).
   - [ADR-010](adr/ADR-010-verification-email.md) : vérification de l'adresse e-mail par code, envoi SMTP direct et Mailpit (EVOL-001, proposé le 2026-12-18).
   - [ADR-011](adr/ADR-011-outbox-notifications.md) : notifications par e-mail, outbox transactionnelle et reprise dans le backend (EVOL-002, proposé le 2026-12-19).
   - [ADR-012](adr/ADR-012-photos-annonces.md) : photos des annonces et photo de profil, contrôle et ré-encodage par Pillow, stockage BYTEA, relais par le frontend (EVOL-003 et EVOL-004, proposé le 2026-12-19).
   - [ADR-013](adr/ADR-013-en-tetes-de-securite.md) : en-têtes de sécurité HTTP, CSP stricte (SEC-001, proposé le 2026-12-20, non validé).
   - [ADR-014](adr/ADR-014-limitation-des-connexions.md) : limitation des essais de connexion par adresse (SEC-002, proposé le 2026-12-20, non validé).
   - [ADR-015](adr/ADR-015-revocation-des-jetons.md) : révocation des jetons par version de compte, changement de mot de passe (EVOL-006, proposé le 2026-12-20, non validé).
   - [ADR-016](adr/ADR-016-durcissement-des-conteneurs.md) : durcissement des conteneurs, `no-new-privileges` et `cap_drop` (SEC-003, proposé le 2026-12-20, non validé).
4. [`features/`](features/) : fiches (PRD) du socle et des fonctionnalités.
5. [`implementation-plans/`](implementation-plans/) : plans d'implémentation validés.
6. [`reviews/`](reviews/) : critiques du reviewer et reviews de PR, recopiées telles quelles.
6bis. [`securite.md`](securite.md) : audit de sécurité du 2026-12-20, mesures prises, limites et vérifications restantes.
7. [`runbook.md`](runbook.md) : installation, démarrage, tests, migrations, dépannage.
8. [`architecture/`](architecture/) : [les trois services, leurs responsabilités et leurs réseaux](architecture/architecture.md) ; [backend : couches, comptes, objets, accès aux données et migrations](architecture/backend-donnees.md).
9. [`user-flows/`](user-flows/) : [gérer son compte](user-flows/gerer-son-compte.md) (inscription, vérification de l'adresse, connexion, profil et photo de profil, déconnexion, erreurs, matrice d'autorisation) ; [publier du matériel](user-flows/publier-du-materiel.md) (publication, photo de l'annonce, erreurs, matrice d'autorisation) ; [rechercher du matériel](user-flows/rechercher-du-materiel.md) (recherche, pagination, erreurs, limites) ; [réserver du matériel](user-flows/reserver-du-materiel.md) (créneaux à la journée, conflits, autorisation, notifications par e-mail, limites) ; [historique des prêts](user-flows/historique-des-prets.md) (emprunts et prêts, statuts, autorisation, limites) ; [laisser un avis](user-flows/laisser-un-avis.md) (dépôt après un emprunt terminé, consultation anonyme, refus, limites).
10. [`agent/`](agent/) : journal de travail avec l'agent ([`journal.md`](agent/journal.md)), prompts significatifs ([`prompts/`](agent/prompts/)) et [vérification finale du MVP](agent/verification-FEATURE-006-et-MVP.md).

## À venir

- `retour-experience.md` : bilan honnête de l'usage de l'agent (à rédiger par l'équipe, par exemple avec la commande `/retex`).

## Source pédagogique

[`sources/synthese_cours_developpement_gearshare.pdf`](sources/synthese_cours_developpement_gearshare.pdf) : synthèse du cours (séances 0 à 6) et cahier de cadrage du professeur.
