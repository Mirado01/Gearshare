# Critique du plan PLAN-SOCLE-S4 par le sous-agent `reviewer`

- **Date :** 2026-12-16.
- **Objet :** [PLAN-SOCLE-S4-frontend-accueil.md](../implementation-plans/PLAN-SOCLE-S4-frontend-accueil.md) (version initiale, non suivie) et la fiche validée [SOCLE-S4](../features/SOCLE-S4-frontend-accueil.md).
- **Nature :** critique automatisée par le sous-agent `reviewer` (lecture seule), demandée par l'agent à notre demande. Ce n'est pas une revue par un pair.
- Le texte ci-dessous est **recopié tel quel**, sans reformulation. Les suites données sont à la fin.

---

# Revue critique du plan PLAN-SOCLE-S4 (frontend : page d'accueil et page d'erreur)

**En bref :** le plan suit fidèlement la fiche validée et présente correctement les décisions ouvertes. Il découpe les étapes dans le bon ordre et prévoit une vérification réelle sérieuse. Je relève pourtant un défaut critique : la façon de simuler le backend (T1) rend les tests d'AC-11 en partie tautologiques. Ils pourraient aussi passer pour une mauvaise raison, par un vrai appel réseau. Plusieurs points importants restent à préciser avant l'implémentation : synchrone ou asynchrone, normalisation de l'URL, JSON non objet, preuve « sans accès à la base », journalisation promise par la fiche, interaction entre D3 b et D4 Q2 a.

## Ce que j'ai vérifié par exécution

Toutes les commandes ont tourné dans des conteneurs jetables (`docker run --rm`), avec des scripts placés dans `/tmp/claude-1000/s/908866666908/scratchpad/sonde/`, hors du dépôt. Je n'ai touché à aucun fichier ni à aucun conteneur du projet.

1. `docker compose version` → `Docker Compose version 2.40.3+ds1-0ubuntu1~24.04.1`.

2. Sonde `s1.py`, lancée dans `gearshare-backend:latest` (`--network none`, `--entrypoint python`, `-I`). Sortie :
   ```
   'http://backend:8000' -> 'http://backend:8000/'
   'http://backend:8000/' -> 'http://backend:8000/'
   'http://u:p@backend:8000/x?q=1#f' -> 'http://u:p@backend:8000/x?q=1#f'
   'ftp://backend' -> ERREUR ValidationError
   httpx2 2.18.1
   base 'http://backend:8000' -> http://backend:8000/health status 307 follow_redirects False
    timeout Timeout(timeout=5)
   base 'http://backend:8000/' -> http://backend:8000/health status 307 follow_redirects False
   ...
   TestClient signature: (self, app, base_url='http://testserver', raise_server_exceptions=True, ..., follow_redirects=True, ...)
   starlette 1.10.0 fastapi 0.168.1
   ```
   Ce que j'en tire :
   - `HttpUrl` (pydantic) ajoute une barre oblique finale.
   - `HttpUrl` accepte un identifiant et un mot de passe, une requête, un fragment et un chemin.
   - `httpx2` fusionne `base_url` et `/health` correctement, avec ou sans barre finale.
   - `httpx2` ne suit pas les redirections par défaut.
   - Le `TestClient` relance bien les exceptions du serveur par défaut (`raise_server_exceptions=True`).

3. Sonde `s2.py`, lancée dans `gearshare-frontend:latest` après `pip install --user jinja2 httpx2==2.18.1`, dans ce seul conteneur jetable. Version résolue : `Jinja2 3.1.6`, `MarkupSafe 3.0.4`. Sortie utile :
   ```
   nouvelle 503 text/html; charset=utf-8 <p>&lt;b&gt;</p>
   ancienne -> exception TypeError unhashable type: 'dict'
   inconnue 404 application/json {"detail":"Not Found"}
   ```
   Ce que j'en tire :
   - L'échappement automatique est actif avec `Jinja2Templates`.
   - L'ancienne signature `TemplateResponse(name, {"request": ...})` provoque une **TypeError** en starlette 1.10.0, et non un avertissement de dépréciation.
   - Par défaut, une route inconnue donne une 404 en JSON.
   - La ligne `ResourceWarning` apparue dans cette sortie venait de mon propre script (fichier non fermé), pas de Jinja2.

