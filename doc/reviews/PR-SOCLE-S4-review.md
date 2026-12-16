# Revue de PR S4 par le sous-agent `reviewer`

- **Date :** 2026-12-16.
- **Objet :** diff `main...HEAD` de la branche `chore/socle-s4-frontend` (HEAD `31d96dd`).
- **Nature :** critique automatisée par le sous-agent `reviewer` (lecture seule), lancée par l'agent avec notre autorisation (étape 7 du plan S4). Ce n'est **pas** une review par un pair ni notre validation humaine.
- Le texte ci-dessous est **recopié tel quel**, sans reformulation. Les suites proposées sont à la fin ; elles attendent notre décision.

---

# Revue de PR — SOCLE S4 (frontend distinct : page d'accueil et page 503)

Relecteur : sous-agent `reviewer`, le 2026-12-16. Branche `chore/socle-s4-frontend`, HEAD `31d96dd`, diff `git diff main...HEAD` (main = `39b75ac`), 8 commits, 26 fichiers, +1782 / −12. Je n'ai modifié aucun fichier et n'ai rien commité. Je n'ai arrêté aucun conteneur ni volume du projet.

## En bref

L'étape est propre et suit fidèlement le plan validé. Les décisions D1, D3, D4 Q1/Q2, D5 et T5 sont appliquées telles qu'elles ont été tranchées. Aucun AC ni aucune fonctionnalité n'a été ajouté. Le frontend n'a aucun accès à la base. Seul le transport HTTP est simulé, avec une garde contre les appels non simulés. La suite donne `30 passed`. La documentation est dans l'ensemble honnête : rouges globaux, AC-1 partiel, erreur de méthode `docker compose config frontend`.

Je ne trouve **aucun défaut bloquant**. Je relève **un défaut important** : une réponse du backend dont le corps compressé est invalide produit une **500** du frontend, et non la page 503. C'est contraire à la règle validée D4 Q2 a (« toute autre issue → page 503 ») et à ce qu'affirment le plan (§ 3) et `architecture.md`. Je relève aussi plusieurs défauts mineurs : une faille de la règle d'URL (requête ou fragment *vides* acceptés), une ligne du runbook sans observation correspondante, et des inexactitudes de comptage dans le journal.

## Ce que j'ai vérifié par exécution

1. **Suite du frontend** : `docker compose run --build --rm --no-deps frontend pytest -v` (HEAD `31d96ddb0d…`, arbre propre) → 30 tests collectés, tous `PASSED`, `30 passed in 0.42s` (Python 3.12.14, pytest 9.2.0).

2. **Sonde 1** dans un conteneur jetable : `docker run --rm --entrypoint python -e PYTHONPATH=/app -v <scratchpad>/s4pr:/sonde:ro gearshare-frontend:latest -W error /sonde/sonde.py`, avec `TestClient(app, raise_server_exceptions=False)` et un `MockTransport` injecté par `get_transport`. Script : /tmp/claude-1000/s/908866666908/scratchpad/s4pr/sonde.py. Sorties réelles (extraits) :
   - corps compressé invalide :
     ```
     gzip_corrompu: 500 text/plain; charset=utf-8 'Internal Server Error'
     ```
   - hiérarchie des exceptions de `httpx2` :
     ```
     DecodingError TransportError ? False mro: ['DecodingError', 'RequestError', 'HTTPError', 'Exception', 'BaseException']
     TooManyRedirects TransportError ? False mro: ['TooManyRedirects', 'RequestError', ...]
     RemoteProtocolError TransportError ? True ...
     InvalidURL TransportError ? False mro: ['InvalidURL', 'Exception', ...]
     ```
   - JSON mal encodé, `status` non chaîne, erreur de programmation :
     ```
     json_encodage_invalide: 503 text/html ...   (journal : « backend indisponible : réponse non JSON »)
     json_profond: 500 text/plain; charset=utf-8 'Internal Server Error'
     status_true: 503 text/html ...
     runtime_error: 500 text/plain ...             (erreur de programmation : reste bien une 500, conforme)
     ```
   - URL acceptées malgré la règle d'URL :
     ```
     URL 'http://backend:8000/?': ACCEPTEE -> 'http://backend:8000/?' path='/' q='' f=None
     URL 'http://backend:8000#': ACCEPTEE -> 'http://backend:8000/#' path='/' q=None f=''
     URL ' http://backend:8000 ': ACCEPTEE -> 'http://backend:8000/'
     URL 'HTTP://BACKEND:8000': ACCEPTEE -> 'http://backend:8000/'
     URL 'http://backend:8000/..': ACCEPTEE -> 'http://backend:8000/'
     ```
   - URL refusées :
     ```
     URL 'http://backend:8000/#x': REFUSEE (['value_error'])
     URL 'http://u@backend:8000': REFUSEE (['value_error'])
     URL 'http://backend:8000//': REFUSEE (['value_error'])
     URL 'http://:8000': REFUSEE (['url_parsing'])
     ```
   - variable en minuscules :
     ```
     minuscules: http://autre:8000/
     ```

