# ADR-004 — Accès aux données, configuration et migrations (S3a)

- **Date :** 2026-12-16
- **Statut :** **accepté le 2026-12-16** par notre relecture humaine. D1 et D7 sont des **décisions humaines** (D1 : SQLAlchemy 2.0.59 ; D7 : option b). D2 à D6 sont des choix de l'agent, **acceptés sous réserve des vérifications prévues** dans le plan S3a. D6 a été modifiée après notre correction 5 (script SQL au lieu d'un script shell).
- **Vérifications prévues, réalisées le 2026-12-16** (implémentation S3a, journal) : compatibilité des versions (`pip check`) ; pilote et validateur (tests AC-4) ; configuration paresseuse (tests EA-2) ; migrations au seul lancement d'`uvicorn` (`run backend true` sans migration) ; base de test créée par le script SQL sur deux volumes neufs ; garde-fou (tests AC-10).
- **Critique du reviewer :** `doc/reviews/PLAN-SOCLE-S3a-review.md` (renvois [rS3a, Xn]).
- **Note de numérotation :** le futur ADR « hachage et JWT » (S5) devient ADR-005.

## Contexte

S3a introduit la base de données dans le backend : configuration, pilote, ORM, migrations et base de test (cours, séance 4, p. 9). Plusieurs choix conditionnent toutes les fonctionnalités suivantes.

Versions relevées le 2026-12-16 avec `pip index versions` dans un conteneur `python:3.12.14-slim` (sortie dans le journal) : `sqlalchemy` 2.1.10 (dernière 2.0.x : 2.0.59), `alembic` 1.20.1, `psycopg` 3.3.10, `psycopg2-binary` 2.9.13, `pydantic-settings` 2.16.4. La compatibilité entre elles n'était **pas encore vérifiée** à la rédaction de cet ADR ; elle l'a été depuis, par une installation réelle (`pip check`, journal du 2026-12-16).

## D1 — Version de SQLAlchemy (décision humaine)

| Option | Pour | Contre |
|---|---|---|
| **A. `sqlalchemy==2.0.59`** (recommandée) | Correspond au libellé de la stack imposée (« SQLAlchemy 2.0 » dans le PDF, p. 16, et le cahier des charges, §4) [rS3a, M2] ; la branche 2.0 reçoit encore des correctifs (2.0.59). | Pas la dernière version. |
| B. `sqlalchemy==2.1.10` | Dernière version ; même style d'API « 2.0 ». | Écart littéral avec la stack imposée, qui demanderait une autorisation écrite ; changements de 2.1 non étudiés. |

**Recommandation de l'agent :** A. La différence fonctionnelle pour nous est nulle, et A évite toute discussion de conformité.

**Décision (humaine, 2026-12-16) : A, `sqlalchemy==2.0.59`.**

## D2 — Pilote PostgreSQL : psycopg 3

Options : `psycopg2-binary` (historique) ; `psycopg[binary]` 3 (successeur maintenu, dialecte `postgresql+psycopg` de SQLAlchemy 2.0). **Retenu : `psycopg[binary]`**, car c'est la ligne maintenue et la forme binaire n'exige aucun compilateur dans l'image `slim`. Conséquence : les URL commencent par `postgresql+psycopg://`. Un validateur de `Settings` refuse `postgresql://` et `postgresql+psycopg2://`, que SQLAlchemy associerait à psycopg2, non installé [rS3a, I9].

## D3 — Configuration : `pydantic-settings`, lue paresseusement

