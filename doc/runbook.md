# Runbook GearShare

Ce document explique comment installer, démarrer, vérifier et dépanner l'application. Il est mis à jour à chaque étape du socle (PLAN-SOCLE-001). **État actuel : S2**. Les trois conteneurs démarrent. Le backend expose `GET /health`, couverte par des tests pytest, et un healthcheck Docker le surveille. Il n'y a encore ni base utilisée, ni migration, ni page web.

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
| `db` | PostgreSQL 17, données dans le volume nommé `pgdata` (nom Docker réel : `<projet>_pgdata`, par exemple `gearshare_pgdata`, où le projet est le nom du dossier cloné) | **Aucun.** La base n'est pas publiée. |
| `backend` | API FastAPI | http://127.0.0.1:8000/health (`{"status":"ok"}`), documentation interactive sur http://127.0.0.1:8000/docs |
| `frontend` | Site web Python | http://127.0.0.1:8080. Il répond encore 404 : aucune page n'existe (prévu en S4). |

Si les ports 8000 ou 8080 sont déjà occupés, changez `BACKEND_PORT` ou `FRONTEND_PORT` dans `.env`.

Si `.env` est absent, Compose s'arrête avec un message explicite :
`required variable POSTGRES_USER is missing a value: Variable POSTGRES_USER manquante : copiez .env.example vers .env`.

## Arrêt et remise à zéro

```bash
docker compose down        # arrête et supprime les conteneurs ; les DONNÉES sont conservées (volume)
docker compose down -v     # supprime AUSSI le volume : la base repart vide
```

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
- **Un `.env` doit exister**, même avec `--no-deps` : Compose lit toute la configuration avant de lancer le service.
- **Réglage de pytest :** `backend/pytest.ini` contient `filterwarnings = error`, donc **tout avertissement fait échouer la suite**. C'est volontaire, pour repérer tôt une dépréciation. En cas de blocage par une bibliothèque tierce, ajoutez une exception ciblée et commentée, jamais une désactivation globale.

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

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `unknown command: docker compose` | Compose v2 absent | Installer le paquet `docker-compose-v2` (Ubuntu) ou Docker Desktop. |
| `required variable POSTGRES_USER is missing` | `.env` absent | `cp .env.example .env` |
| `port is already allocated` | 8000 ou 8080 déjà pris | Changer `BACKEND_PORT` ou `FRONTEND_PORT` dans `.env`. |
| Le backend reste en `Created` | La base n'est pas encore saine | Attendre, ou lire `docker compose logs db`. |
| Le backend reste en `starting` ou passe `unhealthy` | `/health` ne répond pas | `docker compose logs backend`, puis `docker inspect ... .State.Health` (voir ci-dessus). |
| Un test échoue sur un « Warning » | `filterwarnings = error` | Lire l'avertissement ; corriger la cause, ou ajouter une exception ciblée et commentée dans `pytest.ini`. |
