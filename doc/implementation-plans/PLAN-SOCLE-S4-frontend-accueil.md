# PLAN-SOCLE-S4 — Frontend distinct : page d'accueil et page d'erreur

- **Statut :** proposé par l'agent le 2026-12-16, corrigé le même jour après la critique du `reviewer` (renvois `[rS4, …]`), puis à notre demande (cohérence D3, D4 Q2 et AC-12 ; interception limitée des exceptions ; limite d'AC-1), **validé par nous le 2026-12-16**, avec les décisions du § 3.
- **Fiche :** [SOCLE-S4](../features/SOCLE-S4-frontend-accueil.md), validée par nous le 2026-12-16.
- **Plan parent :** [PLAN-SOCLE-001](PLAN-SOCLE-001.md), section S4 (rédigée le 2026-12-15, avant S3a et S3b). **Ce document la remplace pour S4** ; la section d'origine n'est pas modifiée (historique).
- **Décisions liées :** [ADR-001](../adr/ADR-001-architecture-trois-services.md) (trois services), [ADR-003](../adr/ADR-003-client-de-test-httpx2.md) (`httpx2` pour le `TestClient`), [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) (S3b-D6 et sa consigne pour S4), [ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md) (S4-D2 : `httpx2` seul).
- **Critique du reviewer :** [PLAN-SOCLE-S4-review.md](../reviews/PLAN-SOCLE-S4-review.md), recopiée telle quelle, avec les suites données.
- **Branche :** `chore/socle-s4-frontend` (depuis `main` `39b75ac` ; commit documentaire `33d19b1`).

## 1. Objectif et critères d'acceptation

**Objectif (fiche, § 1) :** la page d'accueil du frontend affiche l'état de l'API, obtenu par HTTP auprès du backend (`GET /health`), et une page d'erreur lisible, avec le statut 503, si le backend est indisponible. Le client d'API et la gestion d'erreur serviront à toutes les pages des fonctionnalités.

Critères officiels, **repris de SOCLE-001 sans modification** :

- **AC-11 Frontend vers API.** Given le backend est disponible ; When `GET /` sur le frontend ; Then la page HTML indique que l'API est disponible. L'information vient d'un appel HTTP à `http://backend:8000/health`, sans accès à la base.
- **AC-12 Backend indisponible.** Given le backend est injoignable ou en erreur ; When `GET /` sur le frontend ; Then une page lisible « service momentanément indisponible » avec le statut 503, sans trace de pile.
- **AC-1 Démarrage (complété en S4).** Given un clone propre où `.env` a été copié depuis `.env.example` ; When `docker compose up --build -d` ; Then `db`, `backend` et `frontend` atteignent l'état `healthy`. Constaté seulement après l'état final des trois healthchecks (fiche, § 4).

Exigences de la fiche, demandées par nous, qui ne sont pas des AC officiels : le healthcheck du frontend ne dépend jamais du backend ; un test vérifie que le frontend reste sain quand le backend est arrêté (fiche, § 13).

## 2. Notions du cours appliquées

| Notion | Cours | Où dans ce plan |
|---|---|---|
| Trois services ; le frontend présente, appelle l'API, ne lit jamais la base, ne décide aucune règle métier | séance 4, §5.1, p. 8 | toutes les étapes |
| Rendu serveur avec Jinja2 ; client d'API | séance 4, §5.2, p. 8 | étapes 3 et 4 |
| Post/Redirect/Get | séance 4, §5.2, p. 9 | sans objet en S4 (aucun formulaire) |
| Services joints par leur nom DNS Compose | p. 3 | `BACKEND_URL=http://backend:8000` (étape 2) |
| Test écrit avant le code ; simuler une dépendance externe, pas ce que l'on vérifie | séance 2, p. 6 | toutes les étapes ; seul le **transport** HTTP est simulé (T1) |
| `parametrize` seulement si chaque valeur est un cas utile | p. 6 | étapes 2 et 4 |

## 3. Décisions (tranchées par nous le 2026-12-16)

**Décisions retenues par nous le 2026-12-16** (les options et leurs arguments restent dans la fiche, § 8) :

| Id | Décision | Effet dans ce plan |
|---|---|---|
| S4-D1 | a) `depends_on: backend: condition: service_started` | Étape 5 : `depends_on` ajouté ; point 6 de la vérification exécuté |
| S4-D3 | a) le frontend répond par la page 503 | Étape 4 : `test_accueil_backend_503_affiche_page_503` ; l'option b et son critère complémentaire sont abandonnés |
| S4-D4 Q1 | a) 5 secondes | Constante dans `api_client.py` (étape 3) |
| S4-D4 Q2 | a) seule une réponse 200, objet JSON, `status == "ok"` signifie « disponible » ; toute autre issue → page 503 | Étapes 3 et 4 : tests « redirection non suivie » et « réponse inattendue » |
| S4-D5 Q1 | a) `pydantic-settings` | Étape 2 : dépendance ajoutée, version résolue dans l'image |
| S4-D5 Q2 | a) validation au démarrage | Étape 2 : `check_config.py`, `entrypoint.sh`, `ENTRYPOINT` |
| Extension d'AC-4 au frontend | **Non** | Le contrôle au démarrage est testé, mais n'est pas rattaché à un AC officiel |
| T5 | 404 JSON par défaut de FastAPI conservée | Étape 1 : test de caractérisation |