3. **Sonde 2** : même conteneur jetable, script /tmp/claude-1000/s/908866666908/scratchpad/s4pr/sonde2.py, avec le client réel `construire_client(Settings(), MockTransport)`. Sorties réelles :
   - URL effectivement appelée :
     ```
     'http://backend:8000/?' -> ['http://backend:8000/?/health']
     'http://backend:8000#' -> ['http://backend:8000/health#']
     'http://backend:8000' -> ['http://backend:8000/health']
     ```
   - messages de `check_config` :
     ```
     'http://:secret8000' 1 Configuration invalide : BACKEND_URL — valeur mal formée (URL http ou https attendue)
     'ftp://demo:motdepasse@backend:8000' 1 Configuration invalide : BACKEND_URL — valeur mal formée (URL http ou https attendue)
     'http://backend:8000/api secret' 1 Configuration invalide : BACKEND_URL — chemin interdit dans l'URL
     ```
     Dans tous les cas, la valeur reçue n'est **jamais** affichée.

4. **Contrôles de cohérence** :
   - `git diff --check main...HEAD` → code 0 ;
   - `.env.example` et `.env` absents du diff ; aucun `.env` suivi par git ;
   - `git show 286de71:frontend/tests/test_config.py | grep -c "^def test_"` → `6` fonctions, soit 10 cas après paramétrage ;
   - `grep 31d96dd doc/agent/journal.md doc/implementation-plans/PLAN-SOCLE-S4-frontend-accueil.md` → aucune occurrence ;
   - `grep "stop db" doc/agent/journal.md` → la seule ligne S4 (l. 1075) ne mentionne pas l'état du frontend.

Je n'ai pas refait les vérifications de pile réelle de l'étape 5 (stop/start/pause) : le journal les consigne et je n'avais pas de doute précis justifiant de toucher aux conteneurs du projet.

## Ce que je n'ai fait que lire

- Le diff complet, suppressions comprises : `frontend/app/*.py`, templates, `entrypoint.sh`, `Dockerfile`, `pytest.ini`, requirements, tests, `docker-compose.yml`.
- Le plan validé (§ 1 à § 11), les points clés de la fiche (§ 2, 4, 5, 8, 9).
- Le diff du journal (entrées S4), du runbook, de `doc/README.md`, et `doc/architecture/architecture.md`.
- `backend/entrypoint.sh`, `backend/app/check_config.py` et `backend/requirements.txt`, pour comparer.
- Les messages des 8 commits et la liste des fichiers de chacun.

Je n'ai pas relu en détail ADR-006 ni `PLAN-SOCLE-S4-review.md`, déjà relus lors de la critique du plan.

## Défauts

### Bloquant

Aucun.

### Important

**I1 — Une réponse du backend peut produire une 500 du frontend (`httpx2.DecodingError` non interceptée)**

