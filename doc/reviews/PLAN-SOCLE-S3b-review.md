# Critique du plan S3b (fiche SOCLE-S3b et section S3b de PLAN-SOCLE-001)

- **Date :** 2026-12-16.
- **Relecteur :** sous-agent `reviewer` (critique automatisée, pas une revue par un pair), lancé par l'agent à notre demande (prompt dans `doc/agent/prompts/2026-12-16-s3b-preparation.md`).
- **Objet :** versions non commitées de `doc/features/SOCLE-S3b-sante-base.md` et de la section S3b de `doc/implementation-plans/PLAN-SOCLE-001.md`, sur la branche `chore/socle-s3b-health-db`.
- **Les numéros de ligne** cités renvoient à la version relue, avant l'intégration des remarques.

## Critique du reviewer (texte recopié tel quel)

# Critique indépendante : fiche SOCLE-S3b et plan S3b (avant validation humaine)

**Relecteur :** sous-agent `reviewer`, le 2026-12-16. C'est une critique automatisée, pas une revue par un pair.

**Fichiers relus :**
- `/home/mirado/Projets/GearShare/doc/features/SOCLE-S3b-sante-base.md`
- `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-SOCLE-001.md`, lignes 399-514 et 628-640, plus le diff avec `main`
- les sources demandées et le code actuel

Je n'ai modifié aucun fichier du dépôt et lancé aucune commande Git qui change l'état. `git status` est identique avant et après ma relecture.

## Ce que j'ai vérifié en exécutant des commandes

J'ai écrit et lancé ma propre sonde : `/tmp/claude-1000/s/423613537055/scratchpad/revue_s3b/sonde_revue.py`. Elle a tourné par `docker compose run --rm --no-deps -T -e PYTHONPATH=/app -v ...:/sonde:ro backend python -W error ...`.

Versions constatées dans le conteneur : psycopg 3.3.10, SQLAlchemy 2.0.59, FastAPI 0.168.1, Starlette 1.10.0, anyio 4.16.0.

Sorties réelles :

```
B override generateur: 503 {'ok': False} 0.01s ['override: debut', ('route', 'Session'), 'override: fin']
B override lambda: exception AttributeError 'generator' object has no attribute 'execute'
C rollback=False: commit LEVE PendingRollbackError
C rollback=True: commit OK, in_transaction=False
D 127.0.0.1:1/x_test 0.00s OperationalError
D 192.0.2.1:5432/x_test 2.00s ConnectionTimeout
```

- **B : surcharge de `get_db` sur une route `SessionDep`.** Cela fonctionne quand la surcharge est une fonction génératrice. La fin de la surcharge s'exécute bien. Le 503 arrive en 0,01 s.
- **C : connexion coupée après `BEGIN`.** J'ai coupé la connexion par `pg_terminate_backend` sur la base `_test`.
  - Sans `rollback()`, le `commit()` lève `PendingRollbackError`.
  - Avec `rollback()`, tout se passe bien.
- **D : délais.** `127.0.0.1:1` est refusé immédiatement. `192.0.2.1` avec `connect_timeout=2` échoue en 2,00 s (`ConnectionTimeout`). Cela confirme la sonde de l'agent : 2,08 s, sans script conservé pour cette adresse.

J'ai aussi lu le code source de psycopg 3.3.10 dans le conteneur :
- **Résolution du nom d'hôte :** `conninfo_attempts` appelle `_resolve_hostnames` (`socket.getaddrinfo`) **avant** les tentatives de connexion. Elle n'est donc pas couverte par `connect_timeout`.
- **Délai par défaut :** `_DEFAULT_CONNECT_TIMEOUT = 130`.
- **Délai minimal :** psycopg impose 2 s au minimum (`elif timeout < 2: timeout = 2`).

Le reste a été vérifié **par lecture** seulement.

---

## Critique

Aucun point bloquant.

---

## Important

### I1. Le `rollback()` du repository n'a aucun test capable d'échouer
**Où :** `PLAN-SOCLE-001.md:468`, fiche EA-3 (ligne 67), table de la fiche (ligne 79).