4. Sonde `s3.py` (client `httpx2` non fermé, connexion refusée, `-X dev`, `-W error` par `simplefilter`) : aucun avertissement. Ce cas est limité : aucune connexion n'a abouti. Je ne conclus rien pour un client non fermé après une connexion réussie.

5. Journal S3b, ligne 709 : `docker compose stop db` n'a pas arrêté le backend. Sur ce poste, `stop` ne se propage donc pas aux services dépendants. C'est un indice pour D1 a, pas une preuve.

## Ce que je n'ai fait que lire

Le plan, la fiche SOCLE-S4, ADR-006, la section S4 d'origine de PLAN-SOCLE-001, `frontend/` (Dockerfile, requirements, `main.py`), `docker-compose.yml`, `.env.example`, et côté backend `config.py`, `check_config.py`, `entrypoint.sh`, `tests/conftest.py`, `pytest.ini` et les requirements. Je n'ai pas relu le PDF du cours : les renvois de page du plan reprennent ceux de la fiche validée.

## Critique

**C1. L'override du client entier rend la preuve d'AC-11 tautologique, et des tests peuvent passer par un vrai appel réseau.**

- *Emplacement :* plan, § 4 T1 ; étape 3 (`test_accueil_affiche_api_disponible`) ; § 9 S4-R1.
- *Problème 1, tautologie.* T1 remplace `get_api_client` par un client que le test construit lui-même, avec son `base_url`, son délai et son `follow_redirects`. L'assertion « exactement une requête GET vers `BACKEND_URL + "/health"` » vérifie alors l'URL que le test a fixée, pas celle que le code de production lit dans `get_settings()`. Le `base_url` réel et `follow_redirects=False` ne sont couverts par aucun test pytest. Or D4 Q2 a s'appuie justement sur le comportement « redirection non suivie » : le cas 307 passerait même si le client de production suivait les redirections. Seul le délai est testé (`test_client_api_utilise_le_delai_retenu`). La parade S4-R1 (« URL, méthode et nombre d'appels vérifiés ») ne couvre donc pas ce qu'elle annonce.
- *Problème 2, faux vert.* Les tests tournent par `docker compose run --no-deps frontend`, donc avec `BACKEND_URL=http://backend:8000` fourni par Compose dès l'étape 2, et sans backend. Un test qui oublierait l'override ferait un vrai appel vers `backend`. La résolution échouerait (`ConnectError`), la page serait une 503, et `test_accueil_backend_injoignable_affiche_page_503` passerait sans transport simulé. Le rouge peut donc venir d'une mauvaise raison.
- *Correction :*
  - N'injecter que le **transport** : une dépendance `get_transport` remplacée dans les tests, ou une fabrique `construire_client(settings, transport=None)` utilisée par `get_api_client`. Le client réel (`base_url` issu de la configuration, délai, `follow_redirects`) est alors construit par le code de production dans tous les tests.
  - Dans `conftest.py`, imposer pour toute la session un `BACKEND_URL` de test distinct, par exemple `http://backend-simule.test:8000`, et vider le cache de `get_settings()`.
  - Ajouter une fixture *autouse* qui fait échouer explicitement tout test qui n'a pas installé de transport simulé, par exemple un transport par défaut qui lève `AssertionError("appel réseau non simulé")`.
  - Dans le test d'AC-11, vérifier l'URL complète reçue par le transport : `http://backend-simule.test:8000/health`.
  - Ajouter `test_client_api_ne_suit_pas_les_redirections` si D4 Q2 a est retenue.

## Important

**I1. Synchrone ou asynchrone non précisé : un risque réel de violer « le healthcheck ne dépend jamais du backend ».**

