# SOCLE-S4 — Frontend distinct : page d'accueil et page d'erreur

- **Statut :** proposée par l'agent le 2026-12-16, reprise le même jour après nos deux relectures (§ 13), **validée par nous le 2026-12-16**. Décision **S4-D2 validée** ([ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md)) ; S4-D1, S4-D3, S4-D4 et S4-D5 **tranchées par nous le 2026-12-16** (voir § 8 et le [plan S4](../implementation-plans/PLAN-SOCLE-S4-frontend-accueil.md), § 3).
- **Fiche parente :** [SOCLE-001](SOCLE-001-socle-technique.md). Cette fiche précise l'étape S4. Elle **ne crée aucun AC officiel nouveau** : elle détaille AC-11, AC-12 et complète AC-1, qui figurent déjà dans SOCLE-001. Toute proposition supplémentaire est marquée « facultatif, à valider par nous ».
- **Plan :** section S4 de [PLAN-SOCLE-001](../implementation-plans/PLAN-SOCLE-001.md), rédigée le 2026-12-15, **avant S3a et S3b**. Elle n'a pas encore été réécrite ni revalidée (contrairement aux sections S3a et S3b) ; elle le sera après la validation de cette fiche.
- **Décisions liées :** [ADR-001](../adr/ADR-001-architecture-trois-services.md) (trois services), [ADR-003](../adr/ADR-003-client-de-test-httpx2.md) (`httpx2` pour les tests du backend), [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) (complément S3b, décision S3b-D6 et sa consigne pour S4), [ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md) (`httpx2` seul pour le client HTTP du frontend, S4-D2).
- **Critique du reviewer :** pas encore faite ; elle portera sur le plan S4.

Comme pour SOCLE-001, S3a et S3b, les sections « hypothèse » et « métrique » sont sans objet pour de l'infrastructure.

## 1. Problème et objectif

Après S3b, le frontend est une application FastAPI **sans aucune route** (S1) : http://127.0.0.1:8080 répond 404, il n'a ni healthcheck, ni client d'API, ni template. Aucune des six fonctionnalités ne peut avoir de page tant que le frontend ne sait pas appeler le backend et présenter une erreur lisible.

**Objectif de S4 (PLAN-SOCLE-001, section S4) :** la page d'accueil du frontend affiche l'état de l'API, obtenu **par HTTP** auprès du backend (`GET /health`), et une page d'erreur lisible, avec le statut 503, si le backend est indisponible.

**Ce que S4 prépare :** toutes les pages des fonctionnalités (F1 et suivantes) passeront par ce client d'API et par cette gestion d'erreur.

