# PLAN-SOCLE-001 — Plan d'implémentation du socle technique

- **Fiche :** [SOCLE-001](../features/SOCLE-001-socle-technique.md)
- **Statut :** proposé, **en attente de notre validation**
- **Règles appliquées :**
  - une branche `chore/socle-sN` et une PR par étape, issue de `main` à jour ;
  - test écrit avant le code dès qu'il y a du code Python. Le test est d'abord lancé en échec, et sa sortie est notée dans le journal ;
  - pour l'infrastructure, une commande réelle sert de preuve ;
  - chaque commit laisse l'application démarrable.

**Prérequis du poste :** Docker Compose v2, avec `docker compose version` qui répond. Aujourd'hui, seul `docker-compose` 1.29 est présent (voir le journal du 2026-12-15).

---

## S1 — Conteneurs et réseau (séance 0)

**Notions du cours appliquées :**
- image et conteneur, Dockerfile (p. 3) ;
- volume nommé pour les données de la base (p. 3) ;
- réseau et DNS Compose : les services se joignent par leur nom (p. 3) ;
- `-p` publie un port vers l'hôte, `EXPOSE` documente seulement (p. 3).

**Utilité dans le projet :** l'application démarre partout à l'identique, et les données survivent aux redémarrages.

**Objectif :** les trois conteneurs démarrent avec `docker compose up`. `db` est sain, et `backend` et `frontend` exécutent une application FastAPI **sans aucune route**. Les routes naîtront en S2 et S4, après leurs tests.

**Fichiers :**
- `docker-compose.yml` ;
- `.env.example` (valeurs de démonstration signalées comme telles) ;
- `backend/Dockerfile`, `backend/.dockerignore`, `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/app/__init__.py`, `backend/app/main.py` ;
- `frontend/Dockerfile`, `frontend/.dockerignore`, `frontend/requirements.txt`, `frontend/requirements-dev.txt`, `frontend/app/__init__.py`, `frontend/app/main.py` ;
- `doc/runbook.md`.

**Changements :**
- `db` utilise l'image `postgres:17` avec le volume nommé `pgdata`. Son healthcheck est `pg_isready`, et **aucun port n'est publié**.
- `backend` et `frontend` sont construits à partir de `python:3.12.14-slim` (version mineure figée [revue S1, point 3]) et lancés par uvicorn. Ils publient les ports 8000 (backend, pour `/docs`) et 8080 (frontend), **sur `127.0.0.1` uniquement**, ce qui suffit en développement [revue SOCLE, point 10].
- `backend` a la directive `depends_on: db: condition: service_healthy`.
- Les versions des dépendances sont épinglées après une résolution réelle par `pip` (versions notées dans le message de commit, avec la justification de chaque dépendance).
- L'image installe `requirements-dev.txt`. *Décision de l'agent (choix secondaire délégué) :* une seule image sert à l'exécution et aux tests, ce qui est plus simple. Ce compromis est documenté dans le runbook.

**Commits :**
1. `chore(docker): service db PostgreSQL 17 avec volume nommé et healthcheck`
2. `chore(docker): images backend et frontend minimales`

**Tests :** aucun test pytest, car il n'y a pas encore de code applicatif.

**AC couverts (partiellement) :**
- AC-1 : `db` est sain, et les deux autres conteneurs sont démarrés ;
- AC-2a ;
- AC-3 ;
- AC-5.

**Vérification (sorties collées dans le journal).** Les variables `POSTGRES_*` sont développées **dans** le conteneur, pas dans le shell hôte où elles n'existent pas [revue, point 6] :

```bash
cp .env.example .env
docker compose up --build -d && docker compose ps            # db healthy, backend/frontend Up
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select version();"'   # PostgreSQL 17
docker compose exec backend python -c "import socket; print(socket.gethostbyname('db'))"          # DNS Compose
docker port $(docker compose ps -q db)                        # sortie vide : port non publié (AC-3) [revue, point 9 ; revue S1, point 1]
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "create table t(x int); insert into t values (1);"'
docker compose down && docker compose up -d
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select * from t;"'   # AC-2a : 1 ligne
docker compose down -v                                        # retour à zéro
git check-ignore .env                                         # AC-5
```

