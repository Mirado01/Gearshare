# PR SOCLE S3b — `/health` vérifie la base : description et revue

## Description de la PR (rédigée par l'agent)

- **Branche :** `chore/socle-s3b-health-db`, partie de `main` (`96823de`). Pas de dépôt distant : la « PR » est cette branche, accompagnée de ce document. La fusion est faite par nous.
- **Fiche :** [SOCLE-S3b](../features/SOCLE-S3b-sante-base.md). **Plan :** section S3b de [PLAN-SOCLE-001](../implementation-plans/PLAN-SOCLE-001.md). **Critique du plan :** [PLAN-SOCLE-S3b-review.md](PLAN-SOCLE-S3b-review.md).
- **Commits relus** (5 au-dessus de `main`) :

| Commit | Objet |
|---|---|
| `895602b` | docs : fiche, plan S3b validé, ADR-004 complété, critique du reviewer |
| `ea8f97a` | feat(backend) : attente de connexion à la base bornée à 2 s (S3b-D3) |
| `bafc66d` | feat(backend) : `/health` vérifie la base (503 si injoignable) |
| `f4fdfc9` | docs : statut 503 pour une dépendance indisponible (CLAUDE.md) |
| `8328063` | docs : runbook, architecture et ADR-004 après S3b |

- **AC couverts :** AC-6 complet, AC-7, AC-8 complété, EA-3, et les critères complémentaires d'AC-7 que nous avons approuvés. V-S3b-1 est vérifié par des commandes.
- **Vérifications de l'agent** (détail dans `doc/agent/journal.md`) :
  - `44 passed`, dans deux ordres de fichiers ;
  - pile réelle : 200, puis 503 après `stop db`, `unhealthy` environ 52 s plus tard, puis 200 et `healthy` après `start db`, sans redémarrer le backend.
- **Hors périmètre :** base figée (R3), journalisation détaillée, frontend (S4).

## Revue du reviewer (2026-12-16, texte recopié tel quel)

Sous-agent `reviewer`, lancé sur le diff complet `main...HEAD` à notre demande. C'est une critique automatisée, pas une revue par un pair.

# Revue indépendante du diff S3b complet (`main...HEAD`, 5 commits)

**Périmètre :** j'ai relu `git diff main...HEAD` en entier, soit 18 fichiers, suppressions comprises. J'ai aussi relu le message de chaque commit, puis confronté le diff à la fiche S3b, à la section S3b du plan, à la revue du plan, à ADR-004, au runbook, au document d'architecture, au journal et au texte du cours.

**Règle respectée :** je n'ai modifié aucun fichier du dépôt. Je n'ai lancé ni `stop`, ni `pause`, ni `down`, ni aucune commande git qui change l'état. Les copies mutées et les sondes sont dans `/tmp/claude-1000/s/423613537055/scratchpad/` (`mut1`, `mut2`, `mut3`, `sonde503`).

## Ce que j'ai vérifié par exécution

| Vérification | Résultat réel |
|---|---|
| `docker compose run --build --rm backend pytest -v` | `44 passed in 8.52s` |
| Ordre des fichiers modifié (repository, health, migrations, db, architecture) | `23 passed in 4.85s` |
| 503 lancé avant 200 (`test_health.py`) | `2 passed`, sans fuite de la surcharge de `get_db` |
| Pile réelle | `curl /health` → `200 {"status":"ok","database":"ok"}` ; `docker compose ps` : backend et db `healthy` |
| Mutation 1 : `connect_timeout` retiré de `creer_engine` | `FAILED ... connexion toujours en attente après 15 s` (`1 failed in 15.21s`). Le rouge du journal (15,27 s) est plausible : je l'ai reproduit. |
| Mutation 2 : `session.rollback()` remplacé par `pass` | Seul `test_depot_annule_la_transaction_si_la_connexion_est_coupee` échoue (`PendingRollbackError`). Cela confirme EA-3 et le rouge 3 du journal. |
| Mutation 3 : `except Exception` au lieu de `except OperationalError` | `test_depot_ne_masque_pas_une_erreur_qui_n_est_pas_une_indisponibilite` échoue. S3b-D4 est bien protégée. |
| Code source de psycopg 3.3.10 dans l'image | `_DEFAULT_CONNECT_TIMEOUT = 130` et minimum de 2 s confirmés. Le délai s'applique **à chaque tentative** de la boucle `for attempt in attempts` (`connection.py`, environ l. 99-120). |
| Sonde `sonde503` : route `SessionDep` ordinaire, qui ne capte pas l'erreur, base injoignable | `500 Internal Server Error` (voir I1) |
| `git diff --check main...HEAD` ; `git status` | Aucune erreur ; working tree propre |

