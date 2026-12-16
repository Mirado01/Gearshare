# PR S3a — Configuration, base de test, session et migrations (`chore/socle-s3a-config-db` → `main`)

> **Nature de la review :** critique du sous-agent `reviewer` sur le diff complet, recopiée telle quelle ci-dessous, puis **relecture humaine à faire par nous**. Ce n'est pas une review par un pair : l'équipe compte une seule personne à ce jour.

## Description de la PR

- **Problème :** le backend n'avait ni configuration, ni session, ni migration, ni base de test. Aucune fonctionnalité ne pouvait créer sa première table ni tester une contrainte sur une vraie base (section S3a de PLAN-SOCLE-001, fiche SOCLE-S3a).
- **Ce que la PR apporte :**
  - une configuration validée et lue paresseusement, avec `check_config` (AC-4) ;
  - une session SQLAlchemy et une frontière transactionnelle unique (`get_db` / `SessionDep`, EA-1) ;
  - Alembic avec la migration `0001` vide, appliquée au lancement du serveur seulement (D7) ;
  - une base de test isolée, protégée par un garde-fou (AC-10) ;
  - un healthcheck `db` en TCP (R1) ;
  - la documentation : runbook, architecture, CLAUDE.md, ADR-004.
- **Commits :**

| Commit | Contenu |
|---|---|
| `2184c8d` | Documents préparatoires validés |
| `9736390` | Base de test et garde-fou |
| `faee423` | Configuration |
| `d169c2e` | Session et transactions |
| `45d790a` | Alembic |
| `7f967c5` | Entrypoint |
| `8b5d174` | Documentation |
| `0139797` | Correctif C1 |
| `6a1152c` | Correctif I1 et M6 |
| `1b1a164` | Correctif M5 |
| (commit suivant) | Documentation de la review |

- **Décisions humaines :** D1 `sqlalchemy==2.0.59` ; D7 option b ; D2 à D6 acceptés sous réserve des vérifications ; 5 corrections du plan ; précision EA-2 ; 4 critères complémentaires acceptés ; deux cycles `down -v` autorisés.
- **Dépendances ajoutées**, chacune justifiée dans son commit : `sqlalchemy==2.0.59`, `pydantic-settings==2.16.4`, `psycopg[binary]==3.3.10`, `alembic==1.20.1`.
- **Commandes exécutées :** voir le journal (entrées S3a du 2026-12-16). Suite finale : `32 passed`.
- **Hors périmètre :** `/health` qui consulte la base (S3b), le frontend (S4), la sécurité (S5), toute table métier.
- **À relire en priorité :**
  - `backend/app/db.py` (`SessionDep`, `session_scope`) ;
  - `backend/tests/conftest.py` et `backend/tests/db_guard.py` (isolation de la base de test) ;
  - `backend/entrypoint.sh` ;
  - `docker-compose.yml`.

---

## Critique du reviewer (texte recopié tel quel)

# Revue du diff S3a (`git diff main...chore/socle-s3a-config-db`, de 2184c8d à 8b5d174)

Sous-agent `reviewer`. J'ai relu le diff en entier (31 fichiers, suppressions comprises) et je n'ai modifié aucun fichier. Commandes non destructives réellement exécutées pendant cette revue :

- `docker compose config -q` : OK.
- `docker compose run --rm backend pytest -v` : `30 passed in 5.17s`.
- Suite lancée dans un autre ordre (`tests/test_migrations.py tests/test_config.py tests/test_db.py`) : `17 passed`.
- `python -m app.check_config` sur 5 URL limites, avec `--no-deps` et sans accès à la base.
- Deux petits essais FastAPI dans le conteneur backend (`docker compose exec`), sur le moment où s'exécute la sortie d'une dépendance `yield`. Sorties ci-dessous.
- Contrôle que le mot de passe de `.env` n'apparaît dans aucun fichier suivi. Résultat : absent, et `.env` contient la valeur de démonstration.

---

## Critique

### C1. La frontière transactionnelle valide APRÈS l'envoi de la réponse, et la doc affirme l'inverse comme « constaté »

**Fichiers concernés :**
- `backend/app/db.py:305-307` (`get_db`) ;
- `doc/architecture/backend-donnees.md:42` ;
- `doc/agent/journal.md:410` ;
- `backend/tests/test_db.py:79`.

**Explication.** Avec FastAPI 0.168.1, une dépendance `yield` a par défaut la portée `scope="request"`. Son code de sortie, donc notre `session.commit()`, s'exécute après l'envoi de la réponse. J'ai mesuré ce comportement dans le conteneur. Une dépendance qui lève une exception après le `yield`, ce qui simule un échec du commit, donne :

```
scope par defaut: 201 ['sortie dependance']
scope function: 500
```

Conséquence : si le `commit()` échoue (contrainte `DEFERRABLE`, erreur de sérialisation, connexion perdue), le client reçoit 201/200 alors que la transaction est annulée. La donnée est perdue en silence. C'est contraire à l'EA-1 et à la règle « jamais un succès pour une écriture non validée ».

Le test `test_route_fastapi_valide_ou_annule_selon_la_reponse` ne peut pas voir ce problème : `TestClient` attend la fin de tout l'appel ASGI avant de rendre la main. L'affirmation « le `commit()` a lieu **avant** l'envoi de la réponse », présentée comme « constatée » dans `backend-donnees.md:42` et dans le journal (l. 410), est donc fausse et non prouvée. Pour un projet évalué sur l'authenticité des traces, c'est le point le plus grave.

La partie « une `HTTPException` atteint la dépendance et annule » est, elle, juste.

