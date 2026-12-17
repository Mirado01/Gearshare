# PLAN-SOCLE-S5 — Primitives de sécurité et vérification finale du socle

- **Statut :** proposé par l'agent le 2026-12-16, corrigé le même jour après la critique du `reviewer` (renvois `[rS5, …]`), **validé par nous le 2026-12-16**, avec les décisions du § 3.
- **Fiche :** [SOCLE-S5](../features/SOCLE-S5-primitives-securite.md), validée par nous le 2026-12-16.
- **Plan parent :** [PLAN-SOCLE-001](PLAN-SOCLE-001.md), section S5 (rédigée le 2026-12-15, avant S3a). **Ce document la remplace pour S5** ; la section d'origine n'est pas modifiée (historique).
- **Décisions liées :** [ADR-002](../adr/ADR-002-frontiere-socle-authentification.md), [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) ; ADR-005 (hachage et JWT) à rédiger à l'étape 5.
- **Critique du reviewer :** [PLAN-SOCLE-S5-review.md](../reviews/PLAN-SOCLE-S5-review.md), recopiée telle quelle, avec les suites données.
- **Branche :** `chore/socle-s5` (depuis `main` `76fdda6`).

## 1. Objectif et critères d'acceptation

**Objectif :** fonctions de hachage et de jeton fiables et testées, configuration qui refuse une clé absente ou trop courte, puis vérification du socle complet depuis un clone propre.

Critères officiels, **repris de SOCLE-001 sans modification** (texte complet dans la fiche, § 3) : AC-4 (partie `JWT_SECRET`), AC-13, AC-14, AC-15, AC-1 (partie « clone propre », reportée de S4).

## 2. Notions du cours appliquées

| Notion | Cours | Où |
|---|---|---|
| Hachage dédié, sel aléatoire, coût adapté ; vérifier sans récupérer l'original | séance 5, §6.2, p. 10 | étape 2 |
| JWT signé non chiffré ; claims sujet et expiration ; la signature ne donne pas de droits | séance 5, §6.3, p. 10 | étape 3 |
| Secrets externalisés dans l'environnement | p. 9 | étape 1 |
| Test avant le code ; état connu au début de chaque test ; un bon test échoue si la règle est cassée ; `parametrize` utile ; couverture comme indicateur | séance 2, §3.5-3.6, p. 6 | toutes ; étape 4 |
| Démarrage reproductible depuis un clone | p. 18 | étape 6 |

## 3. Décisions (tranchées par nous le 2026-12-16)

**Décisions retenues par nous le 2026-12-16 :**

| Id | Décision | Effet dans ce plan |
|---|---|---|
| S5-D1 | a) `argon2-cffi` + `PyJWT` | Étapes 2 et 3 |
| S5-D2 | b) 64 caractères ; **en plus**, au moins 32 octets UTF-8 vérifiés | Étape 1 : `min_length=64` et contrôle des octets (le seuil de PyJWT). Avec 64 caractères, le contrôle des octets ne peut pas échouer par la configuration : il est testé directement sur sa fonction |
| S5-D3 | a) 30 min par défaut, `JWT_EXPIRE_MINUTES` ; claims `sub`, `iat`, `exp` seulement | Étapes 1 et 3 |
| S5-D4 | a1) clone séparé `gearshare-verif`, ports différents par le shell ; **jamais de suppression du volume du projet de travail** | Étape 6, variante a1 |
| S5-D5 | a) `pytest-cov` | Étape 4 |
| `.env` local | L'agent ajoute à `.env` une clé aléatoire de 64 caractères hexadécimaux (`secrets.token_hex(32)`), **sans jamais afficher sa valeur** | Étape 1 |
| CLAUDE.md | Ajouter la commande des tests du frontend | Étape 5 |
| T3 | **Modifié par nous :** un haché corrompu lève une **exception explicite du projet**, distincte du mot de passe incorrect ; le haché n'apparaît jamais dans les journaux ni dans le message | Étape 2 (T3 ci-dessous) |
| T4 | Validé : jeton expiré fabriqué dans le test, aucun paramètre spécial dans le code de production | Étape 3 |

Tableau d'origine des options (conservé pour la traçabilité) :