**Sources des exigences** (et non hypothèses de l'agent) :

- cahier des charges, §3 : frontend Python distinct, qui communique **exclusivement** avec le backend par HTTP/JSON ; le backend est le seul composant qui accède à la base ;
- SOCLE-001, US-4 : AC-11 et AC-12 ; US-1 : AC-1 (les trois services `healthy`) ;
- CLAUDE.md, « Architecture » : le frontend ne lit jamais la base, ne contient aucune règle métier, joint les services par leur nom DNS Compose ;
- décision S3b-D6 (2026-12-16, ADR-004) : le frontend ne doit pas être bloqué au démarrage par `depends_on: backend: service_healthy` si le backend est temporairement indisponible ;
- revue PR S2, point 1 : le choix du client HTTP du frontend (`httpx` ou `httpx2`) est soumis à notre validation.

## 2. Périmètre exact

**Dans S4 :**

- `GET /` du frontend : page d'accueil, rendue côté serveur avec Jinja2, qui indique si l'API est disponible ;
- une page d'erreur 503 « service momentanément indisponible », sans trace de pile ;
- un client d'API du frontend (URL du backend lue dans l'environnement, délai d'attente) ;
- `GET /health` du frontend et son healthcheck Docker (AC-1). **Ce healthcheck ne dépend jamais du backend** : il dit seulement que le processus du frontend répond (précision demandée par nous, § 13) ;
- la relation de démarrage entre `frontend` et `backend` dans `docker-compose.yml` (D1) ;
- les tests pytest du frontend, et leur configuration ;
- la documentation : architecture des trois services, runbook, journal, plan.

**Hors S4 :** voir § 10.

## 3. Utilisateurs

- **L'utilisateur du site :** il veut une page qui s'affiche, et un message compréhensible quand le service ne répond pas.
- **Nous, l'équipe :** nous voulons un client d'API et une gestion d'erreur réutilisables pour les pages de F1.
- **Docker Compose :** il s'appuie sur le healthcheck du frontend pour AC-1.
- **L'enseignant :** la grille de revue du cours demande « le frontend appelle-t-il uniquement l'API ? Les erreurs sont-elles compréhensibles ? » (p. 14).

## 4. Critères d'acceptation de l'étape (repris de SOCLE-001, sans modification)

### AC-11 — Frontend vers API

- **Given :** le backend est disponible.
- **When :** `GET /` sur le frontend.
- **Then :** la page HTML indique que l'API est disponible. L'information vient d'un appel HTTP à `http://backend:8000/health`, sans accès à la base.

### AC-12 — Backend indisponible

- **Given :** le backend est injoignable ou en erreur.
- **When :** `GET /` sur le frontend.
- **Then :** une page lisible « service momentanément indisponible » avec le statut 503, sans trace de pile.

Le sens exact de « en erreur » n'est pas fixé par SOCLE-001 : voir D3 et D4 (§ 8).

### AC-1 (complété en S4) — Démarrage

- **Given :** un clone propre où `.env` a été copié depuis `.env.example`.
- **When :** `docker compose up --build -d`.
- **Then :** `db`, `backend` et `frontend` atteignent l'état `healthy`.
- Aujourd'hui, seuls `db` et `backend` ont un healthcheck ; le frontend est seulement `Up`. AC-1 ne sera complet qu'avec S4.
- **Moment de la vérification** (précision de méthode, le critère reste inchangé) : AC-1 est constaté seulement **après que les trois healthchecks ont atteint leur état final**, c'est-à-dire quand aucun service n'est plus en `starting`. *Complément de l'agent (risque S4-R8, non demandé par nous) :* l'état de chaque service est lu séparément (`docker inspect` par service), et non par une recherche de « healthy » dans la sortie globale de `docker compose ps` : cette erreur de lecture a été commise par l'agent lors de la vérification de S3b (journal du 2026-12-16).

## 5. Preuves prévues (AC → tests ou commandes)

| AC | Preuve prévue | Nature |
|---|---|---|
| AC-11 | `test_accueil_affiche_api_disponible` (nom du plan) : backend simulé qui répond 200 ; la page contient l'indication « disponible » ; le transport simulé vérifie que l'URL appelée est exactement `BACKEND_URL + "/health"` | pytest, Given / When / Then |
| AC-11 | `curl -s localhost:8080/` sur la pile réelle | commande |
| AC-12 | `test_accueil_backend_injoignable_affiche_page_503`, `test_accueil_backend_en_erreur_500_affiche_page_503` (noms du plan) ; cas supplémentaires selon D3 et D4 (backend 503, délai dépassé, 4xx ou réponse inattendue) | pytest |
| AC-12 | `docker compose stop backend`, puis `curl -s -w ' %{http_code}' localhost:8080/` (503 lisible), puis `start backend` ; selon D3, aussi `stop db` | commande |
| AC-1 | Attente jusqu'à ce qu'aucun des trois services ne soit plus en `starting` (lecture par service avec `docker inspect -f '{{.State.Health.Status}}'`), **puis** `docker compose ps` : trois services `healthy` | commande (comme en S1 à S3b, pas de test pytest) |
| Healthcheck du frontend indépendant du backend | `test_health_frontend_reste_sain_quand_le_backend_est_arrete` (nom proposé) : **Given** un backend simulé injoignable ; **When** `GET /health` sur le frontend ; **Then** 200, et le transport simulé n'a reçu **aucun** appel | pytest, Given / When / Then (test demandé par nous, § 13 ; ce n'est pas un nouvel AC officiel) |
| Healthcheck du frontend indépendant du backend | `docker compose stop backend`, puis lecture répétée de l'état du frontend pendant au moins la durée d'échec de son healthcheck : il reste `healthy` ; puis `start backend` | commande |

Dans les tests, **seule la dépendance externe est simulée** : le backend, vu depuis le frontend, par un transport HTTP simulé injecté dans le client. Le rendu de la page (template, statut, contenu) est vérifié pour de vrai.

Cas à couvrir (CLAUDE.md, rubrique Tests), adaptés à une page sans formulaire ni authentification :