- *Emplacement :* étapes 1, 3 et 4 ; T1 et T6 ; étape 5, points 3 et 5.
- *Problème :* le plan ne dit pas si les routes sont `def` ou `async def`, ni si le client est `httpx2.Client` ou `AsyncClient`. ADR-006 n'a sondé que le client synchrone.
  - Un `async def` qui appelle un `Client` synchrone bloque la boucle d'événements jusqu'à 5 s par requête. `/health` du frontend ne répond plus et le healthcheck (délai de 3 s) échoue, justement quand le backend est figé. C'est le cas de `pause backend`.
  - À l'inverse, avec des routes `def`, des requêtes nombreuses vers un backend figé occupent le pool de threads d'AnyIO (40 par défaut) ; un `/health` en `def` attendrait lui aussi.
  - Le cache `@lru_cache` est sûr dans les deux cas : je ne le signale pas comme défaut.
- *Correction :* écrire dans le plan, en choix technique secondaire :
  - `GET /` en `def` avec le client synchrone (seul sondé) ;
  - `GET /health` en `async def` sans entrée-sortie, donc servi par la boucle même si le pool de threads est saturé ;
  - cycle de vie du client : dépendance `yield` avec `with httpx2.Client(...)`, pour qu'il soit fermé à chaque requête ;
  - à l'étape 5, point 5, lire l'état du frontend **pendant** `pause backend`, en envoyant quelques requêtes `GET /` concurrentes : il doit rester `healthy`.

**I2. Normalisation de `BACKEND_URL` non spécifiée ; assertion d'URL fragile.**

- *Emplacement :* étape 2 (« URL `http` ou `https` exigée ») ; étape 3 (« `BACKEND_URL + "/health"` »).
- *Problème (vérifié) :*
  - `HttpUrl` transforme `http://backend:8000` en `http://backend:8000/`. Une concaténation naïve donnerait `http://backend:8000//health`, et une assertion `str(settings.backend_url) + "/health"` ne correspondrait plus à l'URL réellement appelée. Seule la fusion de `httpx2` via `base_url` la corrige.
  - `HttpUrl` accepte aussi `http://u:p@backend:8000/x?q=1#f`, ce qui permet de mettre un secret dans l'URL et d'avoir un chemin de base implicite.
  - Avec D5 Q1 b (`os.environ` à la main), rien de tout cela n'est spécifié.
- *Correction :*
  - Fixer la règle : schéma `http` ou `https`, hôte obligatoire, ni identifiants, ni requête, ni fragment, chemin vide ou `/`.
  - Appeler toujours `client.get("/health")` sur `base_url`, sans concaténation.
  - Ajouter des cas utiles à `test_config_backend_url_invalide_est_signalee` : `ftp://…`, `backend:8000` sans schéma, URL avec identifiants.
  - Comme le backend, ne jamais afficher la valeur reçue dans le message de `check_config`.
  - Ces règles relèvent de la façon d'appliquer D5, pas de son choix.

**I3. Cas « JSON qui n'est pas un objet » absent : risque de 500.**

- *Emplacement :* étape 4, `test_accueil_reponse_inattendue_affiche_page_503` (selon D4 Q2 a).
- *Problème :* la fiche, D4 Q2 a, cite « JSON sans le champ attendu ». Le paramétrage du plan s'arrête à 404, 307, corps non JSON et `{"status": "degraded"}`. Un corps `[]`, `"ok"` ou `null` en 200 ferait lever `AttributeError` ou `TypeError` sur `.get("status")`, en dehors de `TransportError` : ce serait une 500, ce que le `TestClient` révélerait seulement si le cas était testé. `{}` (champ absent) manque aussi.
- *Correction :* ajouter `{}` et `[]` (deux cas distincts et utiles) au paramétrage, et dire que le client convertit en `BackendIndisponible` toute réponse qui n'est pas exactement « 200, objet JSON, `status == "ok"` ».

**I4. La moitié « sans accès à la base » d'AC-11 n'a aucune preuve.**