Combinaison retenue : D3 a avec D4 Q2 a, cohérente avec AC-12 (voir ci-dessous). Dans les étapes, les mentions « selon D… » se lisent avec ces décisions.

Tableau d'origine des options (conservé pour la traçabilité) :

| Id | Options (fiche) | Conséquence sur le plan |
|---|---|---|
| **S4-D1** Relation de démarrage | a) `depends_on: backend: condition: service_started` ; b) aucun `depends_on` vers le backend ; c) `service_healthy`, contraire à S3b-D6 | Étape 5 : une ligne de `docker-compose.yml` en plus (a) ou non (b). Vérification : en a, `docker compose up -d frontend` démarre aussi le backend ; en b, non. Dans les deux cas, `stop backend` ne doit pas arrêter le frontend (à vérifier par commande ; le journal de S3b montre seulement que `stop db` n'a pas arrêté le backend, ce qui est un indice, pas une preuve [rS4, verif. 5]). |
| **S4-D3** Backend qui répond 503 (base indisponible) | a) page 503 ; b) accueil 200 « API joignable, base indisponible » | Étape 4. En a : test `test_accueil_backend_503_affiche_page_503`, vérification réelle `stop db` → page 503. En b : test `test_accueil_base_indisponible_affiche_etat_degrade` (200), un template ou un bloc de plus, et un **critère complémentaire** à faire valider (fiche, § 8). |
| **S4-D4 Q1** Délai d'attente | a) 5 s ; b) environ 3 s ; c) variable d'environnement | a, b : constante dans `api_client.py` (étape 3). c : champ de configuration validé et testé **à l'étape 2** [rS4, m4]. Dans tous les cas : test de la valeur configurée et mesure réelle (étape 5). |
| **S4-D4 Q2** Réponses inattendues | a) seule une réponse **200, objet JSON, `status == "ok"`** signifie « disponible », toute autre issue → page 503 ; b) seuls réseau, délai et 5xx → page 503, le reste devient une erreur du frontend | Étape 4. En a : tests 4xx, redirection, corps non JSON, `{}`, `[]`, `status` différent de `"ok"` → 503, et test « redirection non suivie » du client réel. En b : ces cas ne sont pas interceptés ; il faudra décider ce qu'ils affichent (risque de 500, à éviter selon CLAUDE.md). |
| **S4-D5 Q1** Lecture de `BACKEND_URL` | a) `pydantic-settings` ; b) `os.environ` à la main | Étape 2 : dépendance `pydantic-settings` (a ; même version que le backend, `2.16.4`, à résoudre réellement avec `pip check`) ou validation d'URL écrite et testée à la main (b). La règle de validation (étape 2) est la même dans les deux cas. |
| **S4-D5 Q2** Moment de la détection | a) au démarrage du conteneur (comme `check_config` du backend) ; b) à la première requête | Étape 2. En a : `frontend/app/check_config.py`, `frontend/entrypoint.sh`, `ENTRYPOINT` du `Dockerfile`, tests du message d'une ligne. En b : la configuration invalide donne la page d'erreur à la première requête ; tests correspondants. **Facultatif, à valider :** extension d'AC-4 au frontend (seulement avec a). |

**Combinaisons à trancher ensemble** [rS4, I6] :

- **D3 a avec D4 Q2 a :** cohérent ; le cas « backend 503 » est un cas particulier de « toute autre issue → page 503 », et `test_accueil_backend_503_affiche_page_503` le rend explicite.
- **D3 b avec D4 Q2 a :** il faut une règle de priorité. Quel 503 donne l'état dégradé (par exemple exactement `{"status": "degraded", "database": "unavailable"}`) ? Que devient un 503 au corps inattendu (page 503) ? Le frontend lirait alors le champ `database`, ce qui est une interprétation du contenu, à la limite d'une règle dans le frontend.
- **D3 b avec D4 Q2 b :** les deux règles doivent aussi être précisées ensemble (statut 503 attendu, corps attendu, reste).

**Cohérence avec AC-12, quelles que soient les options :** AC-12 n'est pas modifié. Un backend injoignable, un délai dépassé ou une réponse 5xx donnent **toujours** la page 503. Aucune combinaison ne peut produire une 500 du frontend pour une réponse du backend, à une exception près, connue et assumée : un JSON très imbriqué (§ 9, revue de PR, m2).
- **D3 b** est la seule exception envisagée. Elle suppose que nous acceptions explicitement qu'un 503 du backend au corps exact `{"status": "degraded", "database": "unavailable"}` n'est pas « en erreur » au sens d'AC-12. Cette lecture serait consignée dans le critère complémentaire de la fiche (§ 8), sans changer le texte d'AC-12.
- **D4 Q2 b** ne laisse pas de cas sans réponse : l'affichage des réponses inattendues (4xx, redirection, corps non conforme) doit être fixé avec la décision, avant l'étape 4.