- **nominal :** backend disponible ;
- **vivacité du frontend :** `GET /health` du frontend répond 200 même quand le backend est injoignable ;
- **dépendance indisponible :** backend injoignable, backend en erreur 500, et selon D3 et D4 : backend 503, délai dépassé, réponse inattendue ;
- **ressource inexistante :** route inconnue du frontend (comportement à préciser dans le plan) ;
- **données invalides, conflit, 401, 403, créneaux, liste vide :** sans objet en S4 (pas de formulaire, pas de compte, pas de ressource métier).

## 6. Dépendances avec le socle existant

| Étape | Ce dont S4 dépend | Conséquence pour S4 |
|---|---|---|
| S1 | Frontend FastAPI sans route ; `requirements.txt` (`fastapi`, `uvicorn`) annonce Jinja2 et le client HTTP pour S4 ; `requirements-dev.txt` annonce pytest pour S4 ; image `python:3.12.14-slim` sans `curl` ; port `127.0.0.1:${FRONTEND_PORT:-8080}` vers 8000 | Dépendances à ajouter et à épingler ; healthcheck en Python (`urllib`), comme celui du backend |
| S2 | `filterwarnings = error` (décision S2) ; avec `httpx`, le `TestClient` de FastAPI émet une `StarletteDeprecationWarning` (ADR-003) ; pytest et `httpx2` sont dans l'image d'exécution du backend (compromis noté dans le runbook) | Les tests du frontend ont besoin de `httpx2` pour le `TestClient`, sauf exception ciblée ; même compromis d'image à reconduire ou non |
| S3a | Configuration du backend par `pydantic-settings`, avec un arrêt sur un message d'une ligne qui nomme la variable (AC-4, backend seulement) | Modèle possible pour `BACKEND_URL` (D5) |
| S3b | `/health` du backend : 200 `{"status":"ok","database":"ok"}` ou 503 `{"status":"degraded","database":"unavailable"}` ; backend `unhealthy` environ 50 s après l'arrêt de la base ; tentative de connexion à la base bornée à 2 s ; décision S3b-D6 | Le frontend doit traiter le 503 (D3) ; son délai d'attente doit tenir compte des 2 s du backend (D4) ; sa dépendance au backend ne doit pas exiger `service_healthy` (D1) |

## 7. Notions du cours à appliquer

| Notion | Où dans le cours | À quoi elle sert en S4 |
|---|---|---|
| Trois services ; le frontend sert le HTML, appelle l'API, présente réponses et erreurs ; il ne doit ni accéder à la base ni décider des règles métier ; il est serveur pour le navigateur et client du backend | séance 4, §5.1, p. 8 | Toute l'architecture de S4 |
| Rendu côté serveur, Jinja2 injecte dans le HTML les données reçues du backend, le frontend passe par un client d'API | séance 4, §5.2, p. 8 | Templates et client d'API |
| Post/Redirect/Get ; validations de confort revalidées par le backend | séance 4, §5.2, p. 9 | **Sans objet en S4** (aucun formulaire) ; le client d'API ne doit pas l'empêcher en F1 |
| Les services se joignent par leur nom (DNS du réseau Compose) | p. 3 | `http://backend:8000`, jamais une IP |
| Mocker une dépendance externe, ne pas mocker ce que l'on vérifie | séance 2, §3.6, p. 6 | Backend simulé ; rendu de la page réel |
| Grille de revue « Frontend » | p. 14 | Critère de la revue de PR |

## 8. Décisions (toutes tranchées par nous ; S4-D2 par ADR-006, les autres le 2026-12-16)

| Id | Sujet | Statut |
|---|---|---|
| S4-D1 | Relation de démarrage entre `frontend` et `backend` | **Validée par nous le 2026-12-16** : option a, `service_started` |
| S4-D2 | Bibliothèque HTTP du client d'API du frontend | **Validée par nous le 2026-12-16** : option a, `httpx2==2.18.1` seul ([ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md)) |
| S4-D3 | Affichage quand le backend répond 503 (base indisponible) | **Validée par nous le 2026-12-16** : option a, page 503 |
| S4-D4 | Délai d'attente du client, et traitement des réponses 4xx ou inattendues | **Validée par nous le 2026-12-16** : 5 s ; option a (seul 200 + `status: ok` = disponible) |
| S4-D5 | Lecture et validation de `BACKEND_URL` | **Validée par nous le 2026-12-16** : `pydantic-settings`, validation au démarrage ; pas d'extension d'AC-4 |