- *Emplacement :* § 7, ligne AC-11 ; étape 5, point 2.
- *Problème :* AC-11 dit « sans accès à la base ». Aucun test ni aucune commande ne le montre. `curl … | grep disponible` ne prouve pas non plus que l'information vient d'un appel HTTP au backend ; seul le contraste avec le point 3 le suggère.
- *Correction :* ajouter des vérifications réelles collées dans le journal :
  - `docker compose config frontend` : aucune variable `DATABASE_URL` ni `POSTGRES_*` ;
  - `docker compose exec frontend pip list` : ni `psycopg` ni `sqlalchemy` ;
  - `docker compose logs backend` : la ligne d'accès `GET /health` venant de l'adresse du conteneur frontend, et non de `127.0.0.1` (son propre healthcheck), au moment du `curl`.

**I5. Journalisation T8 : la promesse de la fiche n'est pas tenue, et rien n'est testé.**

- *Emplacement :* § 4 T8 ; étape 4.
- *Problème :* la fiche (D4, « Journaux serveur ») dit que « le format et le niveau de ces journaux seront précisés dans le plan ». Le plan n'indique ni nom de logger, ni niveau, ni format, et aucun test ne vérifie que la cause est journalisée sans le corps de la réponse.
- *Correction :* préciser un logger nommé (`gearshare.frontend.api`), le niveau `WARNING` et un message du type « backend indisponible : <classe d'exception> » ou « statut <n> ». Ajouter `test_indisponibilite_journalisee_sans_corps` (`caplog`) : la classe ou le statut sont présents, un corps sentinelle envoyé par le transport est absent. Sans ce test, préciser au moins format et niveau, comme la fiche l'annonce.

**I6. Interaction entre D3 b et D4 Q2 a non signalée.**

- *Emplacement :* § 3, lignes S4-D3 et S4-D4 Q2.
- *Problème :*
  - D4 Q2 a dit « seule une réponse 200 avec `status: ok` signifie disponible, toute autre issue → 503 ». D3 b crée une exception explicite : un 503 dont le JSON contient `database: unavailable` donne une page 200. Les deux options combinées demandent une règle de priorité et une lecture du champ `database` par le frontend, ce qui est une interprétation, à la limite de la « règle métier dans le frontend ».
  - Le plan présente chaque décision isolément, sans indiquer la combinaison à trancher.
  - Symétriquement, avec D3 a et D4 Q2 a, `test_accueil_backend_503_affiche_page_503` est un cas particulier de Q2 a ; c'est cohérent, mais à dire.
- *Correction :* ajouter une ligne « combinaisons » au § 3, sans trancher : en D3 b, préciser quel 503 donne l'état dégradé (corps exact) et ce que devient un 503 au corps inattendu.

**I7. Tests qui ne peuvent pas être rouges, et présentés comme TDD.**

- *Emplacement :* étape 1 (`test_route_inconnue_retourne_404`) ; étape 3 (`test_health_frontend_reste_sain_quand_le_backend_est_arrete`).
- *Problème :*
  - La 404 est le comportement par défaut de FastAPI (vérifié) : ce test est vert dès son écriture.
  - Le test de santé, écrit à l'étape 3 alors que `/health` existe depuis l'étape 1 sans appel au backend, est vert lui aussi. Avec un override du client que `/health` n'utilise pas, « aucun appel » est trivialement vrai.
  - Le § 6 affirme pourtant que « chaque rouge est lancé avant le code ».
- *Correction :* les qualifier honnêtement de tests de caractérisation ou de non-régression (vert attendu, noté comme tel dans le journal). Pour le test de santé, rendre la simulation hostile : transport qui lève une exception à tout appel, et backend « figé » simulé. Rappeler que la preuve forte est la commande de l'étape 5, point 3.

## Mineur

**m1. S4-R9 inexact (§ 9).** En starlette 1.10.0, l'ancienne signature `TemplateResponse(name, {"request": …})` lève une `TypeError`, pas un avertissement (vérifié). *Correction :* écrire « signature `TemplateResponse(request, name, context, status_code=…)` obligatoire » et garder la vérification au premier rouge.

**m2. Durée d'observation, étape 5, point 3.** « Au moins 60 s » est à peine au-dessus du pire cas du healthcheck T6 (5 × (10 s + 3 s) ≈ 65 s). *Correction :* au moins 70 s, ou dériver la durée de `interval`, `timeout` et `retries` dans le plan. On peut aussi utiliser `FailingStreak` (`docker inspect -f '{{json .State.Health}}'`) comme en S3b.