- **Emplacement :** `frontend/app/api_client.py:66-69` (`except httpx2.TransportError`).
- **Problème :** `DecodingError` hérite de `RequestError`, pas de `TransportError` (sortie ci-dessus). Un backend qui répond avec un `Content-Encoding` dont le corps est invalide fait échouer la lecture de la réponse dans `client.get`. L'exception n'est pas interceptée, et le frontend répond `500 Internal Server Error` (sonde `gzip_corrompu`).
- **Conséquence :** la règle validée D4 Q2 a (« toute autre issue → page 503 ») n'est pas respectée. Les affirmations écrites sont fausses en l'état :
  - plan § 3 : « Aucune combinaison ne peut produire une 500 du frontend pour une réponse du backend » ;
  - `doc/architecture/architecture.md:56` : « Tout le reste donne la page 503 ».

  Le cas est rare aujourd'hui (notre backend ne compresse pas), mais il viendra dès qu'un proxy ou un `GZipMiddleware` sera ajouté.
- **Correction proposée :** intercepter `httpx2.RequestError` au lieu de `httpx2.TransportError`. Cette classe regroupe uniquement les échecs liés à l'échange : transport, décodage, et redirections (impossibles ici). Elle n'inclut ni `InvalidURL` ni les erreurs Python, donc une erreur de programmation ou de configuration reste une 500, conformément à l'esprit de l'« interception limitée ». Il faut aussi :
  - ajouter le cas `corps_compresse_invalide` au paramétrage de `test_accueil_reponse_inattendue_affiche_page_503`, en rouge d'abord : `httpx2.Response(200, headers={"content-encoding": "gzip"}, content=b"pas du gzip")` ;
  - ajuster la phrase du plan, d'`architecture.md` et du commit si la classe change ;
  - faire valider par nous ce léger élargissement de « interception limitée : TransportError + décodage JSON ».

### Mineur

**m1 — La règle d'URL laisse passer une requête ou un fragment *vides*, avec une URL appelée fausse**

- **Emplacement :** `frontend/app/config.py:24`, le test `if valeur.query or valeur.fragment`.
- **Problème :** une chaîne vide est « fausse » en Python. `http://backend:8000/?` est donc acceptée, et le client appelle alors `http://backend:8000/?/health`, c'est-à-dire le chemin `/` avec la requête `/health` (sonde 2). Le cas `#` vide est accepté aussi, mais il est sans effet sur l'URL appelée.
- **Conséquence :** une configuration contraire à la règle validée (« ni requête ni fragment ») passe `check_config` et donne une 503 permanente (le backend répond 404), au lieu d'un arrêt au démarrage avec un message clair. Seule une surcharge manuelle est concernée, puisque Compose fixe la valeur.
- **Correction :** tester `valeur.query is not None` et `valeur.fragment is not None`, et ajouter les cas `http://backend:8000/?` et `http://backend:8000#` au paramétrage de `test_config_backend_url_invalide_est_signalee`.

**m2 — JSON très imbriqué : `RecursionError` donne une 500**

- **Emplacement :** `frontend/app/api_client.py:70-72` (`except ValueError`).
- **Problème :** un corps de la forme `[[[…]]]` très profond fait lever `RecursionError` à `reponse.json()` (sonde `json_profond` → 500). Cette exception n'est pas une `ValueError`.
- **Conséquence :** il faut un backend défaillant ou hostile, donc l'impact est faible. C'est néanmoins un deuxième écart à « toute autre issue → page 503 ». La taille du corps n'est pas bornée non plus.
- **Correction :** soit ajouter `RecursionError` à l'interception du décodage, avec un test, soit consigner explicitement cette limite dans le plan (§ 9, « Limites assumées »). Je recommande de la consigner sans élargir davantage.

**m3 — Gestionnaire d'exception en `def` : il passe par le pool de threads**