**✅ S1 réalisée le 2026-12-15** (branche `chore/socle-s1-docker`, sorties dans `doc/agent/journal.md`) :
- AC-1 partiel : `db` sain ; `backend` et `frontend` démarrés, `backend` seulement après `db Healthy`. Pas encore de healthcheck pour `backend` et `frontend` (S2, S4), ni de `depends_on` pour `frontend` (S4) [revue S1, point 6] ;
- AC-2a : persistance après `down`/`up` ;
- AC-3 : aucun port publié pour la base ;
- AC-5 : `.env` ignoré par Git, et message explicite si `.env` est absent.

**Écart constaté :** `docker compose port db 5432` n'affiche pas une sortie vide mais `:0` (Compose 2.40.3). Pour l'AC-3, nous utilisons donc `docker port $(docker compose ps -q db)`, dont la sortie est vide. Cette forme ne dépend pas du nom du projet, donc du dossier cloné [revue S1, point 1].

---

## S2 — API minimale testée (séances 1 et 2)

> Section précisée le 2026-12-15 après la critique du reviewer (`doc/reviews/PLAN-SOCLE-S2-review.md`) et **validée par nous** (prompt du 2026-12-15 : TDD, `filterwarnings = error`, AC, commits). Le choix de `httpx2` est justifié dans l'ADR-003.

**Notions du cours appliquées :**
- une API est un contrat : URL, méthode, statut et format (p. 4) ;
- `response_model` et schéma Pydantic de sortie (p. 5) ;
- router par domaine et documentation OpenAPI (p. 5) ;
- pytest avec TestClient, fixture `yield`, motif Given/When/Then (p. 6) ;
- test écrit avant le code (p. 6).

**Utilité dans le projet :** le contrat de l'API est fixé et vérifié automatiquement. C'est le modèle que suivront toutes les routes des fonctionnalités.

**Fiche de l'étape (extrait de SOCLE-001) :**

| AC | Given | When | Then |
|---|---|---|---|
| AC-6 (partiel, sans la base) | le backend démarré | `GET /health` | 200, `application/json`, corps **exactement** `{"status": "ok"}` |
| AC-8 | le backend démarré | `GET /openapi.json`, `GET /docs` | `GET /health` documentée ; réponse 200 de schéma `HealthRead` (avec sa propriété `status`) ; `/docs` répond 200 en HTML |
| AC-1 (partiel) | `docker compose up --build -d` | la fin du démarrage | `backend` passe à l'état `healthy` (healthcheck HTTP) |

La règle « route inconnue → 404 en JSON » n'est **pas** un AC, car elle ne teste que FastAPI. Elle fait l'objet d'un simple test de contrat [revue S2, point 3].