**m3. Délai de `httpx2` (étape 5, point 5 ; S4-R2).** `Timeout(5)` s'applique séparément à la connexion, la lecture, l'écriture et l'attente du pool : ce n'est pas une durée totale. Avec `pause`, le noyau accepte la connexion et on attend un `ReadTimeout` d'environ 5 s. C'est cohérent, mais le plan devrait le dire pour interpréter `time_total`.

**m4. D4 Q1 c mal placée (§ 3).** Une variable d'environnement de délai est un champ de configuration : il relève de l'étape 2, pas de l'étape 3.

**m5. Étape 3, état intermédiaire.** Entre les étapes 3 et 4, un backend arrêté donne une 500 sur `GET /`. L'application reste « fonctionnelle », mais il faut l'écrire dans la ligne « Vérification » de l'étape 3 pour ne pas surprendre.

**m6. Assertions des tests 503 (étape 4).** Préciser pour chacun : statut 503, `content-type` `text/html`, présence de la phrase exacte « service momentanément indisponible », absence de « Traceback ». Pour AC-11 : `content-type` `text/html`.

**m7. AC-1 « clone propre » (étape 5, point 1).** La vérification tourne sur le dépôt de travail, avec des volumes existants. Ce n'est pas faux (même pratique qu'en S1 à S3b), mais à signaler comme limite. Sinon, faire un `git clone` dans un dossier temporaire avec un autre nom de projet (`-p`) et d'autres ports, sans toucher aux volumes existants. `docker compose up --wait` simplifierait l'attente de l'état final.

**m8. En-têtes des fichiers `requirements`.** `frontend/requirements.txt` annonce « httpx » pour S4 : à corriger en `httpx2` (ADR-006). Préciser que `httpx2` quitte `requirements-dev.txt` quand il passe en dépendance d'exécution à l'étape 3.

**m9. Étape 6.** `doc/architecture/architecture.md` n'existe pas (seul `backend-donnees.md` existe) : écrire « créé », et le relier à `backend-donnees.md`.

**m10. Étape 2, test d'arrêt (Q2 a).** `-e BACKEND_URL=` teste la valeur vide, pas l'absence de la variable : avec `pydantic-settings`, ce sont deux erreurs différentes, `url_parsing` et `missing`. Les deux doivent produire une ligne lisible qui nomme la variable. C'est couvert en pytest par `test_config_*`, mais à préciser.

## Points positifs

- Fidélité à la fiche : aucun AC modifié, les exigences du § 13 sont reprises, et le hors périmètre est respecté. Les décisions D1, D3, D4 et D5 ne sont pas tranchées ; leurs conséquences sont décrites option par option.
- Bon ordre des étapes :
  - `/health` et l'outillage de test d'abord ;
  - `BACKEND_URL` fournie par Compose dans le même commit que la configuration obligatoire ;
  - `jinja2` et `httpx2` passent en dépendances d'exécution au moment où le code les utilise ;
  - le healthcheck vient en dernier.
- Vérification réelle non destructive (`stop`, `start`, `pause`, `unpause`, jamais `down -v`), lecture de l'état par service (S4-R8), et un point d'arrêt prévu si D1 a arrête le frontend avec le backend.
- T2 et S4-R10 (configuration paresseuse, cache vidé) reprennent une vraie leçon de S3a.
- Le test qui vérifie l'absence de tout détail interne dans la page 503 répond bien à S4-R3. L'échappement Jinja2 est confirmé actif par ma sonde.

## Verdict

Le plan est solide sur le fond, mais je ne le considère pas prêt pour l'implémentation en l'état. Avant l'étape 1, il faut :

