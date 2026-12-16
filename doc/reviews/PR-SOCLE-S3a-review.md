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

## Points restant à surveiller

1. **Deux critères complémentaires non validés explicitement** (I4) : « la valeur reçue n'est jamais affichée » (AC-4) et « arrêt si l'URL de test n'est pas une base `_test` ou est celle de l'application » (AC-10). Ils sont implémentés et testés.
2. **Cause du volume trouvé vide** le 2026-12-16 à 08:39 UTC : non établie. Les journaux de `db` concernés ont disparu avec les `down -v` autorisés.
3. **Règle à appliquer dès FEATURE-001 :**
   - les routes utilisent `SessionDep`, jamais `Depends(get_db)` directement ;
   - les repositories font `flush()` après une écriture.

   Rien ne l'impose encore automatiquement : la relecture devra le vérifier.
4. **S3b :**
   - `/health` utilisera la base par `SessionDep` ;
   - le remplacement de `get_db` prévu pour le test du 503 devra porter sur `get_db`, la fonction référencée par `SessionDep`, et non sur l'alias ;
   - le passage du backend en `unhealthy` quand la base tombe reste à confirmer, comme prévu.
5. **M9 :** `sh` est PID 1 pendant `alembic upgrade` ; c'est négligeable tant que les migrations sont courtes.
6. **Le rouge n'est pas rejouable depuis Git** (M7).

---

## Relecture humaine

*À compléter par nous.*
