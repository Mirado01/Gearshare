# Runbook GearShare

Ce document explique comment installer, démarrer, vérifier et dépanner l'application. Il est mis à jour à chaque étape du socle (PLAN-SOCLE-001) et des fonctionnalités. **État actuel : MVP complet, FEATURE-001 à FEATURE-006** (2026-12-18) : comptes, publication, recherche, réservation, historique et avis ; base à la révision `0005`. Ce qui suit vaut toujours : Les trois conteneurs démarrent et ont chacun un healthcheck. Au démarrage, le backend vérifie sa configuration puis applique les migrations Alembic. Il expose `GET /health`, qui **interroge la base** (200 si elle répond, 503 sinon) et que surveille un healthcheck Docker. La suite pytest du backend tourne sur une base PostgreSQL de test isolée. Le frontend affiche une page d'accueil qui indique l'état de l'API, ou une page 503 si le backend est indisponible (voir « Frontend »).

## Prérequis

- Docker Engine et **Docker Compose v2**. La commande `docker compose version` doit répondre ; elle a été vérifiée avec la version 2.40.3. L'ancien `docker-compose` 1.x ne suffit pas.
- Git.
- Python n'est **pas** nécessaire sur le poste : tout s'exécute dans les conteneurs.

## Démarrage (scénario du cahier de cadrage, p. 18)

```bash
git clone <url-du-depot> gearshare && cd gearshare
cp .env.example .env          # valeurs de démonstration, à ne pas réutiliser ailleurs
# puis remplacez JWT_SECRET par une vraie clé (voir « Clé de signature des jetons ») :
# celle de .env.example est publique.
docker compose up --build     # ajoutez -d pour rendre la main au terminal
```

| Service | Rôle | Accès depuis le poste |
|---|---|---|
| `db` | PostgreSQL 17, données dans le volume nommé `pgdata` (nom Docker réel : `<projet>_pgdata`, par exemple `gearshare_pgdata`, où le projet est le nom du dossier cloné). Deux bases : celle de l'application (`POSTGRES_DB`, par exemple `gearshare`) et la base de test `<POSTGRES_DB>_test`, créée au premier démarrage d'un volume neuf. | **Aucun.** La base n'est pas publiée. |
| `backend` | API FastAPI | http://127.0.0.1:8000/health (`{"status":"ok","database":"ok"}`, ou 503 si la base est indisponible : voir « Santé de l'API et de la base »), documentation interactive sur http://127.0.0.1:8000/docs |
| `frontend` | Site web Python (Jinja2), client de l'API | http://127.0.0.1:8080 (page d'accueil : « API disponible », ou page 503) ; santé du frontend seul sur http://127.0.0.1:8080/health |

Si les ports 8000 ou 8080 sont déjà occupés, changez `BACKEND_PORT` ou `FRONTEND_PORT` dans `.env`.

Si `.env` est absent, Compose s'arrête avec un message explicite :
`required variable POSTGRES_USER is missing a value: Variable POSTGRES_USER manquante : copiez .env.example vers .env`.

### Clé de signature des jetons (S5)

- **`JWT_SECRET`** est **obligatoire** : au moins 64 caractères (et 32 octets UTF-8). La valeur de `.env.example` est une **clé de démonstration publique : ne jamais l'utiliser en production** ni sur un serveur accessible. Pour générer une vraie clé et la mettre dans `.env` :
  ```bash
  python3 -c "import secrets; print(secrets.token_hex(32))"   # 64 caractères hexadécimaux
  ```
  N'affichez ni ne commitez jamais cette clé (`.env` est ignoré par Git).
- **`JWT_EXPIRE_MINUTES`** (facultative) : durée de validité des jetons, entier de 1 à 1440 (24 h), 30 par défaut.
- **`.env` antérieur à S5 :** il ne contient pas `JWT_SECRET` ; Compose refuse alors de démarrer (`required variable JWT_SECRET is missing a value`). Ajoutez la ligne.

### Cookies du frontend : `COOKIE_SECURE` (FEATURE-001, ADR-007)

- **`COOKIE_SECURE`** décide si les cookies du frontend (`gearshare_session`, qui porte le jeton, et `gearshare_csrf`) ont l'attribut `Secure`, c'est-à-dire s'ils ne sont envoyés qu'en HTTPS.
  - **`.env.example` : `false`**, pour le poste de développement servi en HTTP sur `127.0.0.1`. Avec `true` en HTTP, le navigateur ne renverrait pas les cookies : chaque formulaire recevrait 403 « Requête refusée », et la connexion ne tiendrait pas.
  - **En production (HTTPS) : supprimer la ligne ou mettre `true`.** Si la variable est absente **ou vide**, Compose transmet `true` (`${COOKIE_SECURE:-true}`) : un oubli reste sûr.
  - **Valeurs acceptées** (vérifié le 2026-12-17) : `true`, `false`, `1`, `0`, `yes`, `no`, `on`, `off`, sans tenir compte de la casse. Toute autre valeur arrête le frontend au démarrage (code 1) avec `Configuration invalide : COOKIE_SECURE — booléen attendu (true ou false)`, sans la valeur reçue.
- **`.env` antérieur à FEATURE-001 :** sans la ligne, les cookies sont `Secure`. Ajoutez `COOKIE_SECURE=false` pour travailler en HTTP sur le poste.
- **Vérifier la valeur vue par le conteneur :**
  ```bash
  docker compose exec frontend python -c 'from app.config import get_settings; print(get_settings().cookie_secure)'
  ```
- Comme les autres variables, elles sont lues **sans tenir compte de la casse** (`jwt_secret` est lue aussi).
- Choix et justification : [ADR-005](adr/ADR-005-hachage-et-jwt.md).

### Ce qui se passe au démarrage du backend (S3a)

Le conteneur lance `backend/entrypoint.sh` :