**S4-D2 (validée, ADR-006) :** `httpx2==2.18.1` seul, pour le client d'API et le `TestClient`.

## 4. Choix techniques secondaires proposés par l'agent

Ce sont des choix d'implémentation, cohérents avec le cours et le backend ; ils sont documentés ici et peuvent être modifiés lors de notre relecture.

- **T1 — Seul le transport est injecté** [rS4, C1]. `api_client.py` expose une fonction de dépendance `get_transport()` (en production : `None`, donc le transport réseau par défaut de `httpx2`) et une fabrique `construire_client(settings, transport)` qui crée **toujours** le client réel : `base_url` lu dans la configuration, délai D4, `follow_redirects=False` explicite. Les tests remplacent seulement `get_transport` par un `httpx2.MockTransport` (`app.dependency_overrides`). Ainsi, le `base_url`, le délai et le suivi des redirections du code de production sont exercés par tous les tests.
- **T2 — Configuration lue paresseusement** (`get_settings()` avec cache, jamais à l'import), comme le backend (S3a, EA-2). Dans les tests, `conftest.py` impose pour toute la session `BACKEND_URL=http://backend-simule.test:8000` (nom réservé qui ne résout pas) et vide le cache de `get_settings()` avant et après chaque test [rS4, C1].
- **T3 — Exception propre au frontend** (`BackendIndisponible`) levée par le client d'API, convertie en page 503 par un gestionnaire d'exception global. Les routes ne manipulent pas les exceptions de `httpx2`.
- **T4 — `GET /health` du frontend** renvoie `{"status": "ok"}` en JSON, sans aucun appel au backend.
- **T5 — Route inconnue du frontend** (fiche, ambiguïté 7) : réponse 404 par défaut de FastAPI (JSON `{"detail":"Not Found"}`, vérifié par le reviewer) en S4 ; une page HTML 404 pourra venir avec les premières pages métier. À confirmer par nous.
- **T6 — Healthcheck du frontend** : même forme que celui du backend (`python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"`, `interval: 10s`, `timeout: 3s`, `retries: 5`, `start_period: 10s`). Pire cas avant `unhealthy` : 5 × (10 s + 3 s) ≈ 65 s [rS4, m2].
- **T7 — Une seule image pour l'exécution et les tests**, comme le backend (le `Dockerfile` du frontend installe déjà `requirements-dev.txt`) : `pytest` présent dans l'image d'exécution. Compromis déjà assumé en S2 et noté dans le runbook.
- **T8 — Journalisation** [rS4, I5] (fiche, D4 « Journaux serveur ») : logger `gearshare.frontend.api`, niveau `WARNING`, un message d'une ligne par indisponibilité, de la forme `backend indisponible : <NomDeClasseDException>` ou `backend indisponible : statut <n>`. Jamais de corps de réponse, d'URL complète avec identifiants, ni de secret. Rien dans la page.
- **T9 — Synchrone et asynchrone** [rS4, I1] : `GET /` en `def` avec le client **synchrone** `httpx2.Client` (le seul sondé dans ADR-006), exécuté dans le pool de threads ; `GET /health` en `async def`, sans aucune entrée-sortie, donc servi par la boucle d'événements même si le pool de threads est occupé par des appels vers un backend figé. Le client est créé et fermé à chaque requête par une dépendance `yield` (`with construire_client(...) as client:`).

## 5. Points d'arrêt (STOP)

1. ~~Validation de ce plan et décisions S4-D1 à S4-D5~~ : **fait par nous le 2026-12-16** (§ 3).
2. **Dépendance nouvelle dont `pip check` ou les tests échouent**, ou avertissement bloquant sous `filterwarnings = error` qui demanderait une exception ciblée : STOP et présentation des options.
3. **Tests qui échouent après 3 tentatives de correction**, ou blocage d'environ 20 minutes : STOP avec le résumé des tentatives.
4. **Fin de l'étape 5** (vérification réelle de la pile) : résultats présentés avant la documentation finale si un comportement observé contredit la fiche (par exemple le frontend arrêté avec le backend en option a de D1, ou le frontend `unhealthy` pendant `pause backend`).
5. **PR prête** (étape 7) : diff complet, revue du `reviewer`, STOP. L'agent ne fusionne pas.

Entre ces points, l'agent enchaîne les étapes du plan validé (CLAUDE.md, « Autonomie »).

## 6. Étapes (un commit chacune, application fonctionnelle à chaque commit)

Commande de test du frontend, utilisée à chaque étape : `docker compose run --build --rm --no-deps frontend pytest -v` (les tests n'ont besoin ni du backend ni de la base).

**Rouge et vert** [rS4, I7] : chaque test de comportement est lancé en rouge avant le code, et la sortie est notée dans le journal. Les **tests de caractérisation** (comportement déjà fourni par FastAPI ou par une étape précédente) sont signalés comme tels : vert attendu dès l'écriture, noté ainsi dans le journal, sans prétendre à un rouge.

**Garde contre les appels non simulés** [rS4, C1] : à partir de l'étape 3, une fixture *autouse* de `conftest.py` installe par défaut un transport qui lève `AssertionError("appel réseau non simulé")`. Un test qui oublierait de simuler le backend échoue donc explicitement, au lieu de passer par un vrai appel réseau.

### Étape 1 — `chore(frontend): outillage de test et santé du frontend`

- **Objectif :** le frontend a une suite pytest qui tourne sous `filterwarnings = error` et une route `GET /health` qui dit seulement qu'il est vivant.
- **Fichiers :** `frontend/requirements-dev.txt` (`pytest==9.2.0` comme le backend, `httpx2==2.18.1` pour le `TestClient`, ADR-006 ; en-tête corrigé : `httpx2`, pas `httpx` [rS4, m8]), `frontend/requirements.txt` (en-tête seulement : « Jinja2 et httpx2 ajoutés en S4 »), `frontend/pytest.ini`, `frontend/tests/__init__.py`, `frontend/tests/conftest.py` (fixture `client` = `TestClient(app)`), `frontend/tests/test_sante.py`, `frontend/app/main.py`.
- **Changements :** route `GET /health` en `async def` (T4, T9) → 200 `{"status": "ok"}`. Aucune dépendance d'exécution.
- **Tests :**
  - `test_health_frontend_repond_200_json` (rouge attendu : 404) : Given le frontend ; When `GET /health` ; Then 200, `application/json`, corps exact `{"status": "ok"}` ;
  - `test_route_inconnue_retourne_404` (T5) : **test de caractérisation**, vert attendu (comportement par défaut de FastAPI).
- **AC couverts :** préparation d'AC-1 (le healthcheck s'appuiera sur cette route).
- **Vérification :** `docker compose run --build --rm --no-deps frontend pytest -v` → rouge puis vert ; `pip check` dans l'image ; `docker compose up --build -d` : le frontend démarre toujours.

### Étape 2 — `feat(frontend): configuration BACKEND_URL`

- **Objectif :** le frontend connaît l'adresse du backend par l'environnement, obligatoire et validée selon S4-D5.
- **Fichiers :** `frontend/app/config.py` ; `docker-compose.yml` (`frontend.environment.BACKEND_URL: "http://backend:8000"`, nom DNS Compose, dans le **même commit** que la configuration obligatoire) ; `.env.example` inchangé (l'adresse interne n'est pas une valeur à personnaliser) ; selon D5 : `frontend/requirements.txt` (`pydantic-settings`, Q1 a), `frontend/app/check_config.py`, `frontend/entrypoint.sh`, `frontend/Dockerfile` (`ENTRYPOINT`, Q2 a) ; selon D4 Q1 c : champ de délai [rS4, m4] ; `frontend/tests/test_config.py`.
- **Règle de validation de `BACKEND_URL`** [rS4, I2] (application de D5, quel que soit Q1) : schéma `http` ou `https` ; hôte obligatoire ; ni identifiant ni mot de passe ; ni requête ni fragment ; chemin vide ou `/`. Aucune valeur par défaut (fiche, D5). Le message d'erreur nomme la variable et **n'affiche jamais la valeur reçue** (comme `check_config` du backend).
- **Tests (rouge avant le code) :**
  - `test_config_backend_url_absente_est_signalee` ;
  - `test_config_backend_url_invalide_est_signalee`, paramétré sur des cas distincts et utiles : `ftp://backend:8000`, `backend:8000` (sans schéma), `http://u:p@backend:8000` (identifiants), `http://backend:8000/api?x=1` (chemin et requête) ;
  - `test_config_backend_url_valide_est_lue` ;
  - si Q2 a : `test_check_config_affiche_la_variable_sans_trace_de_pile` (variable **absente** et valeur **vide**, deux erreurs différentes dans `pydantic-settings` [rS4, m10]) et `test_check_config_accepte_une_configuration_valide`.
- **AC couverts :** aucun AC officiel ; extension d'AC-4 seulement si nous la validons.
- **Vérification :** suite du frontend ; si Q2 a : `docker compose run --rm --no-deps -e BACKEND_URL= frontend true` → code 1 et un message d'une ligne qui nomme la variable, sans la valeur ; `docker compose up --build -d` : le frontend démarre.

### Étape 3 — `feat(frontend): client d'API et page d'accueil`

- **Objectif :** `GET /` appelle `GET /health` du backend (sur `base_url` = `BACKEND_URL`) et affiche « API disponible » quand le backend répond 200 `{"status": "ok", …}`.
- **Fichiers :** `frontend/requirements.txt` (`jinja2`, version résolue dans l'image puis épinglée, justifiée dans le commit — le reviewer a observé `Jinja2 3.1.6` dans un conteneur jetable, à confirmer ; `httpx2==2.18.1` **passe** de `requirements-dev.txt` à `requirements.txt` [rS4, m8]) ; `frontend/app/api_client.py` (T1, T3, T9, délai D4 Q1) ; `frontend/app/main.py` (`GET /` en `def`) ; `frontend/app/templates/base.html`, `frontend/app/templates/accueil.html` ; `frontend/tests/conftest.py` (transport simulé qui enregistre les requêtes ; garde *autouse* ; `BACKEND_URL` de test) ; `frontend/tests/test_accueil.py`.
- **Changements :** appel `client.get("/health")` sur `base_url`, **sans concaténation** [rS4, I2] ; `TemplateResponse(request, "accueil.html", context)` (signature obligatoire en starlette 1.10.0 [rS4, m1]).
- **Tests (rouge avant le code, sauf mention) :**
  - `test_accueil_affiche_api_disponible` (AC-11) : Given un backend simulé qui répond 200 `{"status": "ok", "database": "ok"}` ; When `GET /` ; Then 200, `content-type` `text/html`, la page indique que l'API est disponible, et le transport a reçu **exactement une** requête `GET` vers l'URL complète `http://backend-simule.test:8000/health` [rS4, C1, m6] ;
  - `test_client_api_utilise_le_delai_retenu` (D4 Q1) : le client construit par `construire_client` a le délai décidé ;
  - `test_client_api_ne_suit_pas_les_redirections` (si D4 Q2 a) : le client construit par le code de production a `follow_redirects` à `False` [rS4, C1] ;
  - `test_health_frontend_reste_sain_quand_le_backend_est_arrete` (fiche, § 13) : **test de caractérisation** (vert attendu, `/health` existe depuis l'étape 1) [rS4, I7] ; simulation **hostile** : le transport lève une exception à tout appel ; Then 200 et aucun appel reçu. La preuve forte reste la commande de l'étape 5, point 3.
- **AC couverts :** AC-11.
- **Vérification :** suite du frontend ; `docker compose up --build -d` puis `curl -s localhost:8080/` contient l'indication « disponible ». **État intermédiaire connu** [rS4, m5] : entre les étapes 3 et 4, un backend arrêté donne une 500 sur `GET /` (la page 503 n'existe pas encore) ; l'application reste fonctionnelle quand le backend répond.

### Étape 4 — `feat(frontend): page d'erreur si backend indisponible`

- **Objectif :** toute indisponibilité du backend donne une page 503 lisible, au contenu fixe, jamais une 500.
- **Fichiers :** `frontend/app/templates/erreur.html` ; `frontend/app/api_client.py` (conversion en `BackendIndisponible`, journalisation T8) ; `frontend/app/main.py` (gestionnaire d'exception) ; `frontend/tests/test_accueil.py`.
- **Règle** (selon D4 Q2 a) [rS4, I3] : toute réponse qui n'est pas **exactement** « statut 200, corps JSON qui est un objet, `status == "ok"` » est convertie en `BackendIndisponible`, y compris un JSON qui n'est pas un objet.
- **Interception limitée, pour ne pas masquer les erreurs de programmation :**
  - le client intercepte seulement `httpx2.RequestError` (réseau, délai, corps illisible) et l'erreur de décodage JSON de la réponse. Le plan prévoyait `httpx2.TransportError` ; la revue de PR (I1) a montré que `httpx2.DecodingError` n'en hérite pas, et nous avons validé `RequestError` le 2026-12-16 ;
  - la forme du corps est contrôlée explicitement (`isinstance(corps, dict)`, valeur de `status`), sans s'appuyer sur une exception ;
  - aucun `except Exception` ni `except:` nu ;
  - le gestionnaire global ne traite que `BackendIndisponible`.

  Un bogue du frontend (template absent, erreur de code) reste donc une 500. Le `TestClient` le relance et fait échouer les tests ; il n'est jamais déguisé en page « service momentanément indisponible ».
- **Assertions communes des tests 503** [rS4, m6] : statut 503 ; `content-type` `text/html` ; phrase exacte « service momentanément indisponible » ; absence de « Traceback ». Le `TestClient` relance toute exception du serveur (`raise_server_exceptions=True`, vérifié par le reviewer), donc une 500 fait échouer le test.
- **Tests (rouge avant le code) :**
  - `test_accueil_backend_injoignable_affiche_page_503` (AC-12) : transport qui lève `httpx2.ConnectError` ;
  - `test_accueil_backend_en_erreur_500_affiche_page_503` (AC-12) ;
  - `test_accueil_delai_depasse_affiche_page_503` (AC-12, D4) : transport qui lève `httpx2.ReadTimeout` ;
  - selon D3 : `test_accueil_backend_503_affiche_page_503` (a) **ou** `test_accueil_base_indisponible_affiche_etat_degrade` (b, avec la règle de combinaison du § 3) ;
  - selon D4 Q2 a : `test_accueil_reponse_inattendue_affiche_page_503`, paramétré sur des cas distincts et utiles : 404, redirection 307, corps non JSON, `{}` (champ absent), `[]` (JSON qui n'est pas un objet), `{"status": "degraded"}` en 200 ;
  - `test_page_503_ne_montre_aucun_detail_interne` : la page ne contient ni `backend-simule.test`, ni le nom de l'exception, ni un corps sentinelle envoyé par le transport, ni « Traceback » ;
  - `test_indisponibilite_journalisee_sans_corps` (T8, `caplog`) [rS4, I5] : le logger `gearshare.frontend.api` écrit, au niveau `WARNING`, la classe d'exception ou le statut ; le corps sentinelle est absent du journal.
- **AC couverts :** AC-12.
- **Vérification :** suite du frontend ; vérifications réelles à l'étape 5.

### Étape 5 — `chore(compose): healthcheck du frontend et relation avec le backend`

- **Objectif :** le frontend a un healthcheck indépendant du backend, et sa relation de démarrage suit S4-D1 (AC-1).
- **Fichiers :** `docker-compose.yml` (healthcheck T6 ; `depends_on` selon D1, ou rien) ; remplacement du commentaire « Healthcheck et dépendance "backend sain" ajoutés en S4 ».
- **Tests :** aucun test pytest nouveau (infrastructure) ; la preuve est la vérification réelle ci-dessous, sorties collées dans le journal.
- **AC couverts :** AC-1, AC-11, AC-12 (preuves sur la pile réelle).
- **Vérification réelle (aucune commande destructive, jamais `down -v`) :**
  1. **AC-1 :** `docker compose up --build -d` (ou `--wait` [rS4, m7]), puis lecture de l'état de **chaque** service par `docker inspect -f '{{.State.Health.Status}}'` jusqu'à ce qu'aucun ne soit en `starting` ; puis `docker compose ps` : trois `healthy`. **Limite :** cette commande tourne sur le dépôt de travail, avec ses images et ses volumes existants, et non sur un clone propre. Elle ne prouve donc qu'une partie d'AC-1 : les trois services atteignent `healthy`. La partie « clone propre » n'est pas vérifiée en S4. AC-1 sera noté **partiellement vérifié** à la fin de S4, jusqu'au test depuis un clone propre prévu en S5 (voir § 9).
  2. **AC-11 :** `curl -s -w ' %{http_code}' localhost:8080/` → 200 et « disponible ». Preuve de « sans accès à la base » et de l'origine HTTP [rS4, I4] : `docker compose config frontend` ne contient ni `DATABASE_URL` ni `POSTGRES_*` ; `docker compose exec frontend pip list` ne contient ni `psycopg` ni `sqlalchemy` ; `docker compose logs backend` montre, au moment du `curl`, une ligne d'accès `GET /health` venant de l'adresse du conteneur frontend (et non de `127.0.0.1`, le healthcheck du backend).
  3. **AC-12 et indépendance :** `docker compose stop backend` ; `curl` → 503 et la page lisible ; lecture répétée de l'état du frontend et de `FailingStreak` (`docker inspect -f '{{json .State.Health}}'`) pendant **au moins 70 s** (au-delà du pire cas d'environ 65 s de T6) [rS4, m2] : il reste `healthy` ; `docker compose ps` : le frontend tourne toujours (D1) ; `docker compose start backend`.
  4. **D3 :** `docker compose stop db` ; `curl` → page 503 (a) ou état dégradé (b) ; `docker compose start db`.
  5. **Délai et backend figé (D4 Q1, T9) :** `docker compose pause backend` ; mesure de `curl -s -o /dev/null -w '%{http_code} %{time_total}'` → 503 après environ la durée retenue. Le délai de `httpx2` s'applique **par phase** (connexion, lecture, écriture, attente du pool), ce n'est pas une durée totale : avec `pause`, la connexion est acceptée et l'on attend un `ReadTimeout` [rS4, m3]. **Pendant** la pause, quelques `GET /` concurrents, et lecture de l'état du frontend : il doit rester `healthy` et `GET /health` doit répondre [rS4, I1]. Puis `docker compose unpause backend`.
  6. **D1 a seulement :** constat que `docker compose up -d frontend` démarre aussi le backend (sur une pile arrêtée par `docker compose stop`, sans suppression).

### Étape 6 — `docs: architecture des trois services et bilan de S4`

- **Fichiers :** `doc/architecture/architecture.md`, **créé** [rS4, m9] (diagramme Mermaid navigateur → frontend → backend → db, flux de la page 503, lien vers `backend-donnees.md`) ; `doc/runbook.md` (état S4, URL du frontend, tests du frontend, dépannage, comportement au démarrage) ; `doc/README.md` (lien vers l'architecture, rubrique « À venir ») ; ce plan (bloc « S4 réalisée » : écarts, hashes) ; fiche (§ 13 si nécessaire) ; `doc/agent/journal.md`.
- **Vérification :** liens relatifs vérifiés ; `git diff --check`.

### Étape 7 — Revue de la PR

- Le `reviewer` relit le diff complet `main...HEAD` ; sa revue est recopiée dans `doc/reviews/PR-SOCLE-S4-review.md`, avec nos décisions et les suites. **STOP** pour notre relecture ; l'agent ne fusionne pas.

## 7. Traçabilité AC → tests et vérifications

| Critère | Tests pytest | Vérification réelle |
|---|---|---|
| AC-11 | `test_accueil_affiche_api_disponible` (URL complète, client réel) | étape 5, point 2 (dont « sans accès à la base » et origine HTTP) |
| AC-12 | `test_accueil_backend_injoignable_affiche_page_503`, `test_accueil_backend_en_erreur_500_affiche_page_503`, `test_accueil_delai_depasse_affiche_page_503`, `test_page_503_ne_montre_aucun_detail_interne` ; selon D3 et D4 : `test_accueil_backend_503_affiche_page_503`, `test_accueil_reponse_inattendue_affiche_page_503` | étape 5, points 3, 4 et 5 |
| AC-1 | aucun (infrastructure) ; appui : `test_health_frontend_repond_200_json` | étape 5, point 1 : **vérification partielle** (dépôt de travail, pas de clone propre) ; complétée en S5 |
| Healthcheck indépendant du backend (fiche, § 13) | `test_health_frontend_reste_sain_quand_le_backend_est_arrete` (caractérisation) | étape 5, points 3 et 5 |
| Délai d'attente (D4 Q1) | `test_client_api_utilise_le_delai_retenu`, `test_accueil_delai_depasse_affiche_page_503` | étape 5, point 5 |
| Redirection non suivie (D4 Q2 a) | `test_client_api_ne_suit_pas_les_redirections` | — |
| Journalisation (T8) | `test_indisponibilite_journalisee_sans_corps` | — |
| Configuration (D5) | `test_config_*`, `test_check_config_*` (si Q2 a) | étape 2 |
| Route inconnue (T5) | `test_route_inconnue_retourne_404` (caractérisation) | — |

Cas de CLAUDE.md : nominal, dépendance indisponible, ressource inexistante (route inconnue), configuration invalide ; données invalides, conflit, 401, 403, créneaux et liste vide sont sans objet en S4 (fiche, § 5).

## 8. Migrations et retour arrière

Aucune migration : S4 ne touche ni la base ni le backend. Retour arrière : chaque étape est un commit indépendant ; revenir à `33d19b1` rend le frontend de S1 (sans route). Aucune donnée n'est concernée.

## 9. Risques et limites

| Id | Risque | Parade |
|---|---|---|
| S4-R1 | Transport simulé trop généreux, ou test qui passe par un vrai appel réseau | Seul le transport est simulé, le client réel est construit par le code de production (T1) ; `BACKEND_URL` de test distinct ; garde *autouse* contre les appels non simulés ; URL complète, méthode et nombre d'appels vérifiés ; vérifications réelles de l'étape 5 [rS4, C1] |
| S4-R2 | Backend figé : pages bloquées, healthcheck du frontend touché | Délai D4 (par phase, pas une durée totale) ; test du délai dépassé ; T9 (`/health` en `async def`) ; mesure réelle avec `pause` et requêtes concurrentes [rS4, I1, m3] |
| S4-R3 | Détail interne dans la page 503 | Template fixe ; `test_page_503_ne_montre_aucun_detail_interne` ; journalisation côté serveur seulement, testée (T8) |
| S4-R4 | Échappement Jinja2 désactivé | Templates `.html` avec l'échappement automatique par défaut (actif avec `Jinja2Templates`, vérifié par le reviewer) ; relu en revue |
| S4-R5 | Dépendances nouvelles (`jinja2`, `pytest`, `httpx2`, éventuellement `pydantic-settings`) | Versions résolues dans l'image, épinglées, `pip check`, justification dans chaque commit |
| S4-R6 | Vérification qui détruit des données | Seulement `stop`, `start`, `pause`, `unpause` ; jamais `down -v` sans notre accord |
| S4-R7 | Page 503 brève au démarrage | Attendu ; documenté dans le runbook ; AC-1 constaté après l'état final des healthchecks |
| S4-R8 | *Risque complémentaire identifié par l'agent :* constat d'AC-1 faussé par une lecture globale | Lecture par service (étape 5, point 1) |
| S4-R9 | Signature de `TemplateResponse` : l'ancienne forme `TemplateResponse(name, {"request": …})` lève une `TypeError` en starlette 1.10.0 (vérifié par le reviewer) [rS4, m1] | Signature `TemplateResponse(request, name, context, status_code=…)` obligatoire ; constaté au premier rouge de l'étape 3 ; STOP (point 2) si un avertissement bloquant apparaissait |
| S4-R10 | Conflit entre le cache de `get_settings()` et les tests qui changent `BACKEND_URL` | Fixture qui vide le cache avant et après chaque test, comme dans le backend |
| S4-R11 | `BACKEND_URL` avec identifiants ou chemin implicite ; concaténation qui double la barre oblique | Règle de validation de l'étape 2 ; appel sur `base_url` sans concaténation [rS4, I2] |

**Limites assumées :**

- pas de page HTML 404 (T5) ; pas de mise en forme soignée ; journalisation minimale (T8) ;
- **AC-1 n'est que partiellement vérifié en S4.** La vérification tourne sur le dépôt de travail et ses volumes, pas sur un clone propre. Le test depuis un clone propre est reporté à la vérification finale du socle en S5 (PLAN-SOCLE-001) [rS4, m7, écart documenté dans la revue]. D'ici là, la fin de S4 ne présente pas AC-1 comme entièrement satisfait ;
- la vérification du délai avec `pause` dépend de Docker sur le poste ;
- le client asynchrone de `httpx2` n'est pas utilisé ni sondé (T9) ;
- **JSON très imbriqué** (revue de PR, m2, limite validée par nous) : un corps de la forme `[[[…]]]` très profond fait lever `RecursionError` au décodage et donne une 500, et la taille du corps n'est pas bornée. Il faudrait un backend défaillant ou hostile ; l'interception n'est volontairement pas élargie.

## 10. Hors périmètre

Pages métier, formulaires, authentification (S5, puis F1) ; toute modification du backend ; les commandes du dépôt dans CLAUDE.md (S5).

## 11. S4 réalisée (2026-12-16)

**Commits** sur `chore/socle-s4-frontend` :

| Étape | Commit | Message |
|---|---|---|
| Plan | `ced8703` | `docs(s4): plan validé, revue du reviewer et décisions D1 à D5` |
| 1 | `e282ca9` | `chore(frontend): outillage de test et santé du frontend` |
| 2 | `286de71` | `feat(frontend): configuration BACKEND_URL` |
| 3 | `4e1e3e1` | `feat(frontend): client d'API et page d'accueil` |
| 4 | `1b646e3` | `feat(frontend): page d'erreur si backend indisponible` |
| 5 | `9ef3eb1` | `chore(compose): healthcheck du frontend et relation avec le backend` |
| 6 | `31d96dd` | `docs: architecture des trois services et bilan de S4` |
| Revue de PR | `7cff248` | `fix(frontend): corrections de la revue de PR S4` (I1, m1, m3, m6), puis un commit documentaire (revue recopiée, m2, m4, m5, m7, m8 ; un commit ne peut pas citer son propre hash : il sera reporté à la clôture de S4) |

**Résultat :**
- suite du frontend : `30 passed` ;
- AC-11 et AC-12 vérifiés par les tests et sur la pile réelle ;
- AC-1 **partiellement vérifié** : trois services `healthy` sur le dépôt de travail ; le test depuis un clone propre est prévu en S5.

Sorties réelles dans `doc/agent/journal.md`.

**Écarts et constats par rapport au plan :**
- **Rouges des étapes 2 et 3 :** le rouge est réel mais global. La collecte échouait (`ImportError`, puis `ModuleNotFoundError` au chargement de `conftest.py`), parce que les modules n'existaient pas encore. Le rouge de l'étape 4 est test par test (`14 failed, 16 passed`).
- **Cas paramétrés en plus :** `test_page_503_ne_montre_aucun_detail_interne` et `test_indisponibilite_journalisee_sans_corps` couvrent deux causes chacun (exception réseau, corps d'erreur), et `test_check_config_affiche_la_variable_sans_trace_de_pile` couvre la variable absente et la valeur vide. `test_check_config_n_affiche_pas_la_valeur_recue` a été ajouté à l'étape 2, comme pour le backend.
- **Texte de la page 503 :** reformulé après une première version maladroite. La phrase exigée par AC-12 est inchangée.
- **Journalisation :** les lignes apparaissent dans `docker compose logs frontend` sans préfixe de niveau. Aucune configuration de `logging` n'est faite : Python utilise son gestionnaire par défaut. Le niveau WARNING est vérifié par le test `caplog`.
- **Étape 5, point 2 :** `docker compose config frontend` affiche aussi les services dont le frontend dépend. Le contrôle « pas de variable de base » a été refait par `docker compose exec frontend env`. C'est une erreur de méthode de l'agent, corrigée et consignée.
- **Point d'arrêt n° 4 :** non déclenché, aucun comportement contraire à la fiche.
- **Revue de PR** ([PR-SOCLE-S4-review.md](../reviews/PR-SOCLE-S4-review.md)) : 0 bloquant, 1 important, 8 mineurs ; toutes les suites proposées ont été validées par nous et appliquées. La suite du frontend compte ensuite 35 cas.
