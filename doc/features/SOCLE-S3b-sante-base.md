# SOCLE-S3b — `/health` vérifie la base

- **Statut :** **validée par nous le 2026-12-16**, avec des précisions (D1, D3, D6, critères complémentaires d'AC-7, R3) ; voir § 8.
- **Fiche parente :** [SOCLE-001](SOCLE-001-socle-technique.md). Cette fiche précise l'étape S3b. Elle ne crée pas d'AC officiel nouveau : elle détaille AC-6, AC-7 et AC-8, qui figurent déjà dans SOCLE-001. Les ajouts sont des **critères complémentaires**, identifiés comme tels.
- **Plan :** section S3b de [PLAN-SOCLE-001](../implementation-plans/PLAN-SOCLE-001.md).
- **Décisions liées :** ADR-001 (trois services), [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) (accès aux données, `SessionDep`).
- **Critique du reviewer :** [PLAN-SOCLE-S3b-review.md](../reviews/PLAN-SOCLE-S3b-review.md) (intégrée le 2026-12-16 ; renvois `[rS3b, …]`).

Comme pour SOCLE-001 et S3a, les sections « hypothèse » et « métrique » sont sans objet pour de l'infrastructure.

## 1. Problème

Après S3a, `GET /health` répond `{"status": "ok"}` sans consulter la base. Si PostgreSQL est arrêté ou injoignable :

- `/health` répond quand même 200 : le healthcheck Docker déclare le backend sain, et la future page d'accueil du frontend (S4) annoncera une API disponible alors que plus aucune donnée n'est accessible ;
- rien ne garantit qu'une base injoignable donne une réponse propre plutôt qu'une 500 ou une requête bloquée.

**Sources des exigences** (et non hypothèses de l'agent) :

- SOCLE-001, validée par nous le 2026-12-15 : AC-6 (`{"status": "ok", "database": "ok"}`), AC-7 (503, `{"status": "degraded", "database": "unavailable"}`, jamais 500), AC-8 (contrat OpenAPI) ;
- cours, séance 1, §2.7, p. 5 : « ne pas laisser une absence de ressource devenir une erreur 500 » ; OpenAPI décrit le contrat ; `response_model` contrôle la sortie (§2.6). **Nous étendons** cette règle à une dépendance indisponible : c'est AC-7 (SOCLE-001, validée par nous) et la décision S3b-D1, pas une consigne du cours, qui ne cite le statut 503 nulle part (tableau p. 4) [rS3b, I4] ;
- cours, cahier de cadrage, p. 18 : tester les « cas d'erreur », dont l'**erreur de dépendance**, et « prévoir les healthchecks et l'ordre de disponibilité des dépendances » ;
- cours, séance 2, §3.6, p. 6 : ne pas mocker ce que l'on cherche à vérifier ;
- cours, séance 4, §5.3, p. 9 : le repository fait l'accès aux données, le router traduit HTTP ;
- PLAN-SOCLE-001, section S3b, validée avec le plan le 2026-12-15, dont deux décisions soumises à l'époque : le statut 503 et l'appel direct du repository par le router de santé ;
- suites prévues des revues précédentes : revue PLAN-SOCLE-001 (points 7, 14, 15), revue PLAN S2 (point 7), revue PR S2 (point 8), revue PR S3a (« Points restant à surveiller », point 4).

## 2. Utilisateurs

- **Nous, l'équipe :** nous voulons savoir d'un coup d'œil si le backend **et** sa base fonctionnent.
- **Docker Compose :** le healthcheck du backend repose sur `/health` ; en S4, le frontend attendra un backend sain.
- **L'enseignant :** il évalue « le démarrage du premier coup » et vérifie que « l'application répond, que la base est prête » (p. 18).

## 3. Critères d'acceptation de l'étape

### AC-6 (complet) — Santé nominale

- **Given :** le backend et la base sont disponibles.
- **When :** `GET /health`.
- **Then :** 200, en JSON, avec **exactement** `{"status": "ok", "database": "ok"}`.

### AC-7 — Base indisponible

- **Given :** la base est injoignable.
- **When :** `GET /health`.
- **Then :** **503**, en JSON, avec exactement `{"status": "degraded", "database": "unavailable"}`, et **jamais 500**.
- **[critère complémentaire, proposé par l'agent, **validé par nous le 2026-12-16** ; distinct des exigences du professeur] Et :** le corps ne contient aucun détail interne de l'erreur (ni hôte, ni message du pilote) : il est fixé par le schéma.
- **[critère complémentaire, proposé par l'agent, **validé par nous le 2026-12-16 dans ce seul périmètre** ; distinct des exigences du professeur] Et :** si l'adresse de la base est connue mais ne répond pas du tout (paquets perdus, pas de refus), la **tentative de connexion TCP** échoue en un temps borné : 2 s, ce que vérifie le test. **Ce n'est pas une garantie de durée maximale pour `/health` dans tous les scénarios.** Deux cas ne sont pas bornés : une **résolution DNS** bloquée (psycopg la fait avant ses tentatives) [rS3b, I2], et une connexion **déjà établie** vers une base figée (R3, § 6). Voir § 7, décision S3b-D3.

### Vérification V-S3b-1 — Retour à la normale (par commandes, pas un AC) [rS3b, m8]

- **Given :** la pile tourne, puis la base est arrêtée (`docker compose stop db`).
- **When :** la base redémarre (`docker compose start db`).
- **Then :** `/health` repasse à 200 sans redémarrer le backend (connexions mortes remplacées grâce à `pool_pre_ping`, S3a), et le healthcheck du backend repasse `healthy`.
- Ce n'est pas un AC : c'est la vérification prévue dans le plan validé (`stop db` / `start db`). Elle mesure aussi la durée réelle de l'échec quand `db` est arrêtée (résolution DNS comprise) et montre le passage du backend en `unhealthy`. Ce passage est **voulu, par notre décision S3b-D6 du 2026-12-16** ; la commande vérifie qu'il se produit [rS3b, I3].

### AC-8 (complété) — Contrat OpenAPI

- **Given :** le backend tourne.
- **When :** `GET /openapi.json`.
- **Then :** `/health` y figure avec le schéma `HealthRead` pour la réponse **200 et pour la réponse 503** ; le schéma décrit `status` et `database`, tous deux obligatoires. `/docs` répond toujours 200.
- La mention de la réponse 503 est une **précision** de l'agent : AC-8 demande « son schéma de réponse », et la route en a désormais deux.

## 4. Exigences d'architecture vérifiées (issues de CLAUDE.md et des étapes précédentes)

- **EA-1 (S3a) :** la route reçoit la session par `SessionDep`. La règle est déjà vérifiée par `tests/test_architecture.py`.
- **EA-3 (nouvelle, issue de la revue PLAN-SOCLE-001, point 7) :** une base injoignable ne fait jamais échouer la frontière transactionnelle. Le repository intercepte l'erreur de connexion, annule la transaction (`rollback()`), et la sortie de `get_db` (commit, fermeture) s'exécute sans exception.
  - **Deux cas réels, qui ne se comportent pas pareil** (sondes de l'agent et du reviewer) : si la connexion est impossible dès le départ, aucune transaction n'a commencé et le commit réussit même **sans** `rollback()` ; si la connexion est **coupée après le début** de la transaction, le commit lève `PendingRollbackError` sans `rollback()`. Seul le second cas peut donc prouver le `rollback()` : il a son propre test [rS3b, I1].
  - Honnêtement, pour `/health` le second cas est rare : la session est neuve et `pool_pre_ping` vient de valider la connexion. Le `rollback()` est gardé parce que la fonction du repository est générique.
- **Aucun SQL dans le router :** la requête `SELECT 1` vit dans le repository.

## 5. Relier les AC aux tests

| AC / EA | Test pytest (Given / When / Then) ou commande réelle |
|---|---|
| AC-6 | `test_health_base_disponible_retourne_ok` (remplace `test_health_retourne_200_et_statut_ok`, réécriture prévue depuis la revue PLAN S2) |
| AC-7 | `test_health_base_injoignable_retourne_503` (vraie connexion refusée, pas de mock ; corps exact ; `TestClient` relance toute exception) |
| AC-7, critère « temps borné » | `test_connexion_a_un_hote_muet_echoue_en_temps_borne` |
| V-S3b-1 | Commandes : `stop db`, `curl` (503 et durée), `docker inspect` (`unhealthy`), `start db`, `curl` (200), `healthy` |
| AC-8 | `test_openapi_documente_la_route_health` (complété : 200 et 503) ; `test_docs_repond_200_en_html` (inchangé) |
| EA-3 | `test_depot_detecte_une_base_joignable`, `test_depot_signale_une_base_injoignable_sans_exception` (connexion impossible), `test_depot_annule_la_transaction_si_la_connexion_est_coupee` (connexion coupée par `pg_terminate_backend` : seul test qui échoue sans `rollback()`) |
| EA-1 | `test_le_code_de_l_application_n_utilise_get_db_que_dans_db_py` (S3a, inchangé) |

Cas à couvrir (CLAUDE.md, rubrique Tests), adaptés à une route de santé :

- **nominal :** base disponible ;
- **erreur de dépendance :** connexion refusée, hôte muet ;
- **ressource inexistante :** route inconnue → 404 JSON (S2, inchangé) ;
- **données invalides, conflit, 401, 403, créneaux, liste vide :** sans objet (route sans paramètre, publique, sans ressource métier).

## 6. Hors périmètre

- Vérifier que les migrations sont à jour (`alembic current` = tête) dans `/health` : non demandé par SOCLE-001.
- Une base **gelée** (connexion établie mais serveur figé, par exemple `docker compose pause db`) : le délai de connexion ne s'applique pas à une requête sur une connexion déjà ouverte, et aucun `statement_timeout` n'est posé. Chaque appel de `/health` bloquerait alors un fil d'exécution sans limite, toutes les 10 s, ce qui peut finir par **figer toute l'API**. Analyse par lecture (le reviewer et l'agent n'ont pas lancé `pause`). **Hors périmètre de S3b, par notre décision du 2026-12-16** : la limite est documentée, et aucun mécanisme n'est ajouté pour la traiter (risque S3b-R3) [rS3b, m6].
- Le délai de connexion ne couvre pas l'engine propre d'Alembic (`backend/alembic/env.py`) : la migration au démarrage n'est pas bornée. Sans gêne, puisque le backend attend `db: service_healthy` [rS3b, m5].
- Journalisation de l'erreur côté serveur : non ajoutée (le journal d'accès d'uvicorn montre déjà les 503). Notée depuis comme **dette pour F1** (ADR-004, « Suites à réaliser en F1 » ; plan, « Suites pour F1 ») [revue PR S3b, m5 ; seconde revue, m-g].
- Le frontend (S4), qui lira cette route ; la sécurité (S5).
- Pas d'étape « S3c » : PLAN-SOCLE-001 enchaîne S3b puis S4.

## 7. Évaluation technique et décisions

| Domaine | Impact |
|---|---|
| Base | Aucune table, aucune migration. Une requête `SELECT 1` par appel de `/health` (toutes les 10 s par le healthcheck). |
| Métier | Aucun. |
| API | `/health` : nouveau champ `database`, nouvelle réponse 503. Contrat modifié de façon **compatible pour l'ajout de champ**, mais le test d'égalité exacte de S2 est réécrit. |
| Autorisation | Aucune (route publique, comme en S2). |
| Sécurité | Corps d'erreur fixe, sans détail technique. Aucun secret. |
| Dépendances | Aucune nouvelle. |

**Taille : S** (un repository d'une fonction, un schéma élargi, une route modifiée, un réglage d'engine).

### Décisions

| Id | Sujet | Décision | Statut |
|---|---|---|---|
| S3b-D1 | Statut pour une base injoignable | **503** Service Unavailable. Il ne figure ni dans la liste de CLAUDE.md ni dans le tableau du cours (p. 4). CLAUDE.md est complété dans un commit `docs:` séparé, avec le texte exact ci-dessous [rS3b, m9]. | **Reconfirmée par nous le 2026-12-16** ; CLAUDE.md modifié dans le commit `docs:` séparé (commit 2b) |
| S3b-D2 | Couches | Le router appelle directement le repository, **sans service** : aucune règle métier. Exception limitée à `/health`. | **Validée par nous avec le plan le 2026-12-15** ; tracée dans ADR-004 (section S3b-D2) après la revue PR [seconde revue PR S3b, m-f] |
| S3b-D3 | Attente de connexion bornée | `connect_timeout=2` (secondes) pour les connexions de l'engine **de l'application** (pas celui d'Alembic), via une fonction `creer_engine(url)` utilisée par `get_engine()` et par les tests. Modifie `backend/app/db.py` (S3a). | **Approuvée par nous le 2026-12-16**, avec l'obligation de documenter ses limites (DNS, connexion figée) |
| S3b-D4 | Erreurs interceptées | `sqlalchemy.exc.OperationalError` seulement : une autre erreur (bug, SQL invalide) doit rester visible, pas devenir « base indisponible ». | Décision de l'agent |
| S3b-D5 | Envoi du 503 | Paramètre `response: Response` et `response.status_code = 503` : le corps passe toujours par `response_model`. 503 déclaré dans `responses=` pour OpenAPI. Le schéma accepterait `{"status": "ok", "database": "unavailable"}` : un commentaire le signale, et les tests d'égalité exacte des deux corps couvrent le risque [rS3b, m10]. | Décision de l'agent (vérifiée par une sonde, voir le plan) |
| S3b-D6 | Backend `unhealthy` quand la base est indisponible | Conséquence directe du healthcheck (`urllib` échoue sur un 503). Docker ne redémarre pas un conteneur `unhealthy`. Si, en S4, le frontend attend `backend: service_healthy`, une base en panne **au démarrage** empêche aussi le frontend de démarrer, ce qui rend AC-12 difficile à montrer. Alternative : un healthcheck qui accepte aussi le 503 (« le processus répond »), au prix d'un état Docker moins honnête. | **Approuvée par nous le 2026-12-16** : `unhealthy` quand `/health` répond 503. Consigne pour S4 : le frontend ne doit pas être bloqué au démarrage par `depends_on: backend: service_healthy` si le backend est temporairement indisponible [rS3b, I3] |

**S3b-D3, contexte et options.** Une sonde du 2026-12-16 (plan, « Vérifications préalables ») montre qu'une connexion vers une adresse qui ne répond pas reste bloquée plus de 60 s sans `connect_timeout` (script interrompu). Le code source de psycopg 3.3.10, lu par le reviewer puis par l'agent, précise : sans réglage, psycopg abandonne après **130 s** (`_DEFAULT_CONNECT_TIMEOUT = 130`), et il porte toute valeur inférieure à 2 s à **2 s** [rS3b, m4]. Conséquences :

- pendant ces 130 s, chaque appel bloqué occupe un fil d'exécution. Le healthcheck passe toutes les 10 s, soit environ 13 appels bloqués au plus, sous les 40 fils par défaut d'anyio : pas d'épuisement à lui seul ;
- **l'argument principal est donc ailleurs :** en S4, le frontend qui appelle `/health` attendrait jusqu'à 130 s au lieu de recevoir un 503 rapide et d'afficher sa page « service indisponible » (AC-12).

- **Option A (proposée) :** `connect_timeout=2`. Coût : une ligne de configuration et un test d'environ 2 s. Gain : quand l'adresse de la base est connue mais muette, `/health` répond 503 en environ 2 s au lieu de 130 s. La résolution DNS du nom `db` n'est pas bornée par ce réglage [rS3b, I2].
- **Option B :** ne rien faire. `stop db` (cas courant) échoue de toute façon tout de suite (nom DNS absent, port fermé : sondes à 0,03 s et 0,00 s). Risque : blocage sur une coupure réseau.
- **Option C :** délai configurable par une variable d'environnement. Écartée : aucun besoin de régler cette valeur, une variable de plus à documenter.

**Pourquoi 2 s :** c'est le minimum accepté par psycopg (une valeur plus basse serait portée à 2 s sans le dire ; l'ancien plan prévoyait 1 s). Une connexion à `db` sur le réseau Compose prend quelques millisecondes.

*Correction après la revue PR S3b (m1) : une version précédente disait que « 2 s restent sous le `timeout: 3s` du healthcheck Docker ». Ce raisonnement était inexact. La commande du healthcheck appelle elle-même `urlopen(..., timeout=2)`. Avec une adresse muette, `urllib` abandonne donc vers 2 s, au moment où le 503 arriverait (environ 2,0 s) : le backend passe `unhealthy` par expiration de `urllib`, pas par le 503. Le résultat reste conforme à S3b-D6. Quand la connexion est refusée ou que le nom ne se résout plus (cas `stop db` observé), le 503 arrive tout de suite et c'est lui qui fait échouer le contrôle.*

**S3b-D1, texte exact proposé pour CLAUDE.md** (section « API REST », ligne des statuts) [rS3b, m9] :

> - Statuts : 200, 201 création, 204 suppression, 400, 401 non authentifié, 403 interdit, 404, 409 conflit métier (ex. créneau pris), 422 donnée invalide, 503 dépendance indisponible (ex. base injoignable sur `/health`). Jamais de 500 pour une ressource absente ni pour une dépendance indisponible.

**Limite de S3b-D3, à garder en tête (exigée par notre décision) :** `connect_timeout=2` borne **uniquement la tentative de connexion TCP** vers une adresse connue. Il ne garantit pas de durée maximale absolue à `/health` :

- si la **résolution DNS** du nom `db` est bloquée ou lente, elle précède la tentative et n'est pas bornée ;
- si une connexion **déjà établie** vers une base **figée** est réutilisée, la requête attend sans limite (R3, hors périmètre) ;
- le délai s'applique à **chaque adresse résolue** : si le nom résout vers plusieurs adresses (par exemple IPv4 et IPv6), l'attente peut atteindre 2 s × N. Ce n'est pas le cas sur notre réseau Compose actuel (revue PR S3b, m2).

## 8. Décisions prises par nous (relecture humaine du 2026-12-16)

Nous validons la fiche et le plan avec les précisions suivantes :

1. **D1, approuvée :** une dépendance indisponible, notamment la base de données sur `/health`, produit une réponse **503**. CLAUDE.md est mis à jour dans le commit documentaire séparé prévu (commit 2b).
2. **D3, approuvée :** délai de connexion de 2 s, avec son test. Sa documentation dit clairement qu'il ne garantit pas une durée maximale absolue en cas de résolution DNS bloquée ou de connexion déjà établie mais figée.
3. **D6, approuvée :** le backend devient `unhealthy` quand sa base est indisponible et que `/health` répond 503. **Pour S4 :** le frontend ne devra pas être bloqué au démarrage par une dépendance `service_healthy` si le backend est temporairement indisponible.
4. **Critères complémentaires d'AC-7 :**
   - le critère qui interdit d'exposer les détails internes de l'erreur est **approuvé** ;
   - le critère de délai borné est approuvé **uniquement pour le délai de connexion TCP testé**, et ne doit pas être présenté comme une garantie absolue.
5. **R3 :** hors périmètre de S3b. La limite liée à une base figée est documentée, sans mécanisme complexe pour la traiter.
6. **Fiche et plan approuvés** avec ces précisions. Les critères complémentaires restent distincts des exigences initiales du professeur.