- corriger C1 : injection du transport et non du client, `BACKEND_URL` de test imposé, garde contre les appels réseau non simulés ;
- préciser I1 (synchrone ou asynchrone, cycle de vie du client) et I2 (normalisation de l'URL) ;
- compléter I3 à I6.

Les points mineurs peuvent être corrigés au fil de l'implémentation. La décision de valider le plan, et les choix D1, D3, D4 et D5, restent les vôtres.

---

## Suites données (rédigées par l'agent, 2026-12-16)

Toutes les remarques ont été examinées. Les intégrations sont marquées `[rS4, X]` dans le plan. Rien n'est validé par nous à ce stade : nous relirons le plan corrigé.

| Point | Suite | Où dans le plan |
|---|---|---|
| C1 | **Intégré.** Seul le transport est injecté (T1 réécrit) ; le client réel est toujours construit par le code de production. `BACKEND_URL` de test imposé (`http://backend-simule.test:8000`) et cache vidé ; fixture *autouse* qui fait échouer tout appel non simulé ; URL complète vérifiée ; `test_client_api_ne_suit_pas_les_redirections` (selon D4 Q2 a). | § 4 T1, T2 ; étapes 1, 3, 4 ; § 7 ; S4-R1 |
| I1 | **Intégré** comme choix secondaire T9 : `GET /` en `def` avec le client synchrone ; `GET /health` en `async def` sans entrée-sortie ; client fermé à chaque requête (dépendance `yield`). Vérification pendant `pause backend` avec requêtes concurrentes. | § 4 T9 ; étapes 1, 3 ; étape 5, point 5 |
| I2 | **Intégré** comme règle d'application de D5 (pas comme choix de D5) : `http`/`https`, hôte obligatoire, sans identifiants, requête ni fragment, chemin vide ou `/` ; appel `client.get("/health")` sur `base_url` ; cas de test ajoutés ; valeur jamais affichée. | étape 2 ; étape 3 |
| I3 | **Intégré** : cas `{}` et `[]` ; règle « exactement 200, objet JSON, `status == "ok"` » (selon D4 Q2 a). | étape 4 |
| I4 | **Intégré** : `docker compose config frontend`, `pip list` dans le frontend, ligne d'accès du backend. | étape 5, point 2 ; § 7 |
| I5 | **Intégré** : logger `gearshare.frontend.api`, niveau `WARNING`, format du message ; `test_indisponibilite_journalisee_sans_corps`. | § 4 T8 ; étape 4 ; § 7 |
| I6 | **Intégré** : ligne « Combinaisons » au § 3, sans trancher. | § 3 |
| I7 | **Intégré** : tests de caractérisation signalés comme tels (vert attendu, noté au journal) ; simulation hostile pour le test de santé. | § 6 (préambule) ; étapes 1, 3 |
| m1 | **Intégré** : S4-R9 corrigé (`TypeError`, signature obligatoire). | § 9 |
| m2 | **Intégré** : au moins 70 s, durée dérivée de T6, `FailingStreak` lu. | étape 5, point 3 |
| m3 | **Intégré** : délai par phase, pas une durée totale. | étape 5, point 5 ; S4-R2 |
| m4 | **Intégré** : D4 Q1 c relève de l'étape 2. | § 3 |
| m5 | **Intégré** : état intermédiaire signalé dans l'étape 3. | étape 3 |
| m6 | **Intégré** : assertions précisées. | étapes 3, 4 |
| m7 | **Intégré en partie.** Limite signalée ; `docker compose up --wait` ajouté. **Écarté :** le test depuis un clone propre dans un dossier temporaire, déjà prévu par PLAN-SOCLE-001 pour la vérification finale du socle en S5 ; le refaire en S4 doublerait l'effort. À rediscuter si nous le souhaitons. | étape 5, point 1 ; § 9 |
| m8 | **Intégré** : en-têtes des `requirements`, passage de `httpx2` en dépendance d'exécution. | étapes 1, 3 |
| m9 | **Intégré** : fichier « créé », lien vers `backend-donnees.md`. | étape 6 |
| m10 | **Intégré** : valeur vide et variable absente vérifiées séparément. | étape 2 |

**Désaccord :** aucun sur le fond. Seule la partie « clone propre » de m7 est reportée à S5, pour la raison ci-dessus.