**Correction proposée :**
- Dans `app/db.py`, exposer un alias unique, par exemple `SessionDep = Annotated[Session, Depends(get_db, scope="function")]`, et imposer son usage dans les routers. Vérifié : avec `scope="function"`, la `HTTPException(409)` atteint toujours la dépendance. Sortie : `409 201 ['rollback:HTTPException', 'commit']`.
- Ajouter un test rouge puis vert : une table témoin avec une contrainte `UNIQUE ... DEFERRABLE INITIALLY DEFERRED`, une route qui insère un doublon. Le commit échoue, la réponse attendue n'est pas 201 (500 tant qu'il n'y a pas de gestionnaire), et aucune ligne n'est enregistrée.
- Corriger `backend-donnees.md:42` et `test_db.py:79`.
- Ajouter dans le journal une entrée d'erreur de l'agent : constat erroné, détecté par le reviewer. Ne pas réécrire l'entrée l. 410, mais l'annoter.

À faire avant S3b, puisque `/health` dépendra de `get_db`.

---

## Important

### I1. L'assertion « connexion rendue au pool » peut devenir vide selon l'ordre des tests

**Fichiers concernés :**
- `backend/tests/test_config.py:587-596` (vidage de `get_engine` et `get_session_factory`) ;
- `backend/tests/conftest.py` (fixture `engine`, portée session) ;
- `backend/tests/test_db.py:731, 746`.

**Explication.** Si la fixture `engine` est créée avant un test de `test_config.py`, la fixture autouse vide le cache de `get_engine`. Le `get_db()` suivant crée alors un second engine (E2). Pourtant `engine.pool.checkedout() == 0` est vérifié sur E1, qui vaut toujours 0. L'assertion ne prouve plus rien, et E2 n'est jamais libéré.

L'ordre `tests/test_migrations.py tests/test_config.py tests/test_db.py`, que j'ai lancé, passe : `17 passed`. Il le fait précisément parce que l'assertion est devenue vide. Avec l'ordre alphabétique actuel, le problème ne se voit pas.

**Correction proposée :**
- Dans `test_config.py`, ne vider que `get_settings` : ces tests n'appellent jamais `get_engine`.
- Ou bien, dans les tests EA-1, vérifier le pool de `get_engine()` plutôt que celui de la fixture, en affirmant d'abord `get_engine() is engine`.
- À la fin de la fixture `engine`, vider aussi `get_session_factory`. Aujourd'hui, seul `get_engine` est vidé : la factory reste liée à un engine fermé.

### I2. Le plan contredit le journal sur le volume trouvé vide

**Fichiers concernés :** `doc/implementation-plans/PLAN-SOCLE-001.md:387` contre `doc/agent/journal.md:386`.

**Explication.** Le plan écrit « la cause en est notée dans le journal ». Le journal dit, honnêtement, que la cause « **n'est pas établie** ». Les traces disponibles ne m'ont pas non plus permis de l'établir. Les deux `down -v` ont depuis effacé les journaux de `db` concernés.

**Correction proposée :** écrire dans le plan « cause non établie (voir journal) ». Laisser ce point ouvert dans `PR-SOCLE-S3a-review.md`. Ne pas avancer d'hypothèse comme un fait.

### I3. Le runbook propose un `downgrade` sur la base de l'application sans avertissement

**Fichier concerné :** `doc/runbook.md:94` (`docker compose run --rm backend alembic downgrade -1`).

**Explication.** Dès FEATURE-001, cette commande supprimera des tables et leurs données. C'est une migration destructive, qui relève du point d'arrêt n° 4 de CLAUDE.md. Le runbook la présente pourtant au même rang que `upgrade`, sans aucune mise en garde. `down -v`, lui, est bien signalé comme destructif.

**Correction proposée :** l'annoter « destructif sur la base de l'application, accord humain requis ». Indiquer aussi que l'aller-retour se teste sur la base de test, par `test_migrations_aller_retour`.

### I4. Deux critères complémentaires restent sans décision humaine

**Fichier concerné :** `doc/features/SOCLE-S3a-configuration-base-migrations.md:44, 63` et §9.

**Explication.** Les critères « valeur jamais affichée » (AC-4) et « la suite s'arrête si l'URL de test n'est pas une base `_test` » (AC-10) sont implémentés et testés, mais pas encore validés par vous. Ce n'est pas un défaut du code. En revanche, la PR ne doit pas être présentée comme couvrant des critères validés tant que vous n'avez pas tranché.

**Correction proposée :** poser explicitement la question au STOP de fin de S3a.

---

## Mineur

### M1. Le tableau de traçabilité global n'est pas à jour
`doc/implementation-plans/PLAN-SOCLE-001.md:547` (AC-4) ne cite pas `test_check_config_accepte_une_configuration_valide`. C'est le décompte que votre correction 2 avait fait corriger. La l. 553 (AC-10) annonce « `test_garde_fou_*` (4 tests) » et oublie `test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test`. Elle n'est pas alignée sur la l. 322 ni sur la fiche §5.
**Correction proposée :** aligner les deux lignes.

### M2. ADR-004 se contredit sur la compatibilité
`doc/adr/ADR-004-acces-aux-donnees-et-migrations.md:13` dit encore « compatibilité **pas encore vérifiée** », alors que la l. 5 dit qu'elle est réalisée.
**Correction proposée :** ajouter « (vérifiée depuis, voir l. 5 et le journal) ».

### M3. Affirmation plus large que la preuve
`PLAN-SOCLE-001.md:378` : « la base de l'application est restée sans table **pendant toute la suite** ». Le journal ne montre qu'un `\dt` fait **après** la suite.
**Correction proposée :** écrire « après la suite ».

### M4. Phrase ambiguë dans le runbook
`doc/runbook.md:35` : « Un `docker compose run backend pytest` ou `... alembic ...` ne migre donc pas la base de l'application ». Or `run backend alembic upgrade head` la migre, et c'est voulu.
**Correction proposée :** « l'entrypoint ne migre pas automatiquement ; une commande `alembic` lancée à la main agit sur la base de l'application ».