### S4-D1 — Relation de démarrage entre `frontend` et `backend`

**Contexte.** Le plan (2026-12-15) prévoit `depends_on: backend: condition: service_healthy` et le marque « à revoir en S4 ». Notre décision S3b-D6 l'interdit : si la base est en panne au démarrage, le backend reste `unhealthy` et le frontend ne démarrerait jamais, ce qui empêcherait de montrer AC-12.

| Option | Avantages | Inconvénients |
|---|---|---|
| **a)** `depends_on: backend: condition: service_started` | Ordre de démarrage explicite et lisible dans Compose ; respecte S3b-D6 ; `docker compose up frontend` démarre aussi le backend (et, par lui, `db`) | Compose attend seulement que le **conteneur** du backend soit lancé, pas que l'**API** soit disponible (voir ci-dessous) : pendant les premières secondes, l'accueil affiche la page 503 |
| **b)** Aucun `depends_on` vers le backend | Indépendance totale ; le frontend gère seul l'indisponibilité, ce qu'exige déjà AC-12 | L'ordre de démarrage n'est pas documenté dans Compose ; `up frontend` seul ne lance pas le backend |
| **c)** `service_healthy` (plan initial) | Le frontend ne démarre qu'avec un backend sain | **Contraire à S3b-D6** : à n'envisager que si nous revenons sur cette décision |

**Conteneur démarré ou API disponible : deux états différents.**

- **Conteneur du backend démarré** (`running`) : Docker a lancé le processus principal du conteneur. C'est **tout** ce que garantit `service_started`. À ce moment, le backend peut encore vérifier sa configuration, appliquer les migrations ou lancer uvicorn : il ne répond pas forcément aux requêtes.
- **API du backend réellement disponible** : uvicorn écoute et `GET /health` répond 200 `{"status":"ok","database":"ok"}`, ce qui suppose aussi la base joignable (S3b). C'est ce que reflète l'état `healthy` du healthcheck du backend, et ce que constate le frontend à chaque appel.
- Un conteneur peut donc être démarré alors que l'API n'est pas disponible : au démarrage, base en panne (503, S3b-D6), ou backend figé. Le frontend ne se fie jamais à l'état du conteneur : il décide page par page, d'après la réponse réelle de l'API (D3, D4).

**Conséquences de `service_started` (option a), à vérifier par commande lors de l'implémentation :**

- `depends_on` ne règle que **l'ordre au démarrage** : Compose lance le conteneur du backend avant celui du frontend, sans attendre son healthcheck ;
- une fois démarré, le frontend **ne suit pas** l'état du backend : si le backend s'arrête (`docker compose stop backend`), plante ou devient `unhealthy`, le frontend continue de tourner. Ce comportement attendu repose sur l'absence de l'option `restart: true` dans `depends_on` ; il n'a pas encore été vérifié sur notre pile ;
- au redémarrage du backend (`start backend`), le frontend n'est pas redémarré ; ses pages retrouvent l'API dès que le backend répond.

**Indépendance du frontend, quelle que soit l'option retenue (a ou b) :** quand le backend s'arrête, le frontend reste démarré et `healthy` (son healthcheck ne dépend jamais du backend), et chaque page qui a besoin de l'API affiche la page 503 (AC-12). C'est ce que vérifient le test et la commande du § 5 sur le healthcheck du frontend.

### S4-D2 — Bibliothèque HTTP du client d'API

**Contexte.** Le client doit appeler le backend avec un délai d'attente, et les tests doivent pouvoir injecter un transport simulé. Le `TestClient` des tests du frontend exige `httpx2` sous `filterwarnings = error` (ADR-003).

| Option | Avantages | Inconvénients |
|---|---|---|
| **a)** `httpx2` pour le client **et** pour les tests | Une seule bibliothèque HTTP ; cohérent avec ADR-003 ; pas d'avertissement | Projet jeune (depuis mai 2026, ADR-003) ; présence et comportement de `MockTransport` et des exceptions **non vérifiés** à ce jour |
| **b)** `httpx` (0.29.0 constaté en S2) pour le client, `httpx2` pour le `TestClient` | `httpx` est ancien et très documenté | Deux bibliothèques quasi identiques dans l'image ; risque de confusion entre leurs exceptions et leurs transports ; à vérifier sous `filterwarnings = error` |

