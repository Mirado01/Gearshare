# Backend : accès aux données, transactions et migrations

État : fin de S3a (2026-12-16). Décisions : [ADR-001](../adr/ADR-001-architecture-trois-services.md) (couches), [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) (accès aux données). Notions du cours : séance 3, p. 8 (transactions ACID) ; séance 4, p. 9 (engine, session injectée, Alembic, configuration 12-factor, base de test isolée).

## Vue d'ensemble

```mermaid
flowchart LR
    subgraph backend["conteneur backend"]
        EP["entrypoint.sh<br/>1. check_config<br/>2. alembic upgrade head (si uvicorn)<br/>3. exec uvicorn"]
        R["Router"] -->|"SessionDep"| S["Service<br/>(à venir, F1)"]
        S --> REP["Repository<br/>(à venir, F1)"]
        REP --> SES["Session SQLAlchemy<br/>(une par requête)"]
        CFG["config.get_settings()<br/>(au premier besoin)"] --> ENG["db.get_engine()<br/>pool_pre_ping"]
        SES --> ENG
    end
    ENG -->|"SQL (psycopg 3)"| DB[("db : PostgreSQL 17<br/>gearshare + gearshare_test")]
    EP -->|"migrations"| DB
```

Le frontend n'apparaît pas : il ne parle qu'à l'API HTTP, jamais à la base (ADR-001).

## Configuration

- `app/config.py` : `Settings` (pydantic-settings) lit `DATABASE_URL` dans l'environnement du processus. L'URL doit utiliser le pilote `postgresql+psycopg`.
- `get_settings()` construit la configuration **au premier appel**, puis la garde en cache. Importer l'application, ou créer un `TestClient`, ne lit rien. Deux tests le vérifient (EA-2).
- `app/check_config.py` est appelé au démarrage du conteneur : code 1 et une ligne par variable en défaut, sans la valeur reçue (AC-4).
- Compose construit `DATABASE_URL` à partir de `POSTGRES_*` (ADR-004, D4).

## Session et frontière transactionnelle

```
requête HTTP ──> get_db() ouvre une session
                  │
                  ├─ la route réussit ─────────> commit()   puis close()
                  └─ une exception remonte ────> rollback() puis close(), et l'exception continue
                     (y compris HTTPException)
```

- **`get_db` (dans `app/db.py`) est le seul endroit du backend qui appelle `commit()`.** Ni les services ni les repositories ne valident eux-mêmes.
- **Les routes reçoivent la session par `SessionDep`** (`Annotated[Session, Depends(get_db, scope="function")]`), jamais par `Depends(get_db)` directement. Avec la portée par défaut de FastAPI 0.168.1 (`"request"`), le code qui suit le `yield`, donc le `commit()`, s'exécute **après** l'envoi de la réponse : un commit qui échoue laisserait partir un 201 pour une écriture annulée. Ce défaut a été relevé par le reviewer (revue PR S3a, C1), reproduit, puis corrigé : rouge `assert 201 == 500`, puis vert.
- **Règle pour les repositories (à appliquer dès FEATURE-001) :** appeler `session.flush()` après une écriture. Une violation de contrainte (`UNIQUE`, `CHECK`, exclusion) lève alors `IntegrityError` **dans le service**, qui peut la traduire en exception métier, puis le router en 409. Sans `flush()`, l'erreur n'apparaîtrait qu'au `commit()` de `get_db`, hors du service.
- **Constaté avec FastAPI 0.168.1 :**
  - une `HTTPException` levée par la route atteint la dépendance, qui annule la transaction (`test_route_fastapi_valide_ou_annule_selon_la_reponse`) ;
  - avec `SessionDep`, un commit qui échoue (contrainte `UNIQUE` différée) donne une 500 et aucune ligne enregistrée (`test_echec_du_commit_ne_renvoie_pas_de_succes`).

  Cette règle est **vérifiée automatiquement** par `tests/test_architecture.py` (revue PR S3a, m2). Dans `backend/app`, aucun module autre que `app/db.py` ne doit faire référence à `get_db` (import, alias, attribut ou `Depends`). L'analyse est syntaxique, avec le module `ast`. Les tests, eux, peuvent remplacer `get_db`.
  *Une première version de ce document affirmait que le commit précédait la réponse avec `Depends(get_db)` : c'était faux. `TestClient` attend la fin de tout l'appel et ne pouvait pas le montrer.*
- `pool_pre_ping=True` : une connexion devenue invalide, par exemple après un redémarrage de `db`, est remplacée de façon transparente.
- `expire_on_commit=False` : les objets restent lisibles après le commit sans nouvelle requête. Avec `SessionDep`, la réponse est validée (`response_model`) **pendant** que la session est encore ouverte, donc avant le commit : une erreur de sérialisation provoque une 500 **et annule l'écriture**. Cela a été constaté par le reviewer lors de sa seconde revue, avec une sonde `/serialisation`.

## Modèles et migrations

- `app/models/__init__.py` : `Base`, avec une convention de nommage des contraintes (`uq_<table>_<colonne>`, `fk_…`, `ck_…`, `pk_<table>`). Les `downgrade()` peuvent ainsi supprimer une contrainte par son nom. Aucun modèle avant FEATURE-001.
- `backend/alembic/` : `env.py` cible `Base.metadata` et lit l'URL de la configuration. La migration `0001_baseline` est vide.
- Les migrations sont appliquées **uniquement au démarrage du serveur** (ADR-004, D7). La procédure de création est dans le runbook.

## Tests et base de test

| Mécanisme | Où | Rôle |
|---|---|---|
| Base `<POSTGRES_DB>_test` | `db/init/01-create-test-db.sql` | Créée au premier démarrage d'un volume neuf |
| Garde-fou | `tests/db_guard.py`, `pytest_configure` du conftest | Refuse une base qui ne finit pas par `_test` ou qui est celle de l'application ; arrêt avant le premier test |
| Redirection | conftest | `DATABASE_URL` est remplacée par l'URL de test dans le processus pytest : l'application testée suit son chemin normal |
| Double vérification | fixture `engine`, `alembic_config_pour` | Le garde-fou est repassé sur l'engine réel et avant toute opération Alembic |
| Migration de la base de test | fixture de session autouse | `upgrade head` avant le premier test |
| Remise à zéro entre tests | à venir (FEATURE-001) | `TRUNCATE` des tables métier après chaque test (SOCLE-001, §7) |
