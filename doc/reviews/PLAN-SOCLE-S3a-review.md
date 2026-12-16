# Critique du reviewer — fiche et plan S3a (2026-12-16)

Sous-agent `reviewer`, lancé sur la première version de la fiche `SOCLE-S3a`, de la section S3a de PLAN-SOCLE-001 et de l'ADR-004 (documents non commités sur la branche `chore/socle-s3a-config-db`). Texte recopié tel quel. Les numéros de ligne renvoient à cette première version.

---

# Critique du plan S3a (fiche SOCLE-S3a, PLAN-SOCLE-001 section S3a, ADR-004)

Périmètre relu : la fiche `doc/features/SOCLE-S3a-configuration-base-migrations.md` (nouvelle), le diff complet de `doc/implementation-plans/PLAN-SOCLE-001.md` (suppressions comprises), l'ADR `doc/adr/ADR-004-acces-aux-donnees-et-migrations.md`, et comme contexte : `docker-compose.yml`, `.env.example`, `backend/` (Dockerfile, pytest.ini, conftest, main.py, requirements), `doc/features/SOCLE-001-socle-technique.md`, `doc/reviews/PR-SOCLE-S2-review.md` et les pages 8, 9, 14 et 18 du PDF. Rien n'est implémenté, donc rien n'a été exécuté. Les remarques signalées « à vérifier » sont des hypothèses de ma part, pas des faits constatés.

Appréciation d'ensemble : le plan est sérieux. Les écarts avec la version validée sont signalés (« modifie le plan validé »), R1 est exact et la frontière transactionnelle est testée sur une vraie base. En revanche, il a un défaut d'ordre qui rend le commit 1 impossible à exécuter. Le mécanisme d'isolation de la base de test (le cœur de l'AC-10) peut aussi être contourné par les caches. Enfin, deux affirmations ne sont pas tenues dans les faits : « migration relue avant application » et « relevé des versions dans le journal ».

---

## Critique

**C1. Le commit 1 utilise SQLAlchemy avant de l'installer.**
- **Où :** PLAN-SOCLE-001.md, l. 215 (`db_guard.py` lit le nom de la base « avec `sqlalchemy.engine.make_url` »), alors que `sqlalchemy` n'est ajouté qu'au commit 3 (l. 238).
- **Problème :** au commit 1, `tests/db_guard.py` et le `conftest` lèvent `ModuleNotFoundError`. Toute la suite, y compris les 4 tests de S2, est cassée. Cela contredit à la fois « chaque commit laisse l'application démarrable/testable » et la règle du rouge (l. 201 : « jamais un ImportError »).
- **Correction :** deux options.
  - Ajouter `sqlalchemy` (et sa justification) dès le commit 1.
  - Ou bien analyser l'URL avec `urllib.parse` dans le garde-fou. C'est moins sûr : le schéma `postgresql+psycopg` et les cas limites se gèrent moins bien.

  Je recommande la première option. Il faut aussi corriger la ligne « Dépendances » du commit 3.

**C2. Les caches `lru_cache` peuvent contourner le remplacement de `DATABASE_URL`, donc le garde-fou (AC-10, R3).**
- **Où :** l. 216 (le conftest remplace `os.environ["DATABASE_URL"]`), l. 227 (`get_settings()` en cache), l. 240-241 (`get_engine()` et `get_session_factory()` en cache), l. 229 (tests de configuration avec `monkeypatch` et `get_settings.cache_clear()`), l. 245 (fixture `engine` « via `get_engine()` »).
- **Problème :** la protection repose sur l'environnement, mais l'engine est construit depuis la valeur en cache de `get_settings()`, pas depuis l'environnement au moment de l'appel. Les tests de configuration placent des `DATABASE_URL` arbitraires avec `monkeypatch`, et `test_check_config_accepte_une_configuration_valide` va remplir le cache avec une URL valide de test. Or `monkeypatch` restaure l'environnement sans vider le cache. `test_config.py` passe avant `test_db.py` (ordre alphabétique), donc la fixture de session `engine`, créée au premier usage, sera construite sur l'URL laissée par le dernier test de configuration.
  - Dans le meilleur cas, la connexion échoue.
  - Dans le pire cas (un test qui utilise une URL valide qui ressemble à celle de l'application, par exemple pour l'AC-4), on vise la base de l'application.

  Le `downgrade base` utilise une URL explicite, mais les tests EA-1 et les futurs `TRUNCATE` de FEATURE-001 passent par `get_engine()`.