## Ce que je n'ai fait que lire (non vérifiable sans `stop db`, interdit ici)

- Les observations sur la pile réelle du journal :
  - 503 en environ 10 ms ;
  - `unhealthy` environ 52 s après l'arrêt ;
  - `healthy` environ 4 s après le retour de `db`, sans redémarrage.
- Elles sont cohérentes avec la configuration : intervalle 10 s, 5 essais, et `urllib` échoue sur un 503. Je ne les ai pas reproduites.
- Les rouges 1 et 2 du commit 2 (`ModuleNotFoundError`, puis `3 failed, 2 passed`) : plausibles à la lecture, non reproduits.

---

## Critique

Aucun défaut critique. Aucun cas où une erreur serait masquée, aucun secret, aucune règle métier dans le router ou le frontend, aucune migration ajoutée, aucune nouvelle dépendance.

## Important

**I1. La nouvelle règle de CLAUDE.md promet plus que ce que le code garantit, et aucune suite n'est tracée.** (`CLAUDE.md:37` ; `backend/app/main.py`)

- **Constat :** la règle est générale : « Jamais de 500 … ni pour une dépendance indisponible ». Or seul `/health` traite `OperationalError`, et il n'existe aucun gestionnaire global d'exception.
- **Scénario d'échec, vérifié par la sonde `sonde503` :** dès F1, une route métier qui lit la base pendant que `db` est arrêtée renvoie `500 Internal Server Error`. Elle enfreint alors la règle qui vient d'être ajoutée.
- **Aujourd'hui :** aucune route ne l'enfreint. `/health` est la seule route qui touche la base.
- **Ce qui manque :** ni la fiche (§ 6), ni le plan, ni ADR-004, ni le runbook ne signalent cette conséquence.
- **Correction proposée** (au choix, décision humaine, car elle touche une règle du projet) :
  - **(a)** noter dans ADR-004 et dans le plan, section S4/F1, qu'un gestionnaire global `OperationalError` → 503 au corps fixe devra arriver avec la première route métier, avec son test ;
  - **(b)** préciser la règle dans CLAUDE.md.
- Ne pas l'ajouter maintenant sans validation : ce serait hors du périmètre S3b.

**I2. L'assertion du seul test du critère « délai TCP borné » est faible.** (`backend/tests/test_db.py:205-223`)

- **Constat :** le test vérifie seulement que la connexion échoue en `OperationalError` en moins de 5 s. Il ne vérifie pas que l'échec vient du délai.
- **Scénario d'échec :** sur un poste ou en CI où `192.0.2.1` est refusée tout de suite (« Network unreachable », ICMP), le test passe en 0,0x s, même si `connect_timeout` est retiré : faux vert.
- **Ce que j'ai constaté :** sur ce poste, la mutation 1 prouve que le test détecte la régression. Ce n'est donc vrai qu'ici.
- **Traçabilité :** le plan, commit 1, signale cette limite, mais ni la docstring du test ni le runbook ne la reprennent.
- **Correction proposée** (une ligne dans le sous-processus) :
  - afficher `type(e.orig).__name__` et vérifier qu'il vaut `ConnectionTimeout` ;
  - et/ou vérifier une durée comprise entre 1,5 et 5 s.
- Sur un réseau qui refuse l'adresse, le test échouera alors de façon explicite au lieu de passer sans rien prouver.

**I3. Le plan validé ne décrit pas ce qui a été fait, et le bloc « ✅ S3b réalisée » manque.** (`doc/implementation-plans/PLAN-SOCLE-001.md`, section S3b)

- **Écarts entre le plan et la réalité :**
  - **Commit 1 :** le plan décrit un test qui appelle `creer_engine(...)` directement, un rouge `ImportError` et une étape intermédiaire non commitée. Le test réel passe par `get_engine()` avec `DATABASE_URL`, et le rouge est un blocage de 15 s. L'écart est justifié, et même meilleur, mais il n'est tracé que dans le journal.
  - **Titre du commit 3 :** le plan prévoit « runbook, architecture, plan et journal » ; le commit réel s'intitule « runbook, architecture et ADR-004 ».
  - **Commit 2 :** le test supplémentaire D4 et la vérification « aucun détail interne » ne figurent pas dans le plan.
  - **Après la revue :** le plan prévoit `PR-SOCLE-S3b-review.md` et des commits `fix:`. C'est normal, cela reste à faire.