### M5. URL sans nom de base acceptée par `check_config`
`backend/app/config.py:243-251`. Mesuré : `postgresql+psycopg://u:s3cr3t@db:5432` donne `code=0`. psycopg se connecterait alors à la base du même nom que l'utilisateur, et l'erreur n'apparaîtrait qu'à la migration.
**Correction proposée (facultative) :** exiger un chemin non vide dans le validateur, avec un test.

### M6. Assertion de message trop faible
`backend/tests/test_db_guard.py:870`. `match="_test"` est toujours satisfait par le gabarit du message (« « _test » ») : l'assertion ne distingue pas le motif du refus.
**Correction proposée :** `match="ne se termine pas par"`.

### M7. Le rouge n'est pas visible dans l'historique Git
Chaque commit contient à la fois les tests et le code : le rouge n'est attesté que par le journal et les messages de commit. C'est conforme à la règle du plan (squelette `NotImplementedError` dans le lot de rouge), et c'est honnêtement signalé, y compris les 2 tests EA-2 déjà verts. Il faut seulement le savoir : un enseignant ne pourra pas rejouer ce rouge à partir de Git.
**Correction proposée :** aucune obligatoire.

### M8. Dépendance transitive non utilisée
`python-dotenv`, tiré par `pydantic-settings`, n'est pas utilisé. Il est signalé dans le journal et dans le message de commit. Rien à faire.

### M9. `alembic upgrade` pendant que `sh` est PID 1
`backend/entrypoint.sh`. Pendant la migration, c'est `sh` qui est PID 1, et il ignore SIGTERM : un `docker compose stop` lancé à ce moment attend le délai de grâce. C'est négligeable aujourd'hui.

---

## Points vérifiés sans remarque

- **D1 :** `sqlalchemy==2.0.59`.
- **D7 :** `[ "$1" = "uvicorn" ]`, avec `set -e` puis `exec "$@"`. ENTRYPOINT `sh ./entrypoint.sh`, qui ne dépend pas du bit exécutable. `.gitattributes` force LF pour `*.sh`.
- **Correction 1 :** aucun appel à `/health` dans les tests EA-2.
- **Correction 3 :** le garde-fou s'applique avant toute construction de `Config`, dans `alembic_config_pour`.
- **Correction 5 :** script `.sql`, avec `CREATE DATABASE :"base_test"` (identifiant cité).
- **Précision EA-2 :** sous-processus avec `-W error`, environnement sans les deux variables, `with TestClient(app)` sans requête, tailles des caches à 0.
- **Garde-fou :** je n'ai trouvé aucun chemin qui permette encore de viser la base de l'application depuis pytest. Les protections en place : vérification du suffixe et de l'identité avec l'URL d'origine dans `pytest_configure`, avant la collecte ; remplacement de `DATABASE_URL` dans le processus ; nouveau passage au garde-fou sur l'engine réel et dans `alembic_config_pour` ; `env.py` qui, à défaut, retombe sur la `DATABASE_URL` déjà remplacée ; test du chemin réel par `current_database()` ; test en sous-processus.
- **Messages d'erreur :** `check_config` n'affiche jamais la valeur reçue (testé avec un mot de passe témoin). Les messages du garde-fou n'affichent que le nom de la base.
- **SQL concaténé :** seulement avec la constante `TABLE_TEMOIN`, commentée. Aucune entrée utilisateur.
- **`commit()` :** un seul, dans `session_scope`.
- **Secrets :** aucun secret versionné.
- **Dépendances :** les quatre sont justifiées dans les messages de commit, transitives comprises.
- **Migration `0001` :** vide, réversible.
- **`env.py` :** `NullPool` et `dispose()`.
- **Healthcheck `pg_isready -h 127.0.0.1` :** justifié par l'essai R1 sur tmpfs, décrit avec sa limite.
- **Mocks :** aucun ; le seul `monkeypatch` d'état est l'URL d'origine mémorisée, ce qui est justifié.

---

## Verdict

**Ne pas fusionner en l'état.** Le socle est solide : garde-fou, configuration paresseuse, entrypoint, Alembic et traçabilité globalement honnête. Mais C1 est à la fois un défaut latent de la frontière transactionnelle et une affirmation « constatée » fausse dans la doc et le journal. Il doit être corrigé, avec un test qui échoue d'abord, avant S3b. I1 à I3 sont à corriger dans le même lot de commits `fix:`/`docs:`. I4 demande votre décision. Les points mineurs peuvent être traités ensemble ou notés comme suivis.

---

## Suites données (par l'agent)

| Point | Suite |
|---|---|
| C1 | **Erreur de l'agent, reproduite avant correction.** Mesure dans le conteneur backend : `scope par défaut: statut=201`, `scope='function': statut=500`, et `scope='function' + HTTPException: 409 ['rollback:HTTPException']`. Commit `0139797` : `SessionDep = Annotated[Session, Depends(get_db, scope="function")]`. Le test `test_echec_du_commit_ne_renvoie_pas_de_succes` utilise une contrainte `UNIQUE` différée : rouge `assert 201 == 500`, puis vert (500, aucune ligne). L'architecture et l'ADR-004 sont corrigés, et le journal est **annoté** sans être réécrit. |
| I1 | Commit `6a1152c` : `test_config` ne vide plus que `get_settings` ; la fixture `engine` vide aussi `get_session_factory` ; les tests EA-1 affirment `get_engine() is engine`. Vérifié : `31 passed` dans l'ordre alphabétique, `18 passed` dans l'ordre de la revue. |
| I2 | Plan : « cause non établie (voir le journal) ». **Point laissé ouvert** (voir ci-dessous). |
| I3 | Runbook : `downgrade` retiré du bloc de commandes, avec un avertissement « destructif, accord humain requis » et un renvoi à `test_migrations_aller_retour`. |
| I4 | Question posée à notre relecture (ci-dessous). |
| M1 | Lignes AC-4 et AC-10 de la traçabilité alignées. |
| M2 | ADR-004 : « n'était pas encore vérifiée… elle l'a été depuis ». |
| M3 | Plan : « après la suite (vérifié par `\dt`) ». |
| M4 | Runbook reformulé comme proposé. |
| M5 | Commit `1b1a164` : le validateur exige un nom de base. Rouge `DID NOT RAISE`, puis vert. Commande réelle : `Configuration invalide : DATABASE_URL — le nom de la base est absent`, code 1. |
| M6 | Commit `6a1152c` : `match="ne se termine pas par"`. |
| M7 | Aucune action : la limite est connue et signalée (le rouge est attesté par le journal et les messages de commit). |
| M8 | Aucune action. |
| M9 | Aucune action. Point à surveiller si les migrations deviennent longues. |

