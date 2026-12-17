# Revue de la PR SOCLE-S5 par le sous-agent `reviewer`

- **Date :** 2026-12-16.
- **Objet :** branche `chore/socle-s5`, `main...HEAD`, commits `9748151` à `d6d3694`.
- **Nature :** critique automatisée par le sous-agent `reviewer` (lecture seule), lancée par l'agent à l'étape 7 du plan validé. Ce n'est pas une revue par un pair ; notre relecture et nos décisions suivent.
- Le texte ci-dessous est **recopié tel quel**, sans reformulation. Les suites données sont à la fin.

---

# Revue de la PR SOCLE-S5 (`chore/socle-s5`, `main...HEAD`, de 9748151 à d6d3694)

Revue du sous-agent `reviewer`, faite en lecture seule. Aucun fichier du dépôt n'a été modifié et aucune commande n'a visé le projet Compose `gearshare`.

## En bref

C'est une bonne PR. Le code de sécurité est correct et prudent :
- argon2id avec sel ;
- HS256 seul accepté ;
- `require` sur `exp`, `iat` et `sub` ;
- aucune tolérance d'horloge ;
- exceptions du projet avec `raise … from` ;
- `SecretStr` et `hide_input_in_errors`.

Les décisions de l'équipe (S5-D1 à D5, T3, T4) sont appliquées. Aucun secret n'est commité. Les chiffres du journal (13, 6 et 14 tests, 57, 63 et 77 passed, 99 % et 97 %) concordent avec le code et avec mes propres exécutions. Les AC-4, 13, 14 et 15 sont reliés à des tests qui échouent quand la règle est cassée.

Je ne trouve **aucun défaut critique**. Il reste un défaut **important** : la durée configurable du jeton (S5-D3) n'est vérifiée par aucun test. Si on remplace la durée lue par un `30` en dur, toute la suite reste verte. La pratique d'isolation T7 s'écarte aussi du plan sans que l'écart soit noté. Le reste est mineur, surtout des textes de plan et de fiche pas mis à jour.

## Ce que j'ai vérifié en exécutant

Le code testé vient de `git archive HEAD`. Il a été construit dans des images jetables (`s5review-*`), avec une base PostgreSQL 17.12 jetable sur un réseau dédié. Tout a été supprimé ensuite. `git status` est propre et les trois conteneurs `gearshare-*` sont toujours `healthy`.

1. **Suite du backend avec couverture :** `77 passed in 18.49s`, `TOTAL 154 1 99%`. La seule ligne non couverte est `check_config.py:46` (`sys.exit(main())`).
2. **Suite du frontend :** `35 passed in 0.88s`, `TOTAL 88 3 97%`.
3. **Mutations :** chaque ligne ci-dessous est une modification appliquée seule, sur une copie de `app/` montée dans un conteneur jetable.

| Mutation | Résultat |
|---|---|
| `minutes=settings.jwt_expire_minutes` → `minutes=30` | **`77 passed` (non détectée)** |
| retrait de `options={"require": …}` | `3 failed, 74 passed` |
| `except VerifyMismatchError` placé après `VerificationError` | `1 failed, 76 passed` |
| `hide_input_in_errors=False` | `1 failed, 76 passed` |
| retrait de `min_length=64` | `2 failed, 75 passed` |
| retrait de `gt=0` | `3 failed, 74 passed` |
| ajout de `leeway=60` | `1 failed, 76 passed` |
| retrait du contrôle `isinstance(sujet, str)` | `1 failed, 76 passed` |
| `PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)` | **`77 passed` (non détectée)** |
| validateur des 32 octets neutralisé dans `Settings` | **`77 passed` (non détectée, attendu : code inatteignable, voir m3)** |