1. `python -m app.check_config` vérifie la configuration. En cas d'erreur, il affiche une ligne par variable, par exemple `Configuration invalide : DATABASE_URL — valeur mal formée (URL PostgreSQL attendue)`, et s'arrête avec le code 1. La valeur reçue n'est jamais affichée.
2. `alembic upgrade head` applique les migrations, **seulement si la commande est le serveur** (`uvicorn`) : décision D7 de l'ADR-004. L'entrypoint ne migre donc pas automatiquement lors d'un `docker compose run backend pytest`. En revanche, une commande `alembic` lancée à la main (`run backend alembic upgrade head`) agit, elle, sur la base de l'application.
3. La commande demandée démarre (`uvicorn` par défaut).

`DATABASE_URL` et `TEST_DATABASE_URL` ne figurent pas dans `.env` : Compose les construit à partir de `POSTGRES_USER`, `POSTGRES_PASSWORD` et `POSTGRES_DB`. Le mot de passe ne doit donc contenir ni caractère spécial d'URL (`@ : / % ?`) ni `$`.

## Arrêt et remise à zéro

```bash
docker compose down        # arrête et supprime les conteneurs ; les DONNÉES sont conservées (volume)
docker compose down -v     # supprime AUSSI le volume : la base repart vide
```

`down -v` **efface toutes les données locales**. Au `up` suivant, PostgreSQL recrée les deux bases (application et test), et le backend migre la base de l'application jusqu'à `head`. C'est aussi la seule façon de faire rejouer `db/init/01-create-test-db.sql`, qui ne s'exécute que sur un volume neuf.

## Réseaux Docker : la base isolée du frontend (ADR-008)

Depuis le 2026-12-17, Compose crée **deux réseaux** au lieu du réseau par défaut :

| Réseau (nom Docker) | Services | Particularité |
|---|---|---|
| `donnees` (`<projet>_donnees`) | `db`, `backend` | `internal: true` : aucune sortie vers l'extérieur, aucun port publié |
| `application` (`<projet>_application`) | `backend`, `frontend` | porte les ports publiés sur `127.0.0.1` (8000, 8080) |

Le backend est le seul service présent sur les deux réseaux. Le frontend ne peut pas joindre la base : le nom `db` ne se résout pas, et l'adresse IP de la base est injoignable.

```bash
docker network ls --filter name=gearshare                    # gearshare_donnees, gearshare_application
docker network inspect -f '{{.Internal}} {{range .Containers}}{{.Name}} {{end}}' gearshare_donnees
# Le frontend ne joint pas la base (attendu : gaierror) :
docker compose exec frontend python -c 'import socket; socket.create_connection(("db", 5432), timeout=3)'
# Le backend la joint :
docker compose exec backend python -c 'import socket; socket.create_connection(("db", 5432), timeout=3); print("ok")'
```

- **Pile créée avant ce changement :** `docker compose up --build -d --wait` recrée les conteneurs sur les nouveaux réseaux **sans toucher au volume** (fait le 2026-12-17 ; données identiques avant et après). L'ancien réseau `gearshare_default` reste sur le poste, inutilisé, jusqu'à un `docker compose down`, **sans `-v`**, qui garde les données.
- **`docker compose exec db psql …` fonctionne toujours** : `exec` ne passe pas par le réseau.

## Commandes de vérification

Les variables `POSTGRES_*` existent **dans** le conteneur `db`, pas dans votre terminal. C'est pourquoi la commande `psql` est passée entre apostrophes à `sh -c`. De même, le terminal ne lit pas `.env` : pour que `${BACKEND_PORT:-8000}` suive le port de `.env`, chargez-le d'abord avec `set -a; . ./.env; set +a`.

```bash
docker compose ps                                                     # état : db, backend et frontend (healthy)
curl -s -w ' %{http_code}\n' 127.0.0.1:${BACKEND_PORT:-8000}/health   # {"status":"ok","database":"ok"} 200
docker inspect --format '{{json .State.Health}}' $(docker compose ps -q backend)   # historique du healthcheck
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select version();"'
docker compose exec backend python -c "import socket; print(socket.gethostbyname('db'))"   # DNS Compose
docker port $(docker compose ps -q db)                                # sortie vide : base non publiée
docker compose logs -f backend                                        # journaux d'un service
docker compose exec backend alembic current                           # révision appliquée : 0005 (head)
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -l'            # bases : gearshare et gearshare_test
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'   # tables de l'application
```

## Lancer les tests

Les tests tournent **dans le conteneur backend**, avec le même Python et les mêmes dépendances que l'application. Il n'y a rien à installer sur le poste.

```bash
docker compose run --build --rm backend pytest -v
```

- **`--build`** reconstruit l'image avant les tests, pour ne jamais tester une version périmée du code.
- **`--rm`** supprime le conteneur de test à la fin.
- **Plus de `--no-deps` depuis S3a** : les tests utilisent la base de test, donc `db` doit démarrer.
- **Garde-fou (S3a) :** la suite lit `TEST_DATABASE_URL` (fournie par Compose) et refuse de démarrer si la base ne se termine pas par `_test` ou si c'est la base de l'application (message `Base de test refusée : …`, code 4).
- **Un `.env` doit exister** : Compose lit toute la configuration avant de lancer le service.
- **Ce que fait la suite :** elle remplace `DATABASE_URL` par l'URL de test dans son propre processus, puis migre la base de test jusqu'à `head` avant le premier test. Elle ne touche jamais la base de l'application.
- **Attendre que la pile soit `healthy`** avant un `run` lancé pendant un `up` : cela évite deux démarrages concurrents.
- **Une seule exécution des tests du backend à la fois.** Toutes les exécutions partagent la base de test et la vident à chaque test. Deux exécutions simultanées produisaient de faux échecs (`EmailDejaUtilise`, 401 inattendus) : constaté le 2026-12-17. La suite prend donc un verrou PostgreSQL au démarrage (`pg_try_advisory_lock`) et le garde jusqu'à la fin. Une seconde exécution s'arrête aussitôt avec le message `Une autre exécution des tests utilise déjà la base de test…` (code 4) : attendez la fin de la première, puis relancez. PostgreSQL libère le verrou même si l'exécution est interrompue ou tuée.
- **Réglage de pytest :** `backend/pytest.ini` contient `filterwarnings = error`, donc **tout avertissement fait échouer la suite**. C'est volontaire, pour repérer tôt une dépréciation. En cas de blocage par une bibliothèque tierce, ajoutez une exception ciblée et commentée, jamais une désactivation globale.