**Problème :**
- EA-3 affirme que le repository « annule la transaction (`rollback()`) ».
- Or le seul test prévu, `test_depot_signale_une_base_injoignable_sans_exception`, porte sur `127.0.0.1:1` : la connexion est impossible dès le départ.
- La sonde de l'agent (ligne 434) et ma sonde C montrent que, dans ce cas, `commit()` réussit **sans** `rollback()`, avec `in_transaction()` à `False`.
- Le test passerait donc avec ou sans la ligne `rollback()`. Elle n'a pas de rouge possible : c'est contraire à la règle « test avant le code » et à un AC « relié à un test ».

**Correction proposée :** ajouter un test réel, vérifié par ma sonde C :
- *Given* une session sur la base de test qui a déjà exécuté `SELECT pg_backend_pid()` ;
- *And* cette connexion est coupée par `pg_terminate_backend` depuis une autre connexion ;
- *When* on appelle `database_is_reachable(session)` ;
- *Then* la fonction renvoie `False`, puis `session.commit()` ne lève rien.

Sans `rollback()`, on obtient le rouge `PendingRollbackError`. Il faut aussi dire honnêtement dans la fiche que, pour `/health`, ce cas est rare : la session est neuve et `pool_pre_ping` a validé la connexion juste avant. Le `rollback()` reste justifié parce que la fonction est générique.

### I2. « `connect_timeout=2` borne le pire cas » est inexact pour la résolution DNS
**Où :** fiche ligne 122 (« `/health` répond 503 en environ 2 s dans tous les cas de connexion impossible ») et plan ligne 507 (S3b-R1, parade « `connect_timeout=2` borne le pire cas »).

**Problème :**
- psycopg 3.3 résout le nom (`db`) par `socket.getaddrinfo` avant ses tentatives, et le délai ne s'applique pas à cette étape (code source lu, voir plus haut).
- Or le cas `stop db` est justement un échec de résolution DNS. Si le DNS embarqué de Docker transmet la requête à un résolveur lent (WSL, machine hors ligne, domaines de recherche), la durée ne dépend plus de `connect_timeout`.
- Les 0,03 s de la sonde concernent `hote-inexistant.invalid`, pas `db` avec le conteneur arrêté.

**Correction proposée :**
- reformuler : « borne l'attente de connexion TCP, pas la résolution DNS » ;
- dans R1, remplacer la parade par « mesure réelle avec `stop db` » ;
- noter la durée constatée dans le journal.

### I3. Le passage `unhealthy` du backend est une décision encore ouverte, présentée comme acquise
**Où :** fiche lignes 54-55 (« confirme aussi le passage `unhealthy` voulu ») et plan ligne 479.

**Problème :**
- La revue PR S2 (point 8) demandait de « le décider explicitement ».
- La revue PR S3a (« Points restant à surveiller », point 4) écrit qu'il « reste à confirmer ».
- La fiche et le plan le traitent comme un résultat que les commandes vont constater. Or une commande ne remplace pas une décision humaine.
- La décision a des conséquences :
  - Docker ne redémarre pas un conteneur `unhealthy` ;
  - si le frontend attend un backend sain en S4, une base en panne au démarrage bloque aussi le frontend, ce qui rend AC-12 difficile à montrer.

**Correction proposée :**
- ajouter une ligne S3b-D6 « backend `unhealthy` quand la base est indisponible », avec le statut « à confirmer par nous » ;
- y rappeler la conséquence pour S4 (déjà écrite à la ligne 421).

### I4. La citation du cours est élargie au-delà du texte
**Où :** fiche ligne 21 et plan ligne 411 : « ne pas laisser une erreur devenir une 500 (séance 1, §2.7, p. 5) ».

**Problème :**
- Le texte de la p. 5 dit : « ne pas laisser une **absence de ressource** devenir une erreur 500 ».
- La règle « base injoignable → 503, jamais 500 » vient d'AC-7 (SOCLE-001, que nous avons validée), pas du cours. Le cours ne cite 503 nulle part (tableau p. 4 vérifié).
- Présenter notre extension comme la règle du professeur contredit CLAUDE.md : « ne présente jamais une proposition à toi comme une exigence du professeur ».

**Correction proposée :** citer exactement le cours, puis préciser : « nous l'étendons à une dépendance indisponible (AC-7, décision S3b-D1) ».

---

## Mineur

### m1. Forme exacte de la surcharge de `get_db`
**Où :** plan ligne 464 (« `dependency_overrides[get_db]` = générateur `session_scope(...)` »).

