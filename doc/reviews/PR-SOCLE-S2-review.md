# PR S2 — API minimale testée (`chore/socle-s2-api` → `main`)

> **Nature de la review :** critique du sous-agent `reviewer` sur le diff complet, recopiée telle quelle ci-dessous, puis **relecture humaine à faire par nous**. Ce n'est pas une review par un pair : l'équipe compte une seule personne à ce jour.

## Description de la PR

- **Problème :** le backend tournait sans aucune route, donc sans possibilité de vérification automatique ni de healthcheck (section S2 de PLAN-SOCLE-001).
- **Ce que la PR apporte :**
  - `GET /health`, qui renvoie `{"status": "ok"}`, avec un schéma `HealthRead` déclaré comme `response_model` et un router par domaine ;
  - l'infrastructure pytest : `pytest.ini` avec `filterwarnings = error`, et une fixture `client` ;
  - 4 tests, écrits **avant** le code ;
  - le healthcheck HTTP du backend ;
  - l'ADR-003 (`httpx2`) et la documentation.
- **Commits :**
  - `bb5ab72` : plan S2 validé, critique du reviewer et ADR-003 ;
  - `c36a974` : route et tests (TDD) ;
  - `5b1859e` : healthcheck ;
  - `d0c83fc` : documentation ;
  - `d2aadea` : correctif des tests issu de cette review ;
  - commit de documentation de la review.
- **AC couverts :**
  - AC-6 (partiel, sans la base) ;
  - AC-8 ;
  - AC-1 (partiel, backend `healthy`, vérification manuelle reproductible).
- **Commandes exécutées :** voir le journal, entrée S2 (rouge, vert, `ps`, `inspect`, `curl`, contre-preuve).
- **Hors périmètre :** la base, les migrations, la configuration par l'environnement (S3a et S3b), le frontend (S4) et la sécurité (S5).
- **À relire en priorité :**
  - `backend/tests/test_health.py` ;
  - `backend/pytest.ini` ;
  - le bloc `healthcheck` de `docker-compose.yml`.

---

## Critique du reviewer (texte recopié tel quel)

Revue du diff S2 (`main...chore/socle-s2-api`, 4 commits), relu en entier, suppressions comprises. J'ai relancé deux commandes : `docker compose config -q` (rc=0) et `docker compose run --build --rm --no-deps backend pytest -v`, qui donne **4 passed en 0.07s**.

**Critique**

Aucun point critique. Le router ne contient ni SQL ni règle métier, `response_model` est présent, les dépendances sont justifiées dans le message de commit et l'ADR, et aucun secret n'est commité.

**Important**

1. **`doc/implementation-plans/PLAN-SOCLE-001.md`, ligne « Aucun écart avec cette section du plan ».** C'est faux. Le plan prévoit `sleep 120`, mais le journal et le commit 5b1859e indiquent `sleep 150` avec `--rm`. L'écart est sans conséquence, mais affirmer « aucun écart » est une trace inexacte. Correction : signaler l'écart et sa raison.
2. **`backend/tests/conftest.py`, lignes 6 et 15, impact sur S3a.** `from app.main import app` s'exécute à la collecte, et `with TestClient(app)` lance le lifespan. En S3a, si la configuration (`DATABASE_URL` obligatoire, AC-4) est lue à l'import ou si les migrations tournent dans le lifespan, chaque test en dépendra. Ce risque n'est pas inscrit dans « Impacts sur la suite ». Correction : l'ajouter au plan et prévoir une fabrique `create_app()` ou des surcharges de dépendances.
3. **`backend/Dockerfile` (hérité de S1), rendu concret par S2.** `pytest` et `httpx2` sont désormais dans l'image d'exécution. Le compromis est assumé dans le Dockerfile, mais ni le runbook ni l'ADR-003 ne le rappellent. Correction : le noter dans le runbook (« Choix techniques de S2 »).

**Mineur**