**Vérification réelle obligatoire avant notre décision** (aucune option n'est privilégiée tant qu'elle n'est pas faite) : dans l'image `python:3.12.14-slim`, pour `httpx2` comme pour `httpx`, l'agent vérifiera et consignera dans le journal :

- l'installation et la version résolue ;
- l'existence de `MockTransport` et son usage pour simuler une réponse 200, 500 et 503 ;
- les exceptions réellement levées pour un backend injoignable (connexion refusée) et pour un délai dépassé, et leur classe commune ;
- l'absence de tout avertissement sous `python -W error`, y compris avec le `TestClient` de FastAPI dans la même image ;
- **dans une même image Docker, avec toutes les dépendances de l'option installées ensemble** (et non bibliothèque par bibliothèque) : la compatibilité avec le `TestClient` de FastAPI (qui s'appuie sur `httpx2`, ADR-003), les **exceptions** que le client d'API devra intercepter et les **transports** utilisés par les tests. Pour l'option b, cela inclut de vérifier qu'un `MockTransport` de `httpx` fonctionne avec un client `httpx`, que les exceptions de `httpx` et de `httpx2` ne sont pas confondues, et que les deux paquets cohabitent sans conflit de version.

Les sorties réelles nous seront présentées ; nous choisirons ensuite. La décision sera tracée dans un ADR.

**Décision (validée par nous le 2026-12-16, après la sonde réelle) : option a, `httpx2==2.18.1` seul**, pour le client d'API du frontend et pour le `TestClient` de FastAPI. Raisons : une seule hiérarchie d'exceptions, un seul écosystème de transports, risque concret de confusion reproduit avec l'option b (dans une application de test jouet, et non le frontend réel, la réponse a été 500 au lieu de 503 quand la route interceptait la classe d'exception de l'autre bibliothèque), cohérence avec ADR-003. Risque résiduel : la jeunesse de `httpx2`, limitée par l'épinglage exact. Détail des résultats et limites : [ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md) ; méthode et sorties : `doc/agent/journal.md` (sonde du 2026-12-16).

### S4-D3 — Affichage quand le backend répond 503 (base indisponible)

**Contexte.** Le plan écrit « Règle retenue : un backend qui répond 503 (base dégradée) est traité comme indisponible et donne la page 503 ». Cette règle n'a jamais été validée explicitement, et AC-12 dit seulement « injoignable ou en erreur ».

| Option | Avantages | Inconvénients |
|---|---|---|
| **a)** Page 503 « service momentanément indisponible » (règle du plan) | Simple ; le frontend n'interprète pas le contenu de la réponse ; cohérent avec S3b-D6 (backend `unhealthy`) ; une page métier serait de toute façon inutilisable sans base | Message moins précis : l'utilisateur ne sait pas si c'est l'API ou la base |
| **b)** Accueil en 200 avec « API joignable, base indisponible » | Information plus fine | Le frontend lit et interprète le champ `database` ; un 200 alors que rien ne fonctionne ; s'écarte de l'esprit d'AC-12 et demanderait un critère supplémentaire |

**Proposition privilégiée par l'agent : option a**, pour les avantages ci-dessus. Ce n'est pas une décision : l'option b reste ouverte jusqu'à notre choix.

### S4-D4 — Délai d'attente, réponses 4xx ou inattendues

**Contexte.** Sans délai, un backend figé bloquerait chaque page du frontend. Le plan ne couvre que l'erreur réseau et les réponses 5xx ; une réponse 404, une redirection ou un JSON inattendu n'ont pas de comportement défini.

**Question 1 — valeur du délai d'attente du client.**

| Option | Avantages | Inconvénients |
|---|---|---|
| **a)** 5 s | Au-dessus des 2 s de la tentative de connexion du backend vers la base : le backend a le temps de répondre 503 avant que le frontend abandonne | Un backend figé fait attendre l'utilisateur 5 s avant la page 503 |
| **b)** environ 3 s | Page d'erreur plus rapide | Marge faible au-dessus des 2 s du backend : risque de couper avant son 503 |
| **c)** valeur configurable par variable d'environnement | Souple | Une variable de plus à documenter, à valider et à tester, sans besoin identifié |

**Proposition privilégiée par l'agent : option a (5 s), à confirmer par les tests** : un test où le transport simulé dépasse le délai doit donner la page 503, et la vérification réelle mesurera la durée de la page 503 quand le backend est arrêté. Ce n'est pas une décision.