### Tests du frontend (S4)

```bash
docker compose run --build --rm --no-deps frontend pytest -v
```

- **`--no-deps`** : les tests du frontend n'ont besoin ni du backend ni de la base. Le backend est simulé au niveau du transport HTTP (`httpx2.MockTransport`) ; le client réel est construit par le code de production.
- **Garde :** la suite fixe `BACKEND_URL=http://backend-simule.test:8000`, et tout appel que le test n'a pas simulé échoue explicitement (`AssertionError: appel réseau non simulé`).
- **`frontend/pytest.ini`** contient aussi `filterwarnings = error`.

### Couverture des tests (S5)

```bash
docker compose run --build --rm backend pytest --cov=app --cov-report=term-missing
docker compose run --build --rm --no-deps frontend pytest --cov=app --cov-report=term-missing
```

C'est un **indicateur sans seuil** (cours séance 2, §3.6, p. 6) : une ligne exécutée n'est pas une règle vérifiée. Les tests de la clé et des jetons fixent leur propre `JWT_SECRET` (`backend/tests/conftest.py`), indépendamment du `.env` du poste.

## Santé de l'API et de la base (S3b)

`GET /health` exécute `SELECT 1` sur la base, par la session de la requête.

| Situation | Réponse | Origine |
|---|---|---|
| Base joignable | **200** `{"status":"ok","database":"ok"}` | Exigence du projet : AC-6 (SOCLE-001) |
| Base injoignable (connexion refusée, coupée ou impossible) | **503** `{"status":"degraded","database":"unavailable"}`, jamais 500 | Exigence du projet : AC-7 ; statut 503 = notre décision S3b-D1, inscrite dans CLAUDE.md |
| Contrat | `/openapi.json` documente les réponses 200 et 503 (schéma `HealthRead`) | AC-8 |

**Critères complémentaires, approuvés par nous le 2026-12-16 (distincts des exigences du professeur) :**

- **Corps fixe :** le corps du 503 ne contient aucun détail interne de l'erreur (ni hôte, ni message du pilote). Vérifié par `test_health_base_injoignable_retourne_503`.
- **Connexion TCP bornée à 2 s :** quand l'adresse de la base est connue mais ne répond pas du tout, la **tentative de connexion TCP** échoue en environ 2 s (`connect_timeout=2`), au lieu de 130 s par défaut dans psycopg. Vérifié par `test_connexion_a_un_hote_muet_echoue_en_temps_borne` (adresse `192.0.2.1`) ; mesure directe le 2026-12-16 : 2,07 s.

**Limites connues : ce délai n'est PAS une durée maximale absolue de `/health`.**

- **Résolution DNS :** psycopg résout le nom `db` **avant** sa tentative de connexion. Ce délai n'est donc pas borné par `connect_timeout`. S'il est lent (résolveur lent, poste hors ligne), `/health` attend d'autant.
- **Plusieurs adresses :** le délai s'applique à **chaque adresse résolue**. Si `db` résout vers N adresses (IPv4 et IPv6, par exemple), l'attente peut atteindre 2 s × N. Ce n'est pas le cas sur notre réseau Compose actuel (revue PR S3b, m2).
- **Base figée :** si une connexion est **déjà établie** vers une base figée (par exemple `docker compose pause db`), la requête attend sans limite. Chaque `/health` occupe alors un fil d'exécution, toutes les 10 s, ce qui peut finir par figer toute l'API. **Hors périmètre de S3b, par notre décision** ; aucun mécanisme n'est ajouté. Analyse faite par lecture, non exécutée.
- **Engine d'Alembic :** il n'a pas ce délai. C'est sans gêne : le backend attend `db: service_healthy` avant de migrer.

### Healthcheck du backend quand la base tombe (décision S3b-D6)

Le healthcheck Docker appelle `/health` toutes les 10 s : un 503 compte comme un échec. **Le backend devient donc `unhealthy` quand sa base est indisponible**. C'est voulu : il signale honnêtement une dépendance en panne. Docker **ne redémarre pas** le conteneur.

**Ce que nous avons observé une fois, le 2026-12-16, sur notre poste** (sorties dans `doc/agent/journal.md`). Les durées dépendent de l'environnement : ce sont des observations, pas des garanties.

1. **Après `docker compose stop db`** (arrêt sans suppression du volume) :
   - `/health` a répondu `503` en environ 10 ms à trois reprises : la résolution du nom `db`, arrêté, a échoué tout de suite sur ce poste ;
   - le journal du backend ne montrait aucune erreur 500.
2. **Passage à `unhealthy` :** le backend est passé `unhealthy` environ 52 s après l'arrêt (5 échecs à 10 s d'intervalle). Le journal du healthcheck indiquait `HTTP Error 503: Service Unavailable`.
3. **Après `docker compose start db` :**
   - `db` est redevenu `healthy` en 5 s ;
   - `/health` a de nouveau répondu 200 ;
   - le backend est redevenu `healthy` environ 4 s plus tard, **sans redémarrage** (connexions mortes remplacées grâce à `pool_pre_ping`).

Pour refaire la vérification (non destructif, le volume est conservé) :

```bash
set -a; . ./.env; set +a
docker compose stop db
curl -s -w ' %{http_code} %{time_total}s\n' 127.0.0.1:${BACKEND_PORT:-8000}/health   # 503 attendu
docker inspect --format '{{.State.Health.Status}}' $(docker compose ps -q backend)   # unhealthy après environ 1 min
docker compose start db
curl -s -w ' %{http_code}\n' 127.0.0.1:${BACKEND_PORT:-8000}/health                 # 200 de nouveau
```

**Pour S4 (consigne de notre décision S3b-D6) :** le frontend ne devra pas être bloqué au démarrage par `depends_on: backend: condition: service_healthy` si le backend est temporairement indisponible.

## Migrations (Alembic)

Le schéma de la base n'évolue **que** par des migrations Alembic, relues avant d'être appliquées (cours, p. 9).

```bash
# Créer une migration (fichier généré sur le poste, à relire avant commit)
docker compose run --rm -v ./backend/alembic/versions:/app/alembic/versions backend \
  alembic revision --rev-id 0002 -m "titre court"

# Appliquer à la main, sur la base de l'application
docker compose run --rm backend alembic upgrade head
docker compose exec backend alembic current
```

