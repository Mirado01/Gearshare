# Journal de travail avec l'agent

Une entrée par commande ou demande significative. Nous y notons seulement ce qui s'est réellement passé.

---

## 2026-12-15 — Cadrage initial (prompts 1 et 2)

- **Demande :** cadrage sans écrire de fichier (prompt 1), puis révision après notre réponse « départ de zéro » (prompt 2). Voir `prompts/2026-12-15-cadrage.md`.
- **Ce qu'a fait l'agent :**
  - lecture de CLAUDE.md, du cahier des charges, des 21 pages du PDF et de `.claude/` ;
  - deux brouillons soumis au reviewer avant présentation ;
  - deux rapports présentés en conversation (synthèse dans `cadrage-initial.md`).
- **Décision humaine :** Q1, nous partons de zéro, sans socle de TP (ADR-000).
- **Erreurs de l'agent, détectées par le reviewer :** voir `cadrage-initial.md` §7 et `../reviews/CADRAGE-review-1.md` et `-2.md`. En résumé :
  - la question du socle était mal classée ;
  - des pistes facultatives étaient intégrées au MVP ;
  - il manquait un `flush()` avant le commit ;
  - le premier découpage du socle ne respectait pas « test avant code ».
- **Écart à la règle du journal :** pendant ces deux demandes, nous avions interdit toute création de fichier. Cette entrée a donc été écrite après coup, à l'étape 0, à partir de la conversation.

## 2026-12-15 — Étape 0 : initialisation (prompt 3)

- **Demande :** appliquer les corrections de configuration, consigner la décision, réaliser l'étape 0, préparer SOCLE-001 et le faire critiquer (prompt 3).
- **Vérification de l'environnement (commandes réelles) :**
  - `docker --version` donne 29.1.3, et le démon répond (`docker info`) ;
  - `docker compose version` échoue avec « unknown command: docker compose » : le plugin Compose v2 n'est pas installé ;
  - `docker-compose version` donne 1.29.2 : seul l'ancien Compose v1, obsolète, est présent ;
  - `python3 --version` donne 3.14.10 sur l'hôte. Le projet utilisera Python 3.12 dans les conteneurs.

  **Conséquence :** il faudra installer Compose v2 avant S1, car le scénario du professeur utilise `docker compose up`. Cela demande un `sudo` de notre part.