La phrase est ambiguë. Avec `lambda: session_scope(fab)`, FastAPI injecte un objet générateur au lieu d'une session : ma sonde B obtient `AttributeError: 'generator' object has no attribute 'execute'`.

**Correction :** écrire explicitement une fonction génératrice, `def _session_injoignable(): yield from session_scope(fabrique)`.

Sur le fond, la surcharge est correcte avec `scope="function"` (vérifié). Ce n'est pas un mock de ce qu'on vérifie : le router, le repository, la session et la tentative de connexion sont réels ; seule l'URL change. Le port `127.0.0.1:1` est un bon choix : refus local et immédiat, sans dépendre du DNS. Le `finally` qui retire la surcharge convient ; pour ne rien enlever d'autre, utiliser `pop(get_db, None)` plutôt que `clear()`.

### m2. Le délai du sous-processus
**Où :** plan ligne 455 et `backend/tests/test_db.py:147-155`.

L'assistant `_python` fixe `timeout=60` en dur et retire `DATABASE_URL`. Le plan annonce `timeout=15`.

**Correction :** ajouter un paramètre `timeout` à `_python`, ou un appel dédié. Mesurer la durée dans le sous-processus (ce que le plan prévoit, « < 5 s ») plutôt que dans le processus pytest, qui inclut le démarrage de l'interpréteur.

Le rouge prévu est honnête. Sans délai, psycopg attend 130 s par défaut, donc `TimeoutExpired` se produit à 15 s.

### m3. Les sondes ne sont pas traçables telles quelles
**Où :** plan lignes 423-433.

- Le script conservé, `/tmp/claude-1000/s/423613537055/scratchpad/s3b/sonde_connexion.py`, teste `connect_timeout=2` sur `10.255.255.1`, pas sur `192.0.2.1`.
- Aucun script conservé ne correspond aux lignes `192.0.2.1` (« timeout 15 », « 2,08 s »).
- Le scratchpad est éphémère, et ces sorties ne sont pas encore dans `doc/agent/journal.md` (grep sans résultat).

**Correction :** recopier dans le journal le code exact et la sortie de chaque sonde, avec l'adresse réellement testée. Ma sonde D confirme le résultat sur `192.0.2.1` (2,00 s).

### m4. L'argument de S3b-D3 est approximatif
**Où :** fiche lignes 120-122.

- **Durée de blocage :** sans `connect_timeout`, psycopg 3.3 abandonne après **130 s** (valeur par défaut), pas « plus de 60 s » sans limite.
- **Accumulation :** les appels bloqués « s'accumulent », mais au plus 13 environ (130 s / 10 s), sous les 40 fils d'exécution par défaut d'anyio.
- **Argument plus solide :** en S4, le frontend qui appelle `/health` attendrait jusqu'à 130 s au lieu de recevoir un 503 rapide.
- **Valeur minimale :** 2 s est aussi le minimum imposé par psycopg. Le « 1 s » de l'ancien plan aurait été silencieusement porté à 2 s.

Préciser ces points. La décision reste raisonnable : une ligne de configuration, et elle est bien signalée comme proposition de l'agent.