4. **`check_config`, appelé directement :**
   - `JWT_SECRET=""` → `Configuration invalide : JWT_SECRET — trop courte (au moins 64 caractères)`, rc=1 ;
   - clé de `.env.example` (80 caractères) → rc=0 ;
   - 63 « é » → refusée, rc=1 ;
   - **68 espaces → rc=0 (acceptée)** ;
   - `JWT_EXPIRE_MINUTES=" 5 "` → rc=0 ;
   - `JWT_EXPIRE_MINUTES=1.0` → rc=0, lu comme `1`.
5. **`JWT_EXPIRE_MINUTES=999999999999`** : `check_config` accepte la valeur, puis `create_access_token('1')` lève `OverflowError: date value out of range` (tokens.py:41).
6. **Haché illisible** (`traceback.format_exception` complet, cause comprise) :

| Haché fourni | Résultat |
|---|---|
| `pas-un-hache` | cause `InvalidHashError`, `hash in tb: False` |
| `$argon2id$…$abc$def` | `VerificationError 'Decoding failed'`, `False` |
| `m=1,t=1,p=1` | `VerificationError 'Memory cost is too small'`, `False` |
| empreinte vide | `'Output is too short'`, `False` |
| haché lisible mais mauvais | renvoie `False` (correct) |
| `None` | `AttributeError` (pas `HacheIllisible`) |

7. **Lecture insensible à la casse** (affirmation du runbook) : `jwt_secret` et `jwt_expire_minutes` en minuscules sont bien lues (`7`). C'est confirmé.
8. **Secrets :**
   - `git log --all -p | grep -c -F <clé du .env local>` → `0` (valeur jamais affichée) ;
   - aucun `.env` ajouté dans l'historique de la branche ;
   - aucune chaîne hexadécimale de 40 caractères ou plus hors en-têtes de commit ;
   - seules la clé de démonstration et les clés de test (`"k"*64`, `cle-de-test-uniquement-…`, `autre-cle-de-test-…`) apparaissent.
9. **Aucune route n'utilise `app.security`.** `grep` dans `backend/app` hors `security/` ne trouve que le commentaire de `config.py:34`. ADR-002 est respecté.

## Ce que j'ai seulement lu

- Le diff complet, suppressions comprises.
- Les messages des 7 commits, dont les justifications des dépendances argon2-cffi, PyJWT et pytest-cov. Elles sont présentes et mentionnent les dépendances transitives.
- `docker-compose.yml` : `JWT_SECRET` obligatoire par `:?`, transmis au backend seul ; durée `:-30`.
- `entrypoint.sh`, `pytest.ini`, `.gitignore`.
- La fiche, le plan (§ 3, 4, 6, 7, 11), ADR-005, les ajouts du runbook, et les entrées S4 post-fusion et S5 du journal.

Je n'ai pas refait l'étape 6 (clone propre) ni les vérifications Compose de l'étape 1, puisqu'il m'était interdit de viser le projet. Ces vérifications reposent donc sur le journal.

## Défauts

### Critique

Aucun.

### Important

**I1. La durée configurable du jeton (S5-D3) n'est vérifiée par aucun test.**
- **Où :** `backend/tests/test_tokens.py:96-106`, `backend/tests/conftest.py:286-287`, `backend/app/security/tokens.py:41`.
- **Problème :** `conftest.py` retire `JWT_EXPIRE_MINUTES` pour toute la suite. Le seul test de durée compare donc `exp - iat` à 30 × 60, qui est aussi la valeur par défaut. La mutation `minutes=30` en dur passe (`77 passed`). La décision de l'équipe « réglable par `JWT_EXPIRE_MINUTES` » n'est pas prouvée. Le plan (étape 3, [rS5, m9]) annonçait pourtant « `exp - iat` vaut la durée configurée ».
- **Correction :** ajouter un test Given `JWT_EXPIRE_MINUTES=5` (`monkeypatch.setenv` puis `get_settings.cache_clear()`), When `create_access_token`, Then `exp - iat == 300`.