> **`alembic downgrade` sur la base de l'application est DESTRUCTIF** : il supprime des tables et leurs données. Il demande un accord humain explicite (CLAUDE.md, point d'arrêt 4). Pour vérifier qu'une migration est réversible, on ne l'exécute pas sur la base de l'application : c'est `test_migrations_aller_retour` qui le fait, sur la base de test [revue PR S3a, I3].

- **Numérotation :** `--rev-id` donne un identifiant lisible (`0002`, `0003`…), et le fichier s'appelle `<rev>_<titre>.py`. Il ne doit exister qu'**une seule tête** (`test_une_seule_tete_de_migration`).
- **Retour arrière :** chaque migration a un `downgrade()` réel. `test_migrations_aller_retour` défait toutes les migrations sur la base de test, vérifie qu'il ne reste aucune table, puis les réapplique.
- **Relecture :** sur `main`, une migration est relue dans la PR avant le merge. Sur le poste, elle est appliquée à la base locale dès le prochain démarrage du serveur.
- **`0002_users` (FEATURE-001) :** crée la table `users` et l'index unique `uq_users_email_lower` (e-mail sans casse). Elle s'applique toute seule au démarrage du backend. **Son `downgrade` (`alembic downgrade 0001`) supprime la table et tous les comptes** : ne jamais le lancer sur la base de l'application sans accord explicite. Il n'est exécuté que sur la base de test, par `test_migration_0002_aller_retour`.
- **`0003_items` (FEATURE-002) :** crée la table `items` (objets à prêter), sa clé étrangère vers `users`, ses contraintes CHECK et l'index `ix_items_owner_id`. Elle s'applique toute seule au prochain démarrage du backend (`docker compose up --build -d`) et ne touche pas aux comptes existants. **Son `downgrade` (`alembic downgrade 0002`) supprime la table et toutes les annonces** : jamais sur la base de l'application sans accord explicite. Il n'est exécuté que sur la base de test (`test_migration_0003_aller_retour`) et sur un clone de vérification.
- **`0004_reservations` (FEATURE-004) :** crée l'extension `btree_gist` si elle manque (fournie avec PostgreSQL), puis la table `reservations` et sa contrainte d'exclusion contre les chevauchements. Elle s'applique au prochain démarrage du backend et ne touche ni aux comptes ni aux annonces. **Son `downgrade` (`alembic downgrade 0003`) supprime toutes les réservations** (l'extension reste) : jamais sur la base de l'application sans accord explicite.
- **`0005_reviews` (FEATURE-006) :** crée la table `reviews` (un avis par emprunt, note 1 à 5, commentaire facultatif). Additive : elle s'applique au prochain démarrage du backend sans toucher aux autres tables. **Son `downgrade` (`alembic downgrade 0004`) supprime tous les avis** : jamais sur la base de l'application sans accord explicite ; exécuté seulement sur la base de test (`test_migration_0005_aller_retour`) et sur un clone de vérification.
- **Propriétaire du fichier généré :** l'UID de `appuser` (1000). Vérifié le 2026-12-16 : il coïncide avec celui de notre poste. Sur un autre poste, un `chown` peut être nécessaire.

## Frontend : page d'accueil et page 503 (S4)

Architecture et règles : [architecture/architecture.md](architecture/architecture.md).

**Au démarrage**, `frontend/entrypoint.sh` lance `python -m app.check_config`. Si `BACKEND_URL` est absente ou invalide, le conteneur s'arrête avec le code 1 et une ligne du type `Configuration invalide : BACKEND_URL — valeur mal formée (URL http ou https attendue)`. La valeur reçue n'est jamais affichée. Compose fournit `BACKEND_URL=http://backend:8000` ; elle ne se règle pas dans `.env`. Le nom de la variable est lu **sans tenir compte de la casse** (comportement par défaut de `pydantic-settings`, comme pour `DATABASE_URL` côté backend) : une variable `backend_url` serait donc lue elle aussi.

**Pendant le démarrage de la pile,** l'accueil peut afficher brièvement la page 503 : le frontend démarre dès que le conteneur backend est lancé, sans attendre qu'il soit sain (S4-D1). C'est attendu.

**Ce que nous avons observé une fois, le 2026-12-16, sur notre poste** (sorties dans `doc/agent/journal.md`). Ce sont des observations, pas des garanties.

| Situation | Accueil `GET /` | Frontend |
|---|---|---|
| Pile saine | 200, « API disponible » | `healthy` |
| `docker compose stop backend` | 503, « service momentanément indisponible » | reste `healthy` (relevé pendant 70 s) |
| `docker compose stop db` | 503 (le backend répond lui-même 503) | non relevé |
| `docker compose pause backend` | 503 après environ 5,1 à 5,3 s (délai de 5 s), y compris pour cinq requêtes simultanées | `healthy` ; `/health` du frontend répond en quelques millisecondes |

La cause d'un 503 est écrite dans les journaux du frontend (`docker compose logs frontend`), par exemple `backend indisponible : ConnectError`, `backend indisponible : ReadTimeout` ou `backend indisponible : statut 503`. Le corps de la réponse du backend n'y figure jamais.

## Notions Docker utilisées (cours, séance 0, p. 2-3)