**Choix techniques (décisions de l'agent, validées) :**
- **Dépendances de test** (`backend/requirements-dev.txt`) : `pytest==9.2.0` et `httpx2==2.18.1`. Voir l'ADR-003. Les dépendances transitives sont relevées par `pip freeze` dans le journal.
- **`backend/pytest.ini`** :
  - `testpaths = tests` ;
  - `pythonpath = .` ;
  - `addopts = -ra` ;
  - `filterwarnings = error`. Si une bibliothèque tierce bloque à cause de ce réglage, nous ajouterons une exception ciblée et commentée, jamais une désactivation globale.
- **`tests/__init__.py` conservé**, ce qui évite les collisions de noms entre fichiers de test [revue S2, point 8].
- **Route** synchrone (ADR-001) ; schéma `HealthRead` avec `status: Literal["ok"]`.
- **Healthcheck :**
  - forme : `["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]` ;
  - réglages : `interval: 10s`, `timeout: 3s`, `retries: 5`, `start_period: 10s`.

**Lot 1 : le rouge (pas de commit seul).**
- **Fichiers :** `requirements-dev.txt`, `pytest.ini`, `tests/__init__.py`, `tests/conftest.py`, `tests/test_health.py`.
- **Tests :**
  - `test_health_retourne_200_et_statut_ok` ;
  - `test_openapi_documente_la_route_health` ;
  - `test_docs_repond_200_en_html` (contrat) ;
  - `test_route_inconnue_retourne_404_json` (contrat).
- **Exécution :** `docker compose run --build --rm --no-deps backend pytest -v`. La commande exige un `.env` présent, à cause des `:?` sur `POSTGRES_*` [revue S2, point 10].
- **Le rouge doit échouer pour la bonne raison :** une `AssertionError` (404 au lieu de 200) ou une `KeyError` sur `/health`, et non une erreur d'import ou de configuration [revue S2, point 4]. Les deux tests de contrat passeront probablement dès le rouge, ce qui est annoncé.

**Lot 2 : le vert, commit 1.**
- **Fichiers :** `app/schemas/{__init__,health}.py`, `app/routers/{__init__,health}.py`, `app/main.py` (router inclus, docstring mise à jour).
- **Commit :** `feat(backend): route GET /health et contrat OpenAPI (tests d'abord)`.

**Lot 3 : healthcheck, commit 2.**
- **Vérification :**
  - `docker compose up --build -d` puis `ps` : backend `healthy` ;
  - `docker inspect ... .State.Health` ;
  - `curl 127.0.0.1:${BACKEND_PORT:-8000}/health` et `/docs`.
- **Contre-preuve** [revue S2, point 5] : `docker compose run -d --no-deps backend sleep 120` lance un conteneur où uvicorn ne tourne pas. Il doit passer `unhealthy` en environ 60 s.
- **Commit :** `chore(docker): healthcheck HTTP du backend`.

**Lot 4 : documentation, commit 3.**
- Runbook : « État actuel : S2 », commande de test, `/docs`, healthcheck.
- Plan : S2 cochée avec ce qui a été vérifié.
- Journal : sorties rouge et verte, `pip freeze`.
- CLAUDE.md ne sera complété qu'en S5, comme prévu [revue S2, point 13].

**Ensuite :** le reviewer relit le diff. Sa revue est recopiée dans `doc/reviews/PR-SOCLE-S2-review.md`, chaque défaut retenu reçoit un commit `fix:`, puis STOP pour notre relecture.

**Impacts sur la suite** [revue S2, point 7] :
- **S3b :** le test d'égalité exacte `{"status": "ok"}` sera volontairement réécrit, puisque l'AC-6 complet ajoute le champ `database`.
- **S3a :**
  - `start_period` sera réévalué, car les migrations allongent le démarrage ;
  - `--no-deps` ne vaudra plus, car les tests auront besoin de la base.
- **S3a, tests et configuration** [revue PR S2, point 2] : `conftest.py` importe `app.main` au moment de la collecte, et `with TestClient(app)` lance le cycle de démarrage. Si S3a lit la configuration à l'import, ou lance les migrations au démarrage de l'application, **chaque test** en dépendra. S3a devra donc lire la configuration paresseusement (dépendance FastAPI ou fonction de création de l'application), laisser les migrations dans `entrypoint.sh` et non au démarrage de l'application, et remplacer `get_db` dans les tests.
- **S3b, healthcheck et base indisponible** [revue PR S2, point 8] : quand `/health` renverra 503 (base indisponible, AC-7), le backend passera `unhealthy`. Ce comportement est voulu : il signale honnêtement une dépendance en panne. Il sera confirmé et documenté en S3b, avec le réglage de `start_period`.
- **S4 :** le choix du client HTTP du frontend (`httpx` ou `httpx2`) sera soumis à notre validation [revue S2, point 1].

**✅ S2 réalisée le 2026-12-15** (branche `chore/socle-s2-api`, sorties dans `doc/agent/journal.md`) :
- rouge vérifié : 2 échecs pour la bonne cause (`assert 404 == 200`, `KeyError: '/health'`), les 2 tests de contrat déjà verts ;
- vert : 4 tests passent ;
- backend `healthy` (ExitCode 0), `/health` donne `{"status":"ok"}` (200), `/docs` donne 200 en HTML ;
- contre-preuve : conteneur sans serveur `unhealthy` après 62 s (FailingStreak 5, `Connection refused`).

**Écart :** la contre-preuve a utilisé `run -d --rm ... sleep 150` au lieu de `sleep 120`. La marge permet de couvrir les environ 60 s de bascule et le délai de surveillance ; `--rm` supprime le témoin à l'arrêt. Cet écart est sans conséquence. Une première version de cette section affirmait à tort « aucun écart » ; le reviewer l'a relevé [revue PR S2, point 1].

**Après la review du diff :** assertions des tests renforcées [revue PR S2, points 4 à 6] ; toujours 4 tests verts.

**AC couverts :**
- AC-6 (partiel) : `test_health_retourne_200_et_statut_ok`, `curl` ;
- AC-8 : `test_openapi_documente_la_route_health`, `test_docs_repond_200_en_html` ;
- AC-1 (partiel) : `ps`, `inspect`, contre-preuve.

---

## S3a — Configuration, base de test, session et migrations (séances 3 et 4)

**Notions du cours appliquées :**
- configuration par l'environnement, sans secret en dur (p. 9, 12-factor) ;
- engine et session SQLAlchemy, session injectée par dépendance FastAPI (p. 9) ;
- transaction (ACID) avec une frontière centralisée : commit en cas de succès, rollback en cas d'exception, dans la dépendance (p. 8-9) ;
- Alembic : migration versionnée, relue, avec retour arrière (p. 9) ;
- base de test PostgreSQL isolée (p. 9) ;
- test avant le code (p. 6).

**Utilité dans le projet :** chaque fonctionnalité ajoutera ses tables par migration et testera ses contraintes sur une vraie base, sans jamais toucher aux données de l'application.

**Objectif :**
- le backend valide sa configuration avec un message clair ;
- il applique les migrations au démarrage ;
- la suite de tests tourne sur `gearshare_test`, protégée par un garde-fou.

**Ordre des commits.** L'infrastructure de test est mise en place **d'abord**, et chaque commit suivant commence par son test [revue SOCLE, point 4].

1. `test: base PostgreSQL de test isolée et garde-fou`
   - `db/init/01-create-test-db.sql` : `CREATE DATABASE gearshare_test`, monté dans `/docker-entrypoint-initdb.d`. Il ne s'exécute que sur un volume neuf, ce qui est documenté dans le runbook.
   - `backend/tests/db_guard.py` : `ensure_test_database_url(url)` lève une erreur si le nom de la base ne se termine pas par `_test`.
   - `backend/tests/conftest.py` : `TEST_DATABASE_URL` est obligatoire et passe par ce garde-fou.
   - **Tests :** `test_garde_fou_refuse_une_base_sans_suffixe_test` et `test_garde_fou_accepte_gearshare_test`. C'est la vraie preuve de l'AC-10, plutôt qu'un `current_database()` tautologique [revue, point 8].
2. `feat(backend): configuration validée avec message explicite`
   - `backend/app/config.py` : `Settings` (pydantic-settings), avec `DATABASE_URL` typée `PostgresDsn`. Une valeur vide ou mal formée est donc refusée [revue, point 2].
   - `backend/app/check_config.py` : point d'entrée `python -m app.check_config`. Il charge `Settings`, intercepte `ValidationError`, affiche une ligne par variable en défaut (par exemple « Configuration invalide : DATABASE_URL — champ obligatoire ») et sort avec le code 1, sans trace de pile.
   - **Tests :**
     - `test_config_database_url_absente_est_signalee` ;
     - `test_config_database_url_invalide_est_signalee` ;
     - `test_check_config_affiche_la_variable_sans_trace_de_pile` : code de sortie 1 et sortie lisible, capturée avec `capsys`.
3. `feat(backend): session SQLAlchemy et frontière transactionnelle`
   - `backend/app/db.py` : engine avec `pool_pre_ping=True` (reconnexion propre après un redémarrage de `db`) [revue, point 7], `SessionLocal`, et `get_db`, qui fait commit en cas de succès, rollback en cas d'exception et ferme la session dans tous les cas.
   - Le `conftest` fournit une session sur la base de test et remplace `get_db`.
   - **Tests :**
     - `test_get_db_valide_la_transaction_en_cas_de_succes` ;
     - `test_get_db_annule_la_transaction_en_cas_d_exception`.

     Ces deux tests utilisent une table temporaire, créée dans le test lui-même, et vérifient sur la vraie base ce qui a été validé ou annulé. Ce ne sont pas des mocks.
4. `chore(db): Alembic, migration de départ et application au démarrage`
   - `backend/alembic.ini`, `backend/alembic/script.py.mako`.
   - `backend/alembic/env.py` : prend en priorité `config.get_main_option("sqlalchemy.url")`, puis `Settings().DATABASE_URL` en repli. Le `conftest` renseigne cette option avec `TEST_DATABASE_URL` : la suite migre donc **la base de test, jamais celle de l'application** [revue, point 3].
   - `backend/alembic/versions/0001_baseline.py` : migration vide, `upgrade` et `downgrade` sans opération.
   - Le `conftest` lance `alembic upgrade head` sur la base de test au début de la session.
   - `backend/entrypoint.sh` [revue, point 1], dans cet ordre :
     1. `set -e` ;
     2. `python -m app.check_config` ;
     3. `alembic upgrade head` ;
     4. `exec "$@"`.

     Dans le `Dockerfile` : `ENTRYPOINT ["sh", "./entrypoint.sh"]` (appel par `sh`, qui ne dépend pas du bit exécutable du fichier [revue S1, point 2]) et `CMD ["uvicorn", ...]`. Ainsi, `docker compose run backend pytest` lance bien pytest et non le serveur.

     **Créer une nouvelle migration** (procédure à documenter dans le runbook) : `docker compose run --rm -v ./backend/alembic/versions:/app/alembic/versions backend alembic revision -m "..."`. Le montage permet de récupérer le fichier généré sur le poste pour le relire et le versionner [revue S1, point 2].

     **Conséquence documentée :** tout `run` vérifie la configuration et migre la base de l'application. C'est sans risque, car `upgrade head` est idempotent.
   - **Test :** `test_migrations_aller_retour`, qui enchaîne `downgrade base` puis `upgrade head` sur la base de test.
   - `.env.example` (`DATABASE_URL`, `TEST_DATABASE_URL`), `docker-compose.yml`, `doc/runbook.md`.

**AC couverts :**
- AC-4 (`DATABASE_URL` absente ou invalide) ;
- AC-9 ;
- AC-10 ;
- AC-2b : après `down -v`, la base est recréée et migrée.

**Vérification :**

```bash
docker compose down -v && docker compose up --build -d && docker compose ps
docker compose exec backend alembic current                          # 0001 (head)
docker compose run --build --rm backend pytest -v
docker compose run --rm -e DATABASE_URL=pas-une-url backend true      # message explicite, code 1 (AC-4)
```

---

## S3b — `/health` vérifie la base (séances 1 et 3)

**Notions du cours appliquées :**
- ne jamais transformer une indisponibilité en 500 (p. 5) ;
- couche repository pour l'accès aux données, sans SQL dans le router (p. 9) ;
- transaction et rollback (p. 8).

**Utilité dans le projet :** un contrôle de santé fiable, utilisé par le healthcheck Docker et par la page d'accueil du frontend.

**Fichiers :**
- `backend/app/repositories/__init__.py` ;
- `backend/app/repositories/health.py` : `database_is_reachable(session) -> bool` exécute `SELECT 1`. Sur `OperationalError`, la fonction fait un **`rollback()`** puis renvoie `False`. Ainsi, le commit de `get_db` ne peut pas produire une 500 [revue, point 7].
- `backend/app/routers/health.py` et `backend/app/schemas/health.py` : ajout du champ `database` et de la réponse 503.

**Décisions soumises avec ce plan [revue, points 14 et 15] :**
- **Statut 503.** Il ne figure pas dans la liste de CLAUDE.md. Nous l'utilisons pour signaler qu'une **dépendance est indisponible**, ce qui n'est ni une donnée invalide ni une ressource absente. CLAUDE.md sera complété dans ce sens dans le même commit.
- **Exception aux couches.** Le router appelle directement le repository, sans service, parce qu'un contrôle de santé ne contient aucune règle métier. Cette exception est limitée à `/health`. Toutes les routes des fonctionnalités passent par un service.

**Tests, écrits avant le code :**
- `test_health_base_disponible_retourne_ok` (AC-6).
- `test_health_base_injoignable_retourne_503` (AC-7).
  - `get_db` est remplacé par une session sur un hôte inexistant, avec un délai de connexion de 1 s : c'est une vraie connexion qui échoue, pas un mock.
  - Le test vérifie le statut 503, le corps de la réponse, et qu'aucune exception ne remonte (`TestClient(raise_server_exceptions=True)`).

**Commit :** `feat(backend): /health vérifie la base (503 si injoignable)`

**AC couverts :** AC-6 complet, AC-7.

**Vérification :**

```bash
docker compose run --build --rm backend pytest -v
docker compose up --build -d && curl -s localhost:8000/health           # {"status":"ok","database":"ok"}
docker compose stop db && curl -s -w ' %{http_code}' localhost:8000/health   # 503
docker compose start db && sleep 5 && curl -s localhost:8000/health      # ok de nouveau (pool_pre_ping)
```

---

## S4 — Frontend distinct (séance 4)

**Notions du cours appliquées :**
- architecture à trois services : le frontend est serveur pour le navigateur et client du backend, et ne lit jamais la base (p. 8) ;
- Jinja2 et templates (p. 8) ;
- DNS Compose avec `BACKEND_URL=http://backend:8000` (p. 3) ;
- mock d'une dépendance **externe**, ici le backend vu depuis le frontend (p. 6).

**Utilité dans le projet :** toutes les pages des fonctionnalités passeront par ce client d'API et cette gestion d'erreur.

**Objectif :** la page d'accueil affiche l'état de l'API, obtenu par HTTP, avec une page d'erreur lisible si le backend est indisponible.

**Fichiers :**
- `frontend/app/config.py` (`BACKEND_URL` obligatoire) ;
- `frontend/app/api_client.py` :
  - client httpx avec un délai d'attente ;
  - exception `BackendUnavailable` levée sur une erreur réseau ou une réponse 5xx ;
- `frontend/app/main.py` :
  - `GET /` ;
  - `GET /health`, qui indique seulement que le frontend est vivant ;
  - un gestionnaire qui renvoie une page 503 sur `BackendUnavailable` ;
- `frontend/app/templates/base.html`, `frontend/app/templates/accueil.html`, `frontend/app/templates/erreur.html` ;
- `frontend/pytest.ini`, `frontend/tests/conftest.py`, `frontend/tests/test_pages.py` ;
- `docker-compose.yml` :
  - healthcheck du frontend ;
  - `depends_on: backend: condition: service_healthy` ;
- `doc/architecture/architecture.md` (diagramme Mermaid des trois services et des flux), `doc/runbook.md`.

**Tests, écrits avant le code :** le backend est simulé par `httpx.MockTransport` injecté dans le client. Seule la dépendance externe est simulée ; le rendu de la page est vérifié pour de vrai.

**Règle retenue :** un backend qui répond 503 (base dégradée) est traité comme indisponible et donne la page 503.
- `test_accueil_affiche_api_disponible` (AC-11). Le transport simulé vérifie aussi que l'URL appelée est exactement `BACKEND_URL + "/health"` [revue, point 12].
- `test_accueil_backend_injoignable_affiche_page_503` (AC-12) ;
- `test_accueil_backend_en_erreur_500_affiche_page_503` (AC-12).

**Commits :**
1. `feat(frontend): client d'API et page d'accueil`
2. `feat(frontend): page d'erreur si backend indisponible`
3. `docs: architecture des trois services`

**AC couverts :** AC-11, AC-12, AC-1 (les trois services sains).

**Vérification :**

```bash
docker compose run --build --rm --no-deps frontend pytest -v
docker compose up --build -d && docker compose ps               # 3 services healthy
curl -s localhost:8080/ | grep -i 'disponible'
docker compose stop backend && curl -s -w ' %{http_code}' localhost:8080/ ; docker compose start backend   # 503 lisible
```

---

## S5 — Primitives de sécurité (séance 5)

**Notions du cours appliquées :**
- hachage dédié avec sel aléatoire et coût adapté ; ni MD5, ni SHA-1, ni SHA-256 seuls (p. 10) ;
- JWT signé, avec header, payload et signature, et une expiration ; un JWT n'est **pas chiffré**, donc il ne contient rien de sensible (p. 10) ;
- clé secrète lue dans l'environnement (p. 9) ;
- tests unitaires de fonctions isolées (pyramide des tests, p. 6) ;
- `parametrize` limité à des cas utiles (p. 6).

**Utilité dans le projet :** FEATURE-001 (inscription, connexion, `get_current_user`) s'appuiera sur ces deux modules déjà testés.

**Objectif :** disposer de fonctions de hachage et de jeton fiables, et d'une configuration qui refuse une clé absente ou trop courte.

**Fichiers :**
- `backend/app/security/__init__.py` ;
- `backend/app/security/passwords.py` : `hash_password` et `verify_password`, avec `argon2-cffi` et ses paramètres par défaut ;
- `backend/app/security/tokens.py` : `create_access_token(subject)` et `decode_access_token(token) -> subject`, avec PyJWT.
  - Le décodage impose `algorithms=["HS256"]`, ce qui rejette `alg: none`.
  - Les erreurs de PyJWT sont converties en `InvalidAccessToken`. Ce nom diffère de celui de PyJWT, pour éviter la confusion [revue, point 13]. Ainsi, les couches supérieures ne dépendent pas de la bibliothèque.
- `backend/app/config.py` : `JWT_SECRET` obligatoire, d'au moins 32 caractères ; `JWT_EXPIRE_MINUTES` vaut 30 par défaut ;
- `.env.example` et `docker-compose.yml` (`JWT_SECRET` de démonstration, signalé comme tel) ;
- `doc/runbook.md`, qui précise qu'un `.env` créé avant S5 doit être recopié depuis `.env.example` [revue, point 16] ;
- `doc/adr/ADR-004-hachage-et-jwt.md`.

**Tests, écrits avant le code :**
- `test_hash_differe_du_mot_de_passe_et_est_argon2` (AC-13) ;
- `test_deux_hachages_du_meme_mot_de_passe_different` (AC-13) ;
- `test_verify_accepte_le_bon_mot_de_passe` (AC-13) ;
- `test_verify_refuse_un_mauvais_mot_de_passe` (AC-13) ;
- `test_jeton_valide_redonne_le_sujet_et_contient_exp` (AC-14) ;
- `test_jeton_refuse` (AC-15), paramétré sur cinq cas utiles : jeton expiré, signature altérée, autre clé, jeton malformé, `alg: none` ;
- `test_settings_jwt_secret_absent_ou_trop_court` (AC-4), paramétré sur deux cas : clé absente, clé trop courte.

**Commits :**
1. `feat(security): hachage argon2 des mots de passe`
2. `feat(security): création et vérification des JWT`
3. `docs: ADR-004 hachage et JWT, finalisation du runbook et des commandes du dépôt dans CLAUDE.md`

**AC couverts :** AC-13, AC-14, AC-15, AC-4 (`JWT_SECRET`).

**Vérification finale du socle :**

```bash
docker compose down -v && docker compose up --build -d && docker compose ps     # 3 healthy
docker compose run --build --rm backend pytest -v --cov=app
docker compose run --build --rm --no-deps frontend pytest -v --cov=app
```

`pytest-cov` est la seule dépendance ajoutée à `requirements-dev.txt` en S5. Le cours la cite (p. 6) pour repérer les zones non testées, et elle est justifiée dans le message de commit [revue, point 11].

S'y ajoute un test depuis un clone propre dans un dossier temporaire, avec exactement `git clone`, `cp .env.example .env` et `docker compose up`.

---

## Traçabilité AC → tests ou vérifications

| AC | Étape | Preuve |
|---|---|---|
| AC-1 Démarrage | S1 à S4 | **Vérification manuelle reproductible, sans test pytest** : `docker compose ps` doit montrer les 3 services `healthy`, et `docker inspect ... .State.Health` ; en S2, s'y ajoute la contre-preuve `unhealthy` (commandes dans le runbook et le journal) [revue PR S2, point 9] |
| AC-2a Persistance | S1 | Commandes `down`/`up` |
| AC-2b Recréation et migration | S3a | `down -v`, `up`, `alembic current` |
| AC-3 Isolation réseau | S1 | `docker port $(docker compose ps -q db)` vide, résolution de `db` depuis `backend` (commandes) |
| AC-4 Configuration explicite | S3a, S5 | `test_config_database_url_absente_est_signalee`, `test_config_database_url_invalide_est_signalee`, `test_check_config_affiche_la_variable_sans_trace_de_pile`, `test_settings_jwt_secret_absent_ou_trop_court`, et la commande `run -e DATABASE_URL=pas-une-url` |
| AC-5 Aucun secret | S1 | `git check-ignore .env`, relecture de `.env.example` |
| AC-6 Santé nominale | S2, S3b | `test_health_retourne_200_et_statut_ok`, `test_health_base_disponible_retourne_ok` |
| AC-7 Base indisponible | S3b | `test_health_base_injoignable_retourne_503` et la commande `stop db` |
| AC-8 OpenAPI | S2 | `test_openapi_documente_la_route_health` |
| AC-9 Migrations | S3a | `test_migrations_aller_retour` et `alembic current` |
| AC-10 Base de test | S3a | `test_garde_fou_refuse_une_base_sans_suffixe_test`, `test_garde_fou_accepte_gearshare_test` |
| AC-11 Frontend vers API | S4 | `test_accueil_affiche_api_disponible` et `curl` |
| AC-12 Backend indisponible | S4 | `test_accueil_backend_injoignable_affiche_page_503`, `test_accueil_backend_en_erreur_500_affiche_page_503` |
| AC-13 Hachage | S5 | Les 4 tests `test_hash_*` et `test_verify_*` |
| AC-14 JWT valide | S5 | `test_jeton_valide_redonne_le_sujet_et_contient_exp` |
| AC-15 JWT refusé | S5 | `test_jeton_refuse` (5 cas) |

## Migrations et retour arrière

- **Seule migration :** `0001_baseline`, vide. Son retour arrière est vérifié en S3a par `test_migrations_aller_retour`.
- **Application automatique au démarrage :** `entrypoint.sh` lance `alembic upgrade head`. La règle « relue avant application » est tenue parce que chaque migration est relue dans la PR **avant le merge**, donc avant qu'elle n'atteigne `main` et ne soit appliquée par un `docker compose up`.

## Risques

| Risque | Parade |
|---|---|
| Compose v2 absent | Prérequis bloquant, à installer avant S1. |
| Le script d'initialisation de `gearshare_test` ne tourne pas sur un volume existant | Runbook : `docker compose down -v` après un changement du script ; le garde-fou du `conftest` signale une base absente. |
| Une version de dépendance cassée ou incompatible | Versions épinglées après une résolution réelle, et tests lancés dans l'image. |
| Fins de ligne CRLF dans `entrypoint.sh` sous WSL | `.gitattributes` force LF ; `set -e` ; vérification au premier démarrage. |
| Clé JWT de démonstration utilisée telle quelle | Valeur explicitement « démo » dans `.env.example`, avertissement dans le runbook. |
| Ports 8000 et 8080 déjà pris sur le poste | Ports rendus paramétrables par `.env`. |