- **Emplacement :** `frontend/app/main.py:40-46`.
- **Problème :** Starlette exécute un gestionnaire synchrone dans le pool de threads, alors qu'il ne fait aucune entrée-sortie.
- **Conséquence :** si le pool est saturé par des appels vers un backend figé (au-delà de 40 requêtes simultanées, valeur par défaut d'anyio), même la page 503 attend un thread libre. C'est le risque que T9 visait pour `/health`. La vérification réelle s'est limitée à 5 requêtes concurrentes.
- **Correction :** déclarer `async def page_indisponible(...)`. Aucun test n'est nécessaire au-delà de la suite existante. Facultatif, mais cohérent avec T9.

**m4 — Runbook : « `stop db` → frontend `healthy` » n'est pas une observation consignée**

- **Emplacement :** `doc/runbook.md`, tableau « Ce que nous avons observé une fois », ligne `docker compose stop db`, colonne « Frontend : `healthy` ».
- **Problème :** l'entrée du journal (l. 1075) consigne pour `stop db` seulement « curl / 503 », la ligne de journal `statut 503` et le retour à 200. Aucun relevé de l'état du frontend n'y figure. Le tableau se présente pourtant comme une liste d'observations.
- **Correction :** remplacer par « non relevé » ou par « — », ou bien faire le relevé et le consigner.

**m5 — Inexactitudes du journal et du bilan**

- `doc/agent/journal.md`, entrée « étape 2 » : « `test_config.py` (11 cas) ». Le fichier compte 6 fonctions et **10** cas, ce qui concorde avec le `12 passed` consigné (10 + 2).
- Plan § 11, ligne « 6 » : « son hash est donné dans la revue de PR et le journal ». Aucune occurrence de `31d96dd` à HEAD. C'est normal pour un commit qui ne peut pas citer son propre hash, mais l'affirmation sera fausse si le commit de suite (revue PR) ne l'ajoute pas.
- La dernière entrée du journal (« étapes 3 à 5 », qui couvre aussi l'étape 6) n'a ni ligne « État final », ni ligne « Non fait / STOP », contrairement aux entrées précédentes.
- **Correction :** corriger « 11 » en « 10 » ; ajouter le hash `31d96dd` et la ligne STOP dans le commit qui recopiera cette revue.

**m6 — Journalisation : deux des quatre causes ne sont pas testées**

- **Emplacement :** `frontend/tests/test_accueil.py`, `test_indisponibilite_journalisee_sans_corps`.
- **Problème :** seules `ConnectError` et `statut 500` sont vérifiées. Les messages `réponse non JSON` et `réponse inattendue` (`api_client.py:72,74`) ne sont couverts par aucune assertion, et le test du corps non JSON ne vérifie pas que le corps reçu reste hors du journal.
- **Correction :** ajouter les deux cas au paramétrage, avec un corps sentinelle non JSON. Chaque cas est utile, donc conforme à la règle sur `parametrize`.

**m7 — Lecture de `BACKEND_URL` insensible à la casse**

- **Emplacement :** `frontend/app/config.py:16`.
- **Problème :** `pydantic-settings` (`case_sensitive=False` par défaut) accepte aussi `backend_url` en minuscules (sonde : `minuscules: http://autre:8000/`). Le backend se comporte de la même façon.
- **Correction :** rien d'obligatoire. Au besoin, une phrase dans le runbook, ou `model_config = SettingsConfigDict(case_sensitive=True)` dans les deux applications plus tard.

**m8 — Dépendances transitives non épinglées, en-tête daté inexact**

- **Emplacement :** `frontend/requirements.txt:1`.
- **Problème :**
  - l'en-tête indique « résolues le 2026-12-15 », alors que trois dépendances ont été résolues le 2026-12-16 ;
  - `MarkupSafe`, `httpcore2`, `h11`, `idna`, `truststore` et `python-dotenv` ne sont pas épinglées. C'est la même pratique que dans le backend, donc cohérent, mais la reproductibilité n'est que partielle.
- **Correction :** corriger la date. L'épinglage des dépendances transitives, avec un fichier de contraintes, relève d'une décision d'équipe pour S5 et non d'un correctif de S4.

## Points positifs

- **Conformité au plan :** les fichiers, l'ordre des étapes, les noms de tests et les décisions correspondent au plan validé. Je ne vois aucune fonctionnalité ni aucun AC ajouté. AC-1 est correctement présenté comme « partiellement vérifié ».
- **Tests :**
  - seul le transport est simulé (T1) ;
  - l'URL complète est vérifiée, avec le nombre et la méthode des appels ;
  - la garde *autouse* fait échouer tout appel non simulé ;
  - l'adresse de test ne résout pas ;
  - les contrôles d'absence de détail interne et de corps dans le journal reposent sur des sentinelles ;
  - les tests de caractérisation sont signalés comme tels ;
  - sous `filterwarnings = error`, la suite est verte sans exception.
- **Interception :** aucun `except Exception`. Le gestionnaire est limité à `BackendIndisponible`. Une erreur de programmation reste bien une 500, ce que confirme la sonde `runtime_error`.
- **Configuration :** `check_config` n'affiche jamais la valeur reçue, y compris pour un mot de passe dans l'URL ou une erreur `url_parsing` (vérifié par sonde). L'entrypoint utilise `exec`.
- **Healthcheck :** il est indépendant du backend. `depends_on: service_started` est justifié par S3b-D6.
- **Messages de commit :** ils sont conventionnels, et chaque dépendance y est justifiée (pytest, httpx2 et son déplacement, jinja2, pydantic-settings).
- **Honnêteté de la documentation :** rouges globaux des étapes 2 et 3, erreur de méthode `docker compose config frontend`, observations présentées comme non garanties, code de sortie de `tail` non utilisé comme preuve.

## Verdict

Je ne vois rien qui bloque la fusion. Je recommande de corriger **I1** avant la fusion. La correction est petite (une classe d'exception, un cas de test), mais elle touche une règle que nous avons validée et deux affirmations de la documentation qui sont aujourd'hui fausses. Les points m1, m4 et m5 sont des corrections rapides qu'il vaut mieux inclure dans le même commit de suite. Les points m2, m3, m6, m7 et m8 peuvent être traités maintenant ou consignés comme limites.

La décision de fusion reste la vôtre : cette revue n'est ni une validation humaine ni une review par un pair.

---

## Suites données

**Statut : propositions de l'agent, toutes validées par nous le 2026-12-16 (y compris l'élargissement d'I1 à `httpx2.RequestError`), puis appliquées.** Code et tests : commit `7cff248` (tests d'abord : 3 rouges, puis `35 passed`). Documentation : commit documentaire qui suit `7cff248` (son hash sera reporté à la clôture de S4).

| Point | Gravité | Proposition de l'agent | Nature |
|---|---|---|---|
| I1 | Important | **Corriger avant fusion.** Intercepter `httpx2.RequestError` au lieu de `httpx2.TransportError` ; cas `corps_compresse_invalide` d'abord en rouge ; mise à jour de la phrase « interception limitée » dans le plan (§ 3, étape 4) et `architecture.md`. | Code et tests ; élargissement d'une règle validée, **à valider par nous** |
| m1 | Mineur | Corriger : `is not None` pour la requête et le fragment ; deux cas de test, d'abord en rouge. | Code et tests |
| m2 | Mineur | Consigner la limite au § 9 du plan (JSON très imbriqué, corps non borné), sans élargir l'interception, comme le recommande le reviewer. | Documentation |
| m3 | Mineur | Corriger : `async def page_indisponible` (cohérent avec T9). | Code, sans nouveau test |
| m4 | Mineur | Corriger le runbook : « non relevé » pour l'état du frontend lors de `stop db`. | Documentation |
| m5 | Mineur | Corriger « 11 cas » en « 10 cas » ; ajouter `31d96dd` au plan § 11 et au journal ; ajouter la ligne STOP. | Documentation |
| m6 | Mineur | Corriger : ajouter les causes `réponse non JSON` et `réponse inattendue` au test de journalisation, avec un corps sentinelle. | Tests |
| m7 | Mineur | Ne rien changer en S4 ; une phrase dans le runbook. Décision éventuelle pour les deux applications plus tard. | Documentation |
| m8 | Mineur | Corriger la date de l'en-tête ; l'épinglage des dépendances transitives reste une question d'équipe pour S5. | Documentation |

Les deux nouveaux cas de journalisation (m6) étaient déjà verts avant correction : ce sont des tests de caractérisation, le code journalisait déjà ces causes.