- **Image et conteneur.** Le `Dockerfile` est la recette ; l'image est le résultat construit ; le conteneur est une image en cours d'exécution. `docker compose up --build` reconstruit les images de `backend` et `frontend`.
- **Volume nommé (`pgdata`).** C'est un stockage géré par Docker, qui survit à la suppression du conteneur. Sans lui, la base serait perdue à chaque `down`.
- **Réseaux et DNS Compose.** Jusqu'à FEATURE-001, Compose créait un réseau `<projet>_default`. Depuis ADR-008, il en crée deux, `donnees` et `application` (voir « Réseaux Docker »). Un service est joignable par son nom (`db`, `backend`) **seulement depuis un réseau qu'il partage**, jamais par une IP, car les IP changent à chaque démarrage.
- **`ports` et `EXPOSE`.** `EXPOSE 8000` dans le Dockerfile documente seulement le port. C'est `ports:` dans Compose qui le publie sur le poste, ici limité à `127.0.0.1`. La base n'a pas de `ports:`, donc seul le réseau Docker l'atteint.
- **Healthcheck et `depends_on`.** `pg_isready` dit si PostgreSQL accepte des connexions. `depends_on: condition: service_healthy` fait attendre le backend jusqu'à ce point. Depuis S2, le backend a son propre healthcheck : un petit script Python appelle `GET /health` toutes les 10 s, et le service passe `unhealthy` après 5 échecs. Depuis S3b, `/health` interroge la base : une base indisponible rend donc le backend `unhealthy` (décision S3b-D6). Depuis S4, le frontend a aussi un healthcheck, qui n'interroge que lui-même : un backend arrêté ne le rend pas `unhealthy`. Le frontend dépend du backend par `service_started`, et non `service_healthy` (S4-D1).

## Comptes : inscription, connexion, profil, déconnexion (FEATURE-001)

Parcours détaillé, erreurs et matrice d'autorisation : [user-flows/gerer-son-compte.md](user-flows/gerer-son-compte.md). Décisions : [ADR-007](adr/ADR-007-session-frontend-et-csrf.md) (session et CSRF), [ADR-008](adr/ADR-008-isolation-reseau-de-la-base.md) (réseaux).

| Page (frontend, 127.0.0.1:8080) | API appelée (backend) |
|---|---|
| `/inscription` (formulaire, puis `POST`) | `POST /users` |
| `/connexion` (formulaire, puis `POST`) | `POST /auth/login` |
| `/profil` | `GET /users/me` avec `Authorization: Bearer` |
| `POST /deconnexion` (bouton du profil) | aucune |

**Essayer l'API sans le frontend** (comptes de démonstration sur `exemple.org` ; ils restent dans la base de l'application) :

```bash
curl -s -w ' %{http_code}\n' -H 'content-type: application/json' \
  -d '{"email":"demo@exemple.org","password":"Mot-de-passe-demo-42"}' 127.0.0.1:8000/users      # 201
JETON=$(curl -s -H 'content-type: application/json' \
  -d '{"email":"demo@exemple.org","password":"Mot-de-passe-demo-42"}' 127.0.0.1:8000/auth/login \
  | python3 -c 'import sys, json; print(json.load(sys.stdin)["access_token"])')
curl -s -w ' %{http_code}\n' -H "Authorization: Bearer $JETON" 127.0.0.1:8000/users/me        # 200
```

Le jeton est un secret : ne le collez ni dans un document ni dans un ticket.

**Limite connue (ADR-005, ADR-007) :** la déconnexion efface le cookie du navigateur, mais **ne révoque pas le jeton**. Un jeton copié avant reste accepté par l'API jusqu'à son expiration (`JWT_EXPIRE_MINUTES`, 30 min par défaut). Constaté le 2026-12-17 sur un clone de vérification.

## Vérification de l'adresse e-mail et Mailpit (EVOL-001)

Décision : [ADR-010](adr/ADR-010-verification-email.md). Depuis EVOL-001, un compte doit être vérifié avant de pouvoir se connecter.

- **Lire les codes en développement :** Mailpit capture tous les e-mails envoyés par le backend. Son interface est sur <http://127.0.0.1:8025> (port modifiable par `MAILPIT_PORT`). Aucun e-mail ne sort de la machine.
- **Parcours :** `/inscription` → `/verification` (adresse préremplie) → saisir le code lu dans Mailpit → `/connexion?verifie=1`. Le code vaut 10 min et 5 essais ; « Recevoir un nouveau code » est possible au plus une fois par minute.
- **Par l'API :**

```bash
curl -s -w ' %{http_code}\n' -H 'content-type: application/json' \
  -d '{"email":"demo@exemple.org","code":"123456"}' 127.0.0.1:8000/email-verifications    # 204, 400 ou 409
curl -s -w ' %{http_code}\n' -H 'content-type: application/json' \
  -d '{"email":"demo@exemple.org"}' 127.0.0.1:8000/verification-codes                      # 202 ou 429
```

- **Configuration (`.env`) :** `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_STARTTLS`, et éventuellement `SMTP_USERNAME`/`SMTP_PASSWORD` (les deux ensemble, et seulement avec `SMTP_STARTTLS=true`). Elle est vérifiée au démarrage par `check_config`. Compose vise Mailpit par défaut (`mailpit:1025`, sans STARTTLS). En production : un vrai serveur, `SMTP_STARTTLS=true`, et des identifiants seulement dans `.env`.
- **Comptes créés avant EVOL-001 :** la migration 0006 les a marqués vérifiés. Le retour arrière (`alembic downgrade 0005`) perd l'état de vérification ; après une nouvelle migration montante, **tous** les comptes sont vérifiés.
- **Tests :** aucun e-mail réel n'est envoyé par la suite du backend. `conftest.py` fait échouer tout test qui ouvrirait une vraie connexion SMTP.

## Notifications par e-mail (EVOL-002)

Décision : [ADR-011](adr/ADR-011-outbox-notifications.md). Une réservation confirmée envoie un e-mail à l'emprunteur et un au propriétaire.