**État final vérifié** (sorties dans le journal) :
- `docker compose up --build -d` : backend `healthy`, `alembic current` = `0001 (head)`, `/health` = `{"status":"ok"} 200` ;
- `docker compose config -q` : OK ;
- `docker compose run --rm backend pytest -q` : **`32 passed in 5.56s`**.

**Le reviewer n'a pas relu les correctifs** `0139797`, `6a1152c` et `1b1a164`. Ils restent à examiner lors de notre relecture.
*(Mise à jour : ils ont été relus lors de la seconde revue, ci-dessous.)*

## Points restant à surveiller

1. ~~Deux critères complémentaires non validés explicitement~~ (I4) — *tranché le 2026-12-16 : approuvés, voir « Décisions humaines après la seconde revue »*. : « la valeur reçue n'est jamais affichée » (AC-4) et « arrêt si l'URL de test n'est pas une base `_test` ou est celle de l'application » (AC-10). Ils sont implémentés et testés.
2. **Cause du volume trouvé vide** le 2026-12-16 à 08:39 UTC : non établie. Les journaux de `db` concernés ont disparu avec les `down -v` autorisés.
3. **Règle à appliquer dès FEATURE-001 :**
   - les routes utilisent `SessionDep`, jamais `Depends(get_db)` directement *(vérifié automatiquement depuis `ba75c9b`, `tests/test_architecture.py`)* ;
   - les repositories font `flush()` après une écriture.

   Rien ne l'impose encore automatiquement : la relecture devra le vérifier.
4. **S3b :**
   - `/health` utilisera la base par `SessionDep` ;
   - le remplacement de `get_db` prévu pour le test du 503 devra porter sur `get_db`, la fonction référencée par `SessionDep`, et non sur l'alias ;
   - le passage du backend en `unhealthy` quand la base tombe reste à confirmer, comme prévu.
5. **M9 :** `sh` est PID 1 pendant `alembic upgrade` ; c'est négligeable tant que les migrations sont courtes.
6. **Le rouge n'est pas rejouable depuis Git** (M7).


---

## Seconde revue (2026-12-16), demandée par nous avant la décision de fusion

**Demande :** relire C1, I1 et M5 sur le code et les tests (pas sur le journal) ; vérifier les preuves des critères complémentaires AC-4 (valeur jamais affichée) et AC-10 (arrêt de la suite) ; relire le diff complet par rapport à `main`.

### Critique du reviewer (texte recopié tel quel)

# Seconde revue indépendante : `chore/socle-s3a-config-db` (correctifs C1, I1, M5 ; AC-4 ; AC-10)

Sous-agent `reviewer`. Je n'ai modifié aucun fichier du dépôt. Toutes mes commandes étaient non destructives : pas de `down -v`, pas de suppression, pas de commande git qui modifie l'état. Le seul ajout est une table jetable `revue_c1_scope`, créée puis supprimée dans `gearshare_test` (garde `assert ... endswith("_test")` dans le script). J'ai vérifié le code, les tests et les comportements sans m'appuyer sur le journal ni sur les messages de commit. Mes scripts d'essai sont dans `/tmp/claude-1000/s/423613537055/scratchpad/c1/` (`repro.py`, `m5.py`, `override.py`).

**En bref :** aucun point critique, et aucun défaut important dans le code. C1, I1 et M5 sont réellement corrigés. Il reste deux trous de preuve sur AC-4 et AC-10 : le comportement est correct, mais il n'est pas couvert par un test automatique. La fusion vous revient.

## 1. Sorties réelles

**Suite complète** (`docker compose run --build --rm backend pytest -v -p no:cacheprovider`) :
```
collected 32 items
... (32 lignes PASSED)
============================== 32 passed in 5.50s ==============================
```

**Suite dans plusieurs ordres de fichiers :**
```
== tests/test_migrations.py tests/test_config.py tests/test_db.py
19 passed in 3.23s
== tests/test_db.py tests/test_config.py tests/test_migrations.py
19 passed in 3.20s
== tests/test_health.py tests/test_migrations.py tests/test_db_guard.py tests/test_db.py tests/test_config.py
32 passed in 5.19s
```

**C1 : la vraie `get_db` avec les deux portées**, sur la vraie base de test avec une contrainte `UNIQUE DEFERRABLE INITIALLY DEFERRED`. Script `repro.py`, lancé par `run --no-deps` avec `DATABASE_URL=$TEST_DATABASE_URL` :
```
scope=None     /doublon        status=201 lignes=[]
scope=None     /conflit        status=409 lignes=[]
scope=None     /serialisation  status=500 lignes=[]
scope=function /doublon        status=500 lignes=[]
scope=function /conflit        status=409 lignes=[]
scope=function /serialisation  status=500 lignes=[]
checkedout 0
```

**Remplacement de `get_db` à travers `SessionDep`** (prévu pour le test du 503 en S3b) :
```
{'session': "'SESSION-REMPLACEE'"}
caches: 0 0
```

