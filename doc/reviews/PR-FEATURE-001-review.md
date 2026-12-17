# Revue de la PR FEATURE-001 par le sous-agent `reviewer`

- **Date :** 2026-12-17.
- **Objet :** branche `feature/comptes`, `main...HEAD`, commits `9d6691f` à `298d994` (18 commits).
- **Nature :** critique automatisée par le sous-agent `reviewer`, qui a travaillé en lecture seule sur le dépôt ; l'agent l'a lancé à l'étape 9 du plan validé. **Ce n'est pas une revue par un pair.** La relecture de l'équipe et ses décisions suivent.
- Le texte ci-dessous est **recopié tel quel**, sans reformulation. Après lui viennent les vérifications faites par l'agent principal, puis les suites **proposées**, en attente de la décision de l'équipe.

---

# Revue de la PR FEATURE-001 (`feature/comptes`, `main...HEAD`, de 9d6691f à 298d994)

*Revue faite par le sous-agent `reviewer` le 2026-12-17, en lecture seule. Ce n'est pas une revue par un pair. Aucun fichier du dépôt n'a été modifié et rien n'a été commité.*

## En bref

- **Verdict : la PR est mergeable une fois que l'équipe aura relu cette revue. Je n'ai trouvé aucun problème bloquant.**
  - Les points qui demandent le plus de soin tiennent bien :
    - le point de sauvegarde avant le `flush()` ;
    - le 409, y compris quand deux inscriptions arrivent en même temps (je l'ai reproduit) ;
    - l'unique 401 de `get_current_user`, avec `WWW-Authenticate` ;
    - le 422 qui ne renvoie pas la saisie ;
    - le 503 sur `OperationalError` ;
    - l'ordre des contrôles CSRF ;
    - l'isolation réseau, rejouée en lecture seule.
  - Les deux suites passent avec les nombres indiqués dans le journal : backend 153, frontend 145.
- **1 problème important :** l'attribut `Secure` à la suppression du cookie de session n'est couvert par aucun test. Pourtant AC-14 (« mêmes attributs ») et ADR-007 (« chaque règle a été cassée… et détectée ») disent le contraire. Une mutation de ma part n'a été détectée par aucun test.
- **7 problèmes mineurs :** une deuxième mutation non détectée, l'isolation des tests, la clause de concurrence d'AC-2 sans test automatique, de petits échos dans le 422, le périmètre de `OperationalError`, deux décomptes faux dans le journal et une incohérence dans ADR-008.

## Ce que j'ai vérifié en exécutant

1. **Suites complètes** (base `gearshare_test`, garde-fou actif) :
   - `docker compose run --build --rm backend pytest -q` → `153 passed in 29.79s` ;
   - `docker compose run --build --rm --no-deps frontend pytest -q` → `145 passed in 2.39s`.
   - Ces nombres sont ceux du journal (étape 8) et du plan (§ 9).
2. **Mutations du frontend**, dans des copies jetables du scratchpad montées sur `/app/app`, puis supprimées :
   - **M1** : `effacer_session` avec `secure=False` en dur → **`145 passed`, non détectée** (voir I1) ;
   - **M2** : suppression du contrôle `_FORME_JETON` sur le jeton renvoyé par `POST /auth/login` (`api_client.py:101`) → **`145 passed`, non détectée** (voir m1).
3. **Deux inscriptions simultanées** (AC-2, F1-R1), au niveau du service, sur la base **de test** :
   - deux sessions : la première insère `course@exemple.org` sans valider, la seconde insère `COURSE@exemple.org` dans un thread ;
   - résultats :
     - la seconde attend pendant que la première est ouverte (`True`) ;
     - après le commit de la première, la seconde lève `EmailDejaUtilise` ;
     - le `commit()` de la seconde session réussit ;
     - il y a 1 compte.
   - La table de test a été vidée ensuite. **Le comportement est correct**, mais aucun test automatique ne le vérifie (m3).
4. **Isolation des tests** :
   - j'ai inséré une ligne résiduelle dans `gearshare_test`, comme après une exécution interrompue, puis lancé `test_inscription_renvoie_201_sans_hache` → `1 failed` (`_nombre_de_comptes == 1` faux) ;
   - relancé → `1 passed`, car le démontage a vidé la table (m2).
5. **Messages des 422** :
   - sondes sans base joignable (`DATABASE_URL` vers `127.0.0.1:1`) ;
   - le `msg` d'email-validator **recopie le caractère fautif** : `"…invalid characters before the @-sign: ','."` et `"…after the @-sign contains invalid characters: '_'."` (m4) ;
   - les messages sur le mot de passe ne reprennent jamais la saisie.
6. **Isolation réseau sur la pile de travail**, en lecture seule (connexions TCP, sans écriture) :
   - frontend → `db:5432` : `gaierror` ;
   - frontend → adresse IP de `db` sur `gearshare_donnees` : `TimeoutError` ;
   - backend → `db:5432` : ok ;
   - `gearshare_donnees internal=true` (backend, db) ; `gearshare_application internal=false` (backend, frontend) ;
   - `docker compose config -q` : ok.
7. **Base de travail, en lecture seule** :
   - `users` : 0 ligne ; `users_id_seq.last_value = 2`. Cela s'explique par l'étape 3a : `id 1` créé puis supprimé, et `id 2` consommé par la tentative en doublon qui a reçu 409 ;
   - collation `en_US.utf8` : `lower('ÉRIC')` → `éric`, donc l'index `lower(email)` couvre aussi les adresses non ASCII.
8. **Traçabilité** :
   - les 21 hashes cités dans le journal depuis S5 existent, ainsi que ceux du § 9 du plan ;
   - les 18 commits portent `Co-Authored-By` ;
   - les deux nouvelles dépendances (`email-validator==2.4.0`, `python-multipart==0.0.36`) sont justifiées dans les messages de `661f2d7` et `187ea87` ;
   - seul `.env.example` est versionné ;
   - aucun JWT ni haché réel dans le diff ;
   - `git status` est propre ; les trois services sont `healthy`.
9. **Nombre de tests par fichier** (`--collect-only`) :
   - `test_accounts_service.py` : 12 ;
   - `test_inscription.py` : 5 ;
   - `test_connexion.py` : 12 ;
   - `test_formulaires.py` : 18.

**Mes propres écarts pendant la revue :**
- Mes deux premières sondes des 422 tournaient dans un conteneur backend configuré sur la **base de travail** :
  - la première ne visait que `POST /users`, avec des mots de passe invalides : toujours 422, aucune requête SQL ;
  - la seconde a envoyé **une lecture** (`SELECT` par e-mail, réponse 401), parce qu'une adresse a passé la validation.
- **Le mode automatique a bloqué une troisième sonde**, qui aurait pu **créer un compte dans la base de travail** (`POST /users` avec un mot de passe de 10 caractères). Elle n'a pas été relancée. Je l'ai refaite sur `POST /auth/login` avec un mot de passe vide, sans base joignable.
- Aucune écriture n'a eu lieu dans la base de travail : 0 compte, séquence inchangée.

## Ce que j'ai seulement lu

- **Le diff complet**, suppressions comprises :
  - backend : `dependencies.py`, `errors.py`, `models/`, `repositories/`, `routers/`, `schemas/`, `services/`, `main.py`, migration `0002`, `requirements.txt` ;
  - frontend : `api_client.py`, `session.py`, `pages_comptes.py`, `config.py`, `check_config.py`, gabarits ;
  - `docker-compose.yml`, `.env.example` ;
  - tous les nouveaux tests du backend et `test_deconnexion.py`, `test_profil.py`, `aides_formulaires.py` et le début de `test_session.py` côté frontend.
- `db.py` et `security/` (S5), qui ne sont pas modifiés.
- **Documents :**
  - la fiche (AC-1 à AC-16) ;
  - le plan, § 9 (étapes 0 à 8) ;
  - ADR-007 et ADR-008 en entier ;
  - les diffs d'ADR-005, `architecture.md`, `backend-donnees.md`, `runbook.md` et `README.md` ;
  - `user-flows/gerer-son-compte.md` ;
  - le journal, étapes 0 à 3a et 5, plus les lignes de résultats des autres étapes ;
  - le PDF, p. 14 (§ 8.2 à 8.4).
- **Pas refait :**
  - le parcours de bout en bout sur un clone `gearshare-verif` (les « 86 contrôles OK » de l'étape 8 ne sont pas revérifiés) ;
  - le comportement d'un vrai navigateur ;
  - les autres mutations annoncées dans le journal ;
  - `doc/reviews/PLAN-FEATURE-001-review.md`, que je n'ai pas relue en détail.

## Défauts

### Bloquant

Aucun.

### Important

**I1 — `Secure` à la suppression du cookie de session : aucun test, alors qu'AC-14 l'exige et qu'ADR-007 affirme le contraire.**
- **Fichiers :**
  - `frontend/tests/test_session.py:64-73` : le commentaire dit « mêmes attributs de sécurité », mais le test ne vérifie que `Max-Age`, `Path`, `HttpOnly` et `SameSite`, et seulement avec `COOKIE_SECURE=false` ;
  - `frontend/tests/test_deconnexion.py` et `test_profil.py` ne regardent pas `Secure` non plus ;
  - le code est `frontend/app/session.py:52-53`.
- **Constat :**
  - la mutation M1 (`secure=False` en dur dans `effacer_session`) laisse passer les 145 tests ;
  - AC-14 demande « mêmes `Path` et attributs » ;
  - ADR-007, ligne 84, affirme : « Chaque règle a été cassée volontairement… et au moins un test l'a détectée ». Pour cette règle, c'est faux.
- **Conséquence :**
  - le code actuel est correct ; c'est une régression future qui passerait inaperçue ;
  - en production HTTPS, un effacement sans `Secure` reste en général accepté depuis une origine sécurisée. L'impact direct est donc faible ;
  - mais la règle « mêmes attributs » n'est plus garantie, et une affirmation de traçabilité est inexacte.
- **Correction proposée :**
  - paramétrer `test_effacer_le_cookie_de_session` sur `COOKIE_SECURE` vrai et faux, comme `test_cookie_de_session_attributs`, avec `assert ("secure" in drapeaux) is secure` ;
  - rejouer M1 pour prouver que le test la détecte ;
  - nuancer la phrase d'ADR-007 ou la compléter après correction.

### Mineur

**m1 — La forme du jeton renvoyé par `POST /auth/login` n'est pas testée.**
- **Fichier :** `frontend/app/api_client.py:101`.
- **Constat :** M2 (contrôle `_FORME_JETON` retiré à la connexion) n'est détectée par aucun test. Le cas « 200 avec un `access_token` qui n'a pas la forme d'un JWT » manque dans `test_client_erreurs_de_l_api`.
- **Conséquence :** faible. `lire_profil` refait le contrôle avant tout envoi en en-tête, et `set_cookie` échappe la valeur. Mais une valeur hors contrat serait posée en cookie au lieu de donner 502 (T12).
- **Correction :** ajouter le cas `_reponse(200, {"access_token": "pas un jeton", "token_type": "bearer"})` → `ReponseInattendue` pour `se_connecter`.

**m2 — La base de test n'est vidée qu'au démontage.**
- **Fichier :** `backend/tests/conftest.py:97-115` (`base_vide`).
- **Constat :** après une exécution interrompue (Ctrl-C, conteneur tué), le premier test qui compte les lignes échoue à tort. Reproduit : `1 failed`, puis `1 passed` à la relance.
- **Conséquence :** un faux rouge isolé, qui disparaît seul et peut dérouter.
- **Correction :** vider aussi au début du test, ou une fois par session dans `base_de_test_migree`.

**m3 — La clause « deux inscriptions simultanées » d'AC-2 n'a pas de test automatique.**
- **Fichiers :**
  - AC-2 : `doc/features/FEATURE-001-gerer-son-compte.md:55` ;
  - affirmations reprises dans `doc/architecture/backend-donnees.md:77` et `doc/user-flows/gerer-son-compte.md:105`.
- **Constat :** les tests couvrent l'unicité en base et le doublon **séquentiel**. J'ai vérifié le cas concurrent à la main : 409 métier (`EmailDejaUtilise`), session encore utilisable, 1 compte. Ce n'est pas un test pytest. Le PDF, p. 14 (§ 8.4), cite ce piège.
- **Conséquence :** le comportement est correct aujourd'hui, mais rien ne le protège contre une régression, par exemple une lecture préalable ajoutée dans le service ou la suppression du point de sauvegarde sur ce chemin.
- **Correction :** reprendre mon script en test Given/When/Then avec deux sessions et un thread. Sinon, documenter explicitement que la clause est vérifiée par la contrainte de base et à la main.

**m4 — Le 422 recopie le caractère fautif de l'e-mail.**
- **Fichier :** `backend/app/errors.py:36-41`.
- **Constat :** `msg` est conservé tel quel ; pour certains cas, email-validator y met le caractère refusé (`','`, `'_'`, `SPACE`). AC-3 dit « ni le corps envoyé ».
- **Conséquence :** très faible : un seul caractère, jamais le mot de passe. L'affirmation « jamais la saisie » est seulement un peu trop forte.
- **Correction :** pour `loc[-1] == "email"`, remplacer `msg` par un texte fixe (« adresse e-mail invalide »). Sinon, nuancer la documentation.

**m5 — `OperationalError → 503` couvre plus que la base injoignable.**
- **Fichier :** `backend/app/errors.py:28-32`.
- **Constat :**
  - les annulations de requête, les verrous mortels (deadlocks) et les échecs de sérialisation sont aussi des `OperationalError` : ils donnent 503 « Service indisponible » ;
  - à l'inverse, l'épuisement du pool (`sqlalchemy.exc.TimeoutError`) donne 500.
- **Conséquence :** aucune pour le MVP ; le libellé « la base de données ne répond pas » peut tromper au dépannage.
- **Correction :** préciser dans `errors.py` et `backend-donnees.md` que le 503 couvre « toute erreur opérationnelle de la base ». La question du pool est à trancher plus tard si besoin.

**m6 — Deux décomptes faux dans le journal.**
- **Fichier :** `doc/agent/journal.md`.
- **Constat :**
  - ligne 1421 : « `test_accounts_service.py` : 13 cas » ; il y en a **12** (`--collect-only`, fichier jamais modifié après `baf0f24`) ;
  - ligne 1594 : « `test_connexion.py` : 13 cas » ; il y en a **12** ;
  - les totaux (`107 passed`, `35 failed, 94 passed`) restent justes : 5 + 12 + 18 = 35.
- **Correction :** corriger les deux nombres, avec une mention de correction datée.

**m7 — ADR-008 garde « étape 9 » dans ses options.**
- **Fichier :** `doc/adr/ADR-008-isolation-reseau-de-la-base.md:22`.
- **Constat :** l'option (c) dit encore « Reporter la décision à l'étape 9 (vérification de bout en bout) », alors que la note de correction de la fin indique que la vérification de bout en bout est l'étape 8.
- **Correction :** « étape 8 », ou une note signalant que le texte de l'option est d'origine.

## Limites acceptées (rappel, non bloquantes)

- **409 à l'inscription :** il révèle qu'une adresse a un compte (I6). La connexion ne fait pas de calcul factice pour une adresse inconnue (T3 retiré), si bien que son temps de réponse le révèle aussi. Ces deux points vont ensemble.
- **JWT non révocable après la déconnexion** (ADR-005, ADR-007) : documenté dans AC-14, ADR-007, le runbook et le parcours utilisateur.
- **Jeton anti-CSRF non signé** (T9, ADR-007, limite 2).
- **`COOKIE_SECURE=false`** sur le poste de développement. Le défaut est `true` (Compose `${COOKIE_SECURE:-true}`, `config.py`).
- **Pas de limitation des tentatives de connexion** (hors périmètre).
- **Clé JWT de démonstration** dans `.env.example` (décision S5).

Je n'ai pas trouvé de limite réelle non documentée. Le JSON des pages 404 et 405 du frontend est déjà signalé dans `architecture.md`.

## Points positifs

- **Couches propres :**
  - le router traduit les exceptions métier en levant des `HTTPException` ;
  - le service n'importe ni SQLAlchemy ni FastAPI, et un test d'architecture le vérifie (son détecteur est lui-même testé) ;
  - seul le repository traduit `IntegrityError`, et uniquement pour `uq_users_email_lower` ;
  - les erreurs de programmation restent des 500 (testé avec `RuntimeError` et `ProgrammingError`).
- **Transactions :**
  - `begin_nested()` + `flush()` gardent la session utilisable après un doublon ; c'est testé avec `commit()` et je l'ai confirmé en concurrence ;
  - `commit()` reste uniquement dans `get_db` ;
  - `SessionDep` avec `scope="function"` est réutilisé par `get_current_user` (cache de dépendance) ;
  - pas de N+1.
- **Invariants en base :**
  - `NOT NULL` partout ;
  - index unique sur `lower(email)` ;
  - migration écrite à la main, avec un aller-retour testé sur la base de test seulement et un test qui compare le modèle à la migration.
- **`get_current_user` :**
  - un seul 401 avec `WWW-Authenticate: Bearer` et un corps fixe ;
  - sujet limité aux chiffres ASCII et à la valeur maximale de BIGINT ;
  - testé avec `+1`, `１`, `0`, 2^63, une autre clé, un jeton expiré, altéré ou malformé, et un compte supprimé.
- **Erreurs de l'API :** corps fixes, journaux d'une ligne sans `exc_info`, absence du haché et de l'e-mail vérifiée par `caplog`.
- **Frontend :**
  - CSRF vérifié en premier, avec `compare_digest` sur des octets et des champs `Form("")` (403 et non 422) ;
  - aucun appel à l'API en cas de refus ;
  - 405 sur `GET /deconnexion` ;
  - `Cache-Control: no-store` sur le profil ;
  - cookie mal formé jamais placé dans un en-tête ;
  - aucune règle métier côté frontend : aucun attribut de validation HTML, messages fixes.
- **Isolation réseau :** défense en profondeur effective, rejouée ici.
- **Traçabilité :**
  - le journal raconte honnêtement les erreurs de l'agent (fixture `session`, `--build` oublié, `pytest.skip` retiré, hypothèses fausses dans les tests, données créées puis supprimées sur la base de travail à l'étape 3a) ;
  - les écarts au plan sont listés étape par étape au § 9.

## Verdict

**Mergeable une fois la revue relue, aucun problème bloquant.** Je recommande de corriger **I1** avant le merge : il manque un test, et l'affirmation d'ADR-007 est inexacte. Le coût est faible (un paramètre de test et une phrase). m1 à m7 peuvent être corrigés dans la même passe ou notés pour plus tard, au choix de l'équipe. Je n'ai rien corrigé.

---

## Vérifications de l'agent principal après la revue (2026-12-17)

Les constats factuels ont été recontrôlés, en lecture seule :
- **Base de travail intacte** malgré les sondes du reviewer : migration `0002`, 0 compte, `users_id_seq` à 2 (valeur laissée par l'étape 3a), tables `alembic_version,users`, volume créé le `2026-12-16T09:59:50+01:00` ; trois services `healthy`. Base de test : 0 compte. Aucun conteneur, volume ni réseau `gearshare-verif` restant.
- **I1 confirmé :** `test_effacer_le_cookie_de_session` ne vérifie pas l'attribut `Secure`, et la phrase d'ADR-007 (ligne 84) est trop générale.
- **m6 confirmé :** `--collect-only` donne 12 tests pour `test_accounts_service.py` et 12 pour `test_connexion.py`, et non 13.
- **m7 confirmé :** l'option (c) d'ADR-008 dit toujours « étape 9 ».
- I1, m1 à m5 : non rejoués par l'agent principal ; ils reposent sur les exécutions du reviewer, décrites ci-dessus.

**Écart du reviewer à signaler :** il devait travailler « sans toucher à la base de travail ». Deux de ses sondes ont pourtant tourné dans un conteneur relié à cette base, dont une qui a fait une lecture (`SELECT`). Une troisième, qui pouvait **écrire**, a été bloquée par le mode automatique. Il l'a signalé lui-même, et le contrôle ci-dessus confirme qu'aucune donnée n'a changé.

## Suites proposées par l'agent (en attente de la décision de l'équipe)

Aucune correction n'a été faite. Ce qui suit est une proposition.

| Point | Proposition | Fichiers | Coût |
|---|---|---|---|
| **I1** | Paramétrer `test_effacer_le_cookie_de_session` sur `COOKIE_SECURE` vrai et faux (`assert ("secure" in drapeaux) is secure`). Rejouer la mutation M1 pour prouver qu'elle est détectée. Corriger la phrase d'ADR-007 pour qu'elle dise exactement ce qui a été vérifié | `frontend/tests/test_session.py`, `doc/adr/ADR-007-…` | faible |
| **m1** | Ajouter le cas « 200 avec un `access_token` qui n'a pas la forme d'un JWT » → `ReponseInattendue` pour `se_connecter`, puis rejouer M2 | `frontend/tests/test_api_client_comptes.py` | faible |
| **m2** | Vider aussi les tables **avant** chaque test qui dépend de `base_vide` (même `TRUNCATE`), pour qu'une exécution interrompue ne laisse plus de faux rouge | `backend/tests/conftest.py` | faible |
| **m3** | Test Given/When/Then de deux inscriptions concurrentes : deux sessions, dont une dans un thread ; la seconde attend, puis lève `EmailDejaUtilise`, son `commit()` réussit, et il reste 1 compte | `backend/tests/test_accounts_service.py` | moyen (test avec un thread : à borner par un délai) |
| **m4** | Option a : pour une erreur sur `email`, remplacer `msg` par un texte fixe, testé par un e-mail contenant `,`. Option b : nuancer la documentation (AC-3, ADR) en signalant qu'un caractère refusé peut apparaître | a : `backend/app/errors.py` + test ; b : documents | faible |
| **m5** | Préciser le commentaire de `errors.py` et `backend-donnees.md` : le 503 couvre toute erreur opérationnelle de la base (connexion, annulation, verrou mortel). L'épuisement du pool (500) reste noté comme limite | `backend/app/errors.py` (commentaire), `doc/architecture/backend-donnees.md` | très faible |
| **m6** | Corriger « 13 cas » en « 12 cas », deux fois, avec une mention de correction datée | `doc/agent/journal.md` | très faible |
| **m7** | Remplacer « étape 9 » par « étape 8 » dans l'option (c), avec une mention de correction | `doc/adr/ADR-008-…` | très faible |

**Proposition de l'agent :**
- tout corriger dans une passe, en petits commits (tests d'abord, puis documents), sauf m4, où l'équipe choisit entre les options a et b ;
- puis relancer les deux suites et rejouer les mutations M1 et M2.

Si l'équipe préfère limiter la passe avant le merge, le minimum recommandé par le reviewer est **I1**.

## Suites données (2026-12-17)

**Décision de l'équipe :**
- la revue est validée ;
- correction de I1, m1, m2, m4 (option a), m5, m6 et m7 ;
- **m3 reporté** : les inscriptions simultanées ont été vérifiées à la main par le reviewer, et le coût d'un test avec un thread n'est pas justifié pour cette fusion.

Les tests ont été écrits avant le code. Un commit par point, sauf m6 et m7, qui sont regroupés dans un seul commit de documentation.

| Point | Commit | Ce qui a été fait | Preuve réelle |
|---|---|---|---|
| I1 | `4c7ba09` | `test_effacer_le_cookie_de_session` paramétré sur `COOKIE_SECURE` vrai et faux (`assert ("secure" in drapeaux) is secure`). Phrase d'ADR-007 corrigée, avec une mention de correction. Code inchangé (il était correct) | Avec le code correct : 2 cas passent. Mutation M1 (`secure=False` en dur dans `effacer_session`) : `1 failed, 150 passed`, sur le cas `secure_vrai` |
| m1 | `459b906` | `test_connexion_jeton_mal_forme_est_inattendu`, 5 cas : texte, vide, deux segments, retour à la ligne, nombre → `ReponseInattendue`. Code inchangé | Mutation M2 (contrôle `_FORME_JETON` retiré) : `4 failed, 147 passed`. Le cas « nombre » reste vert sous M2, car il est déjà refusé par `isinstance` |
| m2 | `3402b45` | `base_vide` vide les tables **avant et après** chaque test, avec la même fonction `_vider_les_tables`. Ordre des fixtures inchangé. Test qui insère une ligne avant `base_vide` | Avant correction : `1 failed`. Après : suite verte |
| m4 | `386ca0f` | Option a : le `msg` d'une erreur sur `email` devient « Adresse e-mail invalide » ; « champ manquant » garde son message. `loc` et `type` sont inchangés | Avant correction : `10 failed`, 5 adresses × 2 routes. Après : suite verte. Le frontend n'affiche jamais ce `msg` : il montre ses propres messages fixes |
| m5 | `f97ebff` | Commentaire d'`errors.py`, `backend-donnees.md`, ligne ajoutée au runbook. Le 503 couvre toute `OperationalError` ; l'épuisement du pool donne 500. Comportement et ligne de journal inchangés | Sous-classes vérifiées dans l'image : `QueryCanceled`, `DeadlockDetected`, `SerializationFailure`, `AdminShutdown` et `LockNotAvailable` sont des `OperationalError` ; `sqlalchemy.exc.TimeoutError` n'en est pas une |
| m6 | `57aa4c8` | Journal : « 13 cas » corrigé en « 12 cas », deux fois, avec mention | `--collect-only` : 12 et 12 |
| m7 | `57aa4c8` | ADR-008, option (c) : « étape 9 » corrigé en « étape 8 », avec mention | `grep` : plus aucune « étape 9 » dans les options |
| m3 | — | **Reporté** (décision de l'équipe) | Vérification manuelle du reviewer, décrite plus haut |

**Suites complètes après les corrections :**
- backend `165 passed` (153 + 12) ;
- frontend `151 passed` (145 + 6) ;
- couverture : backend 99 %, frontend 99 % (indicateur, sans seuil) ;
- `pip check` : aucune dépendance cassée ; aucune nouvelle dépendance.

**Base de travail :** jamais utilisée pour ces tests. Contrôle en lecture seule après la passe : `0002`, 0 compte, séquence à 2.

## Complément : pool de connexions épuisé (2026-12-17)

**Origine :**
- en corrigeant m5, l'agent a constaté que l'épuisement du pool donnait 500, ce que `CLAUDE.md` interdit pour une dépendance indisponible ;
- l'équipe a demandé un diagnostic, puis autorisé la correction (a), un gestionnaire 503, et le complément (b), le contrat de `/health`.

**Diagnostic réel**, sur `gearshare_test` uniquement, avec un pool réduit à 1 connexion occupée et 1 s d'attente :
- `POST /auth/login` → 500 et `GET /health` → 500 ; après libération de la connexion, `POST /auth/login` → 401 ;
- exception : `sqlalchemy.exc.TimeoutError`, « QueuePool limit … connection timed out » ;
- ses classes parentes sont `SQLAlchemyError` et `Exception` : ce n'est ni une `OperationalError`, ni une `DBAPIError` ;
- dans SQLAlchemy 2.0.59, elle n'est levée qu'à un seul endroit : `pool/impl.py:167`.

**Correction :**

| Commit | Contenu |
|---|---|
| `8d20b14` | **Code et tests.** `errors.py` : gestionnaire `pool_epuise`, 503 `{"detail":"Service indisponible"}`, ligne de journal fixe `pool_epuise : …`. L'import est explicite (`sqlalchemy.exc.TimeoutError as PoolEpuise`) ; ni `SQLAlchemyError` ni la `TimeoutError` de Python ne sont interceptées. `repositories/health.py` : `except (OperationalError, PoolEpuise)`, si bien que `/health` garde son 503 `{"status":"degraded","database":"unavailable"}`. Fixture `pool_epuise` : vrai pool épuisé sur la base de test, URL reprise de l'`engine` déjà passé au garde-fou |
| `5126fab` | `backend-donnees.md`, runbook, note de suite dans ADR-004 |

**Tests écrits d'abord.** Phase rouge réelle : `3 failed, 166 passed`, toutes les erreurs étant de vraies `sqlalchemy.exc.TimeoutError`. Les tests ajoutés :
- `test_pool_epuise_renvoie_503`, pour l'inscription et la connexion. Il vérifie :
  - le statut 503 et le corps fixe ;
  - qu'aucun de ces éléments n'apparaît dans la réponse ni dans le journal : « QueuePool », « timed out », URL, nom ou mot de passe de la base, mot de passe saisi, e-mail ;
  - la présence de `pool_epuise` et l'absence de `base_indisponible` dans le journal ;
- `test_health_pool_epuise_retourne_503_au_contrat` ;
- un cas `timeout_python_ordinaire` ajouté à `test_erreur_de_programmation_reste_une_500`, qui reste une 500.

**Mutations**, dans des copies jetables :

| Mutation | Résultat |
|---|---|
| Gestionnaire retiré (demandée par l'équipe) | `2 failed, 167 passed`, détectée |
| `PoolEpuise` remplacé par la `TimeoutError` de Python | `3 failed, 166 passed`, détectée, y compris par le cas `timeout_python_ordinaire` |
| `/health` sans le complément (b) | `1 failed, 168 passed`, détectée : le corps générique `{"detail": …}` ne respecte pas le contrat |

**Après la correction :**
- backend `169 passed`, frontend `151 passed` ;
- couverture : `errors.py` et `repositories/health.py` à 100 % ;
- base de travail inchangée, en lecture seule : `0002`, 0 compte, séquence à 2 ;
- aucune connexion restée ouverte sur la base de test.

**Écart relevé :**
- ADR-004 portait depuis S3b une réserve « à trancher dans le plan de F1 » sur ce point et sur l'étendue d'`OperationalError`. Le plan de F1 ne l'a pas reprise : c'est un oubli de l'agent.
- Une note de suite est ajoutée à ADR-004 :
  - le pool est tranché ;
  - **l'étendue d'`OperationalError` (verrous mortels, annulations → 503) reste une décision ouverte pour l'équipe.**

## Complément : classification des `OperationalError` (2026-12-17)

**Origine :**
- ADR-004 portait depuis S3b une réserve sur l'étendue d'`OperationalError` → 503 ;
- l'équipe a décidé de réserver le 503 aux vraies indisponibilités, a demandé un diagnostic, puis a validé la règle proposée.

**Diagnostic réel :**
- conditions : PostgreSQL 17.12 jetable sur un réseau Docker isolé, notre image backend (psycopg 3.3.10, libpq 18, SQLAlchemy 2.0.59, `creer_engine`) ;
- connexions impossibles, toutes **sans SQLSTATE** et non invalidées : port fermé, conteneur arrêté (DNS), serveur gelé (`ConnectionTimeout` en 2,1 s), démarrage, arrêt, trop de connexions, authentification, base absente ;
- coupures en session, toutes **invalidées** : 57P01 (arrêt rapide ou `pg_terminate_backend`), plantage (sans SQLSTATE), 57P05 ;
- base disponible, toutes avec un SQLSTATE et non invalidées : 57014, 55P03, 40001, 40P01.

**Décision de l'équipe :**
- 503 si `connection_invalidated` **ou** `orig.sqlstate is None` ; les autres `OperationalError` donnent une 500 ordinaire ;
- le pool épuisé garde son gestionnaire ;
- aucun texte de message n'est analysé.

| Commit | Contenu |
|---|---|
| `3794954` | **Code et tests.** `db.est_indisponibilite`. Le gestionnaire d'`errors.py` relance les erreurs qui ne sont pas des indisponibilités. `database_is_reachable` applique la même règle |
| `33fb2c7` | **Documentation.** ADR-004 (réserve levée, limites), `backend-donnees.md`, runbook, mention dans le plan (T4) |

**Tests écrits d'abord.** Phase rouge : `3 failed, 170 passed`. Les tests, sur de vraies erreurs de la base de test :
- session coupée par `pg_terminate_backend` → 503, ce qui passait déjà ;
- `statement_timeout` → 500 ;
- `FOR UPDATE NOWAIT` → 500 ;
- erreur de fonctionnement dans `database_is_reachable` : elle remonte au lieu d'afficher « degraded ».

Les tests du pool épuisé et de la `TimeoutError` de Python sont conservés. La connexion refusée est couverte par les tests existants.

**Mutations :**
- retrait de « connexion invalidée » : `2 failed` (session coupée, API et dépôt) ;
- retrait de « sans SQLSTATE » : `5 failed` (base injoignable : inscription, connexion, profil, `/health`, dépôt) ;
- les deux sont détectées.

**Après la correction :**
- backend `173 passed`, frontend `151 passed` ;
- couverture de `db.py`, `errors.py` et `repositories/health.py` : 100 % ;
- base de travail inchangée : `0002`, 0 compte, séquence à 2.

**Écart :**
- pour l'erreur de fonctionnement dans `/health`, l'exception est bien produite par PostgreSQL (`QueryCanceled`, 57014) ;
- mais elle est relancée à la place du `SELECT 1`, qu'on ne peut pas faire annuler de façon fiable : seul le point de levée est substitué.

**Limites acceptées** (consignées dans ADR-004) :
- une erreur de configuration à la connexion donne 503 ;
- la règle dépend de la version de psycopg. *Corrigé le 2026-12-17 (revue ciblée, I1) : il était écrit « les tests de base injoignable le signaleraient », ce qui était faux, puisqu'ils visent un port fermé. Le test témoin `test_refus_du_serveur_a_la_connexion_renvoie_503` le signale désormais (voir le complément ci-dessous) ;*
- `idle_in_transaction_session_timeout` (non utilisé) donnerait 500 ;
- verrou mortel et sérialisation → 500, à revoir avec les réservations.

## Revue ciblée des commits `3794954`, `33fb2c7` et `47890a2`, puis corrections (2026-12-17)

**Nature :**
- revue faite par l'agent principal lui-même, en lecture seule. Ce n'est **ni** une critique indépendante du sous-agent `reviewer`, **ni** une revue par un pair ;
- résultat : aucun problème bloquant, deux problèmes importants (I1, I2) et trois suggestions mineures, que l'équipe a choisi de ne pas traiter ;
- l'équipe a autorisé la correction d'I1 et d'I2.

**I1 — Filet de sécurité annoncé mais inexistant.**
- **Constat :** `db.py`, ADR-004 et ce rapport affirmaient que « les tests de base injoignable » signaleraient une évolution de psycopg qui exposerait le SQLSTATE du serveur à la connexion. C'était faux, puisque ces tests visent un port fermé, où il n'y a pas de serveur.
- **Correction :** test témoin `test_refus_du_serveur_a_la_connexion_renvoie_503`.
  - Il se connecte à une base absente sur le serveur de **test**. Le cas reproduit est bien celui du diagnostic : refus envoyé par le serveur (FATAL 3D000), exposé sans SQLSTATE et sans invalidation par psycopg 3.3.10.
  - Pour prouver que l'erreur vient du serveur sans analyser de message, le test vérifie que la vraie base répond au même hôte, au même port et avec les mêmes identifiants.
  - Il ne fait aucune écriture et ne crée aucune base.
- **Affirmations corrigées**, avec une mention : docstring de `db.py`, ADR-004 et ce rapport. Le journal ne contenait pas cette affirmation (vérifié par `grep`).
- **Pas de phase rouge possible.** Le comportement actuel est correct, et le test sert de témoin. Sa sensibilité est prouvée par une mutation : un refus sans SQLSTATE qui n'est plus reconnu donne `1 failed`.

**I2 — Paramètres SQL dans la trace d'une 500.**
- **Constat :**
  - depuis `3794954`, les `OperationalError` qui ne sont pas des indisponibilités donnent des 500, dont la trace est journalisée par le serveur ;
  - `hide_parameters` valait `False` ;
  - **phase rouge réelle :** la trace d'un vrai `INSERT` d'inscription annulé contenait l'e-mail et le haché argon2 complet.
- **Correction :** `hide_parameters=True` dans `creer_engine`.
  - Le test utilise le service et le dépôt réels. Une transaction concurrente insère la même adresse sans valider, ce qui met l'`INSERT` en attente, puis un thread l'annule avec `pg_cancel_backend`.
  - Le test vérifie que la trace ne contient ni l'e-mail, ni `$argon2`, ni le mot de passe, et qu'elle porte la mention « SQL parameters hidden ».
- **Mutation :** retrait de `hide_parameters` → `1 failed`.

**Erreur de l'agent pendant la correction :**
- **Symptôme :** la première version du test I2 a bloqué la suite pendant plus de 6 minutes. Le thread interrogeait `pg_stat_activity` toujours dans la même transaction, dont l'instantané est figé : il ne voyait jamais l'`INSERT` en attente.
- **Diagnostic,** en lecture seule sur la base de test : l'`INSERT` était bien en attente (`Lock`/`transactionid`).
- **Correction :**
  - le seul conteneur de test lancé par l'agent a été arrêté ;
  - le thread termine désormais sa transaction entre deux lectures ;
  - un garde-fou a été ajouté : si l'`INSERT` n'est pas vu en 5 s, la transaction concurrente est coupée, et le test échoue au lieu de bloquer.

| Commit | Contenu |
|---|---|
| `eb05275` | Code et tests : `hide_parameters=True`, test témoin du refus du serveur, docstring de `est_indisponibilite` |
| `876d0a7` | Documentation : ADR-004 (affirmation corrigée, paramètres masqués), `backend-donnees.md`, correction dans ce rapport |

**Résultats :**
- backend `175 passed`, frontend `151 passed` ;
- `db.py` et `errors.py` couverts à 100 % ;
- base de travail inchangée : `0002`, 0 compte, séquence à 2 ;
- base de test : 0 compte, 0 connexion restante, aucune base `*_absente_test` créée.
- **Classification et réponses HTTP : inchangées.**