- **Pourquoi c'est gênant :** un enseignant qui lit le plan seul voit une démarche différente de la démarche réelle.
- **Correction proposée :** un petit commit `docs:` qui ajoute le bloc « ✅ S3b réalisée », avec :
  - les écarts : test du commit 1 par `get_engine`, test D4 ajouté, titre du commit 3 ;
  - les hashes ;
  - le renvoi au journal.
- **Gravité :** pas bloquant pour la fusion si c'est fait avant ou juste après, avec votre accord. Le journal mentionne déjà l'omission comme volontaire.

## Mineur

**m1. Raisonnement inexact sur le timeout du healthcheck.** (fiche § 7, « Pourquoi 2 s » ; reprise implicite dans ADR-004)

- La fiche dit que « 2 s restent sous le `timeout: 3s` du healthcheck Docker ».
- Or la commande du healthcheck a elle-même `urlopen(..., timeout=2)` (`docker-compose.yml`). Avec une adresse muette, `urllib` abandonne vers 2 s, au moment où le 503 arrive (2,0x s).
- Le résultat reste `unhealthy`, ce qui est conforme à D6, mais par expiration de `urllib` et non par le 503.
- **Correction :** corriger la phrase.

**m2. Le délai de 2 s s'applique à chaque adresse résolue, pas une seule fois.** (`backend/app/db.py:21-25` ; ADR-004, limites de D3 ; runbook)

- psycopg fait une tentative par adresse résolue, avec le délai complet à chaque fois.
- Si `db` résout vers plusieurs adresses (IPv4 et IPv6, réseau Compose avec IPv6), l'attente vaut 2 s × N. Ce n'est pas le cas ici.
- **Correction :** ajouter cette limite à côté de « DNS » et « base figée ».

**m3. `rollback()` dans un repository, non signalé dans `db.py`.** (`backend/app/repositories/health.py:19` ; docstring de `backend/app/db.py:4-7`)

- La docstring de `db.py` décrit `get_db` comme seule frontière transactionnelle, et les repositories comme limités à `flush()`.
- Le `rollback()` du repository de santé est justifié (EA-3, testé), mais il annule toute l'unité de travail de la requête. Une future route qui écrirait puis appellerait cette fonction perdrait ses écritures en silence, alors que `get_db` validerait ensuite sans erreur. Dans ce cas, la connexion est de toute façon perdue.
- **Correction :** mentionner l'exception dans la docstring de `db.py`. Variante : faire porter la vérification par une connexion dédiée plutôt que par la session de la requête.

**m4. S3b-D2 (exception aux couches) est absente d'ADR-004.**

- C'est une exception à une règle d'architecture de CLAUDE.md. Elle n'est tracée que dans le plan, la fiche, le runbook, l'architecture et la docstring du router.
- **Correction :** une ligne dans le complément S3b d'ADR-004, ou un renvoi depuis ADR-001.

**m5. Aucune trace côté serveur de la cause d'un 503.**

- Une erreur d'authentification ou une base absente, survenue pendant le fonctionnement, donne le même 503 qu'une base arrêtée. Seul le journal d'accès d'uvicorn montre le code.
- C'est déclaré hors périmètre (fiche § 6) : je le signale seulement pour le diagnostic, qui deviendra utile en F1.
- **Proposition facultative :** `logger.warning` avec le type de l'exception, jamais renvoyé au client.

**m6. Commentaire Compose non mis à jour.** (`docker-compose.yml`, healthcheck du backend)

- Le commentaire dit toujours « Sain = GET /health répond 2xx », sans préciser que cela inclut désormais la base.
- Ce n'est pas faux. La consigne « aucune configuration modifiée » l'explique.

**m7. Assertions `"sonde" not in response.text` et `"127.0.0.1" not in response.text` redondantes.** (`backend/tests/test_health.py:55-56`)

- L'égalité exacte du corps les implique déjà.
- Elles sont sans danger et utiles comme documentation du critère complémentaire. Rien à changer.

---

## Régressions sur S1, S2 et S3a

Je n'en ai constaté aucune.