**M5 et AC-4 : cas limites de `Settings`** (`m5.py`) :
```
REFUSE  'postgresql+psycopg://u:p@db:5432'                  le nom de la base est absent
REFUSE  'postgresql+psycopg://u:p@db:5432/'                 le nom de la base est absent
REFUSE  'postgresql+psycopg://u:p@db:5432//'                le nom de la base est absent
REFUSE  'postgresql+psycopg://u:p@db:5432/?sslmode=disable' le nom de la base est absent
REFUSE  'postgresql+psycopg://u:p@db:5432?sslmode=disable'  le nom de la base est absent
ACCEPTE 'postgresql+psycopg://u:p@db:5432/%20'              path= '/%20'
ACCEPTE '.../gearshare?sslmode=disable'                     path= '/gearshare'
ACCEPTE 'postgresql+psycopg://u:p@db:5432/a/b'              path= '/a/b'
REFUSE  'postgresql+psycopg:///gearshare'                   url_parsing, empty host
REFUSE  'postgresql+psycopg://u:p@db:abc/gearshare'         url_parsing, invalid port number
```

**AC-4 : sortie de `check_config` pour chaque type d'erreur**, avec un mot de passe témoin `SECRETX` :
```
absente         code=1 fuite=False : Configuration invalide : DATABASE_URL — champ obligatoire
mal formee      code=1 fuite=False : Configuration invalide : DATABASE_URL — valeur mal formée (URL PostgreSQL attendue)
pas une url     code=1 fuite=False : ... — valeur mal formée (URL PostgreSQL attendue)
mauvais pilote  code=1 fuite=False : ... — le schéma doit être postgresql+psycopg://
sans base       code=1 fuite=False : ... — le nom de la base est absent
slash seul      code=1 fuite=False : ... — le nom de la base est absent
mysql           code=1 fuite=False : ... — valeur mal formée (URL PostgreSQL attendue)
vide            code=1 fuite=False : ... — valeur mal formée (URL PostgreSQL attendue)
```

**AC-4 par le vrai entrypoint** (`run --no-deps -e DATABASE_URL=... backend true`) :
```
Configuration invalide : DATABASE_URL — le nom de la base est absent
code=1
Configuration invalide : DATABASE_URL — valeur mal formée (URL PostgreSQL attendue)
code=1
```

**AC-10 : vraie suite pytest, cas lancés à la main :**
```
== même base (les deux en _test)
Exit: Base de test refusée : la base « commune_test » est aussi la base de l'application (DATABASE_URL).
code=4
== TEST_DATABASE_URL absente
Exit: Base de test refusée : TEST_DATABASE_URL est absente (voir doc/runbook.md).
code=4
== TEST_DATABASE_URL = base applicative
Exit: Base de test refusée : la base « gearshare » ne se termine pas par « _test ».
code=4
```

**État du dépôt :**
- `git status --short` : vide ;
- `git diff --check main...HEAD` : aucune erreur ;
- `docker compose config -q` : code 0 ;
- le mot de passe du `.env` n'apparaît dans aucun fichier suivi à `HEAD` ;
- un seul `session.commit()` dans `backend/app` et `backend/alembic` (`db.py:70`) ;
- aucun `Depends(get_db)` sans portée dans le code.

## 2. Relecture des trois correctifs

**C1 (`0139797`) : corrigé.**
- `backend/app/db.py:88` : `SessionDep = Annotated[Session, Depends(get_db, scope="function")]`.
- Le commit a bien lieu avant l'envoi de la réponse. Si le commit échoue, la réponse est 500 avec 0 ligne. Avec la portée par défaut, la même route renvoie **201** alors que rien n'est enregistré : c'est le défaut d'origine.
- `test_echec_du_commit_ne_renvoie_pas_de_succes` (`test_db.py:223-239`) échouerait donc si l'on revenait à la portée par défaut (`assert 201 == 500`). Le test n'utilise aucun mock : la contrainte est réelle.
- Une `HTTPException` est toujours annulée avec `scope="function"` (409, 0 ligne).
- Constat supplémentaire : une erreur de validation du `response_model` survient pendant que la session est encore ouverte. On obtient 500 et un rollback, sans valider l'écriture.
- `app.dependency_overrides[get_db]` fonctionne à travers l'alias. Le point 4 de la section « À surveiller » de la revue est donc juste.

**I1 (`6a1152c`) : corrigé.**
- `test_config.py:17-23` ne vide plus que `get_settings`.
- La fixture `engine` (`conftest.py:62-75`) vide `get_session_factory` puis `get_engine` après `dispose()`.
- Les tests EA-1 affirment `get_engine() is engine` avant de vérifier `engine.pool.checkedout() == 0`. Aucune fixture ne vide plus le cache de l'engine en cours de session. L'assertion sur le pool porte donc toujours sur l'engine réellement utilisé par `get_db`, dans tous les ordres essayés (voir les sorties ci-dessus).
- Détail : rien n'affirme que la fabrique de sessions en cache est liée à `engine`. C'est vrai par construction, puisque les deux caches ne sont vidés qu'ensemble.

**M5 (`1b1a164`) : corrigé.**
- `config.py:26` utilise `(valeur.path or "").strip("/")`.
- `/`, `//`, une URL sans chemin et une URL avec seulement des paramètres de requête (avec ou sans `/`) sont refusés. Une URL avec un nom de base et des paramètres est acceptée.
- Restent acceptés : `/%20` et `/a/b`. Voir le point mineur m5.

## 3. Constats, par gravité

### Critique

Aucun.

### Important (trous de preuve, pas défauts de code)