- **Commit initial sur `main` (`1a3281d`) :** les fichiers fournis (CLAUDE.md, `.claude/`, cahier des charges, PDF), plus `.gitignore` et `.gitattributes`. C'est l'exception autorisée par nous (prompt 3 : « Réalise l'étape 0 »).
  - Nous versionnons le PDF du cours, référencé comme source de vérité dans CLAUDE.md.
  - **Point ouvert :** avant tout push vers un dépôt public, vérifier que sa diffusion est permise.
- **Branche `chore/etape-0` :**
  - `967115a` : corrections de `.claude/` et de CLAUDE.md (détail dans le message de commit) ;
  - commit de documentation : ADR-000 à ADR-002, traces du cadrage, index, ce journal.
- **Décisions de l'agent (choix secondaires délégués) :**
  - pas de rôle global au MVP (ADR-001) ;
  - FastAPI synchrone (ADR-001) ;
  - frontière d'authentification, option A (ADR-002) ;
  - un seul plan pour tout le socle, avec une PR par étape.
- **Pas de dépôt distant pour l'instant :** les « PR » seront préparées sous forme de branche et de description dans `doc/reviews/`. Le merge reste fait par nous.

## 2026-12-15 — SOCLE-001 : fiche et plan (prompt 3, suite)

- **Fiche :** `doc/features/SOCLE-001-socle-technique.md`, avec 15 AC. Hypothèse et métrique sont marquées « non applicables » plutôt qu'inventées.
- **Plan :** `doc/implementation-plans/PLAN-SOCLE-001.md`, découpé en S1, S2, S3a, S3b, S4 et S5.
- **Choix secondaires tranchés par l'agent** (fiche §7) :
  - tests lancés dans le conteneur ;
  - remise à zéro par `TRUNCATE` dès la première table ;
  - pydantic-settings, argon2-cffi, PyJWT ;
  - `requirements.txt` épinglés.
- **Critique du reviewer :** `doc/reviews/PLAN-SOCLE-001-review.md`, avec 3 points critiques, 5 importants et 9 mineurs. Les 17 sont intégrés.
- **Erreurs de l'agent dans la première version du plan, repérées par le reviewer :**
  - `entrypoint.sh` aurait lancé uvicorn même pour `docker compose run backend pytest` ;
  - `env.py` aurait migré la base de l'application pendant les tests ;
  - `-e DATABASE_URL=` ne prouvait pas l'AC-4 ;
  - les commandes `psql` utilisaient des variables inexistantes dans le shell hôte ;
  - `run` sans `--build` aurait pu tester une image périmée ;
  - la base de test était mise en place après le code qu'elle devait tester.
- **Erreur de manipulation de l'agent :** une première tentative d'écriture dans le dossier temporaire a échoué, car le dossier n'existait pas. Aucun fichier du projet n'a été modifié par cette tentative ; elle a été refaite après création du dossier.
- **Vérifications :** aucune exécution de code à ce stade, puisque le livrable est documentaire.
- **STOP :** la fiche et le plan attendent notre validation. Compose v2 est à installer avant S1.

## 2026-12-15 — S1 : conteneurs et réseau (`/bootstrap S1`)

- **Demande :** commencer S1 selon le plan validé et les remarques du reviewer. Ne pas commencer S2. Vérifier pour de vrai et s'arrêter à la fin de S1.
- **Décision humaine :** nous avons validé la fiche SOCLE-001 et PLAN-SOCLE-001, fusionné `chore/etape-0` (`de43c40`) et installé Compose v2 (2.40.3).
- **Branche :** `chore/socle-s1-docker`.
- **Versions résolues pour de vrai** avec `docker run --rm python:3.12-slim pip install fastapi uvicorn` : Python 3.12.14, fastapi 0.168.1, uvicorn 0.57.0 (avec starlette 1.10.0 et pydantic 2.14.4 en dépendances transitives, non épinglées).

### Erreur 1, commise par l'agent

- **Symptôme :** au premier `docker compose config`, l'erreur `yaml: line 9: mapping values are not allowed in this context`.
- **Cause :** une valeur `${POSTGRES_USER:?Variable ... manquante : copiez ...}` sans guillemets ; le `: ` du message casse le YAML.
- **Correction :** mettre les valeurs entre guillemets.
- **Vérification :** sans `.env`, `docker compose config` donne `required variable POSTGRES_USER is missing a value: Variable POSTGRES_USER manquante : copiez .env.example vers .env` (code 1).

### Commit 1 (`1f75b57`) : service `db` seul

| Commande | Résultat réel |
|---|---|
| `docker compose up -d`, puis `ps` | `gearshare-db-1 ... Up 11 seconds (healthy)   5432/tcp` |
| `psql ... select version();` | `PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1) ...` |
| `docker compose port db 5432` | `:0`, code 0. **Écart avec le plan**, qui attendait une sortie vide. |
| `create table t ...; insert ...`, `down`, `up --wait`, `select * from t;` | `1` (AC-2a : persistance) |
| `docker compose down -v`, puis `docker volume ls --filter name=gearshare_pgdata -q` | Sortie vide : volume supprimé |
| `git check-ignore -v .env` | `.gitignore:2:.env	.env` (AC-5) |

### Commit 2 (`d4a90d5`) : images backend et frontend, runbook

Pile complète après `down -v` puis `up --build -d` :

| Commande | Résultat réel |
|---|---|
| Ordre de démarrage | `db Waiting`, puis `db Healthy`, puis `backend Starting` : `depends_on: service_healthy` respecté |
| `docker compose ps` | db `Up (healthy)` `5432/tcp` ; backend `Up` `127.0.0.1:8000->8000/tcp` ; frontend `Up` `127.0.0.1:8080->8000/tcp` |
| DNS, depuis `backend` | `db -> 172.24.0.3` |
| DNS, depuis `frontend` | `backend -> 172.24.0.4` |
| `docker port gearshare-db-1` | Sortie vide (AC-3) |
| `docker port` backend et frontend | `8000/tcp -> 127.0.0.1:8000` et `8000/tcp -> 127.0.0.1:8080` |
| `curl localhost:8000/` et `curl localhost:8080/` | `404` et `404`, attendu : aucune route en S1 |
| `docker compose exec backend whoami` | `appuser` |
| Logs du backend | `Uvicorn running on http://0.0.0.0:8000` |

- **Écart traité :** `docker compose port` renvoie `:0` pour un port non publié dans Compose 2.40.3. L'AC-3 est vérifié avec `docker port gearshare-db-1` ; c'est noté dans le plan et le runbook.
- **Healthchecks de `backend` et `frontend` :** ils ne sont pas encore en place. C'est conforme au plan : ils arrivent avec `/health`, en S2 et S4.
- **Décisions de l'agent**, documentées dans le runbook : utilisateur non root, une image pour l'exécution et les tests, épinglage des seules dépendances directes.

### Review du diff S1 et corrections

- **Critique du reviewer :** recopiée dans `doc/reviews/PR-SOCLE-S1-review.md` (0 point critique, 3 importants, 5 mineurs). Les 8 points sont traités.
- **Point 2, reproduit avant correction :** `docker compose run --rm --no-deps backend sh -c 'touch /app/essai'` donnait `touch: cannot touch '/app/essai': Permission denied`. Correction `44b4ebd` : `chown appuser:appuser /app` et `COPY --chown`.

### Erreur 2, commise par l'agent pendant la re-vérification

- **Commande :** `docker compose up --build -d --wait db`, puis `docker compose up -d`.
- **Effet :** seul `db` est concerné par `--build` (et il n'a rien à construire). Le second `up` a donc réutilisé les **anciennes** images de `backend` et `frontend`, et le test d'écriture a de nouveau affiché `Permission denied`.
- **Détection :** le résultat contredisait la correction, alors que le contenu du `Dockerfile` était le bon.
- **Correction :** `docker compose build` (tous les services), puis `up -d`.
- **Leçon :** c'est exactement le piège de l'« image périmée » signalé par la revue du plan (point 5) ; il faut toujours reconstruire tous les services avant de vérifier.

### Re-vérification complète après correction (sorties réelles)

| Vérification | Résultat |
|---|---|
| `docker compose build` | `backend Built`, `frontend Built` |
| `docker compose ps` | db `postgres:17.12 ... Up (healthy) 5432/tcp` ; backend `127.0.0.1:8000->8000/tcp` ; frontend `127.0.0.1:8080->8000/tcp` |
| Écriture dans `/app` (backend et frontend) | `ecriture_ok` ; `drwxr-xr-x 1 appuser appuser ... /app` ; `appuser` ; `Python 3.12.14` |
| Version de la base | `PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1) ...` |
| `docker port $(docker compose ps -q db)` | `db_published=[]` |
| DNS | `db -> 172.24.0.2` et `backend -> 172.24.0.4` |
| `curl` sur `/` | backend `404` et frontend `404` (pas de route, attendu) |
| Persistance : `create table`, `down`, `up -d --wait`, `select` | `1` |
| Retour à zéro | `down -v` |

- **Remarque :** `docker compose up -d --wait` affiche `backend Healthy` alors que le backend n'a pas encore de healthcheck. Compose considère un conteneur sans healthcheck comme prêt dès qu'il tourne : cela ne vaut pas un vrai contrôle de santé.
- **Points ouverts pour nous :**
  - valider la modification de la fiche (méthode de vérification de l'AC-3) ;
  - valider la non-épingle des dépendances transitives ;
  - faire la relecture humaine de la PR, puis le merge.
- **STOP :** fin de S1. S2 n'est pas commencée.

## 2026-12-15 — Vérification ciblée avant la fusion de S1

- **Demande :** vérifier que les dépendances s'installent et correspondent aux versions annoncées, vérifier les images, confirmer que les vérifications portent sur la dernière version des fichiers. Ne rien modifier sans explication, ne pas commencer S2.

### Dépendances

- **`docker compose build --no-cache` :** les deux images se construisent. Résultat de pip, identique pour les deux : `Successfully installed annotated-doc-0.0.7 annotated-types-0.8.0 anyio-4.16.0 click-8.5.1 fastapi-0.168.1 h11-0.16.0 idna-3.22 opentelemetry-api-1.46.1 pydantic-2.14.4 pydantic-core-2.50.5 starlette-1.10.0 typing-extensions-4.16.0 typing-inspection-0.4.5 uvicorn-0.57.0`.
- **`pip show` dans les conteneurs :** fastapi 0.168.1 et uvicorn 0.57.0, conformes à `requirements.txt`.
- **`pip check` :** `No broken requirements found.` (backend et frontend).
- **Constat :** `opentelemetry-api` est installé sans qu'aucun de nos fichiers ne le demande. `pip show` indique `Required-by: fastapi` : c'est une dépendance transitive.

### Images

- **Python :** le `FROM` résolu à la construction est `python:3.12.14-slim@sha256:f77ac9e4...`, et `python --version` donne `Python 3.12.14` dans les deux conteneurs. `docker image inspect python:3.12.14-slim` répond « No such image » : BuildKit garde l'image de base dans son cache de construction, sans tag local.
- **PostgreSQL :** `postgres --version` donne `17.12 (Debian 17.12-1.pgdg13+1)`, et `show server_version` donne `17.12`. Le digest est `sha256:97fb5337...`.

### Correspondance avec la dernière version des fichiers

- **`git diff --name-only 44b4ebd..HEAD` :** seuls des fichiers de `doc/` ont changé depuis le correctif vérifié ; aucun fichier d'exécution.
- **`.env` local :** il différait de `.env.example` d'une seule ligne de commentaire (l'emoji corrigé après la copie). Il a été recopié depuis `.env.example` pour rejouer exactement le scénario du professeur. Ce fichier n'est pas versionné.
- **Série S1 complète rejouée** sur les images reconstruites sans cache, sur HEAD `997f711` :

| Vérification | Résultat réel |
|---|---|
| Ordre de démarrage | `db Healthy`, puis `backend Started` |
| `docker compose ps` | db `postgres:17.12 Up (healthy) 5432/tcp` ; backend `127.0.0.1:8000->8000/tcp` ; frontend `127.0.0.1:8080->8000/tcp` |
| Backend et frontend | `appuser`, `Python 3.12.14`, `ecriture_ok` |
| `docker port` du service db | `db_published=[]` |
| DNS | `db -> 172.24.0.3`, `backend -> 172.24.0.4` |
| `curl` | backend `404`, frontend `404` (attendu) |
| Persistance | `1` après `down` et `up` |
| Retour à zéro | `down -v`, plus aucun volume |
| `git check-ignore` | `.env` ignoré |
| Sans `.env` | `docker compose config -q` affiche le message explicite, code 1 |

- **Aucune modification de code ni de configuration versionnée.**
