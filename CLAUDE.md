# GearShare — instructions permanentes pour Claude Code

Projet de groupe : plateforme de prêt de matériel entre étudiants. Nous sommes évalués sur la démarche autant que sur le résultat : fiche → plan validé → implémentation → tests → PR → review → merge → documentation, avec des traces authentiques dans `doc/`.

## Sources de vérité

- @doc/cahier-des-charges.md : exigences, périmètre, API, modèle de données, processus. Relis la section concernée avant chaque tâche.
- `doc/sources/synthese_cours_developpement_gearshare.pdf` : synthèse du cours et cahier de cadrage officiel du professeur. Consulte-la (pages ciblées) en cas de doute sur un principe ou une exigence. Si elle contredit le cahier des charges, la consigne du professeur prime : signale la contradiction.
- `doc/features/` et `doc/implementation-plans/` : fiche et plan de la feature en cours.
  Si `doc/cahier-des-charges.md` est absent, arrête-toi et dis-le.
- Décision d'équipe (2026-12-15) : nous ne disposons d'aucun socle de TP ; le socle technique est construit depuis zéro avant les fonctionnalités (écart assumé avec la p. 16 du PDF, voir `doc/adr/ADR-000-depart-de-zero.md`). Il suit la progression des séances 0 à 5 du cours.
- Quand tu appliques une notion du cours, dis brièvement laquelle (séance, page) et à quoi elle sert dans le projet. Ne présente jamais une proposition à toi comme une exigence du professeur.

## Stack imposée (ne jamais en changer sans autorisation écrite)

- Backend : Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic. Base : PostgreSQL 17.
- Frontend : application Python DISTINCTE du backend (rendu serveur, Jinja2), qui n'appelle que l'API REST HTTP/JSON.
- Docker + Docker Compose, au minimum 3 services : frontend, backend, db.
- Authentification : comptes, JWT, mots de passe hachés. Tests : pytest.

## Architecture

- Le frontend ne lit JAMAIS la base et ne contient AUCUNE règle métier. Pattern Post/Redirect/Get après un formulaire. Les services se joignent par leur nom DNS Compose, jamais par IP.
- Backend en couches : Router → Service → Repository → Model.
  - Router : traduit HTTP ↔ métier (URL, statuts, schémas). Pas de règle métier, pas de SQL.
  - Service : règles métier et exceptions métier. Ne connaît ni HTTP ni SQL.
  - Repository : accès aux données uniquement.
  - Model : tables et relations SQLAlchemy.