**I-a. AC-10 : le cas « même base que l'application » n'est pas testé au niveau de la suite réelle.**
- **Fichier :** `backend/tests/test_db_guard.py:371-389`.
- **Explication :** le seul test en sous-processus, `test_la_suite_refuse_une_base_qui_n_est_pas_de_test`, passe `TEST_DATABASE_URL=.../gearshare`. Il démontre donc seulement la **règle du suffixe** à travers `pytest_configure`.
- **Ce qui est démontré, et à quel niveau :**
  - la fonction seule, pour la même base : `test_garde_fou_refuse_l_url_de_l_application` ;
  - `alembic_config_pour` : `test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test[...commune_test]` ;
  - le câblage réel, pour le seul cas du suffixe : le sous-processus ci-dessus ;
  - le chemin applicatif : `test_la_session_de_l_application_vise_la_base_de_test` (`current_database()` se termine par `_test`).
- **Ce qui n'est démontré par aucun test automatique :** le câblage de `pytest_configure`, qui transmet `DATABASE_URL` au garde-fou, et le cas « `TEST_DATABASE_URL` absente ». Supprimer l'argument `url_application` à la ligne 39 du conftest ne ferait échouer aucun test. Le refus ne viendrait alors qu'à l'appel de la fixture `engine`, sous forme d'erreur de test et non d'arrêt avant la collecte.
- Je n'ai constaté le bon comportement (code 4, message explicite) qu'**à la main**.
- **Correction proposée :** paramétrer le test en sous-processus sur trois environnements utiles :
  1. le suffixe absent (le cas actuel) ;
  2. `DATABASE_URL` et `TEST_DATABASE_URL` désignant la même base, par exemple `postgresql+psycopg://demo:x@db:5432/commune_test` et `postgresql+psycopg://demo:y@db/commune_test` ;
  3. `TEST_DATABASE_URL` retirée de l'environnement.

  Le garde-fou refuse avant toute connexion : ces bases n'ont pas besoin d'exister. Remplacer aussi `returncode != 0` par `== pytest.ExitCode.USAGE_ERROR`.

**I-b. AC-4 : « la valeur reçue n'est jamais affichée » n'est démontré que pour une branche sur trois.**
- **Fichiers :** `backend/tests/test_config.py:91-103` ; `backend/app/check_config.py:103-112`.
- **Explication :** `_ligne` a trois branches :
  - `missing` : couverte par `test_check_config_affiche_la_variable_sans_trace_de_pile`, dont l'égalité exacte de la ligne exclut toute fuite ;
  - `value_error` : couverte par `test_check_config_n_affiche_pas_la_valeur_recue`, avec le mauvais pilote ;
  - `else` (`url_parsing`, URL mal formée) : **pas testée contre la fuite**.

  Le cas « sans nom de base » passe par `value_error`, mais avec un message différent, et n'est vérifié qu'au niveau de `Settings` (`ValidationError`), sans contrôle de la sortie. La branche `else` est justement celle où une modification future, par exemple afficher `erreur["msg"]` ou `erreur["input"]`, ferait fuiter le mot de passe sans qu'aucun test ne le voie.
- Ma sonde montre **aucune fuite** pour les 8 types d'erreur.
- **Correction proposée :** paramétrer `test_check_config_n_affiche_pas_la_valeur_recue` sur trois URL contenant le témoin :
  - mauvais pilote : `postgresql+psycopg2://demo:temoin-secret@db:5432/gearshare` ;
  - mal formée : `postgresql+psycopg://demo:temoin-secret@db:abc/gearshare` ;
  - sans nom de base : `postgresql+psycopg://demo:temoin-secret@db:5432`.

  Chacune est un cas utile, puisqu'elle passe par une branche ou un message différent.

Ces deux points ne bloquent pas le fonctionnement, mais il s'agit d'AC dont la preuve est incomplète, au sens de la checklist (8.3) et de CLAUDE.md. Ces deux critères complémentaires sont d'ailleurs encore marqués « pas encore validé explicitement » dans la fiche (`doc/features/SOCLE-S3a-configuration-base-migrations.md:44` et `:63`). I4 de ma première revue reste donc ouvert, et c'est à vous de trancher.

### Mineur

- **m1. La traçabilité EA-1 ne cite pas le test de C1.**
  - `doc/features/SOCLE-S3a-configuration-base-migrations.md:88` et `doc/implementation-plans/PLAN-SOCLE-001.md:324` annoncent « 3 tests » ; il y en a 4 avec `test_echec_du_commit_ne_renvoie_pas_de_succes`.
  - `PLAN-SOCLE-001.md:273` décrit encore une application « qui dépend de `get_db` » au lieu de `SessionDep`.
  - **Correction :** ajouter le test et `SessionDep` dans ces trois lignes.
- **m2. Rien n'impose `SessionDep` automatiquement.** Un `Depends(get_db)` direct dans un futur router réintroduirait C1 sans faire échouer aucun test. C'est déjà noté dans « Points restant à surveiller », point 3.
  - **Correction facultative :** un test qui parcourt `backend/app/**/*.py` et vérifie l'absence de `Depends(get_db`.
- **m3. Assertions faibles dans le test en sous-processus** (`test_db_guard.py:387-389`) : `returncode != 0` et `"passed" not in sortie`.
  - **Correction :** vérifier exactement le code 4 (voir I-a).
- **m4. Imprécision dans `doc/architecture/backend-donnees.md:49`.** `expire_on_commit=False` y est justifié par « construire la réponse » après le commit. Or, avec `scope="function"`, la réponse est validée pendant que la session est encore ouverte (sonde `/serialisation` : 500 et rollback).
  - **Correction :** reformuler. On pourrait aussi documenter cet effet utile : une erreur de sérialisation annule l'écriture.
- **m5. Validateur M5 permissif sur des noms non vides mais inutilisables** : `/%20`, `/a/b`. L'erreur n'apparaîtrait qu'à la connexion.
  - **Correction facultative :** exiger un seul segment non blanc. Faible valeur, puisque Compose construit l'URL.