4. **`backend/tests/test_health.py:13`.** L'égalité exacte `content-type == "application/json"` casserait si un `charset` était ajouté. Correction : `.startswith("application/json")`.
5. **`test_health.py:24`.** L'égalité exacte du `$ref` dépend du nommage de FastAPI (par exemple `HealthRead-Output` si les schémas d'entrée et de sortie sont séparés). C'est acceptable, puisque `properties.status` est aussi vérifié. Il vaudrait mieux vérifier aussi `"status" in ...["required"]`.
6. **`test_health.py:44`.** Le test dépend du message `"Not Found"` de Starlette, et son nom (« 404_json ») n'est vérifié que par `.json()`. Correction : vérifier `"detail" in response.json()` et le content-type.
7. **`doc/runbook.md`, bloc « Vérifier ».** Le port est codé en dur (`127.0.0.1:8000/health`), alors que la revue (point 10) demandait `${BACKEND_PORT:-8000}` et que le tableau suivant invite à changer `BACKEND_PORT`.
8. **`docker-compose.yml`, healthcheck.** La forme et les réglages sont corrects : timeout urllib à 2 s, inférieur aux 3 s de Docker, et un passage en `unhealthy` après environ 60 s, cohérent avec la contre-preuve. Mais en S3b, `/health` renverra 503 quand la base est absente (AC-7), donc le backend passera `unhealthy`. Il faut le décider explicitement, en plus de `start_period`.
9. **`PLAN-SOCLE-001.md`, table des AC.** AC-1 (backend `healthy`) n'est vérifié que manuellement, sans test pytest. C'est cohérent avec le plan, mais il faut le dire dans la traçabilité AC → test (vérification manuelle reproductible, commandes dans le runbook).
10. **Journal.** Les sorties sont cohérentes avec ma ré-exécution. Je n'ai relevé aucun signe de trace fabriquée.

Verdict : la branche est mergeable après correction des points 1 et 2. Ce sont des corrections de documentation et de plan ; le code peut rester tel quel.

---

## Suites données (par l'agent)

| Point | Suite |
|---|---|
| 1 | **Erreur de l'agent reconnue.** Le plan signale maintenant l'écart (`sleep 150` et `--rm`), sa raison, et le fait que la mention « aucun écart » était fausse. |
| 2 | Ajouté aux « Impacts sur la suite » du plan, pour S3a : configuration lue paresseusement, migrations dans `entrypoint.sh` et non au démarrage de l'application, `get_db` remplacé dans les tests. |
| 3 | Runbook, section « Choix techniques de S2 » : `pytest` et `httpx2` présents dans l'image d'exécution, et piste multi-stage pour plus tard. |
| 4, 5, 6 | Commit `d2aadea` : `startswith("application/json")`, `status` dans `required`, route inconnue vérifiée par le content-type et la clé `detail`. Résultat : 4 tests verts. |
| 7 | Runbook : `127.0.0.1:${BACKEND_PORT:-8000}/health`. |
| 8 | Plan, impacts pour S3b : le passage en `unhealthy` quand la base est indisponible est présenté comme voulu ; il sera confirmé et documenté en S3b, avec `start_period`. |
| 9 | Traçabilité : AC-1 est indiqué comme « vérification manuelle reproductible, sans test pytest ». |
| 10 | Rien à faire. |

---

## Relecture humaine

### Relecture humaine - 15 décembre 2026

**Décision : validation de S2 sous réserve du maintien des vérifications effectuées.**

J'ai examiné les tests de l'endpoint `/health`, la configuration pytest et le healthcheck Docker du backend.

Les quatre tests couvrent le fonctionnement nominal de la route, son contrat OpenAPI, la documentation interactive et le comportement d'une route inconnue.

J'ai également compris le rôle de la fixture `TestClient`, le traitement strict des avertissements et le compromis consistant à conserver les dépendances de test dans l'image actuelle.

Le healthcheck Docker vérifie que l'API répond effectivement. Il ne garantit pas encore que la base de données fonctionne correctement ; cette vérification sera à intégrer lors de l'évolution de `/health` en S3.

**Point de vigilance pour S3a :** la configuration et les migrations ne doivent pas être exécutées prématurément à l'importation de l'application ou à chaque création du client de test.

Aucune modification supplémentaire ne me semble nécessaire pour le périmètre de S2.

**Conclusion :** S2 peut être fusionnée dans `main`. S3a reste en attente d'une validation distincte.