### m5. Portée de `connect_timeout`
**Où :** fiche ligne 116 (« toutes les connexions de l'engine »).

`backend/alembic/env.py:46` crée son propre engine, sans délai : la migration au démarrage n'est pas couverte. Ce n'est pas gênant, puisque `depends_on: service_healthy` attend la base, mais il faut l'écrire.

### m6. Le risque S3b-R3 est sous-estimé
**Où :** plan ligne 509.

Cette analyse est faite par lecture et raisonnement, pas par exécution : je ne pouvais pas lancer `pause`. Avec une base gelée, chaque appel `/health` bloque un fil sans limite (pas de `statement_timeout`), toutes les 10 s, ce qui peut finir par épuiser le pool de fils et figer toute l'API. Le classer « hors périmètre » reste acceptable, mais il faut le décrire ainsi.

### m7. S3b-R5 : « suite lancée dans plusieurs ordres » sans moyen prévu
**Où :** plan ligne 510.

Aucun module d'ordre aléatoire n'est installé, et il ne faut pas en ajouter.

**Correction :** donner les commandes, par exemple `pytest tests/test_health.py tests/test_db.py` puis l'ordre inverse.

Point vérifié par lecture : la fixture `client` qui dépend de `engine` n'affecte ni EA-2 (sous-processus), ni `get_engine() is engine`, ni I1, car `creer_engine` n'est pas mise en cache et `get_engine` garde son `lru_cache`. `test_architecture.py` reste vert : les tests ont le droit de citer `get_db`, et le repository reçoit une `Session`.

### m8. « AC-7b » ressemble à un nouvel AC officiel
**Où :** fiche ligne 50.

**Correction :** le renommer « Vérification V-S3b-1 (retour à la normale) ».

### m9. La modification de CLAUDE.md est placée dans un commit `feat`
**Où :** plan ligne 476, fiche ligne 114.

Le statut « à reconfirmer » est bien signalé.

**Correction :** faire un commit `docs:` séparé, et montrer le texte exact à l'humain avant de l'appliquer.

### m10. Le schéma permet des combinaisons incohérentes
**Où :** plan, schéma `HealthRead`.

`Literal` accepte par exemple `{"status": "ok", "database": "unavailable"}`. Les tests d'égalité exacte des deux corps couvrent ce risque ; un commentaire dans le schéma suffit.

### m11. Le port des commandes `curl`
**Où :** plan lignes 489-497.

Le shell ne lit pas `.env`. `${BACKEND_PORT:-8000}` ne suit donc le port de `.env` que si la variable est exportée.

**Correction :** le dire, ou préfixer par `set -a; . ./.env; set +a`.

---

## Points conformes

- **AC-6, AC-7 et AC-8** sont recopiés fidèlement depuis SOCLE-001. Les ajouts sont marqués « critère complémentaire, proposé par l'agent, à valider » ou « précision ». La fiche signale qu'il n'y a pas de S3c.
- **Ordre TDD :** commit 1 (délai), puis commit 2 (tests, puis code), puis commit 3 (docs). Les rouges annoncés sont réalistes, y compris le rouge comportemental intermédiaire du commit 1.
- **Commandes de vérification :** elles ne détruisent rien (`stop` et `start db`, pas de `down -v`).
- **Healthcheck :** `start_period` réévalué sur mesure ; le passage `unhealthy` est attendu environ 50 à 60 s après l'arrêt de `db`.
- **Choix de modélisation :** interception de `OperationalError` seule (S3b-D4) et 503 par `response.status_code` avec `responses=` (S3b-D5, sonde de l'agent cohérente).
- **Complexité :** elle reste proportionnée à un sujet « volontairement simple ». Le seul ajout discutable est le test en sous-processus, d'environ 2 s, qui reste justifié.

## Verdict

**Le plan peut être validé après correction** de I1 (un test pour le `rollback()`), I2 (DNS non borné), I3 (décision `unhealthy` à soumettre) et I4 (citation du cours). Ce sont des corrections de documentation, plus un test à ajouter. Aucun point ne remet en cause l'architecture prévue. Les points mineurs peuvent être corrigés en même temps ou pendant l'implémentation.

Décisions qui restent à prendre par l'équipe :
- S3b-D1 (503 et modification de CLAUDE.md) ;
- S3b-D3 (`connect_timeout`) ;
- le futur S3b-D6 (`unhealthy`) ;
- les deux critères complémentaires d'AC-7.

## Suites données (par l'agent, avant notre relecture)

Avant d'intégrer, l'agent a vérifié lui-même dans le conteneur les affirmations sur psycopg 3.3.10 : `conninfo.py:23` `_DEFAULT_CONNECT_TIMEOUT = 130` ; `conninfo.py:147-149` (valeur inférieure à 2 portée à 2) ; `_conninfo_attempts.py:45` et `:102` (`_resolve_hostnames`, `socket.getaddrinfo`).

| Point | Suite |
|---|---|
| I1 | Nouveau test `test_depot_annule_la_transaction_si_la_connexion_est_coupee` (`pg_terminate_backend`), avec son rouge `PendingRollbackError` prévu ; EA-3 explique honnêtement les deux cas et la rareté du second pour `/health`. |
| I2 | Fiche et plan : « borne l'attente de connexion TCP, pas la résolution DNS ». R1 : parade remplacée par la mesure réelle (`time_total` de `curl`) après `stop db`. |
| I3 | Nouvelle décision **S3b-D6, à prendre par nous**, avec la conséquence pour S4 et une alternative (healthcheck qui accepterait le 503). La vérification ne dit plus que le passage `unhealthy` est « voulu ». |
| I4 | Citation exacte du cours ; l'extension à une dépendance indisponible est attribuée à AC-7 et à S3b-D1. |
| m1 | Surcharge écrite comme fonction génératrice ; `pop(get_db, None)`. |
| m2 | Paramètre `timeout` pour `_python` ; durée mesurée dans le sous-processus. |
| m3 | Code exact et sorties des sondes recopiés dans le journal ; les deux adresses sont distinguées dans le tableau du plan. |
| m4 | Arguments de S3b-D3 corrigés : 130 s par défaut, minimum de 2 s, accumulation bornée, argument principal = S4. |
| m5 | Fiche : l'engine d'Alembic n'est pas couvert, sans gêne. |
| m6 | R3 décrit le risque complet (API figée possible), hors périmètre sous réserve de notre accord. |
| m7 | Deux ordres d'exécution donnés en commandes. |
| m8 | « AC-7b » renommé « Vérification V-S3b-1 ». |
| m9 | Commit 2b `docs:` séparé ; texte exact proposé pour CLAUDE.md dans la fiche, § 7. |
| m10 | Commentaire prévu dans le schéma. |
| m11 | `set -a; . ./.env; set +a` ajouté aux commandes. |

## Relecture humaine — 2026-12-16

Notre message de validation, recopié tel quel :

> Voici mes décisions humaines pour S3b.
>
> Je valide la fiche et le plan sous les précisions suivantes :
>
> 1. D1 : approuvé. Une dépendance indisponible, notamment la base de données sur `/health`, doit produire une réponse HTTP 503. Mets à jour CLAUDE.md dans le commit documentaire séparé prévu.
>
> 2. D3 : approuvé. Configure un timeout de connexion de 2 secondes. Ajoute le test correspondant. Documente clairement que ce délai ne garantit pas une durée maximale absolue en cas de résolution DNS bloquée ou de connexion déjà établie mais figée.
>
> 3. D6 : approuvé. Le backend doit devenir unhealthy lorsque sa base est indisponible et que `/health` retourne 503. Note toutefois pour S4 que le frontend ne devra pas être bloqué au démarrage par une dépendance `service_healthy` si le backend est temporairement indisponible.
>
> 4. AC-7 :
>    - J'approuve le critère complémentaire interdisant d'exposer les détails internes de l'erreur.
>    - J'approuve le critère de délai borné uniquement pour le timeout de connexion TCP testé. Ne présente pas cela comme une garantie absolue pour tous les scénarios.
>
> 5. R3 : hors périmètre de S3b. Documente explicitement la limite liée à une base figée et n'ajoute pas de mécanisme complexe pour la traiter.
>
> 6. Fiche et plan : approuvés avec ces précisions. Les critères complémentaires doivent rester clairement distingués des exigences initiales du professeur.
>
> Tu peux maintenant :
> - intégrer ces décisions dans la fiche et le plan ;
> - mettre à jour les ADR nécessaires ;
> - enregistrer la review et les décisions dans le journal ;
> - effectuer le commit de préparation documentaire.
>
> Ne commence toujours pas l'implémentation. Ne modifie pas le code. Arrête-toi après le commit documentaire et présente-moi le résultat pour validation avant le premier commit d'implémentation.
>
> Respecte les quatre commits prévus et la démarche TDD.

### Suites données par l'agent

| Décision | Intégration |
|---|---|
| D1 | Fiche § 7 et § 8, plan (tableau, commit 2b), ADR-004 (complément S3b). **CLAUDE.md n'est pas modifié dans ce commit de préparation** : il le sera au commit 2b, comme demandé. |
| D3 | Fiche (AC-7, § 7 : paragraphe « Limite de S3b-D3 »), plan (commit 1 : « ce que le test prouve, et seulement cela »), ADR-004 (limites DNS et connexion figée). |
| D6 | Fiche, plan (dépendances aval ; section S4, ligne `depends_on` marquée « à revoir en S4 »), ADR-004. |
| AC-7 | Deux critères complémentaires marqués « validés par nous », le second « dans ce seul périmètre » (délai TCP testé), distincts des exigences du professeur. |
| R3 | Fiche § 6 et plan (R3) : hors périmètre de S3b par notre décision, aucun mécanisme ajouté ; le runbook le dira au commit 3. |