**I2. L'isolation T7 s'écarte du plan sans que l'écart soit noté.**
- **Où :** plan § 4 T7 (ligne 66) et § 11 ; `backend/tests/conftest.py:285-287` ; `backend/tests/test_tokens.py:22-27`.
- **Problème :** le plan prévoyait une fixture `config_securite` qui fixe la clé **et la durée** par `monkeypatch.setenv`. L'implémentation pose `os.environ` globalement dans `pytest_configure`, et `test_tokens.py` se contente de vider le cache. C'est défendable (simple, et indépendant du `.env`). Mais § 11 ne déclare qu'un seul écart, la mutation. La différence a aussi une conséquence directe : la durée n'est jamais variée, d'où I1.
- **Correction :** noter l'écart dans le plan (§ 11) et dans le journal. Facultatif : garder `pytest_configure` et ajouter la variation de durée prévue par I1.

### Mineur

**m1. Durée sans borne haute : une valeur acceptée au démarrage fait planter la création du jeton.**
- **Où :** `backend/app/config.py:37`.
- **Problème :** `check_config` accepte `JWT_EXPIRE_MINUTES=999999999999`, puis `create_access_token` lève `OverflowError`. Avec FEATURE-001, ce serait une erreur 500 à la connexion, alors que `check_config` existe justement pour refuser ce genre de configuration au démarrage. Une durée d'un an serait aussi acceptée sans alerte. Accessoirement, `"1.0"` est lu comme `1` (mode souple de pydantic).
- **Correction :** une borne haute (`le=1440`, par exemple) avec son motif dans `check_config`. Cela touche S5-D3, que l'équipe a fixée à « entier strictement positif » : à soumettre à l'équipe, sans modifier seul.

**m2. Les paramètres argon2 ne sont pas protégés par un test.**
- **Où :** `backend/app/security/passwords.py:10` et `backend/tests/test_passwords.py:446-452`.
- **Problème :** `PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)` passe toute la suite. ADR-005 § 6 retient les paramètres par défaut (`t=3, m=65536, p=4`) et le cours demande un « coût adapté ».
- **Correction :** vérifier le préfixe `$argon2id$v=19$m=65536,t=3,p=4$`. On peut aussi comparer à `argon2.profiles.RFC_9106_LOW_MEMORY` ou aux paramètres par défaut de la bibliothèque, pour ne pas figer des nombres en dur.

**m3. Le contrôle des 32 octets dans `Settings` est du code mort, non testé à cet endroit.**
- **Où :** `backend/app/config.py:49-53`.
- **Problème :** après `min_length=64`, il ne peut jamais échouer (ADR-005 le reconnaît), et sa suppression n'est pas détectée. Ce n'est pas faux, puisque c'est la décision S5-D2. Mais la couverture à 100 % de `config.py` peut donner une fausse impression.
- **Correction :** aucune obligatoire. On peut ajouter une phrase dans l'ADR : « garde-fou si le minimum en caractères baisse un jour ».

**m4. Une clé faite uniquement d'espaces est acceptée.**
- **Où :** `backend/app/config.py:35`.
- **Problème :** 68 espaces → rc=0. C'est une limite assumée (plan § 9). Le texte du plan parle toutefois de « 32 espaces », alors que le seuil est désormais de 64 caractères.
- **Correction :** facultatif, à proposer à l'équipe : refuser une clé vide après `strip()`, ou une clé égale à celle de `.env.example`. Dans tous les cas, corriger « 32 espaces » en « 64 espaces » dans le plan § 9 (ligne 192) et dans la fiche § 7 S5-D2 (ligne 89).