| Point | Constat |
|---|---|
| `SessionDep` (`scope="function"`) | Utilisé par la route |
| Test d'architecture m2 | Passe ; `get_db` n'apparaît hors de `db.py` que dans les tests |
| Frontière transactionnelle | `test_echec_du_commit_ne_renvoie_pas_de_succes` passe ; la surcharge de test garde `session_scope` |
| Garde-fou de la base de test | Renforcé : `client` dépend de `engine`. L'URL de l'engine ne contient pas `connect_args`, donc la comparaison d'URL n'est pas affectée. |
| EA-2 | `test_import_de_l_application_sans_configuration` et `test_creation_du_client_de_test_sans_configuration` passent ; `creer_engine` n'est appelée qu'au premier besoin |
| Migrations | Aller-retour et tête unique passent ; aucune migration ajoutée |
| Healthcheck | `healthy` sur la pile actuelle |
| Isolation des tests | Ordres différents : vert ; `pop(get_db, None)` dans un `finally` |

## Écarts aux exigences et aux décisions humaines

- **D1 :** CLAUDE.md reprend exactement le texte de votre message. Une seule ligne modifiée, dans un commit séparé : conforme. La limite est I1.
- **D3 :** les limites (DNS, base figée, pas de durée maximale absolue) sont écrites dans le code, la fiche, ADR-004, le runbook et l'architecture : conforme. Il manque la nuance « par adresse » (m2).
- **D6 :** conforme. La consigne pour S4 est reportée dans le plan, le runbook et ADR-004.
- **Critères complémentaires d'AC-7 :** ils sont présentés comme distincts des exigences du professeur, et le délai est limité à la tentative TCP : conforme. La faiblesse est le test (I2).
- **R3 :** hors périmètre, documenté, sans mécanisme ajouté ; `unpause` est marqué « non exécutée » : conforme.
- **Cours :** les citations vérifiées dans le texte extrait sont exactes :
  - p. 4 : le tableau des statuts ne contient pas 503 ;
  - p. 5, §2.7 : « ne pas laisser une absence de ressource devenir une erreur 500 » ;
  - p. 6, §3.6 : ne pas mocker ce que l'on vérifie ;
  - p. 9, §5.3 : couches ;
  - p. 18 : « erreur de dépendance » et « prévoir les healthchecks et l'ordre de disponibilité des dépendances ».
  L'extension au 503 est bien présentée comme notre décision, pas comme une consigne du cours.
- **TDD :** chaque AC a un test capable d'échouer.
  - AC-6, AC-7 et AC-8 sont réécrits ou ajoutés avant le code ; leurs rouges sont plausibles.
  - EA-3 a un rouge reproduit par moi.
  - Le test D4 est honnêtement présenté comme un garde-fou, pas comme un test d'abord en échec, avec une contre-épreuve tracée.
- **Pas de mock** de ce qui est vérifié : vraie connexion refusée, vrai `pg_terminate_backend`.

## Documentation et traçabilité

- **Observations ponctuelles :** elles sont présentées comme telles (« observé une fois, sur notre poste », « pas une garantie ») dans le runbook et ADR-004. Les chiffres concordent entre journal, runbook et ADR (10 ms, 52 s, 4 s, 5 s, 2,07 s, 44 tests).
- **Propositions de l'agent :** D3, D4, D5 et les critères complémentaires sont identifiés comme propositions de l'agent, distinctes des décisions humaines.
- **Journal :** il est fidèle aux sorties que j'ai pu reproduire. Les erreurs de l'agent y sont notées, par exemple l'intitulé « Fil d'Alembic » et l'assertion du script. Le journal note aussi que `doc/decisions/` n'existe pas.
- **Incohérences restantes :** le plan (I3) et la phrase sur le timeout du healthcheck (m1).

## Ce qui manque

- Le bloc « ✅ S3b réalisée » du plan (I3). Il est gênant pour la lisibilité de la démarche, pas pour le fonctionnement.
- `doc/reviews/PR-SOCLE-S3b-review.md` : à créer à partir de cette revue, comme le prévoit le plan.
- La suite de I1 (gestionnaire global pour F1) n'est tracée nulle part.

## Verdict (la décision reste humaine)

Le code et les tests de S3b sont corrects, vérifiés par exécution et par trois mutations. Ils ne causent aucune régression sur S1, S2 et S3a.

Je ne vois aucun obstacle critique à la fusion. Je recommande de traiter d'abord, avec votre accord :

- **I2 :** renforcer l'assertion sur `ConnectionTimeout`, en un petit commit `test:` ou `fix:` ;
- **I3 :** ajouter le bloc « réalisé » au plan ;
- **I1 :** tracer la suite pour F1, ou préciser la règle de CLAUDE.md.

Les mineurs peuvent suivre ou être notés comme dette documentée.

## Fichiers concernés (chemins absolus)