| Id | Options | Conséquence sur le plan |
|---|---|---|
| S5-D1 | a) `argon2-cffi` + `PyJWT` (confirmation de la décision de l'agent dans SOCLE-001) ; b) `pwdlib[argon2]` + `PyJWT` | Étapes 2 et 3 : dépendances et appels. Versions résolues dans l'image, épinglées, `pip check` |
| S5-D2 | a) 32 caractères (plancher technique de PyJWT) ; b) 64 caractères | Étape 1 : `min_length`, valeur de démonstration de `.env.example`, clés des tests |
| S5-D3 | durée : a) 30 min réglable par `JWT_EXPIRE_MINUTES` ; b) 30 min constante. Contenu : `sub` (chaîne non vide), `exp`, `iat` | En a : variable dans Compose, `.env.example`, `config.py`, motif de `check_config`, tests (étape 1) |
| S5-D4 | a) clone propre, projet Compose `gearshare-verif`, avec a1) ports par le shell ou a2) `stop` du projet de travail ; b) `down -v` sur le projet de travail ; c) a et b | Étape 6 |
| S5-D5 | a) ajouter `pytest-cov` ; b) non | Étape 4 présente ou supprimée |

**Deux points à valider aussi :**
- **`.env` local :** l'étape 1 rend `JWT_SECRET` obligatoire. Notre `.env` ne la contient pas (`grep -c JWT .env` → `0`, relevé par le reviewer) : sans elle, `docker compose up` et `docker compose run` refuseront de démarrer (`required variable JWT_SECRET is missing a value`). Options : nous ajoutons la ligne nous-mêmes, ou nous autorisons l'agent à recopier dans `.env` la seule ligne `JWT_SECRET` de démonstration de `.env.example` (et `JWT_EXPIRE_MINUTES` si S5-D3 a). `.env` n'est jamais versionné.
- **CLAUDE.md (facultatif) :** le plan initial prévoyait de « finaliser les commandes du dépôt dans CLAUDE.md ». Elles y sont depuis S3a ; il manque seulement la commande des tests du frontend. CLAUDE.md étant nos instructions permanentes, l'agent ne l'ajoute qu'avec notre accord.

## 4. Choix techniques secondaires proposés par l'agent