- **Voir les e-mails en développement :** dans Mailpit (<http://127.0.0.1:8025>), au plus `OUTBOX_POLL_SECONDS` (10 s) après la réservation.
- **État des envois :**

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT id, kind, status, attempts, next_attempt_at, sent_at FROM email_outbox ORDER BY id DESC LIMIT 10"'
docker compose logs backend | grep notification     # échecs et abandons (identifiant seul)
```

- **SMTP en panne :** la réservation reste confirmée ; la ligne reste `en_attente` et est réessayée après 1, 5, 15 puis 60 minutes ; au 5e échec elle passe à `abandonne` (journal `WARNING`). Pour renvoyer une ligne abandonnée, à la main : `UPDATE email_outbox SET status = 'en_attente', attempts = 0, next_attempt_at = now() WHERE id = …`.
- **Doublon possible** (« au moins une fois ») : si le backend s'arrête juste après l'envoi SMTP, l'e-mail repart à l'expiration du bail (60 s). Avec plusieurs instances, l'exclusivité suppose des horloges synchronisées.
- **Configuration (`.env`, facultative) :** `OUTBOX_ENABLED` (`true`), `OUTBOX_POLL_SECONDS` (10, de 1 à 3600), vérifiées par `check_config`. La suite de tests désactive la tâche.

## Photos des annonces (EVOL-003)

Décision : [ADR-012](adr/ADR-012-photos-annonces.md). Une photo facultative par annonce (JPEG, PNG, WebP, 2 Mo au plus), stockée en base après ré-encodage par Pillow.

- **Voir les photos stockées :**

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT item_id, media_type, width, height, octet_length(content), updated_at FROM item_photos ORDER BY item_id"'
```

- **Retirer une photo à la main** (ex. contenu inapproprié signalé) : `DELETE FROM item_photos WHERE item_id = …;` ; l'annonce affiche alors l'image par défaut.
- **Page « Envoi trop volumineux » (413)** : le frontend refuse toute requête de plus de 2 Mo + 64 Kio avant de l'analyser. Entre 2 Mo et cette borne, c'est le backend qui refuse (message sur la page de l'annonce).
- **Retour arrière de la migration 0008** : supprime toutes les photos (pas les annonces). À n'exécuter qu'après sauvegarde.
- **Dépendance :** `pillow` (backend seulement) ; une mise à jour de Pillow se vérifie par `tests/test_images.py`.

## Photo de profil (EVOL-004)

Même traitement que les photos d'annonces (ADR-012, complément EVOL-004). Elle n'est affichée que sur `/profil`.

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT user_id, media_type, width, height, octet_length(content), updated_at FROM user_avatars ORDER BY user_id"'
```

- **Retirer une photo de profil à la main :** `DELETE FROM user_avatars WHERE user_id = …;`.
- **Retour arrière de la migration 0009 :** il supprime toutes les photos de profil (pas les comptes). À n'exécuter qu'après sauvegarde.

## Matériel : publier, consulter, rechercher, réserver, historique et avis (FEATURE-002 à FEATURE-006)

Parcours, erreurs et matrice d'autorisation : [user-flows/publier-du-materiel.md](user-flows/publier-du-materiel.md).

| Page (frontend, 127.0.0.1:8080) | API appelée (backend) |
|---|---|
| `/materiel/nouveau` (formulaire) | `GET /users/me` (vérification de la session) |
| `POST /materiel` | `POST /items` avec `Authorization: Bearer` |
| `/materiel/{id}` | `GET /items/{id}` avec `Authorization: Bearer` |
| `/materiel?q=…&page=N` (recherche, FEATURE-003) | `GET /items?q=…&limit=21&offset=…` avec `Authorization: Bearer` |
| `/materiel/{id}` (périodes réservées, FEATURE-004) | `GET /items/{id}/reservations` |
| `/materiel/{id}` (disponibilités suggérées, EVOL-005) | `GET /items/{id}/suggestions` |
| `POST /materiel/{id}/reservations` (FEATURE-004) | `POST /reservations` |
| `/historique` (Mon historique, FEATURE-005 ; parcours : [user-flows/historique-des-prets.md](user-flows/historique-des-prets.md)) | `GET /users/me/borrowings` puis `GET /users/me/loans` |
| `POST /historique/emprunts/{id}/avis` (FEATURE-006 ; parcours : [user-flows/laisser-un-avis.md](user-flows/laisser-un-avis.md)) | `POST /reviews` |
| `/materiel/{id}` (partie « Avis », FEATURE-006) | `GET /items/{id}/reviews` |

**Essayer l'API sans le frontend** (avec le `$JETON` obtenu comme ci-dessus ; l'annonce reste dans la base de l'application) :

```bash
curl -s -w ' %{http_code}\n' -H "Authorization: Bearer $JETON" -H 'content-type: application/json' \
  -d '{"title":"Perceuse","description":"Avec deux batteries."}' 127.0.0.1:8000/items          # 201
curl -s -w ' %{http_code}\n' -H "Authorization: Bearer $JETON" 127.0.0.1:8000/items/1          # 200 (ou 404)
curl -s -w ' %{http_code}\n' -G -H "Authorization: Bearer $JETON" --data-urlencode 'q=perceuse' \
  127.0.0.1:8000/items                                                                       # 200, liste
```

## Choix techniques de S1 (décisions de l'agent)

- Images `python:3.12.14-slim` et `postgres:17.12`. Les versions mineures sont figées pour que deux clones construisent la même chose. Python 3.12 et PostgreSQL 17 sont imposés par la stack ; la variante `slim` est la variante légère (cours, p. 4). Pour monter de version, il faut modifier ces tags volontairement.
- **Une seule image par service pour l'exécution et les tests** : elle installe `requirements-dev.txt`, qui inclut `requirements.txt`. C'est plus simple, au prix d'une image un peu plus lourde.
- **Processus applicatif lancé sous un utilisateur non root (`appuser`)** : c'est une bonne pratique de sécurité. Elle n'est pas exigée par le cours. `appuser` possède `/app`, pour que pytest et Alembic puissent y écrire.
- **Seules les dépendances directes sont épinglées** (`fastapi==0.168.1`, `uvicorn==0.57.0`, résolues le 2026-12-15 sous Python 3.12.14). Les dépendances transitives ne le sont pas. C'est un compromis de simplicité ; un verrouillage complet reste possible plus tard.

## Choix techniques de S2

- **Client de test `httpx2`** au lieu de `httpx` : `httpx` déclenche une dépréciation de starlette. Voir l'ADR-003, c'est une décision de l'équipe.
- **`pytest` et `httpx2` sont présents dans l'image du backend**, y compris quand elle sert à exécuter l'application, car une seule image sert à l'exécution et aux tests (choix de S1). C'est sans effet sur le fonctionnement, au prix d'une image un peu plus lourde. Une image d'exécution séparée (build multi-stage, cours p. 4) reste possible plus tard [revue PR S2, point 3].

## Choix techniques de S3a (ADR-004)

- **SQLAlchemy 2.0.59** (D1, décision de l'équipe), **psycopg 3** (D2), **pydantic-settings** (D3), **Alembic 1.20.1**.
- **Configuration lue paresseusement** : rien n'est lu à l'import de l'application.
- **`DATABASE_URL` construite par Compose** (D4).
- **Migrations seulement au lancement du serveur** (D7, décision de l'équipe).
- **Base de test créée par un script SQL** (D6) : contrairement à un `.sh`, il ne dépend pas des permissions du fichier.
- **Healthcheck `db` en TCP** (`pg_isready -h 127.0.0.1`). Pendant l'initialisation d'un volume neuf, un `pg_isready` sur le socket Unix répond déjà « accepting connections » alors que le serveur définitif n'est pas démarré (constaté le 2026-12-16, journal).
- **`TEST_DATABASE_URL` est présente dans le conteneur d'exécution** du backend. C'est le même compromis que pour `pytest` dans l'image (S2), acceptable en développement.
- **Les tests se connectent avec `POSTGRES_USER`**, superutilisateur dans l'image `postgres` : c'est une limite assumée en développement.

## Choix techniques de S3b (ADR-004, complément S3b)

- **503 pour une dépendance indisponible** (S3b-D1, décision de l'équipe, inscrite dans CLAUDE.md).
- **Router de santé → repository, sans service** (S3b-D2, validée avec le plan) : un contrôle de santé ne contient aucune règle métier. L'exception est limitée à `/health`.
- **`connect_timeout=2`** (S3b-D3, proposée par l'agent, approuvée par l'équipe), avec les limites ci-dessus.
- **« Base indisponible » a un sens précis** (S3b-D4, précisé le 2026-12-17) : connexion perdue ou impossible (`db.est_indisponibilite`), ou pool de connexions épuisé. Toute autre erreur, y compris une requête annulée ou un verrou indisponible sur une base qui répond, remonte telle quelle et n'est pas masquée en 503. La règle est la même pour `/health` et pour les routes de F1 (réserve d'ADR-004 levée).
- **Backend `unhealthy` si la base est indisponible** (S3b-D6, décision de l'équipe).
- **`start_period` (10 s) inchangé :** le backend était `healthy` en 6 s au démarrage mesuré le 2026-12-16.

## Choix techniques de S4 (plan S4, § 3 et § 4)

- **Client HTTP `httpx2==2.18.1`** (S4-D2, ADR-006) ; **Jinja2 3.1.6** pour les pages ; **pydantic-settings 2.16.4** pour `BACKEND_URL` (S4-D5).
- **`depends_on: backend: condition: service_started`** (S4-D1, décision de l'équipe).
- **Page 503 si le backend répond 503** (S4-D3) ; **délai de 5 s** (S4-D4 Q1) ; **seule une réponse 200 avec `status: ok` signifie « disponible »** (S4-D4 Q2).
- **`GET /` en `def` avec un client synchrone, `GET /health` en `async def`** (T9) : la santé du frontend reste servie même si des requêtes attendent un backend figé.
- **Route inconnue du frontend :** 404 JSON par défaut de FastAPI (T5, décision de l'équipe) ; une page HTML viendra avec les pages métier.
- **`pytest` dans l'image d'exécution du frontend**, comme pour le backend (T7).

## Choix techniques de S5 (ADR-005)

- **`argon2-cffi==25.1.0`** (hachage argon2id, sel aléatoire, paramètres par défaut) et **`PyJWT==2.15.1`** (HS256 seul, claims `sub`, `iat`, `exp` exigés, aucune tolérance d'horloge) : S5-D1.
- **Mot de passe faux → `False` ; haché illisible → `HacheIllisible`**, sans jamais le haché dans le message (T3, décision de l'équipe).
- **Jeton refusé → `InvalidAccessToken`**, cause conservée (`__cause__`) ; FEATURE-001 en fera un 401.
- **Sujet du jeton : chaîne non vide** (`str(user.id)` en FEATURE-001).
- **`pytest-cov==7.1.0`** dans les dépendances de test (S5-D5).

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `unknown command: docker compose` | Compose v2 absent | Installer le paquet `docker-compose-v2` (Ubuntu) ou Docker Desktop. |
| `required variable POSTGRES_USER is missing` | `.env` absent | `cp .env.example .env` |
| `port is already allocated` | 8000 ou 8080 déjà pris | Changer `BACKEND_PORT` ou `FRONTEND_PORT` dans `.env`. |
| `Une autre exécution des tests utilise déjà la base de test` | Une autre suite backend tourne (autre terminal, éditeur) | Attendre sa fin, puis relancer : jamais deux exécutions à la fois. |
| Le backend reste en `Created` | La base n'est pas encore saine | Attendre, ou lire `docker compose logs db`. |
| Le backend reste en `starting` ou passe `unhealthy` | `/health` ne répond pas | `docker compose logs backend`, puis `docker inspect ... .State.Health` (voir ci-dessus). |
| `/health` répond 503 `{"status":"degraded","database":"unavailable"}` et le backend est `unhealthy` | La base est arrêtée ou injoignable (comportement voulu, S3b-D6) | `docker compose ps db`, `docker compose logs db`, puis `docker compose start db`. Le backend redevient sain sans redémarrage. |
| `/health` met longtemps à répondre | Résolution DNS lente, ou base figée (`pause`) : non bornés par `connect_timeout` | `docker compose ps db` (état `paused` ?), puis `docker compose unpause db` le cas échéant (commande non exécutée pendant S3b : le cas « base figée » n'a pas été testé). |
| `test_connexion_a_un_hote_muet_echoue_en_temps_borne` échoue avec « erreur d'origine … au lieu de psycopg.errors.ConnectionTimeout » | L'adresse de test `192.0.2.1` n'est pas ignorée mais **refusée** : poste sans route réseau (hors ligne), ou réseau qui répond « unreachable » pour cette adresse. Le délai de connexion ne peut alors pas être vérifié | Relancer la suite sur un poste avec une route réseau. **Ne pas désactiver le test** (CLAUDE.md) : il échoue volontairement au lieu de passer sans rien prouver (correction I2, seconde revue PR S3b, I-A). |
| `Configuration invalide : BACKEND_URL — …` (frontend arrêté, code 1) | `BACKEND_URL` absente ou invalide (surcharge manuelle) | Ne pas surcharger `BACKEND_URL` ; Compose fournit `http://backend:8000`. |
| L'accueil affiche « service momentanément indisponible » | Backend arrêté, figé, pas encore prêt, ou base indisponible | `docker compose logs frontend` (cause), `docker compose ps`, puis `docker compose start backend` ou `start db`. |
| Un test du frontend échoue avec `appel réseau non simulé` | Le test appelle le backend sans l'avoir simulé | Programmer la réponse avec la fixture `backend_simule.repondre(...)`. |
| Un test échoue sur un « Warning » | `filterwarnings = error` | Lire l'avertissement ; corriger la cause, ou ajouter une exception ciblée et commentée dans `pytest.ini`. |
| Chaque formulaire répond 403 « Requête refusée » | Le cookie `gearshare_csrf` n'est pas renvoyé : `COOKIE_SECURE=true` sur un poste en HTTP, cookies bloqués, ou page restée ouverte avant une connexion ou une déconnexion (jeton renouvelé) | Recharger la page du formulaire. Sur le poste en HTTP, mettre `COOKIE_SECURE=false` dans `.env`, puis `docker compose up -d` |
| Après une connexion réussie, `/profil` renvoie toujours vers `/connexion` | Cookie de session non renvoyé (`Secure` en HTTP), ou jeton refusé par l'API (expiré, clé `JWT_SECRET` changée, compte supprimé) | Vérifier `COOKIE_SECURE` (voir « Cookies du frontend ») ; se reconnecter |
| `Configuration invalide : COOKIE_SECURE — booléen attendu (true ou false)` (frontend arrêté, code 1) | Valeur de `COOKIE_SECURE` invalide | Mettre `true` ou `false`, ou retirer la ligne |
| `Configuration invalide : SMTP_HOST — …` ou `SMTP_FROM — …` (backend arrêté, code 1) | Variable SMTP absente ou invalide (surcharge manuelle, `.env` ancien) | Reprendre le bloc SMTP de `.env.example` (EVOL-001) |
| La page de vérification affiche « L'envoi du code a échoué » | Serveur SMTP injoignable (Mailpit arrêté, mauvais `SMTP_HOST`) | `docker compose ps mailpit`, `docker compose logs backend` (avertissement sans code), puis `docker compose up -d mailpit` et redemander un code |
| Aucun e-mail dans Mailpit après l'inscription | Envoi échoué à l'inscription : le compte est créé quand même | Sur `/verification`, « Recevoir un nouveau code » (immédiatement possible après un échec) |
| Connexion refusée avec redirection vers `/verification` | Compte non vérifié (EVOL-001) | Saisir le code reçu, ou en redemander un |
| Un renvoi reçoit 429 alors qu'une minute semble écoulée | L'horloge du conteneur a reculé de quelques secondes (constaté sous WSL2) | Attendre la durée de `Retry-After` |
| L'API répond 503 `{"detail":"Service indisponible"}` alors que la base semble tourner | Le backend n'a pas pu se connecter ou a perdu sa connexion : base en démarrage ou en arrêt, trop de connexions, ou mot de passe ou base changés depuis le démarrage (ces erreurs de configuration donnent aussi 503) | `docker compose logs backend` (ligne `base_indisponible : …`), puis `docker compose logs db` pour la cause côté PostgreSQL. Une requête annulée ou un verrou mortel ne donnent **pas** 503 mais 500 |
| L'API répond 503 et le journal du backend montre `pool_epuise : …` | Toutes les connexions du pool SQLAlchemy sont occupées (réglages par défaut : 5, plus 10 en dépassement), et aucune ne s'est libérée dans les 30 s d'attente : requêtes lentes ou bloquées, ou trafic trop fort. `/health` répond alors 503 `degraded`, et le healthcheck peut marquer le backend `unhealthy` | `docker compose logs backend` ; côté base, en lecture seule : `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT state, count(*) FROM pg_stat_activity GROUP BY state"'` |
| La connexion affiche « Une erreur est survenue » (502) | L'API a répondu 500, par exemple un haché de mot de passe illisible en base (donnée corrompue) | `docker compose logs backend` : ligne `hache_illisible : …` (sans le haché) |
| Le frontend ne joint pas `db` (`gaierror`) | Comportement voulu depuis ADR-008 | Rien à faire : seul le backend accède à la base |
| `required variable JWT_SECRET is missing a value` | `.env` antérieur à S5 | Ajouter `JWT_SECRET` à `.env` (voir « Clé de signature des jetons »). |
| `Configuration invalide : JWT_SECRET — trop courte (au moins 64 caractères)` (backend arrêté, code 1) | Clé trop courte | Générer une clé par `secrets.token_hex(32)`. |
| `Configuration invalide : JWT_SECRET — composée uniquement d'espaces` | Clé vide de sens | Générer une clé par `secrets.token_hex(32)`. |
| `Configuration invalide : JWT_EXPIRE_MINUTES — entier entre 1 et 1440 attendu (minutes)` | Durée nulle, négative, non numérique ou supérieure à 24 h | Corriger ou retirer la ligne (30 par défaut). |
| `Configuration invalide : DATABASE_URL — …` (backend arrêté, code 1) | URL mal formée, mauvais pilote, ou mot de passe avec un caractère spécial | Vérifier `POSTGRES_*` dans `.env`. Le pilote attendu est `postgresql+psycopg://`. |
| Le backend s'arrête pendant `alembic upgrade head` avec une erreur de connexion | Mot de passe faux : `check_config` vérifie la forme de l'URL, pas la connexion | Vérifier `POSTGRES_PASSWORD`. Si le volume a été créé avec un autre mot de passe, `docker compose down -v` (efface les données). |
| `Base de test refusée : …` (code 4) | `TEST_DATABASE_URL` ne vise pas une base `*_test`, ou vise la base de l'application | Ne pas surcharger `TEST_DATABASE_URL`, ou la faire pointer vers une base `*_test`. |
| `Base de test « …_test » injoignable ou absente` (code 4) | Volume créé avant S3a : la base de test n'existe pas | `docker compose down -v`, puis `up` (efface les données locales). |
