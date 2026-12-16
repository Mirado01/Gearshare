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

> Section **réécrite le 2026-12-16** à partir de la version validée du 2026-12-15. Elle intègre les impacts relevés en S2 (revue PR S2, point 2 ; notre relecture humaine de S2), la fiche [SOCLE-S3a](../features/SOCLE-S3a-configuration-base-migrations.md) et la critique du reviewer ([PLAN-SOCLE-S3a-review.md](../reviews/PLAN-SOCLE-S3a-review.md) ; les renvois [rS3a, Xn] désignent ses points). Décisions : [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md). **Statut : validé par nous le 2026-12-16** (D1, D7, D2 à D6 décidés ; cinq corrections intégrées ; précision EA-2 intégrée ; feu vert pour l'implémentation, `docker compose down -v` exclu de ce feu vert).

**Notions du cours appliquées :**
- configuration par l'environnement, sans secret en dur (séance 4, §5.6, p. 9, 12-factor) : l'URL de la base vient de l'environnement ;
- engine et session SQLAlchemy, session injectée par dépendance FastAPI, créée pour la requête puis fermée (§5.4, p. 9) ;
- transaction ACID, `COMMIT` ou `ROLLBACK` (séance 3, §4.4, p. 8) : la frontière transactionnelle est centralisée dans la dépendance ;
- Alembic : migration versionnée, relue avant application (§5.6, p. 9) ;
- base PostgreSQL de test isolée, session de test (§5.6, p. 9) ;
- test avant le code, Given / When / Then (séance 2, p. 6).

**Utilité dans le projet :** chaque fonctionnalité ajoutera ses tables par migration et testera ses contraintes sur une vraie base, sans jamais toucher aux données de l'application.

**Objectif :** le backend valide sa configuration avec un message clair, migre la base au démarrage, et la suite pytest tourne sur la base de test, protégée par un garde-fou.

### Décisions de conception (détail et alternatives : ADR-004)

| Sujet | Décision | Statut |
|---|---|---|
| D1 Version de SQLAlchemy | `2.0.59` (option A) plutôt que `2.1.10` | **Décidé par nous le 2026-12-16 : 2.0.59** |
| D7 Quand migrer | option b : l'entrypoint vérifie toujours la configuration, mais ne migre que si la commande est le serveur (`uvicorn`) [rS3a, I3] | **Décidé par nous le 2026-12-16 : option b** |
| D2 Pilote | `psycopg[binary]` 3, URL `postgresql+psycopg://` exigée par un validateur | Décision de l'agent |
| D3 Lecture de la configuration | `get_settings()` en cache, appelée au premier besoin, jamais à l'import | Décision de l'agent, répond à notre point de vigilance S2 |
| D4 Origine de `DATABASE_URL` | construite par Compose à partir de `POSTGRES_*` (au lieu de l'écrire dans `.env.example`) | Décision de l'agent, **modifie le plan validé** |
| D5 Moment des migrations | `entrypoint.sh` (inchangé) | Déjà validé |
| D6 Ciblage de la base de test | le `conftest` remplace `DATABASE_URL` par `TEST_DATABASE_URL` (après garde-fou) avant tout accès à la configuration ; plus de surcharge de `get_db` en S3a | Décision de l'agent, **modifie le plan validé** |
| Création de la base de test | script **SQL** `db/init/01-create-test-db.sql` qui lit `POSTGRES_DB` par `\getenv` (psql) et crée `<POSTGRES_DB>_test` ; il ne dépend pas des permissions du fichier (vérifié le 2026-12-16, voir le commit 1) | Décision de l'agent, **modifiée après notre correction 5** (le `.sh` initialement prévu dépendait du bit exécutable) |
| Healthcheck de `db` | `pg_isready -h 127.0.0.1` (risque R1) | Décision de l'agent, **modifie un fichier de S1** |
| Session | `autoflush` par défaut (activé) ; règle : le repository fait `flush()` après une écriture, la dépendance ne fait que valider [rS3a, I4] | Décision de l'agent |

### Règles transverses de l'étape

- **Rouge pour la bonne raison** (revue S2, point 4) : le lot de rouge contient le squelette minimal du code (signature, classe vide ou `raise NotImplementedError`), pour que l'échec soit une `AssertionError`, un `Failed: DID NOT RAISE` ou un `NotImplementedError`, jamais un `ImportError`. La sortie du rouge est collée dans le journal.
- **Caches et isolation** [rS3a, C2] : `get_settings()`, `get_engine()` et `get_session_factory()` sont en cache. Donc :
  - les tests de `Settings` construisent `Settings()` directement, jamais par `get_settings()` ;
  - une fixture autouse de `test_config.py` vide les trois caches **avant et après** chaque test ;
  - la fixture `engine` repasse `engine.url` au garde-fou avant de la céder (la protection porte sur l'objet qui se connecte vraiment).
- **URL explicite pour Alembic dans les tests** [rS3a, I7] : un seul assistant `alembic_config_pour(url)` (dans `tests/`) construit la `Config` à partir du chemin absolu de `alembic.ini`, passe l'URL avec `render_as_string(hide_password=False)` en doublant les `%`, et pose `configure_logger = False`. **Avant toute opération**, il appelle le garde-fou complet `ensure_test_database_url(url, url_application_originale)` (suffixe `_test` et différence avec l'URL d'origine de l'application, mémorisée par le conftest avant son remplacement) ; un refus lève `UnsafeTestDatabase` sans qu'aucune `Config` ne soit construite [relecture humaine, correction 3]. La fixture de session et le test d'aller-retour l'utilisent tous deux.
- **Action destructive** [rS3a, M9] : `docker compose down -v` efface les données locales. Notre accord explicite sera demandé au moment de l'exécuter.

### Prérequis de l'implémentation (avant le commit 1)

- Installer réellement les dépendances dans `python:3.12.14-slim` et vérifier leur compatibilité avec nos versions (`pydantic 2.14.4`, `fastapi 0.168.1`) : `pip install`, `pip check`, `python -W error -c "import sqlalchemy, alembic, psycopg, pydantic_settings"`. Versions candidates : `sqlalchemy==2.0.59` (sous réserve de D1), `alembic==1.20.1`, `psycopg[binary]==3.3.10`, `pydantic-settings==2.16.4`. Si l'une échoue, nous le signalons avant d'en choisir une autre.
- Une seule fois sur le poste, avec notre accord : `docker compose down -v`, car le volume actuel a été créé sans base de test (R2).

### Commit 1 — `test: base PostgreSQL de test isolée et garde-fou`

- Dépendance : `sqlalchemy` (pour `make_url` ; justifiée dans le message de commit) [rS3a, C1].
- `db/init/01-create-test-db.sql` [relecture humaine, correction 5] :
  ```sql
  \getenv base_app POSTGRES_DB
  \set base_test :base_app '_test'
  CREATE DATABASE :"base_test";
  ```
  Monté en lecture seule dans `/docker-entrypoint-initdb.d`.
  - **Comportement réel de l'image, lu dans son code** (`/usr/local/bin/docker-entrypoint.sh` de `postgres:17.12`, fonction `docker_process_init_files`, journal du 2026-12-16) : un `*.sh` est **exécuté** s'il a le bit exécutable (`[ -x "$f" ]`), sinon **sourcé** ; un `*.sql` est toujours passé à `psql -v ON_ERROR_STOP=1`. Un `.sh` dépendrait donc des permissions du fichier sur l'hôte, d'où le choix d'un `.sql`.
  - **Vérification réelle déjà faite** (conteneurs jetables, hors de la pile du projet) : avec ce fichier en mode 644 puis 755, le journal montre `running /docker-entrypoint-initdb.d/01-create-test-db.sql` puis `CREATE DATABASE`, et `pg_database` contient `gearshare` et `gearshare_test` dans les deux cas.
  - À l'implémentation, cette vérification est rejouée sur la pile du projet (commande ci-dessous).
- `docker-compose.yml` :
  - montage `./db/init:/docker-entrypoint-initdb.d:ro` ;
  - healthcheck `db` : `pg_isready -h 127.0.0.1 -U ... -d ...` (R1) ;
  - backend : `TEST_DATABASE_URL` construite à partir de `POSTGRES_*` avec la forme `${...:?message}` [rS3a, M6].
- `backend/tests/db_guard.py` : `ensure_test_database_url(test_url, app_url=None) -> URL`. Lève `UnsafeTestDatabase` avec un message clair si :
  - l'URL de test est illisible (`ArgumentError` de `make_url` converti) ;
  - elle n'a pas de nom de base ;
  - le nom de base ne se termine pas par `_test` ;
  - elle désigne la même base que l'URL de l'application (même hôte, port et nom ; utilisateur et mot de passe ignorés).
- `backend/tests/conftest.py` : au chargement, lit `TEST_DATABASE_URL` (obligatoire), la passe au garde-fou avec la `DATABASE_URL` d'origine, puis place l'URL de test dans `os.environ["DATABASE_URL"]`. En cas de refus, `pytest.exit(message, returncode=...)` **avant la collecte**. Aucune lecture de configuration avant ce point.
- `backend/tests/test_db_guard.py`, tests :
  - `test_garde_fou_refuse_une_base_sans_suffixe_test`, paramétré sur des cas utiles : `gearshare` (base de l'application), `gearshare_test_old` (suffixe non final), `test_gearshare` (préfixe au lieu de suffixe) ;
  - `test_garde_fou_accepte_une_base_de_test` (`gearshare_test`, avec et sans `app_url`) ;
  - `test_garde_fou_refuse_l_url_de_l_application` : deux URL qui finissent toutes deux par `_test` et désignent la même base, avec des mots de passe différents [rS3a, I2] ;
  - `test_garde_fou_refuse_une_url_sans_base_ou_illisible`, paramétré : URL sans nom de base, chaîne qui n'est pas une URL ;
  - `test_la_suite_refuse_une_base_qui_n_est_pas_de_test` : sous-processus `pytest` avec `TEST_DATABASE_URL` visant `gearshare` ; code de retour non nul, message du garde-fou, aucun test exécuté [rS3a, I1].
- Runbook : `--no-deps` disparaît de la commande de test.
- **Vérification :** après `down -v` (avec notre accord) et `up -d db`, `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -l'` montre `gearshare_test`.

### Commit 2 — `feat(backend): configuration validée avec message explicite`

- Dépendance : `pydantic-settings` (justifiée dans le message de commit).
- `backend/app/config.py` : `Settings(BaseSettings)` avec `database_url: PostgresDsn` (alias `DATABASE_URL`), sans `env_file`, et un validateur qui exige le schéma `postgresql+psycopg` [rS3a, I9] ; `get_settings()` décorée par `functools.lru_cache`.
- `backend/app/check_config.py` : `main() -> int`. Construit la configuration, intercepte `ValidationError`, écrit sur la sortie d'erreur une ligne par champ en défaut, par exemple `Configuration invalide : DATABASE_URL — champ obligatoire`, **sans la valeur reçue** (`input_value` de pydantic contient le mot de passe). `if __name__ == "__main__": sys.exit(main())`. Il ne teste pas la connexion : un mauvais mot de passe passe ce contrôle et échoue ensuite à la migration (documenté dans le runbook).
- `backend/tests/test_config.py` (fixture autouse de vidage des caches, `monkeypatch` pour l'environnement) :
  - `test_config_database_url_absente_est_signalee` (AC-4) ;
  - `test_config_database_url_invalide_est_signalee` (AC-4) ;
  - `test_config_database_url_mauvais_pilote_est_signalee` : `postgresql://...` et `postgresql+psycopg2://...` refusées (AC-4) [rS3a, I9] ;
  - `test_check_config_affiche_la_variable_sans_trace_de_pile` : code de retour 1, une ligne nommant `DATABASE_URL`, pas de `Traceback` (AC-4) ;
  - `test_check_config_n_affiche_pas_la_valeur_recue` : une URL invalide contenant un mot de passe témoin ; le témoin n'apparaît pas dans la sortie (AC-4) ;
  - `test_check_config_accepte_une_configuration_valide` : code 0 (nominal).

### Commit 3 — `feat(backend): session SQLAlchemy et frontière transactionnelle`

- Dépendance : `psycopg[binary]` (justifiée dans le message de commit).
- `backend/app/db.py` :
  - `get_engine()` en cache : `create_engine(str(get_settings().database_url), pool_pre_ping=True)` (reconnexion propre après un redémarrage de `db`) ;
  - `get_session_factory()` en cache : `sessionmaker(bind=get_engine(), expire_on_commit=False)` ;
  - `session_scope(factory)` : générateur ; `try: yield session; session.commit()` ; `except Exception: session.rollback(); raise` ; `finally: session.close()`. Le `commit()` est dans le `try`, donc un échec du commit est aussi suivi d'un rollback ; `GeneratorExit` (client déconnecté) ne valide rien et ferme la session [rS3a, M8] ;
  - `get_db()` : dépendance FastAPI, `yield from session_scope(get_session_factory())`. **C'est le seul endroit du backend qui appelle `commit()`.**
- `backend/tests/conftest.py` : fixture `engine` de session (via `get_engine()`, repassée au garde-fou, `dispose()` en fin de session) ; fixture `table_temoin` qui fait `DROP TABLE IF EXISTS` puis crée une petite table réelle, et la supprime en fin de test [rS3a, I6].
- `backend/tests/test_db.py`, tests sur la vraie base de test, sans mock :
  - `test_session_valide_la_transaction_en_cas_de_succes` : Given une table témoin vide ; When une ligne est insérée via `get_db()` et le générateur se termine normalement ; Then une **nouvelle connexion** voit la ligne, et `engine.pool.checkedout() == 0` (EA-1) [rS3a, I5] ;
  - `test_session_annule_la_transaction_en_cas_d_exception` : Given la même table ; When une `ExceptionTemoin` est levée dans le générateur après l'insertion ; Then **cette** exception remonte, une nouvelle connexion ne voit aucune ligne, et la connexion est rendue au pool (EA-1) ;
  - `test_route_fastapi_valide_ou_annule_selon_la_reponse` : petite application `FastAPI()` locale au test, qui dépend de `get_db` (depuis la revue PR, C1 : par `SessionDep`) ; une route qui insère et répond 201 ⇒ ligne présente ; une route qui insère puis lève `HTTPException(409)` ⇒ ligne absente. Ce test constate, pour FastAPI 0.168.1, que l'exception atteint bien la dépendance (EA-1) [rS3a, I4] ;
  - `test_la_session_de_l_application_vise_la_base_de_test` : une session obtenue par `get_db()` exécute `SELECT current_database()` ; le nom finit par `_test`. Cela vérifie le chemin de l'application (`get_db` → `get_settings` → environnement remplacé), pas la fixture (AC-10) [rS3a, I1] ;
  - `test_import_de_l_application_sans_configuration` : sous-processus Python, `cwd` = `backend/`, environnement copié **sans** `DATABASE_URL` ni `TEST_DATABASE_URL`, qui importe seulement `app.main` ; code 0 et sortie d'erreur vide (EA-2) [relecture humaine, correction 1] ;
  - `test_creation_du_client_de_test_sans_configuration` : même environnement ; le sous-processus crée `TestClient(app)` et entre dans son contexte (`with`, donc démarrage et arrêt de l'application), **sans aucune requête HTTP**, puis affiche `get_settings.cache_info().currsize` et `get_engine.cache_info().currsize` ; Then code 0, sortie d'erreur vide et les deux valeurs à 0 : la configuration n'a pas été lue et aucun engine, donc aucune connexion, n'a été créé (EA-2) [précision humaine du 2026-12-16]. Sans `DATABASE_URL`, une lecture prématurée échouerait de toute façon avec une `ValidationError`.

### Commit 4a — `chore(db): Alembic et migration de départ`

- Dépendance : `alembic` (justifiée dans le message de commit).
- `backend/app/models/__init__.py` : `Base(DeclarativeBase)` avec une `MetaData(naming_convention=...)` (noms de contraintes déterministes, utiles aux `downgrade`). Aucun modèle. Placée ici, à son premier usage [rS3a, M10].
- `backend/alembic.ini` : `script_location = %(here)s/alembic`, `sqlalchemy.url` vide, `file_template = %%(rev)s_%%(slug)s`.
- `backend/alembic/script.py.mako` (modèle standard).
- `backend/alembic/env.py` :
  - URL = `config.get_main_option("sqlalchemy.url")` si renseignée, sinon `get_settings().database_url` ;
  - `fileConfig` seulement si `config.attributes.get("configure_logger", True)` ;
  - engine avec `poolclass=NullPool`, libéré après usage ;
  - `target_metadata = Base.metadata`, `compare_type=True`.
- `backend/alembic/versions/0001_baseline.py` : révision `0001`, `upgrade()` et `downgrade()` sans opération.
- `backend/tests/alembic_helpers.py` : `alembic_config_pour(url)`, qui applique le garde-fou avant toute opération (voir les règles transverses).
- `backend/tests/conftest.py` : fixture de session autouse qui lance `upgrade head` sur la base de test, via `alembic_config_pour`, avant le premier test (AC-10). Si la base de test n'existe pas, `pytest.exit` avec un message qui renvoie au runbook.
- `backend/tests/test_migrations.py` :
  - `test_migrations_aller_retour` : `downgrade base` ⇒ `alembic_version` vide et aucune table de `public` hors `alembic_version` ; puis `upgrade head` (dans un `finally`) ⇒ la révision en base est la tête du script (AC-9) [rS3a, I6]. **Limite assumée :** avec une `0001` vide, ce test ne devient vraiment significatif qu'à partir de la première table (FEATURE-001) ;
  - `test_une_seule_tete_de_migration` : `ScriptDirectory.get_heads()` a exactement un élément (AC-9) ;
  - `test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test`, paramétré sur deux cas utiles : URL de la base `gearshare` (suffixe absent) et URL finissant par `_test` mais identique à l'URL d'origine de l'application ; `UnsafeTestDatabase` est levée et aucune connexion n'est ouverte (AC-10) [relecture humaine, correction 3].
- **Procédure « créer une migration »** (runbook) : `docker compose run --rm -v ./backend/alembic/versions:/app/alembic/versions backend alembic revision --rev-id 0002 -m "..."`, puis relecture du fichier sur le poste avant commit. Le montage relatif est à vérifier réellement ; le fichier appartient à l'UID de `appuser` (1000), qui coïncide avec celui du poste actuel mais pas forcément ailleurs [rS3a, M11].

### Commit 4b — `chore(backend): entrypoint qui vérifie la configuration et migre au démarrage`

- `backend/entrypoint.sh` : `set -e` ; `python -m app.check_config` ; `alembic upgrade head` **seulement si `$1` vaut `uvicorn`** (D7, option b, décidée par nous) ; puis `exec "$@"`. Preuve ajoutée : `docker compose run --rm backend true` ne migre pas (aucune ligne `Running upgrade` dans sa sortie).
- `backend/Dockerfile` : `ENTRYPOINT ["sh", "./entrypoint.sh"]`, `CMD` uvicorn inchangé.
- `docker-compose.yml` : backend `DATABASE_URL` construite à partir de `POSTGRES_*`, forme `${...:?message}` ; `start_period` du healthcheck réévalué après mesure du temps de démarrage réel.
- `.env.example` : commentaire « mot de passe sans caractère spécial d'URL (`@ : / %`) ni `$` » ; aucune nouvelle variable.
- **Preuve (commandes réelles, sorties dans le journal) :** deux cycles `down -v` / `up --build -d` (R1), `alembic current`, `run -e DATABASE_URL=pas-une-url backend true`.

### Commit 5 — `docs: runbook, architecture, commandes du dépôt, plan, ADR-004 et journal après S3a`

- Runbook : état S3a ; commandes de test et de migration ; « attendre `healthy` avant un `run` » [rS3a, M7] ; dépannage (base de test absente, configuration invalide, mauvais mot de passe, caractère spécial) ; compromis « `TEST_DATABASE_URL` présente dans le conteneur d'exécution », à côté de celui de S2.
- `doc/architecture/backend-donnees.md` : engine, session par requête, frontière transactionnelle, règle « le repository fait `flush()`, la dépendance valide », place d'Alembic [rS3a, M12].
- CLAUDE.md, section « Commandes du dépôt » : lancer les tests, créer et appliquer une migration (dès S3a plutôt qu'en S5) [rS3a, M12].
- Plan : S3a cochée, écarts signalés. ADR-004 : statut selon nos décisions.
- Journal : rouges, verts, versions installées (`pip freeze`), commandes de vérification.

**Ensuite :** critique du reviewer sur le diff, recopiée dans `doc/reviews/PR-SOCLE-S3a-review.md`, corrections en commits `fix:`, puis STOP pour notre relecture.

### AC couverts

| AC / EA | Preuve |
|---|---|
| AC-4 (`DATABASE_URL`) | 6 tests de `test_config.py` (5 cas d'erreur et 1 nominal) + commande `run -e DATABASE_URL=pas-une-url` [relecture humaine, correction 2] |
| AC-9 | `test_migrations_aller_retour`, `test_une_seule_tete_de_migration`, `alembic current` |
| AC-10 | 5 tests de `test_db_guard.py` (dont le sous-processus pytest), `test_la_session_de_l_application_vise_la_base_de_test`, `test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test`, migration de la base de test en début de session |
| AC-2b | commandes : table témoin, `down -v`, `up`, `alembic current`, `psql -l`, `\dt` ne listant que `alembic_version` (vérification manuelle reproductible) [relecture humaine, correction 4] |
| EA-1 | 4 tests de `test_db.py` (générateur, route FastAPI, échec du commit ⇒ pas de succès ; ce dernier ajouté après la revue PR, C1) |
| EA-2 | `test_import_de_l_application_sans_configuration`, `test_creation_du_client_de_test_sans_configuration` |

Les 4 tests de S2 doivent rester verts sans modification.

### Vérification

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "create table temoin_s3a(x int);"'   # témoin AC-2b
docker compose down -v                                                          # avec notre accord (destructif)
docker compose up --build -d && docker compose ps                               # db et backend healthy
docker compose exec backend alembic current                                     # 0001 (head)        AC-9, AC-2b
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -l'                      # gearshare et gearshare_test
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'   # seule alembic_version   AC-2b
docker compose logs db | grep -E 'running|sourcing'                            # 01-create-test-db.sql « running »
docker compose run --rm backend true                                            # D7 : pas de « Running upgrade »
docker compose run --build --rm backend pytest -v                               # tout vert
docker compose run --rm -e DATABASE_URL=pas-une-url backend true; echo "code=$?"  # une ligne, code=1   AC-4
docker compose down && docker compose up -d && docker compose exec backend alembic current   # toujours 0001 (idempotent)
```

### Risques propres à S3a

| # | Risque | Parade |
|---|---|---|
| R1 | Sur un volume neuf, l'image `postgres` exécute les scripts d'initialisation sur un serveur temporaire qui n'écoute que le socket Unix. `pg_isready` sans `-h` peut alors répondre « prêt » avant le vrai démarrage : le backend tenterait de migrer et échouerait (`set -e`), précisément dans le scénario de l'enseignant. | Healthcheck `pg_isready -h 127.0.0.1` : il ne passe qu'une fois le serveur définitif à l'écoute en TCP. Preuve par deux cycles `down -v` / `up` réels. |
| R2 | Le script d'initialisation ne s'exécute que sur un volume neuf ; nos volumes de S1/S2 n'ont pas de base de test. | `down -v` une fois (avec notre accord) ; message explicite de la suite si la base de test manque ; runbook. |
| R3 | Un test viserait la base de l'application (en particulier `downgrade base`). | Garde-fou au chargement du conftest, remplacement de `DATABASE_URL`, caches vidés autour des tests de configuration, garde-fou repassé sur l'engine, URL explicite pour Alembic, test du chemin réel (`current_database()`). |
| R4 | Une erreur de configuration affiche le mot de passe de la base. | Message construit à partir du nom du champ et du type d'erreur, jamais de `input_value` ; test dédié. |
| R5 | `filterwarnings = error` bloque sur un avertissement de SQLAlchemy, Alembic ou psycopg, ou sur un `ResourceWarning` de connexion non fermée. | `NullPool` dans `env.py`, `dispose()` des engines ; sinon lire l'avertissement et corriger la cause, ou exception ciblée et commentée (règle de S2). |
| R6 | Incompatibilité entre les nouvelles dépendances et pydantic 2.14.4 ou FastAPI 0.168.1. | Installation réelle et `pip check` avant le commit 1 ; signalement avant tout changement de version. |
| R7 | Un mot de passe avec un caractère spécial d'URL ou un `$` casse `DATABASE_URL` construite par Compose. | Avertissement dans `.env.example` et le runbook ; AC-4 signale l'URL mal formée. |
| R8 | Le démarrage plus long (migrations) fait passer le backend `unhealthy` trop tôt. | Mesure réelle, puis réglage de `start_period`. |
| R9 | Deux `alembic upgrade head` simultanés sur la base de l'application. | Avec D7 option b (décidée), seul le serveur migre ; le risque ne subsiste que si deux serveurs démarrent ensemble, ce qui n'arrive pas avec un seul service backend. Runbook : attendre `healthy`. Verrou consultatif PostgreSQL : option facultative, non retenue. |
| R10 | Alembic lancé dans pytest modifie la journalisation de toute la suite. | `configure_logger = False` dans les tests. |

### ✅ S3a réalisée le 2026-12-16

Branche `chore/socle-s3a-config-db` ; sorties réelles dans `doc/agent/journal.md`.

- **Compatibilité des dépendances** vérifiée avant le commit 1 : `pip check` OK, import avec `-W error` OK, pydantic et FastAPI inchangés.
- **Commits** (rouge constaté avant chaque vert) :

| Commit | Rouge | Vert (suite complète) |
|---|---|---|
| `9736390` base de test et garde-fou | 8 `NotImplementedError`, 1 `assert 0 != 0` | 13 passed |
| `faee423` configuration | 4 `DID NOT RAISE`, 3 `NotImplementedError` | 20 passed |
| `d169c2e` session et transactions | 4 `NotImplementedError` (les 2 tests EA-2 passaient déjà : ce sont des garde-fous de non-régression) | 26 passed |
| `45d790a` Alembic | 4 `NotImplementedError` | 30 passed |
| `7f967c5` entrypoint | (infrastructure : preuves par commandes) | 30 passed via l'entrypoint |

- **AC-4 :** `run -e DATABASE_URL=pas-une-url backend true` produit une ligne et le code 1.
- **D7 :** `run backend true` ne migre pas.
- **AC-9 :** `alembic current` donne `0001 (head)` ; l'aller-retour est testé.
- **AC-10 :** les tests du garde-fou passent, et la base de l'application était encore sans table **après** la suite (vérifié par `\dt`) [revue PR S3a, M3].
- **AC-2b, deux cycles `down -v` / `up --build -d`** autorisés par nous :
  - la table marqueur a disparu, et seule `alembic_version` reste ;
  - `gearshare_test` existe ;
  - le backend est `healthy` en 16 s.
- **R1 :** aucun échec dans les deux cycles. Un essai à part (conteneur jetable `--tmpfs`, script d'initialisation ralenti) montre que, pendant l'initialisation, `pg_isready` sans `-h` répond déjà « accepting connections », alors qu'avec `-h 127.0.0.1` il répond « no response ».
- **Procédure « créer une migration »** vérifiée réellement : le fichier est généré sur le poste avec l'UID 1000. Le fichier d'essai a été supprimé.
- **Écarts avec cette section :**
  - `start_period` conservé à 10 s, puisque le backend est sain en 15 à 16 s, construction comprise ;
  - le `down -v` des prérequis n'a pas été nécessaire avant le commit 3 : la base de test existait déjà. Le volume a été trouvé vide, pour une **cause non établie** (voir le journal) [revue PR S3a, I2] ;
  - `Base` est bien au commit 4a ;
  - aucun autre écart.
- **Après la review du diff** (`doc/reviews/PR-SOCLE-S3a-review.md`) :
  - **C1, erreur de l'agent :** la session est désormais injectée par `SessionDep` (`scope="function"`), pour que le commit précède la réponse. Nouveau test : rouge `assert 201 == 500`, puis vert ;
  - **I1 :** isolation des caches ;
  - **M5 :** URL sans nom de base refusée ;
  - corrections de documentation ;
  - suite finale : **32 passed**.

---

## S3b — `/health` vérifie la base (séances 1, 2 et 3)

> Section **réécrite le 2026-12-16** à partir de la version validée du 2026-12-15 (visible dans l'historique Git, commit `96823de` et antérieurs). Elle intègre S3a (`SessionDep`, test d'architecture, `pool_pre_ping`), la fiche [SOCLE-S3b](../features/SOCLE-S3b-sante-base.md), des sondes réelles et la critique du reviewer ([PLAN-SOCLE-S3b-review.md](../reviews/PLAN-SOCLE-S3b-review.md), renvois `[rS3b, …]`). **Statut : validée par nous le 2026-12-16** avec les précisions de la fiche, § 8.

**Ce qui change par rapport à la version du 2026-12-15 :**
- la route reçoit la session par `SessionDep` (S3a, C1) ;
- le test du 503 remplace `get_db` (la fonction référencée par `SessionDep`, revue PR S3a), par une session sur un **port fermé** (`127.0.0.1:1`, refus immédiat et local) plutôt que sur un « hôte inexistant avec un délai de 1 s » : pas de dépendance au DNS ni au réseau ;
- **nouveau :** attente de connexion bornée (`connect_timeout=2`, S3b-D3), proposée après la sonde « hôte muet » ;
- **nouveau :** OpenAPI documente aussi la réponse 503 (précision d'AC-8) ;
- la fixture `client` dépendra de la fixture `engine`, pour que tout accès à la base par l'application passe d'abord par le garde-fou (principe de la revue S3a, C2).

**Notions du cours appliquées :**
- « ne pas laisser une absence de ressource devenir une erreur 500 », `response_model` contrôle la sortie, OpenAPI décrit le contrat (séance 1, §2.6 et §2.7, p. 5). **Nous étendons** la première règle à une dépendance indisponible : base injoignable → 503 au corps fixe. Cette extension vient d'AC-7 et de S3b-D1, pas du cours [rS3b, I4] ;
- tester les cas d'erreur, dont l'« erreur de dépendance » (cahier de cadrage, p. 18) et ne pas mocker ce que l'on vérifie (séance 2, §3.6, p. 6) : le test du 503 fait une vraie tentative de connexion qui échoue ;
- transaction, `ROLLBACK` (séance 3, §4.4, p. 8) : après l'échec, la transaction est annulée et la frontière de `get_db` reste saine ;
- repository pour l'accès aux données, router pour HTTP (séance 4, §5.3, p. 9) ;
- healthchecks et ordre de disponibilité des dépendances (cahier de cadrage, p. 18).

**Utilité dans le projet :** un `/health` honnête, utilisé par le healthcheck Docker et, en S4, par la page d'accueil du frontend.

**Dépendances :**
- **amont (fait) :** S2 (route, schéma, healthcheck HTTP du backend), S3a (`get_db`, `SessionDep`, `session_scope`, `pool_pre_ping`, base de test, garde-fou, `test_architecture.py`) ;
- **aval :** S4 lira `/health` (AC-11) et affichera une page 503 si le backend répond 503 (AC-12 ; revue PLAN-SOCLE-001, point 12). **Consigne pour S4 (notre décision S3b-D6)** : le frontend ne doit pas être bloqué au démarrage par `depends_on: backend: service_healthy` si le backend est temporairement indisponible.

### Vérifications préalables (sondes du 2026-12-16, scripts jetables dans le scratchpad, dépôt et pile inchangés)

Lancées par `docker compose run --rm --no-deps ... backend python -W error ...`. Sorties réelles, recopiées dans le journal.

| Sonde | Résultat | Conséquence |
|---|---|---|
| Hôte inconnu (`hote-inexistant.invalid`) | `OperationalError` en 0,03 s | Cas `stop db` : échec immédiat attendu (à confirmer par la commande réelle) |
| Port fermé (`db:5433`) | `OperationalError` en 0,00 s | Cas retenu pour le test du 503 (avec `127.0.0.1:1`) |
| Adresse muette `10.255.255.1`, **sans** `connect_timeout` | aucune réponse ; script interrompu par `timeout 60` | Risque de blocage : S3b-D3 |
| Même adresse `10.255.255.1`, `connect_timeout=2` (script `sonde_connexion.py`) | `ConnectionTimeout` en 2,00 s | |
| Adresse muette `192.0.2.1` (RFC 5737, réservée à la documentation), sans délai | interrompu par `timeout 15` (code 124) | Idem ; adresse retenue pour le test (jamais attribuée sur un vrai réseau) |
| Adresse `192.0.2.1`, `connect_timeout=2` (commande en ligne, code recopié dans le journal) [rS3b, m3] | `ConnectionTimeout` en 2,08 s ; confirmé par la sonde du reviewer : 2,00 s | S3b-D3 efficace pour une adresse muette. **Ne couvre pas la résolution DNS** (lue dans psycopg 3.3.10) [rS3b, I2] |
| Session : échec de connexion puis `commit()` **sans** `rollback()` | commit sans erreur, `in_transaction=False` | Aucune transaction n'avait commencé : ce cas ne peut pas prouver le `rollback()` |
| Sonde du reviewer : connexion **coupée après `BEGIN`** (`pg_terminate_backend` sur la base `_test`), puis `commit()` | sans `rollback()` : `PendingRollbackError` ; avec : commit sans erreur | Le `rollback()` est nécessaire dans ce cas ; il a son propre test [rS3b, I1] |
| Sonde du reviewer : `dependency_overrides[get_db]` sur une route `SessionDep` | fonction génératrice : 503 en 0,01 s, la fin de la surcharge s'exécute ; `lambda: session_scope(...)` : `AttributeError: 'generator' object has no attribute 'execute'` | La surcharge doit être une **fonction génératrice** [rS3b, m1] |
| Code source de psycopg 3.3.10 (lu) | délai par défaut 130 s ; valeur minimale 2 s ; `getaddrinfo` avant les tentatives | Arguments de S3b-D3 corrigés (fiche § 7) [rS3b, m4] |
| `response.status_code = 503` avec `response_model` | 503, corps filtré par le schéma (un champ en trop est retiré) ; OpenAPI liste `200` et `503` avec `HealthRead` | S3b-D5 |

### Décisions (détail, contexte et options : fiche § 7)

| Id | Décision | Statut |
|---|---|---|
| S3b-D1 | 503 pour « dépendance indisponible » ; CLAUDE.md complété (commit 2b) | **Reconfirmée par nous le 2026-12-16** |
| S3b-D2 | Router → repository sans service, pour `/health` seulement | Validée avec le plan le 2026-12-15 |
| S3b-D3 | `connect_timeout=2` via `creer_engine(url)` ; limites (DNS, connexion figée) documentées | **Approuvée par nous le 2026-12-16** |
| S3b-D4 | Seule `OperationalError` est interceptée | Décision de l'agent |
| S3b-D5 | `response.status_code = 503`, `responses={503: ...}` | Décision de l'agent |
| S3b-D6 | Backend `unhealthy` quand la base est indisponible ; consigne pour S4 ci-dessus | **Approuvée par nous le 2026-12-16** [rS3b, I3] |

### Branche et commits

Branche `chore/socle-s3b-health-db`, créée depuis `main` (`96823de`). Chaque commit laisse l'application démarrable ; chaque test est lancé en échec avant le code, avec la sortie notée dans le journal.

**Commit 0 — `docs: fiche, plan S3b validé, critique du reviewer`** (après notre validation).

**Commit 1 — `feat(backend): attente de connexion à la base bornée à 2 s`** (S3b-D3)
- Test d'abord, dans `backend/tests/test_db.py` :
  - `test_connexion_a_un_hote_muet_echoue_en_temps_borne` : dans un **sous-processus** (comme les tests EA-2) avec `timeout=15`, `creer_engine("postgresql+psycopg://u:p@192.0.2.1:5432/sonde_test").connect()` doit lever `OperationalError`. La durée est **mesurée dans le sous-processus** (pas dans pytest, qui compterait le démarrage de l'interpréteur) et doit être inférieure à 5 s. L'assistant `_python` de `test_db.py` fixe aujourd'hui `timeout=60` en dur : il reçoit un paramètre `timeout` [rS3b, m2]. Le sous-processus évite qu'un rouge bloque la suite : sans délai (130 s par défaut), `subprocess.TimeoutExpired` fait échouer le test proprement à 15 s.
  - Rouge attendu : `creer_engine` n'existe pas encore (`ImportError` dans le sous-processus). Pour constater aussi le **vrai** rouge comportemental, une étape intermédiaire `creer_engine` sans `connect_timeout` est lancée une fois : `TimeoutExpired` attendu, noté dans le journal, non commitée.
- Code : `backend/app/db.py`, `creer_engine(url: str) -> Engine` = `create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 2})` ; `get_engine()` l'appelle.
- **Ce que le test prouve, et seulement cela (notre décision sur AC-7) :** la tentative de connexion TCP vers une adresse muette est bornée. Il ne prouve aucune durée maximale de `/health` en cas de DNS bloqué ou de connexion figée.
- **Limite assumée :** sur un réseau où `192.0.2.1` est refusée immédiatement (« network unreachable »), le test passe sans prouver le délai. Il prouve au moins que l'échec est rapide.
  - *Dépassé par `4a85eee` (correction I2, revue PR S3b) : le test exige désormais un `psycopg.errors.ConnectionTimeout`. Sur un tel réseau, ou sur un poste sans route réseau, il **échoue** explicitement au lieu de passer ; il ne doit pas être désactivé (diagnostic dans le runbook, « Dépannage ») [seconde revue PR S3b, I-A].*

**Commit 2 — `feat(backend): /health vérifie la base (503 si injoignable)`**
- Tests d'abord :
  - `backend/tests/test_health.py` :
    - `test_health_base_disponible_retourne_ok` (AC-6) : remplace `test_health_retourne_200_et_statut_ok` ; 200, JSON, corps exact `{"status": "ok", "database": "ok"}`, sur la vraie base de test ;
    - `test_health_base_injoignable_retourne_503` (AC-7) : fixture `base_injoignable` qui pose `app.dependency_overrides[get_db] = _session_injoignable`, une **fonction génératrice** `def _session_injoignable(): yield from session_scope(fabrique)`, où `fabrique = sessionmaker(bind=creer_engine("postgresql+psycopg://u:p@127.0.0.1:1/injoignable_test"))` (une `lambda` injecterait le générateur lui-même, constaté par le reviewer). Dans un `finally`, elle retire seulement cette surcharge (`pop(get_db, None)`, pas `clear()`) et fait `dispose()` sur l'engine [rS3b, m1]. Le test vérifie 503, JSON, corps exact. `TestClient` relance toute exception du serveur (`raise_server_exceptions=True` par défaut) : une 500 ou une exception ferait échouer le test ;
    - `test_openapi_documente_la_route_health` (AC-8, complété) : réponses `200` et `503` → `HealthRead` ; `status` et `database` dans `required`.
  - `backend/tests/test_health_repository.py` (EA-3) :
    - `test_depot_detecte_une_base_joignable` : `database_is_reachable(session)` vaut `True` sur la base de test ;
    - `test_depot_signale_une_base_injoignable_sans_exception` : vaut `False` sur `127.0.0.1:1`, puis `session.commit()` et `session.close()` ne lèvent rien, et `session.in_transaction()` vaut `False` ;
    - `test_depot_annule_la_transaction_si_la_connexion_est_coupee` [rS3b, I1] : *Given* une session sur la base de test qui a exécuté `SELECT pg_backend_pid()` ; *And* cette connexion est coupée par `pg_terminate_backend(pid)` depuis une autre connexion de la fixture `engine` ; *When* `database_is_reachable(session)` ; *Then* `False`, puis `session.commit()` ne lève rien. Rouge attendu sans `rollback()` : `PendingRollbackError` (constaté par la sonde du reviewer). Le rouge sera produit en écrivant d'abord la fonction sans `rollback()` (étape notée dans le journal, non commitée). `pg_terminate_backend` ne vise que ce `pid`, sur la base `_test`.
  - `backend/tests/conftest.py` : la fixture `client` dépend de `engine` (garde-fou appliqué avant toute requête).
  - Rouge attendu : `ModuleNotFoundError` (`app.repositories`) pour EA-3 ; `assert` sur le corps pour AC-6 ; `assert 200 == 503` pour AC-7 ; absence de `503` dans OpenAPI pour AC-8.
- Code :
  - `backend/app/repositories/__init__.py` ;
  - `backend/app/repositories/health.py` : `database_is_reachable(session: Session) -> bool` exécute `SELECT 1` ; sur `OperationalError`, `session.rollback()` puis `False` (S3b-D4) ;
  - `backend/app/schemas/health.py` : `HealthRead` avec `status: Literal["ok", "degraded"]` et `database: Literal["ok", "unavailable"]`, et un commentaire : les deux combinaisons valides sont construites par la route [rS3b, m10] ;
  - `backend/app/routers/health.py` : `get_health(session: SessionDep, response: Response) -> HealthRead`, `responses={503: {"model": HealthRead, ...}}` (S3b-D5) ; docstring qui signale l'exception de couches (S3b-D2) ;

**Commit 2b — `docs: statut 503 pour une dépendance indisponible (CLAUDE.md)`** (S3b-D1, reconfirmée) : texte exact proposé dans la fiche, § 7. Commit séparé, pour qu'une règle du projet ne change pas dans un commit `feat` [rS3b, m9].

**Commit 3 — `docs: runbook, architecture, plan et journal après S3b`**
- Runbook : état S3b, corps de `/health` (200 et 503), comportement `unhealthy` voulu quand la base tombe, procédure `stop db` / `start db`, dépannage.
- `doc/architecture/backend-donnees.md` : premier repository, exception de couches de `/health`, `connect_timeout`.
- ADR-004 : complément « attente de connexion bornée » (S3b-D3).
- Plan : bloc « ✅ S3b réalisée » ; journal.

**Ensuite :** le reviewer relit le diff complet ; revue recopiée dans `doc/reviews/PR-SOCLE-S3b-review.md` ; chaque défaut retenu reçoit un commit `fix:` ; STOP pour notre relecture. Pas de fusion par l'agent.

### Vérification (commandes réelles, sorties collées dans le journal)

Le shell ne lit pas `.env` : `${BACKEND_PORT:-8000}` ne suit le port de `.env` que si la variable est exportée. Charger d'abord `.env` [rS3b, m11].

```bash
set -a; . ./.env; set +a                                                   # BACKEND_PORT de .env dans le shell
docker compose run --build --rm backend pytest -v                          # toute la suite
docker compose run --rm backend pytest -q tests/test_health.py tests/test_health_repository.py tests/test_db.py   # un ordre
docker compose run --rm backend pytest -q tests/test_db.py tests/test_health_repository.py tests/test_health.py   # ordre inverse [rS3b, m7]
docker compose up --build -d && docker compose ps                         # backend healthy
curl -s -w ' %{http_code}\n' 127.0.0.1:${BACKEND_PORT:-8000}/health      # {"status":"ok","database":"ok"} 200
docker compose stop db                                                    # arrêt NON destructif (volume conservé)
curl -s -w ' %{http_code} %{time_total}s\n' 127.0.0.1:${BACKEND_PORT:-8000}/health   # {"status":"degraded","database":"unavailable"} 503, durée MESURÉE (DNS compris) [rS3b, I2]
# attendre ~60 s, puis constater l'état : unhealthy attendu (5 échecs à 10 s d'intervalle ; S3b-D6)
docker inspect --format '{{.State.Health.Status}}' $(docker compose ps -q backend)
docker compose start db                                                   # puis attendre db healthy
curl -s -w ' %{http_code}\n' 127.0.0.1:${BACKEND_PORT:-8000}/health      # 200 de nouveau, sans redémarrer le backend
docker inspect --format '{{.State.Health.Status}}' $(docker compose ps -q backend)   # healthy
```

`start_period` (10 s) : réévalué en mesurant le délai jusqu'à `healthy` après `up --build -d` (16 s mesurées en S3a, déjà compatibles avec 5 essais à 10 s). Modifié seulement si la mesure l'exige.

### Risques

| Id | Risque | Parade |
|---|---|---|
| S3b-R1 | `stop db` ne donne pas un échec immédiat : l'échec passe par la résolution DNS de `db`, **non bornée** par `connect_timeout` (résolveur lent sous WSL ou hors ligne) | Mesure réelle avec `stop db` (`time_total` de `curl`), notée dans le journal ; si elle est lente, nous le signalons avant toute parade [rS3b, I2] |
| S3b-R2 | Test de délai fragile selon le réseau (adresse refusée au lieu d'être muette) | Adresse RFC 5737 ; limite documentée ; sous-processus avec `timeout`. *Depuis `4a85eee` : sur un tel réseau, le test échoue explicitement (pas de faux vert) ; diagnostic dans le runbook, test non désactivé [seconde revue PR S3b, I-A]* |
| S3b-R3 | Base gelée (`pause`) : une requête sur une connexion déjà ouverte n'a pas de délai ; chaque `/health` bloque un fil sans limite, toutes les 10 s, jusqu'à pouvoir figer toute l'API (analyse par lecture, non exécutée) | **Hors périmètre de S3b, par notre décision du 2026-12-16** : limite documentée (fiche § 6 et § 7, runbook au commit 3), aucun mécanisme ajouté ; le healthcheck Docker signale quand même `unhealthy` par son propre délai [rS3b, m6] |
| S3b-R4 | La surcharge de `get_db` fuit vers d'autres tests | Fixture avec `finally` et `pop(get_db, None)` ; suite lancée dans les deux ordres donnés ci-dessus |
| S3b-R5 | `client` dépend maintenant de `engine` : effet sur les tests EA-2 et 404 | EA-2 passe par des sous-processus sans la fixture ; l'engine est paresseux ; `creer_engine` n'est pas mis en cache, `get_engine` garde son `lru_cache` (I1 de S3a inchangé ; relu par le reviewer) ; constaté par la suite complète |

**AC couverts :** AC-6 complet, AC-7, AC-8 complété ; EA-3 ; vérification V-S3b-1 par commandes.

**✅ S3b réalisée le 2026-12-16** (branche `chore/socle-s3b-health-db` ; commandes et sorties réelles dans `doc/agent/journal.md` ; revue dans `doc/reviews/PR-SOCLE-S3b-review.md`) [revue PR S3b, I3]

| Commit | Contenu |
|---|---|
| `895602b` | Préparation : fiche, plan validé, ADR-004, critique du plan |
| `ea8f97a` | Commit 1 : `connect_timeout=2` (`creer_engine`) |
| `bafc66d` | Commit 2 : `/health` vérifie la base (200 / 503) |
| `f4fdfc9` | Commit 2b : statut 503 dans CLAUDE.md |
| `8328063` | Commit 3 : runbook, architecture, ADR-004 |
| `007f42b` | Revue du diff complet et nos décisions |
| `4a85eee` | Correction I2 : le test exige `psycopg.errors.ConnectionTimeout` |
| `a3c586b` | Documentation : I1, I3, m1 à m6 |
| `4eaf257` | Seconde revue, m-a et m-b : test du délai sans variable `PG*` héritée, message clair si la connexion réussit |
| *(commit suivant)* | Seconde revue : documentation (I-A, I-B, m-c, m-d, m-f, m-g) |

**Vérifié :**
- **Suite :** `44 passed`, dans deux ordres de fichiers.
- **Pile réelle :** 200, puis 503 après `stop db`, sans aucune 500.
- **Observations ponctuelles sur notre poste, pas des garanties :** `unhealthy` environ 52 s après l'arrêt ; `healthy` de nouveau environ 4 s après le retour de `db`, sans redémarrer le backend.
- **Contre-épreuves :**
  - **Reviewer :** trois mutations détectées (sans délai, sans `rollback()`, avec `except Exception`).
  - **Agent :** deux mutations détectées (`db.py` sans délai ; `except SQLAlchemyError`). Le cas « sans `rollback()` » a été constaté par le rouge de l'implémentation.

**Écarts réels avec ce plan :**

1. **Commit 1.**
   - **Prévu :** le test appelait `creer_engine(...)` directement, avec un rouge `ImportError` et une étape intermédiaire non commitée.
   - **Fait :** le test passe par le chemin réel, `get_engine()` avec `DATABASE_URL`. Le rouge a été constaté sur le code existant : « connexion toujours en attente après 15 s », `1 failed in 15.27s`, sans étape jetable.
   - **Pourquoi :** cela prouve que l'engine de l'application porte bien le délai.
2. **Commit 2.**
   - **Test ajouté hors plan :** `test_depot_ne_masque_pas_une_erreur_qui_n_est_pas_une_indisponibilite`, à notre demande (S3b-D4). Il est passé dès la première version : c'est un garde-fou, prouvé par une contre-épreuve, pas un test d'abord en échec.
   - **Vérification ajoutée :** le test du 503 contrôle aussi l'absence de détail interne (`127.0.0.1`, `sonde`).
   - **Conforme au plan :** le rouge `PendingRollbackError` a été obtenu avec un repository d'abord sans `rollback()`.
3. **Commit 2b :** CLAUDE.md reprend la formulation exacte de notre message (`/health` sans backticks), et non celle de la fiche.
4. **Commit 3.**
   - **Titre réel :** « runbook, architecture et ADR-004 ».
   - **Report :** ce bloc « réalisée » n'y figurait pas, car notre consigne limitait le commit à trois documents. Il est ajouté ici (I3).
5. **Après la revue PR :**
   - `PR-SOCLE-S3b-review.md` a été créé (`007f42b`) ;
   - le correctif I2 (`4a85eee`) a reproduit le faux vert de l'ancien test en remplaçant l'adresse muette par `127.0.0.1:1` (port fermé, connexion refusée) : `1 passed in 0.91s`. Le nouveau test échoue dans ce cas ;
   - le reste est traité en documentation (ce commit).
6. **`start_period` (10 s)** n'a pas été modifié : le backend était `healthy` en 6 s.

**Suites pour F1** (décisions humaines du 2026-12-16 ; détail dans ADR-004, « Suites à réaliser en F1 ») :
- **I1 :** un gestionnaire global `OperationalError` → **503** au corps fixe, avec un test dédié, sera implémenté avec la **première route métier de F1**. CLAUDE.md reste inchangé. Aujourd'hui, seule `/health` respecte la règle « jamais de 500 pour une dépendance indisponible », parce qu'elle est la seule route qui touche la base.
  - **Ensemble exact des exceptions à définir dans le plan de F1** [seconde revue PR S3b, m-c] : un `OperationalError` générique est trop large. Dans psycopg, il couvre aussi un deadlock (`DeadlockDetected`), une annulation de requête (`QueryCanceled`), un échec de sérialisation ou un verrou indisponible, qui ne sont pas des indisponibilités. À l'inverse, l'épuisement du pool (`sqlalchemy.exc.TimeoutError`) n'est pas un `OperationalError` : son traitement reste à décider. Rien n'est implémenté maintenant.
- **m5 (dette) :** journalisation côté serveur de la cause d'un 503, reportée à F1.
- **S4 :** le frontend ne doit pas être bloqué au démarrage par `backend: service_healthy` (S3b-D6).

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
  - `depends_on: backend: condition: service_healthy` ; **à revoir en S4** : notre décision S3b-D6 (2026-12-16) demande que le frontend ne soit pas bloqué au démarrage si le backend est temporairement indisponible ;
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
- `doc/adr/ADR-005-hachage-et-jwt.md` (renuméroté : ADR-004 est pris par S3a).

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
3. `docs: ADR-005 hachage et JWT, finalisation du runbook et des commandes du dépôt dans CLAUDE.md`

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
| AC-2b Recréation et migration | S3a | table témoin, `down -v`, `up`, `alembic current`, `\dt` (seule `alembic_version`) |
| AC-3 Isolation réseau | S1 | `docker port $(docker compose ps -q db)` vide, résolution de `db` depuis `backend` (commandes) |
| AC-4 Configuration explicite | S3a, S5 | `test_config_database_url_absente_est_signalee`, `test_config_database_url_invalide_est_signalee` (dont l'URL sans nom de base), `test_config_database_url_mauvais_pilote_est_signalee`, `test_check_config_affiche_la_variable_sans_trace_de_pile`, `test_check_config_n_affiche_pas_la_valeur_recue`, `test_check_config_accepte_une_configuration_valide`, `test_settings_jwt_secret_absent_ou_trop_court`, et la commande `run -e DATABASE_URL=pas-une-url` |
| AC-5 Aucun secret | S1 | `git check-ignore .env`, relecture de `.env.example` |
| AC-6 Santé nominale | S2, S3b | `test_health_retourne_200_et_statut_ok` (S2), remplacé en S3b par `test_health_base_disponible_retourne_ok` |
| AC-7 Base indisponible | S3b | `test_health_base_injoignable_retourne_503` ; critère complémentaire « délai TCP » : `test_connexion_a_un_hote_muet_echoue_en_temps_borne` ; commande `stop db` |
| AC-8 OpenAPI | S2, S3b | `test_openapi_documente_la_route_health` (complété en S3b : réponse 503) |
| AC-9 Migrations | S3a | `test_migrations_aller_retour`, `test_une_seule_tete_de_migration` et `alembic current` |
| AC-10 Base de test | S3a | `test_garde_fou_*` (4 tests), `test_la_suite_refuse_une_base_qui_n_est_pas_de_test`, `test_la_session_de_l_application_vise_la_base_de_test`, `test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test` |
| AC-11 Frontend vers API | S4 | `test_accueil_affiche_api_disponible` et `curl` |
| AC-12 Backend indisponible | S4 | `test_accueil_backend_injoignable_affiche_page_503`, `test_accueil_backend_en_erreur_500_affiche_page_503` |
| AC-13 Hachage | S5 | Les 4 tests `test_hash_*` et `test_verify_*` |
| AC-14 JWT valide | S5 | `test_jeton_valide_redonne_le_sujet_et_contient_exp` |
| AC-15 JWT refusé | S5 | `test_jeton_refuse` (5 cas) |

## Migrations et retour arrière

- **Seule migration :** `0001_baseline`, vide. Son retour arrière est vérifié en S3a par `test_migrations_aller_retour`.
- **Application automatique au démarrage :** `entrypoint.sh` lance `alembic upgrade head`. La règle « relue avant application » est tenue parce que chaque migration est relue dans la PR **avant le merge**, donc avant qu'elle n'atteigne `main` et ne soit appliquée par un `docker compose up`. **Limite** [rS3a, I3] : sur le poste de développement, une migration écrite sur une branche est appliquée à la base locale dès le premier démarrage du serveur, donc avant la PR. La relecture garantit `main`, pas les bases locales. Notre décision D7 (option b) limite cette application au démarrage du serveur : `run ... pytest` ne migre pas la base de l'application.

## Risques

| Risque | Parade |
|---|---|
| Compose v2 absent | Prérequis bloquant, à installer avant S1. |
| Le script d'initialisation de `gearshare_test` ne tourne pas sur un volume existant | Voir S3a, risque R2 : `docker compose down -v` (avec notre accord), message explicite de la suite si la base de test manque. |
| Une version de dépendance cassée ou incompatible | Versions épinglées après une résolution réelle, et tests lancés dans l'image. |
| Fins de ligne CRLF dans `entrypoint.sh` sous WSL | `.gitattributes` force LF ; `set -e` ; vérification au premier démarrage. |
| Clé JWT de démonstration utilisée telle quelle | Valeur explicitement « démo » dans `.env.example`, avertissement dans le runbook. |
| Ports 8000 et 8080 déjà pris sur le poste | Ports rendus paramétrables par `.env`. |