- **Correction :**
  - une fixture autouse dans `test_config.py` qui vide les trois caches **avant et après** chaque test (`yield` puis `cache_clear()`) ;
  - les tests de `Settings` construisent `Settings()` directement, sans passer par `get_settings()` ;
  - la fixture `engine` revérifie `engine.url.database` avec `ensure_test_database_url` avant tout usage (vraie double protection, appliquée à l'objet qui se connecte réellement) ;
  - le plan l'écrit noir sur blanc.

---

## Important

**I1. AC-10 : le mécanisme lui-même n'est prouvé par aucun test.**
- **Où :** fiche l. 80, plan l. 218-220 et 283.
- **Problème :** les trois tests vérifient la fonction pure `ensure_test_database_url`. Aucun test ne prouve que la suite appelle réellement le garde-fou, ni que l'application testée vise la base de test, ni que la suite « s'arrête avant le premier test » (précision S3a, fiche l. 59). Une erreur de câblage dans le conftest (oubli de l'appel, remplacement fait après un import qui fige la configuration) laisserait les 5 cas verts.
- **Correction :** ajouter deux tests.
  - `test_la_session_de_l_application_vise_la_base_de_test` : Given la suite, When une session est obtenue par `get_db()`, Then `SELECT current_database()` renvoie un nom qui finit par `_test`. Ce n'est pas la tautologie relevée dans la revue précédente (point 8) : on vérifie le chemin de l'application (`get_db` → `get_settings` → environnement remplacé), pas la fixture de test.
  - Un test en sous-processus : `pytest` lancé avec `TEST_DATABASE_URL=...gearshare` doit sortir avec un code non nul, le message attendu, et « no tests ran ».

**I2. Le test `test_garde_fou_refuse_l_url_de_l_application` doit isoler sa règle.**
- **Où :** l. 220.
- **Problème :** si le test prend l'URL réelle de l'application (`gearshare`), la règle du suffixe la refuse déjà. Le test passerait même si la comparaison « même base » n'existait pas : c'est une assertion faible.
- **Correction :**
  - utiliser deux URL identiques qui **finissent par `_test`** ;
  - comparer hôte + port + nom de base, pas les chaînes brutes (utilisateur et mot de passe peuvent différer) ;
  - ajouter les cas limites utiles : `DATABASE_URL` absente (le garde-fou doit accepter `None`), URL sans nom de base (`database is None`), URL illisible (`make_url` lève `ArgumentError`, qu'il faut convertir en `UnsafeTestDatabase` avec un message clair).

**I3. « Migration relue avant application » : l'affirmation est inexacte en développement.**
- **Où :** ADR-004 l. 45 (D5), plan l. 486, entrypoint l. 262.
- **Problème :** l'entrypoint lance `alembic upgrade head` sur la **base de l'application** pour tout `docker compose run backend ...`, y compris `pytest` et `alembic revision`. Dès qu'un développeur écrit `0002` sur sa branche et lance les tests, la migration est appliquée à sa base d'application avant toute relecture et avant la PR. L'affirmation « tenue par la relecture de la PR avant le merge » n'est donc vraie que pour `main`.
  - De plus, la phrase de l'AC-10 « jamais la base de l'application » (fiche l. 58) est vraie pour la suite pytest mais pas pour la commande de test du runbook, qui migre la base de l'application.
- **Correction :** au choix.
  - (a) Le dire honnêtement dans l'ADR et le plan : « en développement, une migration est appliquée à la base locale dès le premier `run` ; la relecture porte sur `main` ».
  - (b) L'entrypoint lance `check_config` dans tous les cas, mais ne migre que si la commande est le serveur (`[ "$1" = "uvicorn" ]`) ou si une variable `MIGRATE_ON_START` est vraie. La commande AC-4 `run ... backend true` reste valable.

  C'est un choix de l'équipe, à présenter comme tel.

**I4. `autoflush=False` combiné à un commit dans la dépendance : les violations de contrainte sortent trop tard pour donner un 409.**
- **Où :** l. 241-243.
- **Problème :** avec `autoflush=False`, un `INSERT` n'est envoyé qu'au `commit()`, donc dans le code de la dépendance qui suit le `yield`. Une violation `UNIQUE` (e-mail déjà pris en FEATURE-001) ou d'exclusion (créneau pris) lève alors `IntegrityError` hors du service : le service ne peut pas la traduire en exception métier, et le router ne peut pas en faire un 409. On obtient une 500 ou, selon le moment où FastAPI exécute le code après `yield` par rapport à l'envoi de la réponse, un 201 pour une ligne non enregistrée. Ce moment dépend de la version de FastAPI : **à vérifier pour fastapi 0.168.1** dans sa documentation, je ne l'affirme pas.
- **Correction :**
  - justifier `autoflush=False` ou revenir à la valeur par défaut ;
  - écrire dans le plan (et plus tard dans CLAUDE.md ou l'architecture) la règle « le repository fait `session.flush()` après une écriture pour que l'erreur d'intégrité apparaisse dans le service ; la dépendance ne fait que valider » ;
  - ajouter en EA-1 un test **à travers FastAPI**, avec une petite application `FastAPI()` locale au test qui dépend de `get_db` : une route qui insère, puis une route qui lève `HTTPException`. Les deux tests actuels pilotent le générateur à la main (`next` / `throw`) et ne prouvent pas que FastAPI transmet bien l'exception à la dépendance.

**I5. EA-1 : « ferme la session dans les deux cas » n'a pas de test.**
- **Où :** fiche l. 71, plan l. 247-248.
- **Correction :** dans les deux tests, vérifier que `engine.pool.checkedout() == 0` après la fin du générateur. C'est une vraie observation, pas un mock. Vérifier aussi que, dans le test du rollback, l'exception relancée est **la même** que celle injectée (`pytest.raises(ExceptionTemoin)`).

**I6. AC-9 : l'assertion de l'aller-retour est faible.**
- **Où :** l. 260.
- **Problème :** avec une `0001` vide, `downgrade base` puis `upgrade head` ne prouvent presque rien, et la seule assertion porte sur l'état final. Un `downgrade` incomplet dans une future migration (une table oubliée) passerait.
- **Correction :**
  - après `downgrade base`, vérifier que `alembic_version` est vide et qu'**aucune table** ne reste dans le schéma `public` en dehors de `alembic_version` (via `inspect(engine).get_table_names()`) ;
  - remettre `upgrade head` dans un `finally` pour ne pas laisser la base de test à `base` si le test échoue au milieu de la suite ;
  - dire honnêtement dans la fiche que ce test ne devient significatif qu'à partir de la première table ;
  - prévoir que la fixture `table_temoin` fasse `DROP TABLE IF EXISTS` **au début** de chaque test, sinon un reste laissé par un test interrompu ferait échouer l'assertion « aucune table ».

**I7. Alembic appelé depuis pytest : chemins et journalisation.**
- **Où :** l. 254 (`script_location = alembic`), l. 256 (`fileConfig(..., disable_existing_loggers=False)`), l. 260 (`Config("alembic.ini")`).
- **Problèmes :**
  - **Chemins :** `Config("alembic.ini")` et `script_location = alembic` dépendent du répertoire courant. Correction : `script_location = %(here)s/alembic`, et dans les tests `Config(str(Path(__file__).parents[1] / "alembic.ini"))`.
  - **Journalisation :** même avec `disable_existing_loggers=False`, `fileConfig` ajoute un handler sur la sortie d'erreur et règle le niveau du logger racine (WARN dans le modèle standard). Lancé dans le processus pytest (fixture de session et test d'aller-retour), il modifie la journalisation pour le reste de la suite, `caplog` compris. Correction : n'appeler `fileConfig` que si `config.attributes.get("configure_logger", True)` est vrai (recette de la documentation Alembic, à vérifier pour 1.20) ; les tests passent `False`.
  - **Mot de passe masqué :** si l'URL explicite est construite à partir de `engine.url`, `str(url)` **masque le mot de passe** (`***`) en SQLAlchemy 2.0. Il faut `url.render_as_string(hide_password=False)`. Et `set_main_option` passe par `configparser` : un `%` dans l'URL doit être doublé.
  - **Pool :** `env.py` doit utiliser `poolclass=NullPool` (comme le modèle officiel) et libérer son engine. Sinon des connexions restent ouvertes, ce qui avec `filterwarnings = error` peut donner un `ResourceWarning` transformé en erreur, ou un échec de type « unraisable » imprévisible.
  - **URL explicite partout :** la fixture de session (l. 258) doit aussi passer l'URL de test explicitement, par le même assistant que le test d'aller-retour. Aujourd'hui, la « double protection » n'est annoncée que pour ce dernier.

**I8. Trace citée mais absente : le relevé des versions.**
- **Où :** fiche l. 117 (« relevé réel du 2026-12-16, voir le journal »), ADR-004 l. 11 (« sortie dans le journal »).
- **Problème :** `doc/agent/journal.md` ne contient aucune entrée du 2026-12-16 ni de sortie de `pip index versions`. Je n'ai trouvé `2.0.59` et `2.1.10` que dans la fiche, le plan et l'ADR. Tel quel, le renvoi ne peut pas être vérifié, ce qui est contraire à la règle « ne rien inventer ».
- **Correction :** coller la sortie réelle dans le journal avant de présenter la fiche. Si la commande n'a pas été exécutée, retirer l'affirmation.

**I9. `PostgresDsn` accepte des URL que l'application ne peut pas utiliser.**
- **Où :** l. 227.
- **Problème :** `PostgresDsn` accepte `postgresql://...` et `postgresql+psycopg2://...`. Avec SQLAlchemy 2.0, `postgresql://` charge par défaut le pilote psycopg2, qui ne sera pas installé. `check_config` laisserait donc passer l'URL, puis Alembic s'arrêterait avec une trace de pile, ce qui est contraire à l'esprit de l'AC-4 et à la p. 18 (« erreurs de configuration explicites »).
- **Correction :** un validateur qui exige le schéma `postgresql+psycopg`, et un test de plus : `test_config_database_url_mauvais_pilote_est_signalee`.
- **Cas voisin à documenter :** une URL bien formée avec un mauvais mot de passe passe `check_config`, puis Alembic produit une trace (sans le mot de passe). Le dire dans le runbook, ou décider que `check_config` ne teste pas la connexion.

**I10. Commit 4 trop gros.**
- **Où :** l. 251-266.
- **Problème :** le commit 4 mélange Alembic, la migration, la fixture de session, deux tests, l'entrypoint, le Dockerfile, `DATABASE_URL` dans Compose, `.env.example` et le runbook. Le passage de l'entrypoint est le plus risqué pour « démarrable » (CRLF, `set -e`, healthcheck, `start_period`) et mérite une preuve séparée.
- **Correction :** scinder.
  - 4a `chore(db): Alembic et migration de départ` : tests d'abord.
  - 4b `chore(backend): entrypoint qui vérifie la configuration et migre au démarrage` : preuve par les commandes `down -v` / `up` / `alembic current` / `run -e DATABASE_URL=pas-une-url`.

---

## Mineur

**M1. Reformulations d'AC non signalées.**
- **Où :** fiche l. 41 et l. 65.
- AC-4 : SOCLE-001 dit « un message d'une ligne », la fiche dit « une ligne par variable en défaut ».
- AC-2b : la fiche ajoute « et la base de test existe ».

Ce sont des changements d'AC, pas seulement des façons de vérifier, et ils ne portent pas la marque **[précision S3a]**. Il faut les marquer ou les signaler comme modifications proposées.

**M2. Propositions de l'agent présentées comme « précisions ».**
- **Où :** fiche l. 20-26 et l. 42, 52, 59.
- La section « Sources des exigences (et non hypothèses de l'agent) » est exacte pour les sources citées (j'ai vérifié les p. 8, 9 et 18). En revanche, les trois **[précision S3a]** (valeur jamais affichée, une seule tête, suffixe `_test` et différence avec `DATABASE_URL`) sont des propositions de l'agent, raisonnables mais qui ne viennent ni du professeur ni de SOCLE-001.
- Correction : écrire « [précision S3a, proposée par l'agent, à valider] ».
- ADR-004 l. 17 : « c'est la version du cours » est un peu fort. Le PDF (stack commune) et le cahier des charges disent « SQLAlchemy 2.0 », ce qui suffit à justifier l'option A. Écrire plutôt « libellé de la stack imposée ».

**M3. Argument inexact dans D6.**
- **Où :** ADR-004 l. 53.
- « Cela donne à la suite des droits d'administration » : la suite se connecte déjà avec `POSTGRES_USER`, qui est superutilisateur dans l'image `postgres`. L'argument valable est la séparation des responsabilités, ainsi que l'absence de création cachée.
- Correction : corriger l'argument, et noter que les tests tournent en superutilisateur (limite assumée en développement).

**M4. EA-2 : la deuxième moitié du point de vigilance humain n'est pas testée.**
- **Où :** plan l. 249.
- La relecture humaine de S2 vise aussi « à chaque création du client de test ».
- Correction :
  - étendre le sous-processus à `with TestClient(app) as c: assert c.get("/health").status_code == 200`, sans `DATABASE_URL` (vrai jusqu'à S3b) ;
  - préciser que l'environnement du sous-processus est une copie **sans** `DATABASE_URL` ni `TEST_DATABASE_URL` (le conftest les a injectées dans `os.environ`), avec `cwd` fixé sur `backend/`.

**M5. Script d'initialisation sous WSL et dans l'image.**
- **Où :** l. 210.
- R1 est exact. Le serveur temporaire d'initialisation est lancé avec `listen_addresses=''`, il n'écoute donc que le socket Unix, et `pg_isready -h 127.0.0.1` ne passe qu'avec le serveur définitif. Les deux cycles `down -v` / `up` réels prévus sont la bonne preuve.
- Pour le script lui-même : l'entrypoint de l'image **source** un `.sh` non exécutable au lieu de l'exécuter. Il fonctionne donc sans bit `x` sous WSL, mais il ne doit contenir ni `exit` ni `set -e` global qui changerait le comportement de l'entrypoint. Il doit rester lisible par l'utilisateur `postgres` (droits 644 suffisants).
- `.gitattributes` couvre déjà `*.sh eol=lf`.
- Le documenter en commentaire dans le script.

**M6. Compose.**
- **Où :** l. 214 et l. 264.
- Dans le service `backend`, reprendre la forme `${POSTGRES_PASSWORD:?...}` (comme le service `db`) pour éviter une URL silencieusement vide.
- Un `$` dans le mot de passe est lui aussi interprété par Compose : l'ajouter à l'avertissement de R7.
- `TEST_DATABASE_URL` est présente dans le conteneur d'exécution : compromis acceptable en développement, à mentionner à côté du compromis « pytest dans l'image » de S2.

**M7. Concurrence des migrations.**
- Un `docker compose run backend pytest` lancé pendant que `up` démarre le backend exécute deux `alembic upgrade head` en parallèle sur la base de l'application. Alembic ne prend aucun verrou. C'est sans effet avec `0001` vide, mais risque un échec « relation already exists » avec de vraies tables.
- Correction : le documenter dans le runbook (« attendre `healthy` »), ou prendre un `pg_advisory_lock` dans `env.py` (option facultative).

**M8. Génératrice de session.**
- **Où :** l. 242.
- Placer le `commit()` **dans** le `try`, pour qu'un échec du commit soit lui aussi suivi d'un `rollback()`.
- Utiliser `except Exception` (et non `BaseException`) pour que `GeneratorExit`, en cas de client déconnecté, passe par `finally: close()` sans commit.
- Le préciser dans le plan.

**M9. `down -v` prérequis (l. 206).**
- C'est destructif pour les données locales. Il n'y a probablement aucune donnée aujourd'hui, mais il faut le dire, et demander notre accord explicite au moment de l'exécuter (point d'arrêt 4 de CLAUDE.md).

**M10. `Base` et `naming_convention` au commit 3.**
- **Où :** l. 244.
- `Base` n'a aucun usage avant le commit 4 (`target_metadata`).
- La déplacer dans le commit 4, qui est son premier usage, par cohérence avec ADR-002 (« les couches naissent avec leur premier usage »).

**M11. Procédure « créer une migration ».**
- **Où :** l. 266.
- Le fichier est créé par `appuser`. L'UID 1000 coïncide avec celui du poste actuel, mais ce n'est pas garanti ailleurs : le noter dans le runbook.
- Le montage relatif `-v ./backend/...` avec `docker compose run` est à vérifier réellement sous Compose v2, je ne l'affirme pas.

**M12. Fichiers à mettre à jour non listés.**
- `doc/architecture/` (session, frontière transactionnelle, place d'Alembic).
- La section « Commandes du dépôt » de CLAUDE.md : prévue en S5, mais les commandes de test et de migration naissent en S3a, donc mieux vaut les y ajouter dès maintenant.
- La ligne « Risques » générale du plan (l. ~493), qui parle encore de « garde-fou du conftest signale une base absente » sans renvoyer à R2.

**M13. Écart avec la réponse au point 2 de la revue S2.**
- `PR-SOCLE-S2-review.md` l. 67 annonçait « `get_db` remplacé dans les tests ». Le plan l'abandonne et le signale (l. 195), ce qui est honnête. Il faut toutefois ajouter une ligne dans le journal qui relie les deux.
- Vérifier aussi que S3b (l. 337 : `get_db` remplacé pour le test du 503) reste cohérent : ce remplacement-là demeure, mais pour une autre raison.

---

## Réponses directes aux 7 questions

1. **Preuves des AC.**
   - AC-4 : bien couvert, sous réserve de I9.
   - AC-9 : couvert, mais l'assertion est faible (I6).
   - AC-10 : seule la fonction est testée, pas le mécanisme (I1, I2).
   - AC-2b : commandes, acceptable pour de l'infrastructure.
   - EA-1 : solide sur la vraie base, mais la fermeture et le passage par FastAPI ne sont pas couverts (I4, I5).
   - EA-2 : régression utile mais partielle (M4).
   - Aucun mock de ce qu'on vérifie.
2. **Ciblage de la base de test.** L'idée de remplacer l'environnement est bonne, mais les caches la rendent contournable (C2). L'ordre d'import est correct tant que `app.main` ne lit rien à l'import. Il faut gérer les sous-processus explicitement (M4).
3. **Ordre des commits.** Le commit 1 est impossible à exécuter (C1). Le commit 4 est trop gros (I10). Les autres respectent « test d'abord ».
4. **R1.** Exact, et la parade est correcte (M5).
5. **Écarts avec le plan validé.** Ils sont signalés honnêtement. Deux formulations restent inexactes : D5 / « relue avant application » (I3) et l'argument de D6 (M3).
6. **Propositions présentées comme exigences.** Pas d'abus grave, mais les « précisions S3a » sont des propositions de l'agent à présenter comme telles (M2). D1 est correctement laissé à l'équipe. La question I3 (b) relève aussi de l'équipe.
7. **Risques oubliés.**
   - `fileConfig` et la journalisation, `NullPool`, `ResourceWarning` avec `filterwarnings=error` : I7.
   - Mot de passe masqué par `str(url)` : I7.
   - Script d'initialisation sourcé : M5.
   - Concurrence des migrations : M7.
   - Trace du journal absente : I8.
   - Aucun secret dans les documents relus : `.env.example` ne contient que des valeurs de démonstration.

---

## Suites données (par l'agent, avant notre validation)

| Point | Suite |
|---|---|
| C1 | **Erreur de l'agent.** `sqlalchemy` est installée dès le commit 1 (justifiée dans son message) ; `psycopg` reste au commit 3. |
| C2 | **Erreur de l'agent.** Fixture autouse qui vide les caches avant et après chaque test de `test_config.py` ; les tests de `Settings` construisent `Settings()` directement ; la fixture `engine` repasse `engine.url` au garde-fou. Écrit dans le plan. |
| I1 | Deux tests ajoutés : `test_la_session_de_l_application_vise_la_base_de_test` et `test_la_suite_refuse_une_base_qui_n_est_pas_de_test` (sous-processus pytest). |
| I2 | Cas du garde-fou revus : URL identiques finissant par `_test`, comparaison hôte + port + base, `DATABASE_URL` absente, URL sans base, URL illisible. |
| I3 | **Soumis à notre décision** (option b recommandée par l'agent). En attendant, l'ADR-004 et le plan décrivent honnêtement la situation de chaque option. |
| I4 | `autoflush` laissé à sa valeur par défaut ; règle « le repository fait `flush()` » consignée dans le plan et l'architecture ; test à travers une petite application FastAPI locale (insertion validée, `HTTPException` annulée). Le moment d'exécution du code après `yield` dans FastAPI 0.168.1 sera constaté par ce test, pas supposé. |
| I5 | `engine.pool.checkedout() == 0` et exception témoin identique. |
| I6 | Assertions après `downgrade base` (aucune table hors `alembic_version`, version vide), `upgrade head` dans un `finally`, `DROP TABLE IF EXISTS` au début de `table_temoin`, limite du test avec une `0001` vide dite dans la fiche. |
| I7 | `%(here)s`, chemin absolu de `alembic.ini`, `configure_logger`, `render_as_string(hide_password=False)` et `%` doublé, `NullPool`, un seul assistant `alembic_config_pour(url)` utilisé par la fixture et par le test. Les points « à vérifier » le seront à l'implémentation. |
| I8 | **Erreur de l'agent.** La commande avait été exécutée mais sa sortie n'était pas consignée. Elle est maintenant collée dans le journal (entrée du 2026-12-16). |
| I9 | Validateur qui exige `postgresql+psycopg` ; test `test_config_database_url_mauvais_pilote_est_signalee`. Mauvais mot de passe : `check_config` ne teste pas la connexion (choix de l'agent), le cas est documenté dans le runbook. |
| I10 | Commit 4 scindé en 4a (Alembic) et 4b (entrypoint). |
| M1, M2 | Reformulations et précisions marquées « proposée par l'agent, à valider » ; formulation de l'ADR corrigée. |
| M3 | Argument de D6 corrigé ; tests en superutilisateur notés comme limite. |
| M4 | Sous-processus étendu au `TestClient` ; environnement sans `DATABASE_URL` ni `TEST_DATABASE_URL`, `cwd` fixé. |
| M5 | Commentaire dans le script ; ni `exit` ni `set -e` global. |
| M6 | Forme `:?` dans le service `backend` ; `$` ajouté à R7 ; compromis `TEST_DATABASE_URL` noté. |
| M7 | Runbook : attendre `healthy` avant `run`. Le verrou consultatif est noté comme option facultative, non retenue. Avec l'option b de I3, le risque disparaît pour `pytest`. |
| M8 | `commit()` dans le `try`, `except Exception`, `finally: close()`. |
| M9 | `down -v` présenté comme action destructive : notre accord sera demandé au moment de l'exécuter. |
| M10 | `Base` déplacée au commit 4a. |
| M11 | UID noté dans le runbook ; montage relatif à vérifier réellement à l'implémentation. |
| M12 | `doc/architecture/backend-donnees.md`, section « Commandes du dépôt » de CLAUDE.md (dès S3a) et ligne de risque générale ajoutés au plan. |
| M13 | Ligne ajoutée au journal ; S3b inchangée : le remplacement de `get_db` y reste, pour simuler une base injoignable. |

---

## Relecture humaine — 2026-12-16

Texte de notre relecture, recopié tel quel depuis le prompt envoyé à l'agent :

> La relecture humaine de S3a et S3b est favorable à l'architecture générale.
>
> Je confirme les choix suivants :
> - D1 : SQLAlchemy 2.0.59.
> - D7 : option b, migrations uniquement lorsque l'entrypoint lance uvicorn.
> - D2 à D6 : choix proposés acceptés, sous réserve des vérifications prévues.
>
> Avant toute implémentation, corrige les points suivants dans la fiche et le plan :
>
> 1. EA-2 : le test `test_import_de_l_application_sans_configuration` ne doit plus appeler `/health` après S3b, puisque cette route dépendra de la base. Il doit uniquement vérifier l'import de l'application sans configuration.
> 2. AC-4 : corriger le décompte des tests de configuration : six tests sont décrits, et non cinq.
> 3. Sécurité Alembic : appliquer le garde-fou de base de test directement dans `alembic_config_pour(url)` avant toute opération de migration.
> 4. AC-2b : ajouter une preuve vérifiant que la base applicative recréée est vide de tables métier.
> 5. Script PostgreSQL : vérifier le comportement réel de l'entrypoint selon que le script d'initialisation est exécuté ou sourcé. Ne pas dépendre des permissions WSL.
>
> Ne commence pas encore l'implémentation.

### Suites données (par l'agent)

| Correction | Suite |
|---|---|
| 1 | EA-2 réduit à l'import seul (code 0, sortie d'erreur vide), dans la fiche et le plan. La suite donnée au point M4 du reviewer est donc remplacée pour sa partie `TestClient`. |
| 2 | **Erreur de l'agent (décompte).** « 6 tests de `test_config.py` (5 cas d'erreur et 1 nominal) » dans le plan ; le test nominal est ajouté à la ligne AC-4 de la fiche, où il manquait. |
| 3 | `alembic_config_pour(url)` appelle le garde-fou complet avant de construire la `Config` ; test `test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test` (2 cas) ajouté ; ADR-004 (D6) mis à jour. |
| 4 | AC-2b : table témoin créée avant `down -v`, puis `\dt` sur la base de l'application, qui ne doit lister que `alembic_version`. |
| 5 | Code de l'image lu, puis vérification réelle dans des conteneurs jetables (journal). Un `.sh` est exécuté ou sourcé selon son bit exécutable, donc selon les permissions de l'hôte. **Le script devient un `.sql`** (`\getenv`), passé à `psql` quels que soient ses droits, et vérifié en modes 644 et 755. La suite donnée au point M5 du reviewer est remplacée. |