- **T1 — Valeurs jamais affichées** [rS5, I9] : `JWT_SECRET` est un `SecretStr` (masqué dans `repr`) ; `Settings` reçoit `model_config = SettingsConfigDict(hide_input_in_errors=True)`, ce qui retire aussi la valeur de `str(ValidationError)` pour `DATABASE_URL` ; `check_config` ne lit jamais le champ `input` des erreurs. La clé n'est lue en clair (`get_secret_value()`) que dans `tokens.py`.
- **T2 — Motif de `check_config` selon la variable** [rS5, I7] : `champ obligatoire` ; `trop courte (au moins N caractères)` pour `JWT_SECRET` ; `entier strictement positif attendu` pour `JWT_EXPIRE_MINUTES` (S5-D3 a ; devenu `entier entre 1 et 1440 attendu (minutes)` après la revue PR S5, m1) ; le motif d'URL pour `DATABASE_URL` seulement ; sinon `valeur invalide`, sans parler d'URL.
- **T3 — `verify_password`** [rS5, I5], **décision de l'équipe du 2026-12-16** : seule `VerifyMismatchError` (mauvais mot de passe) donne `False`. `InvalidHashError` (chaîne qui n'est pas un haché argon2) et `VerificationError` hors `VerifyMismatchError` (haché d'aspect argon2 mais corrompu) deviennent l'exception du projet `HacheIllisible`, levée avec `raise … from erreur`. Son message est fixe et ne contient jamais le haché ; aucun journal n'écrit le haché. Pour FEATURE-001, un haché illisible reste une erreur interne, distincte d'un mot de passe faux. *Proposition initiale de l'agent, remplacée : laisser remonter les exceptions d'argon2.*
- **T4 — Jeton expiré dans les tests** [rS5, m3] : deux façons, au choix de notre relecture.
  - *Proposition de l'agent :* fabriquer le jeton expiré **dans le test**, avec `jwt.encode` et la même clé, et `exp` dans le passé. L'API de production reste `create_access_token(sujet)` sans paramètre réservé aux tests.
  - Autre option : un paramètre `duree` dans `create_access_token`, qui accepterait une durée négative.
- **T5 — `decode_access_token`** [rS5, I3, m4] : `algorithms=["HS256"]` ; `options={"require": ["exp", "iat", "sub"]}` ; aucune tolérance d'horloge (`leeway` à 0, valeur par défaut de PyJWT) ; un jeton dont `exp` vaut l'instant présent est refusé (comportement observé de PyJWT). Toute `jwt.PyJWTError` devient `InvalidAccessToken` **avec `raise … from erreur`**, ce qui permet aux tests de vérifier la cause. Aucune autre exception n'est convertie.
- **T6 — `create_access_token(sujet)`** [rS5, I4] : `sujet` doit être une chaîne (`TypeError` sinon) non vide (`ValueError` sinon). Charge utile : `sub`, `iat`, `exp` (S5-D3).
- **T7 — Configuration isolée dans les tests** [rS5, I6] : `tokens.py` lit la clé et la durée par `get_settings()`. Une fixture `config_securite` fixe `JWT_SECRET` (clé de test de 32 octets au moins) et la durée par `monkeypatch.setenv`, et vide le cache de `get_settings()` avant et après chaque test. Les tests ne dépendent donc pas du `.env` du poste. *Réalisé autrement (écart déclaré au § 11, revue PR S5, I2) : `pytest_configure` fixe la clé et retire la durée pour toute la suite ; un test fait varier la durée par `monkeypatch.setenv`.*
- **T8 — Aucun appel au hachage ni au jeton depuis une route** en S5 : les modules sont des fonctions pures, testées unitairement (ADR-002).

## 5. Points d'arrêt (STOP)

1. ~~Validation de la fiche, du plan et des décisions~~ : **fait par nous le 2026-12-16** (§ 3).
2. Dépendance dont `pip check` ou les tests échouent, ou avertissement bloquant sous `filterwarnings = error`.
3. Tests qui échouent après 3 tentatives, ou blocage d'environ 20 minutes.
4. Fin de l'étape 6 si la vérification depuis un clone propre échoue, ou si une commande risque de viser le projet `gearshare`.
5. PR prête (étape 7) : revue du `reviewer`, STOP. L'agent ne fusionne pas.

## 6. Étapes (un commit chacune)

Commande de test du backend : `docker compose run --build --rm backend pytest -v` (base de test). Chaque test de comportement est lancé en rouge avant le code ; un rouge global (module absent) est noté comme tel dans le journal.

### Étape 1 — `feat(config): JWT_SECRET obligatoire`

- **Objectif :** le backend refuse de démarrer sans clé de signature valide (AC-4), et aucune valeur refusée n'apparaît dans une trace.
- **Fichiers :** `backend/app/config.py` (`jwt_secret: SecretStr`, `min_length` selon S5-D2 ; `jwt_expire_minutes: int`, strictement positif, 30 par défaut, selon S5-D3 a ; `hide_input_in_errors=True`) ; `backend/app/check_config.py` (T2) ; `docker-compose.yml` (`JWT_SECRET: "${JWT_SECRET:?Variable JWT_SECRET manquante : copiez .env.example vers .env}"` ; `JWT_EXPIRE_MINUTES: "${JWT_EXPIRE_MINUTES:-30}"` selon S5-D3 a) ; `.env.example` (clé de démonstration nommée comme telle, de la longueur requise ; ligne commentée pour la durée) ; `backend/tests/conftest.py` ou `backend/tests/test_config.py` (fixture T7) ; `backend/tests/test_config.py`.
- **Tests (rouge avant le code) :**
  - `test_settings_jwt_secret_absent_ou_trop_court` (AC-4), paramétré : absente, longueur minimale moins un ;
  - `test_settings_jwt_secret_de_longueur_minimale_est_accepte` (cas limite) ;
  - `test_check_config_signale_jwt_secret_sans_afficher_la_valeur` (AC-4), paramétré : absente, trop courte ; une ligne qui nomme `JWT_SECRET`, la valeur témoin absente de la sortie ;
  - `test_erreur_de_configuration_ne_contient_pas_la_valeur` (T1) : `str(ValidationError)` ne contient ni la clé témoin ni le mot de passe témoin de `DATABASE_URL` ;
  - selon S5-D3 a : `test_settings_jwt_expire_minutes_par_defaut_et_invalide` (30 par défaut ; `0`, `-5` et `abc` refusés) *— réalisé en deux tests : `test_settings_jwt_expire_minutes_par_defaut` et `test_settings_jwt_expire_minutes_invalide_est_signalee` (revue PR S5, m5)* et `test_check_config_signale_jwt_expire_minutes` (motif « entier strictement positif attendu ») ;
  - les tests existants de `DATABASE_URL` restent verts, avec la fixture T7.
- **Vérification :**
  - suite du backend ;
  - `docker compose run --rm -e JWT_SECRET=court backend true` → code 1, une ligne qui nomme `JWT_SECRET`, sans la valeur ;
  - variable **absente** au niveau du conteneur [rS5, m5] : Compose s'arrête avant `check_config` avec son propre message ; le cas est prouvé par le test unitaire et par ce message, et peut être observé par `docker run --rm -e DATABASE_URL=… gearshare-backend true` (sans `JWT_SECRET`) ;
  - `docker compose up --build -d --wait` → trois `healthy`.

### Étape 2 — `feat(security): hachage argon2 des mots de passe`

- **Objectif :** AC-13.
- **Fichiers :** `backend/requirements.txt` (bibliothèque selon S5-D1) ; `backend/app/security/__init__.py` ; `backend/app/security/passwords.py` ; `backend/tests/test_passwords.py`.
- **Tests (rouge avant le code) :**
  - `test_hash_differe_du_mot_de_passe_et_est_argon2` : le haché commence par `$argon2` et ne contient pas le mot de passe ;
  - `test_deux_hachages_du_meme_mot_de_passe_different` ;
  - `test_verify_accepte_le_bon_mot_de_passe` ;
  - `test_verify_refuse_un_mauvais_mot_de_passe` ;
  - `test_verify_hache_illisible_leve_hache_illisible` (T3), paramétré sur deux cas : `"pas-un-hache"` (cause `InvalidHashError`) ; haché d'aspect argon2 mais corrompu (cause `VerificationError`, et **pas** `VerifyMismatchError`) [rS5, I5]. Chaque cas vérifie `HacheIllisible`, sa cause, et que le haché n'apparaît pas dans `str(exception)`.
- **Vérification :** suite du backend ; `pip check`. Message de commit : dépendance justifiée, et dépendances transitives (`argon2-cffi-bindings`, `cffi`, `pycparser`) non épinglées, comme l'existant [rS5, m6].

### Étape 3 — `feat(security): création et vérification des JWT`

- **Objectif :** AC-14 et AC-15.
- **Fichiers :** `backend/requirements.txt` (`PyJWT`) ; `backend/app/security/tokens.py` ; `backend/tests/test_tokens.py`.
- **Tests (rouge avant le code), avec la fixture T7 :**
  - `test_jeton_valide_redonne_le_sujet_et_contient_exp` (AC-14) : `decode_access_token` redonne le sujet ; la charge utile, lue dans le test par `jwt.decode` avec la même clé et `algorithms=["HS256"]`, contient `exp` et `iat`, et `exp - iat` vaut la durée configurée [rS5, m9] ;
  - `test_jeton_refuse` (AC-15), paramétré sur **six valeurs pour cinq catégories d'AC-15**, plus l'attaque réaliste [rS5, I3, m1]. Chaque cas part d'un **jeton témoin** dont le test vérifie d'abord qu'il est accepté (sauf `alg: none` et malformé), n'altère qu'un élément, puis vérifie `InvalidAccessToken` **et** la cause (`exc.value.__cause__`) :
    - expiré : `exp` dans le passé (T4) → `ExpiredSignatureError` ;
    - signature altérée : un caractère **au milieu** de la signature → `InvalidSignatureError` (changer le dernier caractère donne `DecodeError: Invalid crypto padding`, d'après le reviewer [rS5, m2]) ;
    - charge utile modifiée, signature d'origine → `InvalidSignatureError` ;
    - autre clé (32 octets au moins) → `InvalidSignatureError` ;
    - malformé : `"pas.un.jeton"` et une chaîne sans point → `DecodeError` ;
    - `alg: none` (`jwt.encode(…, None, algorithm="none")`) → `InvalidAlgorithmError` ;
  - `test_jeton_sans_claim_obligatoire_est_refuse`, paramétré : sans `sub`, sans `exp`, sans `iat` → `MissingRequiredClaimError` (T5) ;
  - `test_jeton_ne_contient_que_sub_exp_iat` (S5-D3 : rien de sensible) ;
  - `test_create_access_token_refuse_un_sujet_qui_n_est_pas_une_chaine_non_vide`, paramétré : `42` → `TypeError`, `""` → `ValueError` (T6).
- **Vérification :** suite du backend ; `pip check`. Message de commit : dépendance justifiée [rS5, m6].

### Étape 4 — `chore(test): mesure de couverture` (seulement si S5-D5 a)

- **Fichiers :** `backend/requirements-dev.txt`, `frontend/requirements-dev.txt` (`pytest-cov`, version résolue et épinglée ; le reviewer a observé `pytest-cov 7.1.0` côté frontend, `35 passed` sous `filterwarnings = error`).
- **Tests :** aucun nouveau ; `pytest --cov=app` sur les deux suites, résultat consigné comme indicateur, sans seuil. Le backend n'a pas encore été essayé avec `pytest-cov` (S5-R5).

### Étape 5 — `docs: ADR-005 hachage et JWT, runbook`

- **Fichiers :**
  - `doc/adr/ADR-005-hachage-et-jwt.md` : contexte, options S5-D1 à S5-D3, décision ; choix T3 (~~pas d'exception du projet pour argon2~~ remplacé par la décision de l'équipe : exception du projet `HacheIllisible` ; revue PR S5, m5), T5 (algorithme, claims obligatoires, aucune tolérance d'horloge), T6 (sujet en chaîne non vide : consigne pour FEATURE-001) ;
  - `doc/README.md` (index) ;
  - `doc/runbook.md` : `JWT_SECRET`, génération d'une clé, `.env` antérieur à S5, lecture des variables insensible à la casse [rS5, m11], dépannage, commandes de couverture ;
  - CLAUDE.md seulement si nous l'autorisons ; ce plan et la fiche ; journal.

### Étape 6 — Vérification finale du socle (selon S5-D4)

**En a (proposition de l'agent), commandes complètes** [rS5, I1, I2, m8]. Aucune commande ne vise le projet `gearshare` ; le hash vérifié est consigné.

```bash
DEPOT=/home/mirado/Projets/GearShare
VERIF=$(mktemp -d)/gearshare-verif            # le nom du dossier n'est jamais « gearshare »
git clone --branch chore/socle-s5 "$DEPOT" "$VERIF"
cd "$VERIF" && git rev-parse --short HEAD     # hash vérifié, consigné dans le journal
cp .env.example .env                          # .env identique à .env.example (Given d'AC-1)
export COMPOSE_PROJECT_NAME=gearshare-verif   # garde-fou, en plus de -p
# a1 : ports surchargés par le shell (le projet de travail continue de tourner)
export BACKEND_PORT=18000 FRONTEND_PORT=18080
# a2 (au lieu de a1) : dans $DEPOT, `docker compose stop`, puis ports par défaut
docker compose -p gearshare-verif up --build -d --wait
for s in db backend frontend; do docker inspect -f '{{.State.Health.Status}}' gearshare-verif-$s-1; done
docker compose -p gearshare-verif run --rm backend pytest -q
docker compose -p gearshare-verif run --rm --no-deps frontend pytest -q
curl -s -w ' %{http_code}\n' 127.0.0.1:18000/health ; curl -s -w ' %{http_code}\n' 127.0.0.1:18080/
docker compose -p gearshare-verif ps          # contrôle : seuls les conteneurs gearshare-verif-*
docker compose -p gearshare-verif down -v --rmi local
docker compose ls                             # gearshare toujours présent et intact
```

- **En b :** `docker compose down -v` dans `$DEPOT` (accord explicite), `up --build -d --wait`, `alembic current`, suites.
- **Après la revue de PR (étape 7) :** si des corrections sont commitées, la vérification est refaite sur le nouveau hash [rS5, m8].
- **Limite :** le cache de construction de Docker est partagé avec le poste ; `--no-cache` seulement si nous le demandons.
- **AC couverts :** AC-1 (clone propre) ; non-régression des suites.

### Étape 7 — Revue de la PR

Le `reviewer` relit `main...HEAD` ; revue recopiée dans `doc/reviews/PR-SOCLE-S5-review.md`. **STOP.**

## 7. Traçabilité AC → tests et vérifications

| Critère | Tests | Vérification réelle |
|---|---|---|
| AC-4 (`JWT_SECRET`) | `test_settings_jwt_secret_absent_ou_trop_court`, `test_settings_jwt_secret_de_longueur_minimale_est_accepte`, `test_check_config_signale_jwt_secret_sans_afficher_la_valeur` (absente, trop courte), `test_erreur_de_configuration_ne_contient_pas_la_valeur` | étape 1 : `run -e JWT_SECRET=court` (trop courte) ; absente : message de Compose, ou `docker run` sans la variable [rS5, m5] |
| AC-13 | `test_hash_differe_du_mot_de_passe_et_est_argon2`, `test_deux_hachages_du_meme_mot_de_passe_different`, `test_verify_accepte_le_bon_mot_de_passe`, `test_verify_refuse_un_mauvais_mot_de_passe` | — |
| AC-14 | `test_jeton_valide_redonne_le_sujet_et_contient_exp` (charge utile lue par `jwt.decode`) | — |
| AC-15 | `test_jeton_refuse` (cinq catégories, avec la cause) | — |
| AC-1 (clone propre) | aucun (infrastructure) | étape 6 |
| Cas de test hors AC (T3, T5, T6, S5-D3) | `test_verify_hache_illisible_leve_hache_illisible`, `test_jeton_sans_claim_obligatoire_est_refuse`, `test_jeton_ne_contient_que_sub_exp_iat`, `test_create_access_token_refuse_…`, `test_settings_jwt_expire_minutes_…`, `test_check_config_signale_jwt_expire_minutes` | — |

## 8. Migrations

Aucune : S5 ne crée aucune table (ADR-002).

## 9. Risques et limites

Risques S5-R1 à S5-R9 : fiche, § 8. Limites assumées :
- la qualité aléatoire de `JWT_SECRET` n'est pas vérifiable, seule sa longueur l'est (~~32 espaces~~ 64 espaces étaient acceptés ; depuis la revue PR S5, m4, une clé faite uniquement d'espaces est refusée ; la clé de démonstration de `.env.example` reste acceptée, sinon le scénario `cp .env.example .env` d'AC-1 ne démarrerait plus — décision de l'équipe du 2026-12-17) ;
- pas de révocation ni de rafraîchissement de jeton (FEATURE-001 ou plus tard) ;
- paramètres d'argon2 par défaut de la bibliothèque, non réglés ;
- la vérification depuis un clone propre ne couvre que le code commité, avec le cache de construction de Docker du poste ;
- dépendances transitives non épinglées, comme l'existant.

## 10. Hors périmètre

Voir la fiche, § 9.

## 11. Avancement (rempli pendant l'implémentation)

| Étape | Commit | Vérification réelle |
|---|---|---|
| Fiche, plan, revue, décisions | `9748151` | — |
| 1 — `JWT_SECRET` obligatoire | `1986e2d` | `57 passed` ; clé courte, durée invalide, variable absente refusées au démarrage (code 1, valeur non affichée) ; trois services `healthy` |
| 2 — hachage argon2 | `2fb1f38` | `63 passed` ; haché absent de la trace complète |
| 3 — JWT | `9a72dad` | `77 passed` ; trois mutations détectées par les tests |
| 4 — couverture | `787624f` | backend 99 % (`77 passed`), frontend 97 % (`35 passed`) |
| 5 — documentation | `6c61786` | liens vérifiés |
| 6 — clone propre (a1) | commit de cette étape (voir `git log`) | **hash vérifié `6c61786`** : `.env` identique à `.env.example`, trois `healthy`, `0001 (head)`, backend `77 passed`, frontend `35 passed`, `/health` 200, `/` 200 « API disponible » ; seul `gearshare-verif` supprimé, `gearshare_pgdata` intact |

**Écarts au plan :**
- à l'étape 3, la vérification par mutation (dans des conteneurs jetables) a été ajoutée par l'agent ; elle n'était pas prévue ;
- **T7 (relevé par la revue PR S5, I2, non déclaré par l'agent avant la revue) :** la fixture `config_securite` prévue n'a pas été écrite. `pytest_configure` (`backend/tests/conftest.py`) pose `JWT_SECRET` et retire `JWT_EXPIRE_MINUTES` dans `os.environ` pour toute la suite ; `test_tokens.py` vide seulement le cache. Conséquence : la durée n'était jamais variée, d'où le défaut I1. Nous gardons `pytest_configure` (simple, indépendant du `.env`) ; I1 est corrigé par un test qui pose `JWT_EXPIRE_MINUTES=5` par `monkeypatch.setenv`.

**Corrections après la revue de la PR** (décisions de l'équipe du 2026-12-17, détail dans la revue et le journal) :

| Commit | Objet | Vérification réelle |
|---|---|---|
| `e86d9b1` | revue recopiée | — |
| `09ad441` | tests : I1 (durée 5 min → 300 s), m2, m6, m8, m9 | voir ligne suivante |
| `574ceff` | config : m1 (durée 1 à 1440), m4 (clé faite d'espaces), m3 | `85 passed`, couverture 99 % ; 6 mutations détectées, dont `minutes=30` en dur |