**Question 2 — traitement des réponses inattendues du backend.**

| Option | Avantages | Inconvénients |
|---|---|---|
| **a)** Seule une réponse **200 dont le corps JSON contient `"status": "ok"`** signifie « API disponible ». **Toute autre issue** donne la page 503 : erreur réseau, délai dépassé, réponse 5xx (dont 503), 4xx, redirection (non suivie), corps qui n'est pas du JSON, JSON sans le champ attendu, ou `status` différent de `"ok"` | Aucun cas non traité ; jamais de 500 côté frontend pour une réponse du backend | Un bug de contrat (par exemple une 404 après un changement d'URL) est présenté comme « indisponible » ; il faut le diagnostiquer autrement |
| **b)** Seules les erreurs réseau, le délai dépassé et les 5xx donnent la page 503 ; une 4xx ou un corps inattendu devient une erreur du frontend | Distingue panne et bug | Une réponse inattendue risque une 500 côté frontend, contraire à l'esprit de « jamais de 500 » (CLAUDE.md) |

**Proposition privilégiée par l'agent : option a.** Ce n'est pas une décision.

**Dans tous les cas, aucun détail interne n'est exposé** : la page 503 a un contenu fixe, identique pour toutes les causes. Elle ne montre ni le statut reçu du backend, ni son corps, ni l'URL du backend, ni le nom ou le message de l'exception, ni une trace de pile. Des tests le vérifieront (risque S4-R3).

**Journaux serveur.** La cause réelle d'une erreur (type d'exception, statut reçu, délai dépassé) **peut** être consignée dans les journaux serveur du frontend (sortie du conteneur, lue par `docker compose logs frontend`), pour le diagnostic. Ces informations restent côté serveur : elles ne sont **jamais** montrées à l'utilisateur, ni dans la page, ni dans les en-têtes. Les journaux eux-mêmes ne doivent contenir ni corps de réponse complet, ni secret, ni donnée personnelle. Le format et le niveau de ces journaux seront précisés dans le plan ; la journalisation détaillée côté backend reste une dette notée pour F1.

### S4-D5 — Lecture et validation de `BACKEND_URL`

**Contexte.** Deux questions distinctes sont à séparer.

- **L'obligation.** Le plan initial (2026-12-15, section S4, non revalidée) annonce `BACKEND_URL` comme **obligatoire** : le frontend ne doit pas deviner l'adresse du backend. Cette obligation vient du plan ; elle n'est pas une décision nouvelle de l'agent. Le revalider fera partie de la validation du plan S4. Elle exclut une valeur par défaut silencieuse (par exemple `http://backend:8000` inscrite dans le code).
- **La façon de la faire respecter.** L'obligation dit **que** la variable doit être fournie ; elle ne dit **ni comment** elle est lue et validée, **ni quand** une absence ou une valeur invalide est détectée. AC-4 ne concerne que le backend.

**Question 1 — lecture et validation.**

| Option | Avantages | Inconvénients |
|---|---|---|
| **a)** `pydantic-settings`, comme le backend (S3a) | Même modèle que le backend ; validation d'URL fournie | Une dépendance de plus dans le frontend |
| **b)** `os.environ` lu à la main, avec un message d'erreur explicite | Aucune dépendance | Validation d'URL à écrire et à tester soi-même |

**Question 2 — moment de la détection.**

| Option | Avantages | Inconvénients |
|---|---|---|
| **a)** Au démarrage du conteneur : arrêt avec un message d'une ligne qui nomme la variable, comme `check_config` dans `entrypoint.sh` côté backend (S3a) | Erreur visible tout de suite ; le frontend n'est jamais `healthy` avec une configuration fausse | Un mécanisme de démarrage de plus dans le frontend ; la lecture doit rester paresseuse pour que les tests puissent fournir leur propre valeur (leçon de S3a) |
| **b)** À la première requête qui appelle le backend : page d'erreur | Rien à ajouter au démarrage | Un frontend `healthy` mais inutilisable ; l'erreur de configuration se confond avec une panne du backend |

L'option « valeur par défaut » n'est pas listée : elle contredit l'obligation du plan.