**m5. Plusieurs textes de plan et de fiche ne sont plus à jour par rapport au code et aux décisions.**
- **Où et problème :**
  - plan, étape 5, ligne 136 : « choix T3 (pas d'exception du projet pour argon2) », contraire à la décision T3 de l'équipe (`HacheIllisible`). ADR-005 est correct ;
  - plan § 7, ligne 183 : `test_verify_hache_illisible_leve_une_exception` ; le test réel s'appelle `test_verify_hache_illisible_leve_hache_illisible` ;
  - plan, étape 1, ligne 90 : `test_settings_jwt_expire_minutes_par_defaut_et_invalide` ; dans le code, ce sont deux tests (`…_par_defaut`, `…_invalide_est_signalee`) ;
  - fiche § 7, ligne 89 : le runbook « indiquera » `secrets.token_urlsafe(48)` ; le runbook, `.env.example` et ADR-005 utilisent `token_hex(32)`.
- **Correction :** mettre ces lignes à jour, ou les annoter « remplacé par … » pour garder l'historique.

**m6. Le message des exceptions est vérifié, mais pas la trace complète.**
- **Où :** `backend/tests/test_passwords.py:494`.
- **Problème :** ADR-005 § 5 affirme que le haché n'apparaît « ni dans le message ni dans la trace complète (vérifié à l'étape 2) ». Le test ne vérifie que `str(exc.value)`. La vérification de la trace n'a été faite qu'à la main (journal ; je l'ai refaite : `False` pour 4 hachés).
- **Correction :** ajouter `assert hache not in "".join(traceback.format_exception(exc.value))` dans le test paramétré.

**m7. `verify_password(mdp, None)` lève `AttributeError`, pas `HacheIllisible`.**
- **Où :** `backend/app/security/passwords.py:36-47`.
- **Problème :** hors périmètre tant qu'il n'y a pas de table, et une colonne `NOT NULL` l'empêchera dans FEATURE-001.
- **Correction :** à noter pour FEATURE-001 (`password_hash NOT NULL`). Rien à faire en S5.

**m8. Des jetons « témoins » sont fabriqués sans servir.**
- **Où :** `backend/tests/test_tokens.py:554` et `:577`.
- **Problème :** `_expire()` et `_autre_cle()` appellent `_temoin()` sans en utiliser le résultat. Le jeton refusé est fabriqué indépendamment, si bien que l'affirmation « chaque cas part d'un jeton témoin et n'altère qu'un élément » est inexacte pour ces deux cas. Le cas expiré modifie d'ailleurs aussi `iat`. C'est sans effet sur la validité, car la cause est vérifiée.
- **Correction :** supprimer ces appels et ajuster le commentaire de la ligne 543. On peut aussi dériver ces jetons de la charge utile du témoin.

**m9. Le jeton expiré n'est testé qu'à une seconde de la limite.**
- **Où :** `backend/tests/test_tokens.py:556`.
- **Problème :** ADR-005 et la docstring affirment qu'un jeton dont `exp` vaut l'instant présent est déjà refusé. Aucun test ne fixe ce cas limite : `exp = now - 1 s` détecte bien un `leeway=60`, mais pas un `leeway=1`.
- **Correction :** facultatif. Un test avec `exp = int(time.time())` le couvrirait.

## Points positifs

- Le code de production est sobre et correct :
  - liste d'algorithmes imposée ;
  - `require` sur les trois claims ;
  - `VerifyMismatchError` interceptée avant `VerificationError` ;
  - messages d'exception fixes ;
  - cause conservée ;
  - clé lue seulement par `tokens.py` ;
  - aucune route (ADR-002).
- Les tests vérifient la **cause** de chaque refus. Les mutations critiques (`require`, `leeway`, ordre des `except`, `hide_input`, `min_length`, `gt=0`, contrôle du type du sujet) sont toutes détectées.
- Aucune valeur refusée n'apparaît dans les erreurs. Un test le prouve pour le mot de passe de `DATABASE_URL` et pour la clé.
- `.env.example` porte un avertissement explicite. Compose refuse de démarrer sans clé. La clé locale ne figure nulle part dans l'historique. Les dépendances sont épinglées et justifiées dans les commits.
- Le journal est précis et honnête : rouges globaux notés comme tels, erreur du script de contrôle de `.env` reconnue, mutation présentée comme une initiative non prévue. Tous ses chiffres que j'ai pu recouper sont exacts.

## Verdict

**Prête à fusion sous réserve de I1**, qui demande un test de quelques lignes. I2 et m5 relèvent de la documentation : on peut les corriger dans la même passe. Les mineurs m1 et m4 demandent une décision de l'équipe et ne bloquent pas. S'il y a des corrections, la vérification depuis un clone propre est à refaire sur le nouveau hash, comme le prévoit le plan à l'étape 6.

La décision de fusionner reste à l'équipe.

---

## Suites données

**En attente de notre décision** (2026-12-16) : aucune correction n'a été faite. L'agent a seulement recopié la revue ; les propositions de suites figurent dans le journal et dans le rapport présenté à l'équipe.

**Décisions de l'équipe (2026-12-17)**, puis corrections de l'agent :

| Point | Décision de l'équipe | Fait | Commit |
|---|---|---|---|
| I1 | Corriger : test avec `JWT_EXPIRE_MINUTES=5`, durée de 300 s | `test_duree_du_jeton_suit_jwt_expire_minutes` | `09ad441` |
| I2 | Documenter l'écart dans le plan (§ 11) et le journal | Écart T7 déclaré ; `pytest_configure` conservé | `82f8c5b` |
| m1 | Durée maximale 1440 min (24 h) | `le=1440` ; motif `entier entre 1 et 1440 attendu (minutes)` ; tests 1440 accepté, 1441 et 999999999999 refusés | `574ceff` |
| m2 | Corriger comme proposé | Paramètres du haché comparés au profil `RFC_9106_LOW_MEMORY` | `09ad441` |
| m3 | Corriger comme proposé | Phrase « garde-fou » dans ADR-005 et commentaire dans `config.py` | `574ceff`, `82f8c5b` |
| m4 | Refuser les clés faites uniquement d'espaces **et** la clé de démonstration | Espaces : refusés (motif `composée uniquement d'espaces`). **Clé de démonstration : non refusée**, voir ci-dessous | `574ceff` |
| m5 | Corriger comme proposé | Lignes du plan et de la fiche annotées « remplacé par » | `82f8c5b` |
| m6 | Corriger comme proposé | Trace complète vérifiée dans le test paramétré | `09ad441` |
| m7 | Rien en S5 ; report à FEATURE-001 | Rien modifié | — |
| m8 | Corriger comme proposé | Appels à `_temoin()` retirés, commentaire corrigé | `09ad441` |
| m9 | Corriger comme proposé | Cas `expire_a_l_instant_present` (`exp = int(time.time())`) | `09ad441` |

**Clé de démonstration (m4) :** avant de l'implémenter, l'agent a signalé un conflit. Refuser la clé de `.env.example` empêcherait le scénario `cp .env.example .env` puis `docker compose up` (AC-1, et le cahier de cadrage du professeur, p. 18). Trois options ont été présentées : ne pas la refuser, avertir sans refuser, ou refuser et modifier AC-1. **Notre décision du 2026-12-17 : ne pas la refuser.** La limite est notée dans ADR-005 et dans le plan § 9.

**Vérifications réelles après correction :**
- suite du backend : `85 passed`, couverture `TOTAL 158 1 99%` ;
- mutations sur des copies jetables de `app/` : les six sont détectées. `minutes=30` en dur : 1 échec. argon2 affaibli : 1. `leeway=1` : 1. Haché dans la trace : 2. Sans borne haute : 3. Clé d'espaces acceptée : 1 ;
- clone propre (variante a1) du hash `82f8c5b`, `.env` identique à `.env.example` :
  - trois services `healthy`, migration `0001 (head)` ;
  - backend `85 passed`, frontend `35 passed` ;
  - `/health` 200 `{"status":"ok","database":"ok"}`, `/` 200 « API disponible » ;
  - seul `gearshare-verif` a été supprimé ; le volume `gearshare_pgdata` est intact.

La décision de fusionner reste à l'équipe.