- **m6. `_meme_base` compare les hôtes comme des chaînes** (`db_guard.py:135-141`). `db` et l'IP du même serveur seraient vus comme différents. La règle du suffixe `_test` protège quand même. Rien à faire, sinon le savoir.
- **m7. Découpage des commits.** Le commit C1 (`0139797`) contient aussi les assertions `get_engine() is engine`, qui relèvent de I1. C'est annoncé dans son message ; c'est seulement un découpage imparfait.
- **m8. Revue à mettre à jour.** `doc/reviews/PR-SOCLE-S3a-review.md:224` dit « Le reviewer n'a pas relu les correctifs ». Il faut l'actualiser avec cette seconde revue, sans réécrire la première, ce qui est déjà prévu.

### Points de la première revue : état vérifié dans le diff

- **C1 :** fermé (code, test, architecture l. 41-47, ADR-004 l. 74-76, journal annoté l. 411 sans réécriture).
- **I1 :** fermé.
- **I2 :** plan l. 387, « cause non établie », laissé ouvert dans la revue.
- **I3 :** runbook, `downgrade` retiré du bloc de commandes et averti comme destructif.
- **I4 :** toujours ouvert. C'est une décision humaine, pas un défaut.
- **M1 à M6 :** traités.
- **M7 à M9 :** sans action, comme annoncé.