Déjà retenu dans SOCLE-001 (§7). Précision S3a : `get_settings()` construit `Settings` au premier appel (mise en cache), jamais à l'import. `Settings` lit uniquement les variables d'environnement du processus (pas de fichier `.env` lu par Python : c'est Compose qui lit `.env`).

## D4 — `DATABASE_URL` construite par Compose à partir de `POSTGRES_*`

Options :
- **a. Écrire `DATABASE_URL` et `TEST_DATABASE_URL` en clair dans `.env.example`** (plan initial) : le mot de passe y figure trois fois, avec un risque d'incohérence ; un `.env` copié avant S3a doit être recopié.
- **b. Les construire dans `docker-compose.yml`** à partir de `POSTGRES_USER`, `POSTGRES_PASSWORD` et `POSTGRES_DB` : une seule source de vérité, et les `.env` existants restent valables.

**Retenu : b.** Compromis : un mot de passe contenant des caractères spéciaux d'URL (`@`, `:`, `/`, `%`) casserait l'URL ; `.env.example` le signale. La validation de `DATABASE_URL` (AC-4) reste utile : elle protège tout lancement hors Compose et toute surcharge (`-e DATABASE_URL=...`).

## D5 — Migrations appliquées par le script de démarrage du conteneur

Déjà retenu dans le plan validé (S3a, commit 4) ; rappelé ici avec ses alternatives :
- **a. `entrypoint.sh`** : vérification de configuration, `alembic upgrade head`, puis `exec "$@"` (retenu) ;
- b. au démarrage de l'application (lifespan FastAPI) : écarté, car chaque `TestClient` déclencherait les migrations (point de vigilance de notre relecture S2) ;
- c. un service Compose dédié `migrate` : plus propre en production multi-instances, mais un service de plus à comprendre et à ordonner ; inutile avec un seul backend.

Conséquence honnête [rS3a, I3] : la règle « migration relue avant application » est tenue pour `main` par la relecture de la PR avant le merge. Sur un poste de développement, en revanche, une migration écrite sur une branche est appliquée à la base locale dès le démarrage, avant toute relecture. D7 règle l'étendue de ce démarrage.

## D6 — Base de test : créée par un script d'initialisation de PostgreSQL, ciblée par une variable d'environnement

- Un script **SQL** `db/init/01-create-test-db.sql`, monté dans `/docker-entrypoint-initdb.d`, crée `<POSTGRES_DB>_test` au premier démarrage d'un volume neuf. Il lit `POSTGRES_DB` par la commande `\getenv` de psql (disponible depuis PostgreSQL 15).
  - **Pourquoi pas un `.sh`** (correction 5 de notre relecture) : le code de l'image `postgres:17.12` (`docker_process_init_files`) **exécute** un `.sh` s'il a le bit exécutable et le **source** sinon. Le comportement dépendrait donc des permissions du fichier sur l'hôte (WSL, `core.filemode`). Un `.sql` est toujours passé à `psql -v ON_ERROR_STOP=1`.
  - **Vérifié le 2026-12-16** dans des conteneurs jetables `postgres:17.12` : base `gearshare_test` créée avec le fichier en mode 644 comme en 755 (sorties dans le journal).
- La suite lit `TEST_DATABASE_URL`, la fait passer par un garde-fou (suffixe `_test`, différente de `DATABASE_URL`), puis **remplace `DATABASE_URL` par cette URL dans l'environnement du processus pytest** avant tout accès à la configuration. Toute l'application testée, Alembic compris, vise donc la base de test par le chemin normal, sans mock ni surcharge de dépendance.
- Toute opération Alembic lancée par les tests passe par `alembic_config_pour(url)`, qui **applique le garde-fou avant de construire la configuration** (correction 3 de notre relecture), puis passe l'URL de test explicitement à Alembic : double protection, en particulier pour `downgrade base`.

Alternative écartée : créer la base de test depuis le `conftest` (`CREATE DATABASE` si absente). Plus robuste sur un volume ancien, mais la suite de tests prendrait en charge la création d'infrastructure, de façon cachée, ce qui mélange deux responsabilités [rS3a, M3]. Limite assumée en développement : les tests se connectent avec `POSTGRES_USER`, superutilisateur dans l'image `postgres`. Le cas du volume ancien est traité par un message explicite et le runbook (`docker compose down -v`).

## D7 — Quand l'entrypoint migre-t-il ? (décision humaine)

Soulevée par le reviewer [rS3a, I3]. L'entrypoint vérifie toujours la configuration (AC-4) ; la question porte seulement sur `alembic upgrade head`.

| Option | Pour | Contre |
|---|---|---|
| a. Migrer à chaque démarrage du conteneur, quelle que soit la commande | Le plus simple ; c'était le plan validé. | `docker compose run backend pytest` migre aussi la base de l'application, avant toute relecture d'une migration en cours d'écriture ; risque de deux migrations simultanées si `up` démarre en même temps (R9). |
| **b. Migrer seulement si la commande est le serveur** (`[ "$1" = "uvicorn" ]`) (recommandée) | `pytest` ne touche que la base de test ; `alembic ...` lancé à la main reste explicite ; plus de migrations simultanées par `run`. | Une condition de plus dans le script ; il faut lancer `alembic upgrade head` à la main pour migrer sans démarrer le serveur (documenté dans le runbook). |

**Recommandation de l'agent :** b.

**Décision (humaine, 2026-12-16) : b, migrations uniquement lorsque l'entrypoint lance `uvicorn`.**

## Complément après la revue PR S3a (C1)

Les routes reçoivent la session par `SessionDep` (`Depends(get_db, scope="function")`). Avec la portée par défaut de FastAPI 0.168.1, le commit s'exécutait après l'envoi de la réponse. Ce choix technique secondaire, pris par l'agent après la revue, est signalé ici ; détail dans `doc/architecture/backend-donnees.md`.

## Complément S3b — santé de la base (décisions humaines du 2026-12-16)

*Décisions prises lors de la validation du plan S3b ([fiche SOCLE-S3b](../features/SOCLE-S3b-sante-base.md), § 7 et § 8). Mis à jour après l'implémentation (commits `ea8f97a`, `bafc66d`, `f4fdfc9`) avec les vérifications réelles : voir « Vérifications de S3b » ci-dessous et `doc/agent/journal.md`.*

### S3b-D1 — 503 pour une dépendance indisponible (décision humaine)

- **Contexte :** une base injoignable sur `/health` doit donner une réponse claire, jamais une 500 (AC-7). Le 503 ne figurait ni dans CLAUDE.md ni dans le tableau des statuts du cours (p. 4).
- **Options :**
  - 503 Service Unavailable ;
  - 500 : interdit par AC-7 ;
  - 200 avec `database: "unavailable"` : le healthcheck Docker ne verrait pas la panne.
- **Décision :** **503** pour une dépendance indisponible, notamment la base sur `/health`. CLAUDE.md est complété dans un commit `docs:` séparé.
- **Conséquence :** nous étendons la règle du cours (« ne pas laisser une absence de ressource devenir une erreur 500 », p. 5) à une dépendance indisponible. C'est notre décision, pas une consigne du professeur.

### S3b-D3 — Attente de connexion bornée à 2 s (proposée par l'agent, approuvée par nous)

- **Contexte :** sans réglage, psycopg 3.3.10 attend **130 s** une adresse qui ne répond pas (code source lu ; sondes : blocage de plus de 60 s, puis échec en 2,0 à 2,1 s avec le réglage).
- **Options :**
  - `connect_timeout=2` ;
  - rien ;
  - une variable d'environnement : écartée, aucun besoin de régler cette valeur.
- **Décision :** `connect_timeout=2` pour l'engine de l'application, par une fonction `creer_engine(url)`. 2 s est le minimum accepté par psycopg. L'engine d'Alembic n'est pas concerné, puisque le backend attend `db: service_healthy`.
- **Limites, à ne pas perdre de vue :** ce délai borne **uniquement la tentative de connexion TCP** vers une adresse connue. Ce **n'est pas une durée maximale absolue** pour `/health`. Deux cas restent sans limite :
  - une **résolution DNS** bloquée, que psycopg fait avant ses tentatives ;
  - une connexion **déjà établie** vers une base **figée**. Ce cas est hors périmètre de S3b, sans mécanisme ajouté.

  De plus, le délai s'applique à **chaque adresse résolue** : si le nom résout vers N adresses, l'attente peut atteindre 2 s × N (revue PR S3b, m2).

### S3b-D2 — Exception aux couches pour `/health` (validée avec le plan le 2026-12-15) [revue PR S3b, m4]

- **Contexte :** CLAUDE.md impose Router → Service → Repository → Model. Un contrôle de santé ne contient aucune règle métier.
- **Options :**
  - un service `health` qui ne ferait que relayer l'appel au repository ;
  - un appel direct du router au repository.
- **Décision :** le router de `/health` appelle **directement** `repositories/health.py`, sans service.
- **Portée :** l'exception est **limitée à `/health`**. Toutes les routes des fonctionnalités passent par un service.
- **Conséquence liée (EA-3) :** le `rollback()` de `database_is_reachable` annule toute l'unité de travail de la requête. Cette fonction ne doit pas être appelée depuis une route qui écrit (docstring de `app/db.py`, revue PR S3b, m3).

### S3b-D6 — Backend `unhealthy` quand la base est indisponible (décision humaine)

- **Contexte :** le healthcheck du backend appelle `/health`. Un 503 le fait échouer.
- **Options :**
  - accepter cet effet : `unhealthy` signale honnêtement la panne ;
  - un healthcheck qui accepte aussi le 503 : l'état Docker serait moins honnête.
- **Décision :** le backend devient `unhealthy` quand sa base est indisponible et que `/health` répond 503. Docker ne redémarre pas le conteneur ; il repasse `healthy` quand la base revient.
- **Conséquence pour S4 :** le frontend ne devra pas être bloqué au démarrage par `depends_on: backend: service_healthy` si le backend est temporairement indisponible.

### Vérifications de S3b (2026-12-16, sorties dans le journal)

| Décision | Vérification réelle | Nature |
|---|---|---|
| S3b-D1 | `test_health_base_injoignable_retourne_503` (vraie connexion refusée) ; pile réelle après `stop db` : `503` trois fois, aucune ligne 500 dans le journal du backend. CLAUDE.md complété (`f4fdfc9`). | Test automatique + observation |
| S3b-D3 | Rouge : « connexion toujours en attente après 15 s » ; vert : `test_connexion_a_un_hote_muet_echoue_en_temps_borne` ; mesure directe 2,07 s (`ConnectionTimeout`). | Test automatique. Ne prouve **que** la borne de la tentative TCP |
| S3b-D4 | `test_depot_ne_masque_pas_une_erreur_qui_n_est_pas_une_indisponibilite`. Passé dès la première version : c'est un garde-fou, pas un rouge d'abord. Contre-épreuve : une copie qui intercepte `SQLAlchemyError` le fait échouer (`DID NOT RAISE DBAPIError`). | Test automatique + contre-épreuve |
| EA-3 (`rollback()`) | Rouge `PendingRollbackError` sans `rollback()`, puis vert (`pg_terminate_backend`). | Test automatique |
| S3b-D6 | `unhealthy` environ 52 s après `stop db` (`HTTP Error 503`) ; `healthy` environ 4 s après le retour de `db`, sans redémarrage. | **Observation ponctuelle** sur notre poste, pas une garantie de durée |

**Limites constatées ou connues :**
- sur notre poste, la résolution DNS de `db` arrêtée a échoué en environ 10 ms. Ce n'est pas garanti ailleurs : le DNS n'est pas borné par `connect_timeout` ;
- une base figée n'est pas traitée : c'est hors périmètre de S3b, par notre décision.

### Suites à réaliser en F1 (revue PR S3b, décisions humaines du 2026-12-16)

- **I1, gestionnaire global `OperationalError` → 503 :**
  - **Constat :** CLAUDE.md interdit toute 500 pour une dépendance indisponible, et nous conservons cette règle inchangée. Aujourd'hui, seule `/health` traite `OperationalError`. Le reviewer l'a constaté avec une sonde : une route ordinaire qui utilise la base pendant que celle-ci est injoignable renvoie 500.
  - **Décision :** un **gestionnaire global** d'exception `OperationalError` → **503** avec un **corps fixe**, sans détail interne, et couvert par un **test dédié**, sera implémenté **avec la première route métier de F1**. Il n'est pas implémenté en S3b.
  - **Réserve, à trancher dans le plan de F1** [seconde revue PR S3b, m-c] : l'ensemble exact des exceptions transformées en 503 reste à définir. Un `OperationalError` générique est trop large : dans psycopg, `DeadlockDetected`, `QueryCanceled`, `SerializationFailure` et `LockNotAvailable` en sont des sous-classes (vérifié par le reviewer), alors qu'elles ne signalent pas une base indisponible. À l'inverse, l'épuisement du pool (`sqlalchemy.exc.TimeoutError`) n'en est pas un et donnerait aujourd'hui une 500 : la décision est à prendre en F1. Pistes à évaluer alors, sans engagement : connexion invalidée, SQLSTATE de classe 08.
  - **Suite (2026-12-17, revue de la PR FEATURE-001) :**
    - Cette réserve n'avait pas été reprise dans le plan de F1, ce qui est un oubli de l'agent. La revue de la PR l'a retrouvée par d'autres chemins (m5, puis le diagnostic du pool).
    - **Pool épuisé : tranché par l'équipe, corrigé.** Il donne maintenant 503, avec un gestionnaire dédié et la ligne de journal `pool_epuise`, et `/health` répond `degraded` (commit `8d20b14`).
    - **Étendue d'`OperationalError` : tranchée par l'équipe le 2026-12-17, réserve levée.**
      - **Diagnostic réel** sur un PostgreSQL 17.12 jetable, avec notre pilote (psycopg 3.3.10, libpq 18, SQLAlchemy 2.0.59) :
        - toutes les connexions impossibles (refus, nom inconnu, délai, démarrage, arrêt, trop de connexions, authentification) arrivent **sans SQLSTATE**, même quand le serveur en envoie un. La piste « classe 08 » n'en reconnaîtrait aucune ;
        - les coupures en cours de session (arrêt du serveur 57P01, plantage) sont marquées `connection_invalidated` par SQLAlchemy ;
        - les erreurs d'une base disponible (40P01, 57014, 40001, 55P03) portent un SQLSTATE et ne perdent pas la connexion. La classe 57 mêle 57P01 (arrêt) et 57014 (annulation), d'où l'impossibilité de filtrer par classe.
      - **Paramètres SQL masqués (revue ciblée, I2, 2026-12-17) :** les `OperationalError` qui ne sont pas des indisponibilités deviennent des 500 ordinaires, dont la trace est journalisée par le serveur. Le texte d'une erreur SQLAlchemy contient la requête **et ses paramètres** : un vrai `INSERT` d'inscription annulé écrivait l'e-mail et le haché argon2 en clair dans cette trace. `creer_engine` passe donc `hide_parameters=True`, ce qui couvre toutes les erreurs SQL, pas seulement celles-ci. Le test `test_trace_d_une_erreur_sql_ne_contient_pas_les_parametres` le vérifie (commit `eb05275`). La classification et les réponses HTTP sont inchangées.
      - **Décision :** 503 si `connection_invalidated` **ou** `orig.sqlstate is None` (`db.est_indisponibilite`) ; toute autre `OperationalError` est relancée et reste une 500 ordinaire ; le pool épuisé garde son gestionnaire ; aucun texte de message n'est analysé. Même règle dans `database_is_reachable`. Commit `3794954`.
      - **Limites acceptées :**
        - une erreur de configuration à la connexion (mot de passe, base absente) donne aussi 503, faute de SQLSTATE ;
        - si une future version de psycopg exposait le SQLSTATE du serveur à la connexion, ces cas passeraient en 500. *Correction du 2026-12-17 (revue ciblée, I1) : la première version affirmait que « les tests de base injoignable le signaleraient ». C'était faux : ces tests visent un port fermé, où l'erreur vient du client et n'aura jamais de SQLSTATE.* Le test `test_refus_du_serveur_a_la_connexion_renvoie_503` couvre désormais ce cas : il se connecte à une base absente sur le serveur de test, ce qui produit un vrai refus du serveur (FATAL 3D000), aujourd'hui sans SQLSTATE et donc 503. Il échouera si psycopg change ce comportement (commit `eb05275`) ;
        - une coupure par `idle_in_transaction_session_timeout` (réglage non utilisé) lève une `InternalError` et donnerait 500 ;
        - les verrous mortels et échecs de sérialisation donnent 500 : un éventuel 409 ou une nouvelle tentative seront à décider avec les réservations.
- **m5, journalisation détaillée (dette) :** la cause d'un 503 (base arrêtée, authentification, base absente) n'est pas journalisée côté serveur ; seul le journal d'accès d'uvicorn montre le code. Une journalisation (type de l'exception, jamais renvoyé au client) est reportée à F1.

## Conséquences générales

- Quatre dépendances d'exécution nouvelles, épinglées après résolution réelle et justifiées dans le message de commit.
- Les contraintes reçoivent des noms déterministes (convention de nommage de la `MetaData`), pour que les migrations futures puissent les supprimer par leur nom dans `downgrade`.