- Schémas Pydantic distincts XxxCreate / XxxUpdate / XxxRead ; toujours `response_model` ; jamais de champ interne exposé (ex. password_hash).
- Session SQLAlchemy injectée par dépendance FastAPI ; frontière transactionnelle centralisée (pas de `commit()` dispersés). Éviter le N+1.
- Les invariants sont aussi garantis en base (UNIQUE, FK, NOT NULL, CHECK, contrainte d'exclusion pour les créneaux), pas seulement en Python.
- Toute évolution du schéma passe par une migration Alembic relue avant application, avec retour arrière pensé.

## API REST

- URL orientées ressources au pluriel (`/items`, `/reservations`), la méthode exprime l'action. Routes littérales avant routes paramétrées. Routers par domaine.
- Statuts : 200, 201 création, 204 suppression, 400, 401 non authentifié, 403 interdit, 404, 409 conflit métier (ex. créneau pris), 422 donnée invalide, 503 dépendance indisponible (ex. base injoignable sur /health). Jamais de 500 pour une ressource absente ni pour une dépendance indisponible.

## Sécurité

- Mots de passe : jamais en clair, jamais chiffrés de façon réversible, jamais MD5/SHA-1/SHA-256 seuls ; bcrypt ou argon2 avec sel.
- JWT signé avec expiration, clé issue de l'environnement ; un JWT signé n'est pas chiffré : rien de sensible dedans.
- Autorisation toujours vérifiée côté backend (propriété de la ressource ; le MVP n'a pas de rôle global, voir ADR-001). Une protection visuelle côté frontend ne compte pas.
- Jamais de SQL concaténé avec une entrée utilisateur. Jamais de secret commité : seul `.env.example` (valeurs de démonstration) est versionné.

## Tests

- Chaque critère d'acceptation (AC) est relié à au moins un test pytest au format Given / When / Then. Le test s'écrit avant le code. Pour l'infrastructure pure (Dockerfile, Compose), la vérification est une commande réelle dont la sortie est collée.
- Toujours couvrir : nominal, données invalides, ressource inexistante, conflit, non connecté (401), jeton invalide ou expiré, sans permission (403), cas limites (dates, créneaux chevauchants/adjacents, liste vide).
- `parametrize` seulement si chaque valeur est un cas utile. Base PostgreSQL de test isolée, état remis à zéro. Ne pas mocker ce qu'on veut vérifier. Ne jamais désactiver un test pour le faire passer.

## Git

- Une branche par feature (`feature/nom-court`) ou par étape du socle (`chore/socle-sN`), jamais de commit direct sur `main` (seule exception : le commit initial du dépôt, autorisé et tracé dans le journal). Commits petits et fréquents, format conventionnel (feat, fix, test, docs, refactor, chore). Une étape = un commit cohérent qui laisse l'application fonctionnelle.
- Tu ne merges JAMAIS, pas de `push --force`. Toute nouvelle dépendance est justifiée dans le message de commit.

## Documentation

- Mets à jour `doc/` à chaque étape concernée : architecture, user-flows, features, implementation-plans, adr, agent, reviews, runbook, retour-experience.
- Rédige au « nous » : objectif de l'étape, ce qu'elle prépare, ce que nous avons vérifié, ce qui reste à faire. Aucun secret ni donnée personnelle.
- Journal : à la fin de chaque commande `/…` et de chaque demande significative, ajoute dans `doc/agent/journal.md` la date, la commande, les décisions, les erreurs (les tiennes comme celles qu'on t'a fait corriger) et les vérifications réelles. Il alimente le retour d'expérience : ne rien inventer ni embellir.

## Autonomie et points d'arrêt

Tu enchaînes seul les étapes d'un plan validé. Tu t'arrêtes (STOP) et attends notre réponse dans ces cas :

1. Fiche feature (ou fiche du socle) rédigée.
2. Plan rédigé (après critique du sous-agent `reviewer`).
3. Choix structurant ou décision métier importante : présente 2 ou 3 options avec leurs compromis, ne décide pas seul. Pour un choix technique secondaire, prends toi-même une décision simple et cohérente avec le cours, documente-la (ADR ou plan) et signale-la : ne nous demande pas de valider chaque détail.
4. Migration destructive ou risquée.
5. PR prête : tu ne merges pas. En travail solo, la review est la critique du `reviewer` + notre relecture tracée, présentée comme telle (pas une review par un pair).
6. Bloqué depuis une vingtaine de minutes, ou tests qui échouent après 3 tentatives de correction : résume ce que tu as essayé et demande.
   Ne modifie pas de fichier hors de ceux du plan sans le dire. Ne dis jamais « terminé » sans avoir exécuté les tests et collé leur sortie réelle.

## Commandes du dépôt

Complétée en S3a (2026-12-16) ; le détail et le dépannage sont dans `doc/runbook.md`.

- Démarrer : `cp .env.example .env` (une fois), puis `docker compose up --build -d`. Le backend vérifie sa configuration et migre la base au démarrage.
- Lancer les tests du backend : `docker compose run --build --rm backend pytest -v` (base `*_test` isolée, garde-fou).
- Lancer les tests du frontend : `docker compose run --build --rm --no-deps frontend pytest -v` (backend simulé, sans base).
- Mesurer la couverture (indicateur, sans seuil) : ajouter `--cov=app --cov-report=term-missing` à l'une ou l'autre commande.
- Créer une migration : `docker compose run --rm -v ./backend/alembic/versions:/app/alembic/versions backend alembic revision --rev-id 000N -m "titre"`, puis la relire avant commit.
- Appliquer ou vérifier une migration : `docker compose run --rm backend alembic upgrade head` ; `docker compose exec backend alembic current`.
- Remettre la base à zéro (destructif, accord humain requis) : `docker compose down -v`.

## Exigences pédagogiques complémentaires — obligatoires

### Respect du sujet

- Le sujet officiel est volontairement simple. La priorité est la qualité de conception, du code, des tests et de la démarche, pas la quantité de fonctionnalités.
- Le périmètre fonctionnel officiel est limité à : gestion du compte, publication de matériel, recherche, réservation sur un créneau, historique des prêts et avis après emprunt.
- Toute proposition supplémentaire doit être présentée comme facultative et soumise à validation humaine.
- Ne transforme jamais une hypothèse en exigence officielle.

### Traçabilité authentique

- Conserve les prompts significatifs réellement utilisés, les plans proposés, les retours du reviewer, les corrections demandées et les réponses de l'agent.
- Documente les erreurs réellement rencontrées, leur détection, leur correction et les vérifications effectuées.
- Ne fabrique jamais de prompt, de résultat de test, de review, de validation ou de décision.
- Distingue clairement les propositions de l'agent des décisions validées par nous.
- Les traces doivent permettre à un enseignant de comprendre notre démarche et de suivre les itérations.

### Justification des décisions

Pour chaque décision technique ou fonctionnelle importante, documente :

- le contexte et le problème ;
- les options envisagées ;
- la solution retenue ;
- les raisons de ce choix ;
- les compromis et conséquences.

Utilise des ADR pour les décisions structurantes.

### Validation humaine

- Nous gardons la responsabilité du besoin, du périmètre, des règles métier, de la sécurité et des décisions d'architecture.
- Tu peux analyser et proposer, mais tu ne valides jamais à notre place.
- Avant chaque étape nécessitant une validation, présente clairement les éléments à examiner et attends notre accord.
- Ne prétends jamais qu'une fonctionnalité est validée sans vérification humaine explicite.

### Qualité du rendu pédagogique

- La documentation doit raconter le travail réellement effectué, au « nous ».
- Le retour d'expérience doit être honnête : réussites, limites de l'agent, erreurs, interventions humaines et apprentissages.
- Privilégie quelques fonctionnalités bien conçues et vérifiées plutôt qu'un grand nombre de fonctionnalités inachevées.
- Chaque critère d'acceptation doit être vérifiable et relié à des tests réels.