Je n'ai trouvé dans le diff des correctifs et de la documentation :
- ni secret ;
- ni dépendance nouvelle (les trois commits de correctif n'en ajoutent aucune) ;
- ni SQL concaténé avec une entrée utilisateur ;
- ni `commit()` dispersé ;
- ni mock de ce qui est vérifié.

## 4. Verdict sur la fusion

**Rien ne bloque la fusion côté code.** C1, I1 et M5 sont réellement corrigés, et je l'ai vérifié par exécution, pas par lecture du journal : la suite passe (`32 passed`) dans tous les ordres essayés, et aucun point critique ou important de la première revue n'est rouvert.

Je recommande deux choses avant de fusionner :
1. **Combler I-a et I-b** : deux paramétrages de tests existants, une quinzaine de lignes. Sinon, notez explicitement dans la relecture humaine que ces deux critères complémentaires ne sont prouvés que par des commandes manuelles.
2. **Trancher I4** : valider ou non les deux critères complémentaires concernés.

m1 et m8 sont des corrections de documentation à faire dans le même lot. La décision de fusionner vous appartient.

### Suites données à la seconde revue (par l'agent)

| Point | Suite |
|---|---|
| I-a | Commit `fc88444` : `test_la_suite_refuse_une_base_qui_n_est_pas_de_test` est paramétré sur 3 cas réels (`suffixe_absent`, `meme_base_que_l_application`, `url_de_test_absente`). Il exige le code `ExitCode.USAGE_ERROR` (4) et le motif exact du refus. |
| I-b | Même commit : `test_check_config_n_affiche_pas_la_valeur_recue` est paramétré sur les 3 branches de message (`mauvais_pilote`, `sans_nom_de_base`, `mal_formee`), avec un mot de passe témoin. |
| Contre-épreuve de I-a et I-b | Les nouveaux cas passaient d'emblée : le comportement était déjà correct. Pour prouver qu'ils détectent une régression, l'agent a monté dans un conteneur deux copies modifiées, sans toucher au dépôt (`git status` inchangé). (1) Avec un `conftest` qui ne transmet plus `DATABASE_URL` au garde-fou : `FAILED ...[meme_base_que_l_application]`, `1 failed, 2 passed`. (2) Avec un `check_config` qui affiche `erreur['input']` dans la branche générique : `FAILED ...[mal_formee]`, `AssertionError: assert 'temoin-secret' not in ...`, `1 failed, 9 passed`. |
| m1 | La traçabilité EA-1 (fiche et plan) cite `test_echec_du_commit_ne_renvoie_pas_de_succes` (4 tests) et `SessionDep`. |
| m3 | Traité avec I-a (code exact). |
| m4 | Architecture reformulée : la réponse est validée pendant que la session est ouverte, donc une erreur de sérialisation donne une 500 et annule l'écriture (constat du reviewer). |
| m8 | La phrase « le reviewer n'a pas relu les correctifs » est complétée par une mention, sans être effacée. |
| m2 | **Non fait, facultatif** : un test qui interdirait `Depends(get_db)` dans `backend/app`. Il reste dans les points à surveiller ; c'est à nous de décider s'il est utile. |
| m5 | **Non fait, facultatif** : `/%20` et `/a/b` restent acceptés. C'est de faible valeur, puisque Compose construit l'URL. |
| m6, m7 | Aucune action : limites connues et signalées. |
| I4 | **Toujours ouvert, décision humaine.** Les deux critères complémentaires sont désormais prouvés par des tests automatiques, mais pas encore validés par nous. |

### Vérification finale (agent, sorties réelles)

- `docker compose run --build --rm backend pytest -v -p no:cacheprovider` : **`36 passed in 5.05s`**.
- Ordre inverse des fichiers (`test_migrations`, `test_health`, `test_db_guard`, `test_db`, `test_config`) : `36 passed in 5.12s`.
- `docker compose config -q` : OK. Pile : `backend Up (healthy)`, `db Up (healthy)`, `frontend Up`.
- `git diff --stat main...HEAD` : `32 files changed, 2540 insertions(+), 80 deletions(-)` (avant le commit de documentation de cette seconde revue). `git diff --check main...HEAD` : aucune erreur.
- `grep` dans `backend/app` : la seule occurrence de `Depends(get_db` est la définition de `SessionDep` (avec `scope="function"`) et son commentaire. Un seul `.commit()`, dans `session_scope`.
- Aucun point critique ouvert. Aucun point important ouvert côté code ; I4 et I2 (cause du volume vide) restent ouverts comme **questions**, pas comme défauts.

---

## Décisions humaines après la seconde revue (2026-12-16) et suites

Ces décisions sont les nôtres. L'agent les a seulement appliquées.

1. **I4 tranché.** Nous approuvons les deux critères complémentaires, conservés comme tels et distincts des exigences initiales du professeur :
   - AC-4 : les messages d'erreur n'exposent jamais les valeurs reçues ;
   - AC-10 : la suite refuse toute base qui n'est pas une base de test distincte de la base applicative.

   La fiche (§§ 5 et 9) est mise à jour.
2. **m2 accepté, à condition d'un test robuste et simple.** Commit `ba75c9b`, `tests/test_architecture.py`, avec deux tests :
   - un test du détecteur sur un faux paquet : usage direct, alias, attribut, `Depends` ; il ignore `db.py` et les commentaires ;
   - un test sur le vrai code : `get_db` n'apparaît dans `backend/app` que dans `app/db.py`.
   - **Première approche écartée par l'agent, non commitée :** parcourir `app.routes` et l'arbre de dépendances de FastAPI. La contre-épreuve l'a fait échouer : une copie de `routers/health.py` avec `Depends(get_db)` donnait `2 passed`. Les routes ajoutées par `include_router` apparaissent dans FastAPI 0.168.1 sous une classe privée `_IncludedRouter`, et non comme `APIRoute`. La vérification dépendait donc d'un détail interne de FastAPI : elle était fragile.
   - **Approche retenue :** analyse syntaxique (module `ast` de la bibliothèque standard). Elle est indépendante de la mise en forme et de FastAPI.
   - **Rouge :** 2 `NotImplementedError`.
   - **Contre-épreuve :** la même copie fautive, montée dans un conteneur sans toucher au dépôt, fait échouer le test sur `routers/health.py:4` (import) et `:15` (`Depends`).
   - **Limite assumée :** la règle est plus stricte que « les routes ». Aucun code applicatif autre que `db.py` ne peut référencer `get_db`. Un usage légitime futur, s'il en existe un, devra modifier ce test explicitement.
3. **m5 non implémenté**, sur notre décision : le gain ne justifie pas la complexité. `/%20` et `/a/b` restent acceptés par la configuration.
4. **Cause du volume trouvé vide** (2026-12-16, 08:39 UTC) : **elle reste inconnue.** Nous la conservons explicitement comme question ouverte. Les journaux de `db` qui auraient pu l'expliquer ont disparu avec les deux `down -v` autorisés, et aucune hypothèse n'a été vérifiée.

### Vérification finale après ces suites (agent, sorties réelles)

- `docker compose run --build --rm backend pytest -q -p no:cacheprovider` : **`38 passed in 5.00s`**.
- Ordre inverse des fichiers (`test_migrations`, `test_health`, `test_db_guard`, `test_db`, `test_config`, `test_architecture`) : `38 passed in 5.17s`.
- Diff et état Git : voir le journal (entrée « décisions humaines après la seconde revue »).

### Points encore ouverts

- Cause du volume vide : **inconnue**, voir ci-dessus.
- Fusion : décision humaine.
- Aucun point critique ni important ouvert côté code.

---

## Relecture humaine

*Section rédigée par l'agent à notre demande, à partir de notre message de validation du 2026-12-16. Les décisions et la validation sont les nôtres ; les résultats sont ceux des commandes réellement exécutées et consignées dans le journal.*

- **Date de validation :** 2026-12-16.
- **Objet :** branche `chore/socle-s3a-config-db` : configuration validée, base de test isolée, session et frontière transactionnelle, migrations Alembic.

### Résultats finaux vérifiés

- Suite complète : **38 tests réussis** (`38 passed in 5.00s` ; `38 passed in 5.48s` après le dernier commit de documentation). Elle réussit aussi avec les fichiers de test en ordre inverse (`38 passed in 5.17s`).
- `docker compose config -q` : OK. `git diff --check main...HEAD` : aucune erreur.
- Correctifs de la première revue (C1, I1, M5) : vérifiés par exécution lors de la seconde revue.
- Preuves automatiques complètes pour AC-4 et AC-10. Contre-épreuves par mutation : un test qui échoue pour chaque régression introduite volontairement.
- Règle `SessionDep` vérifiée par `tests/test_architecture.py` ; la contre-épreuve détecte un `Depends(get_db)` direct.
- Branche **non fusionnée** au moment de cette validation.

### Décisions prises

- D1 : `sqlalchemy==2.0.59`.
- D7 : option b, la migration ne s'exécute que lorsque l'entrypoint lance `uvicorn`.
- D2 à D6 : choix acceptés sous réserve des vérifications, qui ont été faites.
- Critères complémentaires AC-4 (aucune valeur reçue exposée dans les messages d'erreur) et AC-10 (refus de toute base qui n'est pas une base de test distincte de la base applicative) : **approuvés**, distincts des exigences initiales du professeur.
- m2 : test architectural ajouté et **validé**.
- m5 : **volontairement non implémenté** ; le gain ne justifie pas la complexité.

### Limites connues et points non résolus

- **Cause du volume trouvé vide** (2026-12-16, 08:39 UTC) : **inconnue**. Les journaux qui auraient pu l'expliquer ont disparu avec les deux `down -v` autorisés.
- m5 : des noms de base non vides mais inutilisables (`/%20`, `/a/b`) restent acceptés par la configuration. L'erreur n'apparaîtrait qu'à la connexion.
- m6 : le garde-fou compare les hôtes comme des chaînes. La règle du suffixe `_test` reste la protection principale.
- Test m2 : plus strict que « les routes ». Tout usage futur de `get_db` hors de `app/db.py` devra modifier ce test explicitement.
- `downgrade` est destructif dès que des migrations métier existeront (voir le runbook).
- La review a été faite par le sous-agent `reviewer` et par notre relecture, pas par un pair.

### Validation humaine

**Nous validons S3a le 2026-12-16** : les modifications apportées, dont le test architectural m2, et les critères complémentaires AC-4 et AC-10. La fusion dans `main` reste à faire par nous. S3b n'est pas commencée.