**Facultatif, à valider par nous :** étendre AC-4 au frontend (`BACKEND_URL` absente ou invalide → arrêt avec un message d'une ligne qui nomme la variable). Ce serait un **critère complémentaire**, distinct des exigences du professeur ; il n'est pas ajouté sans notre accord. Il n'a de sens qu'avec l'option a de la question 2.

## 9. Ambiguïtés et risques

### Ambiguïtés relevées (non tranchées par l'agent)

1. **Plan contradictoire sur `depends_on`** : `service_healthy` dans le plan, interdit par S3b-D6 (→ D1).
2. **Client HTTP non choisi** : réservé à notre validation depuis la revue PR S2, point 1 (→ D2). **Résolu le 2026-12-16** : `httpx2` seul (ADR-006).
3. **« En erreur » dans AC-12** : la règle « backend 503 → page 503 » du plan n'a jamais été validée (→ D3).
4. **Réponses 4xx ou inattendues** : non couvertes par le plan (→ D4).
5. **Comportement si `BACKEND_URL` manque** : non défini (→ D5).
6. **Portée de `GET /health` du frontend** : le plan dit qu'il « indique seulement que le frontend est vivant ». S'il interrogeait le backend, une panne de la base rendrait toute la pile `unhealthy` en cascade. **Précisé lors de notre première relecture** : le healthcheck du frontend ne dépend jamais du backend (§ 13), avec un test et une commande dédiés (§ 5).
7. **Route inconnue du frontend** : la réponse attendue (page HTML 404 ou réponse par défaut de FastAPI) n'est pas définie.
8. **Commandes du dépôt** : les tests du frontend (`docker compose run --build --rm --no-deps frontend pytest -v`, selon le plan) ne figurent pas dans CLAUDE.md, dont la mise à jour est prévue en S5.

### Risques

| Id | Risque | Parade proposée |
|---|---|---|
| S4-R1 | Un transport simulé trop généreux fait passer les tests sans rien prouver (cours p. 6) | Le transport vérifie l'URL et la méthode exactes ; vérification complémentaire sur la pile réelle (`stop backend`, et `stop db` selon D3) |
| S4-R2 | Pas de délai d'attente : un backend figé bloque chaque page | D4 ; un test du délai dépassé |
| S4-R3 | Détail technique ou trace de pile dans la page 503 | Contenu fixe du template ; test qui vérifie l'absence de détail interne (comme le critère complémentaire validé pour AC-7) |
| S4-R4 | Échappement Jinja2 désactivé par erreur | Garder l'échappement automatique par défaut des templates `.html` ; à relire en revue |
| S4-R5 | Dépendances nouvelles (Jinja2, client HTTP, pytest, éventuellement `pydantic-settings`) | Versions épinglées après résolution réelle dans l'image ; chacune justifiée dans le message de commit |
| S4-R6 | Vérification réelle qui modifie l'environnement | Uniquement `stop` et `start` ; jamais `down -v` sans notre accord |
| S4-R7 | Démarrage : l'accueil affiche brièvement la page 503 tant que le backend n'est pas prêt (selon D1) | Comportement attendu et documenté dans le runbook ; AC-1 n'est constaté qu'après l'état final des trois healthchecks |
| S4-R8 | *Risque complémentaire identifié par l'agent, non demandé par nous :* constat d'AC-1 faussé par une lecture globale de `docker compose ps` (erreur commise par l'agent en S3b) | Lecture de l'état de chaque service séparément |

## 10. Hors périmètre

- Toute page métier, tout formulaire (donc pas encore de Post/Redirect/Get), toute authentification (cookies, JWT, CSRF) : F1 et suivantes, après S5.
- Les primitives de sécurité (hachage, JWT) : S5.
- La mise en forme soignée (CSS, charte graphique) : une page lisible suffit.
- Toute lecture de la base par le frontend : interdite (cahier des charges, §3).
- Toute modification du backend : aucune n'est prévue en S4.
- Les commandes du dépôt dans CLAUDE.md : prévues en S5.

## 11. Évaluation technique

| Domaine | Impact |
|---|---|
| Base | Aucun. |
| Métier | Aucun. |
| API (backend) | Aucun changement ; le frontend consomme `GET /health` tel que défini en S3b. |
| Frontend | `GET /`, page d'erreur 503, `GET /health`, client d'API, templates, configuration. |
| Autorisation | Aucune (pages publiques). |
| Docker | Healthcheck du frontend ; relation avec le backend (D1) ; variable `BACKEND_URL`. |
| Dépendances | Ajouts dans `frontend/requirements*.txt`, selon D2 et D5. |

**Taille : S** (deux pages, un client, une configuration, un healthcheck).

## 12. Étapes de réalisation proposées

Sur la branche `chore/socle-s4-frontend`, après validation de cette fiche, puis du plan :

0. **docs :** réécriture de la section S4 du plan avec nos décisions D1 à D5, critique du sous-agent `reviewer` recopiée dans `doc/reviews/PLAN-SOCLE-S4-review.md`. **STOP** pour notre validation du plan.
1. **chore(frontend) :** dépendances épinglées et justifiées, `pytest.ini` (`filterwarnings = error`), `conftest.py`. Vérification : la suite du frontend se lance.
2. **feat(frontend) :** configuration `BACKEND_URL`, client d'API et `GET /` (AC-11). Tests écrits d'abord, rouge noté dans le journal.
3. **feat(frontend) :** page 503 (AC-12) : backend injoignable, erreur 500, et les cas retenus en D3 et D4.
4. **chore(compose) :** `GET /health` du frontend (test d'indépendance vis-à-vis du backend écrit d'abord), son healthcheck et la relation choisie en D1 (AC-1). Vérification réelle : trois services `healthy` **après l'état final des trois healthchecks** ; `stop backend` : page 503 et frontend toujours `healthy` ; `stop db` selon D3.
5. **docs :** `doc/architecture/architecture.md` (diagramme des trois services et des flux), runbook, bloc « S4 réalisée » du plan, journal ; ADR si D2 le demande.
6. **Revue :** relecture du diff complet par le `reviewer`, recopiée dans `doc/reviews/PR-SOCLE-S4-review.md`. **STOP** pour notre relecture ; l'agent ne fusionne pas.

Chaque commit laisse l'application fonctionnelle.

## 13. Décisions prises par nous

**Fiche validée par nous le 2026-12-16. S4-D2 validée le 2026-12-16 (ADR-006) ; S4-D1, S4-D3, S4-D4 et S4-D5 ne sont pas tranchées.**

**Précisions demandées par nous lors de la première relecture (2026-12-16)**, intégrées par l'agent dans cette version :

1. D1 : préciser les conséquences de `service_started` et l'indépendance du frontend quand le backend s'arrête.
2. D2 : garder les deux options sans trancher ; vérification réelle de `httpx2`, de `httpx` et de `MockTransport` obligatoire avant notre décision.
3. D3 : garder les deux options ; indiquer que la proposition privilégiée est l'option a.
4. D4 : indiquer 5 s comme proposition privilégiée, à confirmer par les tests ; définir explicitement le traitement des réponses inattendues, sans exposer de détail interne.
5. D5 : préciser que `BACKEND_URL` est annoncée comme obligatoire dans le plan initial, et distinguer cette obligation du choix de la validation au démarrage.
6. Ajouter un test de `GET /health` du frontend qui vérifie que le frontend reste sain quand le backend est arrêté.
7. Préciser que le healthcheck du frontend ne dépend jamais du backend.
8. Préciser que la vérification d'AC-1 intervient après le passage des trois healthchecks à leur état final.

**Précisions demandées par nous lors de la seconde relecture (2026-12-16)**, intégrées par l'agent :

1. D1 : clarifier la distinction entre conteneur du backend démarré et API du backend réellement disponible.
2. D2 : préciser que la vérification contrôle la compatibilité des bibliothèques avec le `TestClient` de FastAPI, leurs exceptions et leurs transports, dans la même image Docker.
3. D4 : préciser que les causes des erreurs peuvent être consignées dans les journaux serveur, sans exposer à l'utilisateur les détails internes, les corps de réponse ou des informations sensibles.
4. S4-R8 : le conserver uniquement comme risque complémentaire identifié par l'agent, et non comme exigence demandée par nous.

**Décision S4-D2 (2026-12-16)**, prise par nous après la sonde technique réelle de l'agent (journal) : option a, `httpx2==2.18.1` seul pour le client HTTP du frontend et le `TestClient` de FastAPI. Justifications : une seule hiérarchie d'exceptions, un seul écosystème de transports, risque concret de confusion reproduit avec l'option b, cohérence avec ADR-003. Risque résiduel documenté : jeunesse de `httpx2`. Trace : [ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md).

Les critères officiels AC-1, AC-11 et AC-12 ne sont pas modifiés.
