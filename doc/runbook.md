# Runbook GearShare

Ce document explique comment installer, démarrer, vérifier et dépanner l'application. Il est mis à jour à chaque étape du socle (PLAN-SOCLE-001). **État actuel : S3a**. Les trois conteneurs démarrent. Au démarrage, le backend vérifie sa configuration puis applique les migrations Alembic ; il expose `GET /health`, surveillée par un healthcheck Docker. La suite pytest tourne sur une base PostgreSQL de test isolée. `/health` ne consulte pas encore la base (S3b), et il n'y a pas encore de page web (S4).

## Prérequis

- Docker Engine et **Docker Compose v2**. La commande `docker compose version` doit répondre ; elle a été vérifiée avec la version 2.40.3. L'ancien `docker-compose` 1.x ne suffit pas.
- Git.
- Python n'est **pas** nécessaire sur le poste : tout s'exécute dans les conteneurs.

## Démarrage (scénario du cahier de cadrage, p. 18)

```bash
git clone <url-du-depot> gearshare && cd gearshare
cp .env.example .env          # valeurs de démonstration, à ne pas réutiliser ailleurs
docker compose up --build     # ajoutez -d pour rendre la main au terminal
```

| Service | Rôle | Accès depuis le poste |
|---|---|---|
| `db` | PostgreSQL 17, données dans le volume nommé `pgdata` (nom Docker réel : `<projet>_pgdata`, par exemple `gearshare_pgdata`, où le projet est le nom du dossier cloné). Deux bases : celle de l'application (`POSTGRES_DB`, par exemple `gearshare`) et la base de test `<POSTGRES_DB>_test`, créée au premier démarrage d'un volume neuf. | **Aucun.** La base n'est pas publiée. |
| `backend` | API FastAPI | http://127.0.0.1:8000/health (`{"status":"ok"}`), documentation interactive sur http://127.0.0.1:8000/docs |
| `frontend` | Site web Python | http://127.0.0.1:8080. Il répond encore 404 : aucune page n'existe (prévu en S4). |

Si les ports 8000 ou 8080 sont déjà occupés, changez `BACKEND_PORT` ou `FRONTEND_PORT` dans `.env`.

Si `.env` est absent, Compose s'arrête avec un message explicite :
`required variable POSTGRES_USER is missing a value: Variable POSTGRES_USER manquante : copiez .env.example vers .env`.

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

## Commandes de vérification

Les variables `POSTGRES_*` existent **dans** le conteneur `db`, pas dans votre terminal. C'est pourquoi la commande `psql` est passée entre apostrophes à `sh -c`.

```bash
docker compose ps                                                     # état : db (healthy), backend (healthy), frontend (Up)
curl -s 127.0.0.1:${BACKEND_PORT:-8000}/health                        # {"status":"ok"} (BACKEND_PORT : voir .env)
docker inspect --format '{{json .State.Health}}' $(docker compose ps -q backend)   # historique du healthcheck
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select version();"'
docker compose exec backend python -c "import socket; print(socket.gethostbyname('db'))"   # DNS Compose
docker port $(docker compose ps -q db)                                # sortie vide : base non publiée
docker compose logs -f backend                                        # journaux d'un service
docker compose exec backend alembic current                           # révision appliquée : 0001 (head)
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
- **Réglage de pytest :** `backend/pytest.ini` contient `filterwarnings = error`, donc **tout avertissement fait échouer la suite**. C'est volontaire, pour repérer tôt une dépréciation. En cas de blocage par une bibliothèque tierce, ajoutez une exception ciblée et commentée, jamais une désactivation globale.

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
- **Propriétaire du fichier généré :** l'UID de `appuser` (1000). Vérifié le 2026-12-16 : il coïncide avec celui de notre poste. Sur un autre poste, un `chown` peut être nécessaire.

## Notions Docker utilisées (cours, séance 0, p. 2-3)

- **Image et conteneur.** Le `Dockerfile` est la recette ; l'image est le résultat construit ; le conteneur est une image en cours d'exécution. `docker compose up --build` reconstruit les images de `backend` et `frontend`.
- **Volume nommé (`pgdata`).** C'est un stockage géré par Docker, qui survit à la suppression du conteneur. Sans lui, la base serait perdue à chaque `down`.
- **Réseau et DNS Compose.** Compose crée un réseau `<projet>_default` (par exemple `gearshare_default`). Chaque service y est joignable par son nom (`db`, `backend`), jamais par une IP, car les IP changent à chaque démarrage.
- **`ports` et `EXPOSE`.** `EXPOSE 8000` dans le Dockerfile documente seulement le port. C'est `ports:` dans Compose qui le publie sur le poste, ici limité à `127.0.0.1`. La base n'a pas de `ports:`, donc seul le réseau Docker l'atteint.
- **Healthcheck et `depends_on`.** `pg_isready` dit si PostgreSQL accepte des connexions. `depends_on: condition: service_healthy` fait attendre le backend jusqu'à ce point. Depuis S2, le backend a son propre healthcheck : un petit script Python appelle `GET /health` toutes les 10 s, et le service passe `unhealthy` après 5 échecs. Celui du frontend arrivera en S4.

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

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `unknown command: docker compose` | Compose v2 absent | Installer le paquet `docker-compose-v2` (Ubuntu) ou Docker Desktop. |
| `required variable POSTGRES_USER is missing` | `.env` absent | `cp .env.example .env` |
| `port is already allocated` | 8000 ou 8080 déjà pris | Changer `BACKEND_PORT` ou `FRONTEND_PORT` dans `.env`. |
| Le backend reste en `Created` | La base n'est pas encore saine | Attendre, ou lire `docker compose logs db`. |
| Le backend reste en `starting` ou passe `unhealthy` | `/health` ne répond pas | `docker compose logs backend`, puis `docker inspect ... .State.Health` (voir ci-dessus). |
| Un test échoue sur un « Warning » | `filterwarnings = error` | Lire l'avertissement ; corriger la cause, ou ajouter une exception ciblée et commentée dans `pytest.ini`. |
| `Configuration invalide : DATABASE_URL — …` (backend arrêté, code 1) | URL mal formée, mauvais pilote, ou mot de passe avec un caractère spécial | Vérifier `POSTGRES_*` dans `.env`. Le pilote attendu est `postgresql+psycopg://`. |
| Le backend s'arrête pendant `alembic upgrade head` avec une erreur de connexion | Mot de passe faux : `check_config` vérifie la forme de l'URL, pas la connexion | Vérifier `POSTGRES_PASSWORD`. Si le volume a été créé avec un autre mot de passe, `docker compose down -v` (efface les données). |
| `Base de test refusée : …` (code 4) | `TEST_DATABASE_URL` ne vise pas une base `*_test`, ou vise la base de l'application | Ne pas surcharger `TEST_DATABASE_URL`, ou la faire pointer vers une base `*_test`. |
| `Base de test « …_test » injoignable ou absente` (code 4) | Volume créé avant S3a : la base de test n'existe pas | `docker compose down -v`, puis `up` (efface les données locales). |