- `/home/mirado/Projets/GearShare/CLAUDE.md`
- `/home/mirado/Projets/GearShare/backend/app/db.py`
- `/home/mirado/Projets/GearShare/backend/app/repositories/health.py`
- `/home/mirado/Projets/GearShare/backend/app/routers/health.py`
- `/home/mirado/Projets/GearShare/backend/app/main.py`
- `/home/mirado/Projets/GearShare/backend/tests/test_db.py`
- `/home/mirado/Projets/GearShare/backend/tests/test_health.py`
- `/home/mirado/Projets/GearShare/docker-compose.yml`
- `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-SOCLE-001.md`
- `/home/mirado/Projets/GearShare/doc/features/SOCLE-S3b-sante-base.md`
- `/home/mirado/Projets/GearShare/doc/adr/ADR-004-acces-aux-donnees-et-migrations.md`
- Sonde I1 : `/tmp/claude-1000/s/423613537055/scratchpad/sonde503/sonde.py`
- Copies mutées : `/tmp/claude-1000/s/423613537055/scratchpad/mut1`, `/tmp/claude-1000/s/423613537055/scratchpad/mut2`, `/tmp/claude-1000/s/423613537055/scratchpad/mut3`

---

## Décisions humaines sur la revue (2026-12-16, message recopié tel quel)

> La revue complète S3b est reçue. Voici mes décisions humaines :
>
> I1 : option A. Conserver la règle actuelle de CLAUDE.md. Documenter dans le plan et ADR-004 qu'un gestionnaire global OperationalError → 503, avec corps fixe et test dédié, devra être implémenté avec la première route métier de F1. Ne pas l'implémenter maintenant.
>
> I2 : à corriger dans un commit dédié. Renforcer le test pour vérifier explicitement que l'erreur est bien un ConnectionTimeout. Inspecte la structure réelle de l'exception psycopg et choisis une assertion robuste. Ne rends pas le test artificiellement vert avec une simple mesure de durée. Reproduis le rouge si possible, puis le vert.
>
> I3 : à corriger dans un commit documentaire ultérieur. Ajouter le bloc « S3b réalisée » au plan, avec les écarts réels, les hashes et le renvoi au journal.
>
> Points mineurs :
> - m1 : corriger l'explication du timeout du healthcheck.
> - m2 : préciser que le délai s'applique à chaque adresse résolue.
> - m3 : documenter l'exception de rollback() dans db.py.
> - m4 : tracer l'exception architecturale dans ADR-004.
> - m5 : reporter la journalisation détaillée à F1 et la noter comme dette.
> - m6 : actualiser le commentaire du healthcheck dans docker-compose.yml.
> - m7 : ne rien changer.
>
> Première étape uniquement :
> 1. Enregistre fidèlement la revue complète dans doc/reviews/PR-SOCLE-S3b-review.md.
> 2. Mets à jour le journal avec mes décisions.
> 3. Ne corrige encore aucun des points I2, I3 ou mineurs.
> 4. Ne modifie pas le code, les tests, CLAUDE.md ou la configuration.
> 5. Vérifie le diff et arrête-toi.
>
> Présente-moi les fichiers modifiés et le diff pour validation humaine. Ne commence pas la correction I2 sans mon accord.

## Suites données

| Point | Décision humaine | État |
|---|---|---|
| I1 | Option A : règle de CLAUDE.md conservée ; gestionnaire global `OperationalError` → 503 (corps fixe, test dédié) à tracer dans le plan et ADR-004, implémenté avec la première route métier de F1 | À documenter, non fait |
| I2 | Commit dédié : assertion explicite `ConnectionTimeout` (structure réelle de l'exception psycopg), rouge puis vert ; pas une simple mesure de durée | En attente de notre accord pour commencer |
| I3 | Commit documentaire : bloc « S3b réalisée » dans le plan (écarts, hashes, journal) | Non fait |
| m1 | Corriger l'explication du timeout du healthcheck | Non fait |
| m2 | Préciser « par adresse résolue » | Non fait |
| m3 | Documenter l'exception de `rollback()` dans `db.py` | Non fait |
| m4 | Tracer l'exception architecturale (S3b-D2) dans ADR-004 | Non fait |
| m5 | Journalisation détaillée reportée à F1, notée comme dette | Non fait |
| m6 | Actualiser le commentaire du healthcheck dans `docker-compose.yml` | Non fait |
| m7 | Aucun changement | Clos |

## Relecture humaine

*À compléter par nous.*
