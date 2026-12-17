# PLAN-FEATURE-001 — Gérer son compte (MVP)

- **Statut :** proposé par l'agent le 2026-12-17, corrigé le même jour après la critique du `reviewer` (renvois `[rF1, …]`), **validé par nous le 2026-12-17**, avec les décisions I5, I6 et I7 du § 3. Aucune ligne de code n'est écrite.
- **Fiche :** [FEATURE-001](../features/FEATURE-001-gerer-son-compte.md), validée par nous le 2026-12-17. **Le plan ne porte que sur le MVP : AC-1 à AC-16.**
- **Critique du reviewer :** [PLAN-FEATURE-001-review.md](../reviews/PLAN-FEATURE-001-review.md), recopiée telle quelle, avec les suites données.
- **Branche :** `feature/comptes` (depuis `main` `be6270b`).
- **Décisions liées :** ADR-001 (couches, pas de rôle), ADR-002 (frontière socle / FEATURE-001), ADR-004 (session, `flush()`, migrations), ADR-005 (primitives S5, réutilisées sans modification). [ADR-007](../adr/ADR-007-session-frontend-et-csrf.md) (cookie de session et CSRF, décision O2), rédigé à l'étape 7. ADR-008 (isolation réseau de la base, décision de l'équipe du 2026-12-17, après l'étape 4).

## 1. Notions du cours appliquées

| Notion | Cours | Où |
|---|---|---|
| Contraintes en base qui complètent la validation ; migration avec retour arrière | séances 3-4, p. 8-9 ; § 8.2, p. 14 | étape 1 |
| Couches Router → Service → Repository ; transaction centralisée | séance 4, p. 9 ; § 5.7, p. 10 | étapes 2, 3a, 3b |
| Identification / authentification / autorisation ; 401 ≠ 403 ; flow de connexion ; `get_current_user` | séance 5, §6.1-6.4, p. 10 | étapes 2, 3a, 3b |
| Matrice d'autorisation : chaque ligne devient un test | séance 5, §6.5, p. 11 | § 5 bis, étape 7 |
| Cookies, CSRF, redirection vers la connexion sur 401 ; aucune protection seulement visuelle | séance 5, §6.6, p. 11 | étapes 4 à 6 |
| Tester token absent, invalide, expiré (« piège majeur ») | p. 11 | étapes 3b, 6 |
| Plan du bas vers le haut, une étape = un commit ; traçabilité AC → tests | séance 6, §7.6, p. 12 | tout le plan |

## 2. Choix techniques secondaires proposés par l'agent (décidés par délégation, à relire)

CLAUDE.md nous autorise à trancher les choix techniques secondaires ; ils sont listés ici pour être relus et contestés.

- **T1 — Unicité de l'e-mail sans casse (Q3) :** l'e-mail est enregistré **tel que normalisé par `email-validator`** (domaine en minuscules) ; l'unicité est garantie par un **index unique sur `lower(email)`** (`uq_users_email_lower`), et la recherche compare `lower(email) = lower(:email)`. Toute la comparaison de casse est faite **par PostgreSQL** (constaté par le reviewer : l'index est utilisé, `diag.constraint_name` est exploitable). Colonne `VARCHAR(254)`, alignée sur la limite d'`email-validator` [rF1, m14] (à confirmer à l'installation). *Option écartée :* minuscules en Python + `CHECK (email = lower(email))` : `str.lower()` et `lower()` de PostgreSQL peuvent différer hors ASCII.
- **T2 — Doublon détecté par la base seulement, traduit par le repository** [rF1, I2, I3] : le service **ne fait pas** de lecture préalable. `repositories/users.creer()` fait `add` + `flush()` **dans `with session.begin_nested():`** (point de sauvegarde : seule l'insertion fautive est annulée, la session reste utilisable et le `commit()` de `get_db` réussit — constaté par le reviewer). Une `IntegrityError` **dont `orig.diag.constraint_name == "uq_users_email_lower"`** devient `EmailDejaPris`, exception neutre définie dans `app/repositories/exceptions.py` (sans SQLAlchemy) ; toute autre `IntegrityError` remonte telle quelle. Le service traduit `EmailDejaPris` en `EmailDejaUtilise`. Ainsi le service n'importe ni SQLAlchemy ni FastAPI (test d'architecture, étape 2).
- **T3 — Haché factice à la connexion : retiré** (décision I6 du 2026-12-17). L'inscription révèle déjà qu'une adresse a un compte (409, limite acceptée) : égaliser le temps de réponse de la connexion n'apporterait rien. *Proposition initiale de l'agent, remplacée : vérifier un haché factice quand l'e-mail est inconnu.*
- **T4 — Exceptions et passage en HTTP :** exceptions métier dans `app/services/exceptions.py` (`EmailDejaUtilise`, `IdentifiantsInvalides`). Elles sont traduites **dans les routers** par `raise HTTPException(...)`. **Toujours levées, jamais renvoyées sous forme de réponse** [rF1, I3] : `get_db` annule alors la transaction. Trois **gestionnaires globaux** dans `app/main.py`, chacun avec un corps fixe et une ligne de journal fixe, **sans** `exc_info`, sans haché, sans e-mail, sans URL :
  - `HacheIllisible` → **500** `{"detail": "Erreur interne"}` (Q5) ;
  - `sqlalchemy.exc.OperationalError` → **503** `{"detail": "Service indisponible"}` (AC-16) [rF1, I5] ; *évolution après la revue de la PR (2026-12-17, décisions de l'équipe) : 503 seulement pour une vraie indisponibilité (`db.est_indisponibilite`), les autres `OperationalError` restent des 500 ; le pool épuisé (`sqlalchemy.exc.TimeoutError`) donne aussi 503 (voir ADR-004 et `doc/reviews/PR-FEATURE-001-review.md`)* ;
  - `RequestValidationError` → **422** avec, pour chaque erreur, seulement `loc`, `type` et `msg` (ni `input` ni `ctx`) [rF1, I1].
- **T5 — `get_current_user` (`app/dependencies.py`) :** `HTTPBearer(auto_error=False)` (constaté : en-tête absent, `Basic`, `Bearer` vide → `None`) ; `None` → 401 ; `InvalidAccessToken` → 401 ; `sub` accepté **seulement** s'il correspond à `^[1-9][0-9]{0,18}$` (ASCII) et ne dépasse pas la valeur maximale de BIGINT [rF1, m2], sinon 401 ; compte absent (`obtenir_compte` renvoie `None`) → 401. Tous ces 401 ont le même corps et `WWW-Authenticate: Bearer`.
- **T6 — Validation des entrées (Q4), schémas Pydantic :** `UserCreate.password` de 8 à 128 caractères ; `LoginRequest.password` de 1 à 128 (le minimum est une règle d'inscription ; le maximum protège du hachage coûteux, F1-R5) ; e-mails en `EmailStr` → **nouvelle dépendance `email-validator`** côté backend (voie officielle de pydantic). La forme « Nom <a@exemple.org> » est refusée (422) [rF1, m14] : un test le vérifie, et un validateur est ajouté seulement si `EmailStr` l'accepte. *`hide_input_in_errors` est retiré : il ne protège pas le corps d'un 422 (constaté par le reviewer, I1) ; c'est le gestionnaire de T4 qui le fait.*
- **T7 — Remise à zéro de la base entre tests** [rF1, m6] : fixture `base_vide` **non `autouse`**, dont dépendent `client` et `session` (elle est donc démontée après elles). À son démontage, `TRUNCATE … RESTART IDENTITY CASCADE` sur les tables de `Base.metadata` **présentes** en base (inspection), noms quotés par `engine.dialect.identifier_preparer.quote`. Les tests unitaires (`test_passwords`, `test_config`, …) ne dépendent pas de la base.
- **T8 — Cookie de session :** `gearshare_session` (le jeton), `HttpOnly`, `SameSite=Lax`, `Path=/`, **sans `Max-Age`** (l'expiration réelle est celle du jeton ; un 401 de l'API efface le cookie). `Secure` selon **`COOKIE_SECURE`** du frontend : **vrai par défaut** (sûr si la variable est oubliée en production), **`false` dans `.env.example`** pour le poste en HTTP, avec un avertissement. Compose transmet `${COOKIE_SECURE:-true}`. Les tests fixent `COOKIE_SECURE` dans `pytest_configure` du frontend (indépendants du `.env`) [rF1, m7].
- **T9 — CSRF par double soumission :** à chaque page qui contient un formulaire, le frontend garantit un cookie `gearshare_csrf` (`secrets.token_urlsafe(32)`, `HttpOnly`, `SameSite=Lax`, même `Secure`) et place la même valeur dans un champ caché `csrf`. À chaque `POST`, la vérification est faite **en premier** (avant de lire les autres champs) par `secrets.compare_digest` ; absent ou différent → **403**, sans appel au backend [rF1, I4]. Le jeton est **renouvelé** à la connexion et à la déconnexion [rF1, m12]. *Limite :* sans signature, un attaquant capable d'écrire un cookie pour notre domaine contournerait la protection ; notée dans ADR-007. *Option écartée :* jeton signé par une clé du frontend (une variable secrète de plus).
- **T10 — Formulaires :** **tous les champs déclarés `Form("")`** (aucun 422 du frontend, aucune validation à la place de l'API) [rF1, I4] → **nouvelle dépendance `python-multipart`** côté frontend (exigée par FastAPI pour lire un formulaire). Aucun attribut de validation HTML. Après un refus de l'API, **message générique fixe par statut** (par exemple « Cette adresse est déjà utilisée. », « Données invalides. », « Adresse ou mot de passe incorrect. ») : aucune règle de l'API n'est recopiée [rF1, m11].
- **T11 — Confirmation d'inscription :** `303` vers `/connexion?inscrit=1` ; message fixe si le paramètre vaut `1`, rien sinon (aucun contenu fourni par l'utilisateur n'est réaffiché).
- **T12 — Statuts du frontend après une réponse de l'API :** connexion refusée (401) → page réaffichée avec **400** (un 401 exigerait `WWW-Authenticate`) [rF1, m1] ; 500 de l'API → page d'erreur générique, **502** ; **503 de l'API ou backend injoignable → page 503 de S4** [rF1, I5] ; autre statut inattendu → 502.

## 3. Décisions prises par nous le 2026-12-17 (après la critique du reviewer)

- **I5 : ajouter AC-16** (base indisponible → 503 sur `/users`, `/auth/login` et `/users/me`).
- **I6 : option a** : la limite du 409 est acceptée et documentée ; **T3 retiré** ; pas de vérification par e-mail dans cette fonctionnalité.
- **I7 : les cinq propositions sont validées** : CSRF aussi à la connexion ; `GET /deconnexion` → 405 ; échec de connexion : page en 400, API en 401 ; redirection vers `/connexion?inscrit=1` ; renouvellement du jeton anti-CSRF à la connexion et à la déconnexion.
- **`.env` local :** l'agent est autorisé à ajouter `COOKIE_SECURE=false` au `.env` de travail pour les vérifications en HTTP ; `.env` n'est jamais commité ; le défaut reste `true` (production).

Tableau des questions posées (conservé pour la traçabilité) :

| Id | Question | Options | Proposition de l'agent |
|---|---|---|---|
| I6 | L'inscription répond 409 pour une adresse déjà utilisée : elle révèle quelles adresses ont un compte, ce qu'AC-5 évite à la connexion | a) accepter cette limite (documentée dans la fiche et ADR-007) ; b) ne rien révéler (demande une vérification par courriel, hors périmètre) | **a**, et **retirer T3** (haché factice), devenu sans objet. Variante : a en gardant T3 |
| I5 | Ajouter **AC-16** : base injoignable → 503 sur les trois routes | a) l'ajouter ; b) ne pas l'ajouter (mais CLAUDE.md interdit déjà le 500 pour une dépendance indisponible) | **a** |
| I7 | Valider les règles marquées *(proposition de l'agent)* dans la fiche : CSRF aussi sur la connexion ; `GET /deconnexion` → 405 ; statuts relayés (409, 422) ; 400 après un échec de connexion ; `WWW-Authenticate` sur l'échec de connexion ; `/connexion?inscrit=1` ; renouvellement du jeton anti-CSRF | valider, modifier ou retirer chacune | les valider |

**`.env` de travail :** `COOKIE_SECURE=false` est ajouté par l'agent, avec notre autorisation du 2026-12-17, avant les vérifications manuelles (étapes 5, 6 et 8) [rF1, m7].

## 4. Points d'arrêt (STOP)

1. Validation de ce plan et des décisions du § 3.
2. Migration `0002` : créatrice (non destructive) ; son `downgrade()` **supprime la table `users`** et n'est jamais appliqué hors de la base de test sans notre accord (point d'arrêt n° 4 de CLAUDE.md).
3. Dépendance dont `pip check` ou les tests échouent ; avertissement bloquant sous `filterwarnings = error`.
4. Tests qui échouent après 3 tentatives, ou blocage d'environ 20 minutes.
5. PR prête (étape 9) : revue du `reviewer`, STOP. L'agent ne fusionne pas.

## 5. Étapes (un commit chacune, du bas vers le haut)

Commandes : backend `docker compose run --build --rm backend pytest -v` ; frontend `docker compose run --build --rm --no-deps frontend pytest -v`. Chaque test de comportement est lancé en rouge avant le code ; un rouge global (module absent) est noté comme tel dans le journal. Domaines ordinaires dans les tests (`exemple.org`) [rF1, m14].

### Étape 0 — `docs(f1): fiche, plan et revue du plan`

Commit des documents validés (fiche, plan, revue) et du journal, **seulement avec notre autorisation**.

### Étape 1 — `feat(db): table users et migration 0002`

- **Objectif :** la table des comptes existe avec ses invariants garantis en base, et la base de test est remise à zéro entre tests.
- **Fichiers :** `backend/app/models/user.py` ; `backend/app/models/__init__.py` (import du modèle pour `Base.metadata`) ; `backend/alembic/versions/0002_users.py` (créée par la commande du runbook, écrite à la main, relue) ; `backend/tests/conftest.py` (fixture `base_vide`, T7) ; `backend/tests/test_migrations.py` ; `backend/tests/test_users_table.py`.
- **Changements :** `users(id BIGINT IDENTITY, email VARCHAR(254) NOT NULL, password_hash TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())`, clé primaire `pk_users` ; index unique `uq_users_email_lower` sur `lower(email)` ; `downgrade()` : `drop_index` puis `drop_table`.
- **Tests :**
  - `test_migration_0002_aller_retour` : `upgrade head` → table et index présents ; `downgrade 0001` → absents ; `upgrade head` (dans un `finally`) [rF1, m5] ;
  - `test_colonnes_users_non_nulles` : inspection, `nullable is False` pour chaque colonne [rF1, m5] ;
  - `test_email_unique_sans_casse_en_base` : `a@exemple.org` puis `A@Exemple.ORG` → `IntegrityError`, `constraint_name == "uq_users_email_lower"` ;
  - `test_password_hash_obligatoire_en_base` : `INSERT` sans haché → `IntegrityError` (m7 de la revue PR S5) ;
  - `test_base_remise_a_zero_entre_tests` (deux tests qui insèrent la même ligne ; le second réussit) ;
  - `test_modele_et_migration_concordent` (`alembic.autogenerate.compare_metadata` sans différence) : **essayé**, gardé seulement s'il ne produit aucun avertissement [rF1, m5] ; sinon, abandon noté dans le journal ;
  - `test_migrations_aller_retour` (existant, `downgrade base`) : inchangé, doit rester vert.
- **AC couverts :** AC-15 ; AC-2 (partie base).
- **Vérification :** suite du backend ; relecture de `0002_users.py` notée dans le journal ; `docker compose up --build -d --wait`, puis `docker compose exec backend alembic current` → `0002 (head)` ; trois `healthy`.

### Étape 2 — `feat(users): repository et service des comptes`

- **Objectif :** les règles d'inscription, d'authentification et de lecture du compte existent et sont testées sans HTTP.
- **Fichiers :** `backend/app/repositories/exceptions.py` (`EmailDejaPris`) ; `backend/app/repositories/users.py` ; `backend/app/services/__init__.py` ; `backend/app/services/exceptions.py` ; `backend/app/services/accounts.py` ; `backend/tests/conftest.py` (fixture `session` : une session de la fabrique de test, dépendant de `base_vide`, validée au démontage seulement si le test a réussi, sinon annulée) ; `backend/tests/test_accounts_service.py` ; `backend/tests/test_architecture.py`.
- **Changements :** repository : `creer(session, email, password_hash)` (T2), `par_email(session, email)`, `par_id(session, id)`. Service : `inscrire(session, email, mot_de_passe)` ; `authentifier(session, email, mot_de_passe)` (`IdentifiantsInvalides` pour e-mail inconnu **et** mot de passe faux ; `HacheIllisible` remonte ; aucun haché factice, T3 retiré) ; `obtenir_compte(session, id)` (`None` si absent).
- **Tests :**
  - `test_inscrire_cree_un_compte_avec_hache_argon2` (le haché commence par `$argon2id$` ; `verify_password` l'accepte) ;
  - `test_inscrire_email_deja_utilise_sans_casse` → `EmailDejaUtilise` ; **la session reste utilisable** et le premier compte est conservé (T2, point de sauvegarde) [rF1, I3] ;
  - `test_creer_autre_integrity_error_n_est_pas_un_doublon` (repository : violation d'une autre contrainte → `IntegrityError` remonte) ;
  - `test_authentifier_renvoie_le_compte_casse_indifferente` ;
  - `test_authentifier_refuse_email_inconnu_et_mauvais_mot_de_passe` (paramétré : deux cas, même exception) ;
  - `test_authentifier_hache_illisible_leve_hache_illisible` ;
  - `test_obtenir_compte_absent_renvoie_none` ;
  - `test_services_n_importent_ni_sqlalchemy_ni_fastapi` (analyse `ast`, comme `test_architecture.py`) [rF1, I2] ;
- **AC couverts :** AC-1, AC-2, AC-4, AC-5, AC-6 (partie métier) ; AC-9 (compte absent).
- **Vérification :** suite du backend.

### Étape 3a — `feat(api): inscription et connexion`

- **Objectif :** `POST /users` et `POST /auth/login` répondent avec les statuts de la fiche, sans jamais renvoyer la saisie ni un détail interne.
- **Fichiers :** `backend/requirements.txt` (`email-validator`, épinglé, justifié) ; `backend/app/schemas/users.py` (`UserCreate`, `UserRead`) ; `backend/app/schemas/auth.py` (`LoginRequest`, `TokenRead`) ; `backend/app/routers/users.py` (`POST /users`) ; `backend/app/routers/auth.py` ; `backend/app/main.py` (routers ; trois gestionnaires de T4) ; `backend/tests/conftest.py` (fixture `compte`) ; `backend/tests/test_api_inscription.py` ; `backend/tests/test_api_connexion.py`.
- **Tests :**
  - `test_inscription_renvoie_201_sans_hache` (AC-1) ;
  - `test_inscription_email_deja_utilise_renvoie_409` (paramétré : même casse, casse différente ; un seul compte en base) (AC-2) ;
  - `test_inscription_invalide_renvoie_422` (paramétré : e-mail absent, mot de passe absent, e-mail mal formé, « Nom <a@exemple.org> », 7 caractères, 129 caractères ; **aucun compte en base**) [rF1, m4, m14] et `test_inscription_mot_de_passe_aux_limites_est_acceptee` (8 et 128) (AC-3) ;
  - `test_422_ne_renvoie_jamais_la_saisie` (paramétré : mot de passe trop court, e-mail absent avec mot de passe présent, JSON tronqué ; sur `/users` et `/auth/login` : ni le mot de passe ni `input` dans la réponse) [rF1, I1] (AC-3, AC-5) ;
  - `test_connexion_renvoie_un_jeton_bearer` (AC-4 : `token_type`, `sub == str(id)`, `set(charge) == {"sub", "iat", "exp"}`, casse de l'e-mail indifférente) [rF1, m3] ;
  - `test_connexion_refusee_meme_reponse` (AC-5 : e-mail inconnu et mauvais mot de passe → 401, corps identiques, `WWW-Authenticate: Bearer`) ;
  - `test_connexion_invalide_renvoie_422` (AC-5 : champ manquant, e-mail mal formé, 129 caractères) ;
  - `test_connexion_hache_illisible_renvoie_500_sans_detail` (AC-6 : haché corrompu écrit par le test ; corps fixe ; `caplog` ne contient ni le haché ni l'e-mail) ;
  - `test_base_injoignable_renvoie_503` (paramétré : `POST /users`, `POST /auth/login` ; `get_db` remplacé par une session sur `engine_injoignable` ; corps fixe ; `caplog` sans URL ni mot de passe) [rF1, I5] (AC-16).
- **AC couverts :** AC-1 à AC-6 ; AC-16 (inscription, connexion).
- **Vérification :** suite du backend ; `pip check` ; sur la pile : `curl` `POST /users` (201), même e-mail en majuscules (409), mot de passe de 7 caractères (422, sans la saisie), `POST /auth/login` (200 puis 401).

### Étape 3b — `feat(api): get_current_user et profil`

- **Objectif :** `GET /users/me` renvoie le compte du titulaire du jeton et refuse tout le reste par 401.
- **Fichiers :** `backend/app/dependencies.py` (T5) ; `backend/app/routers/users.py` (`GET /users/me`) ; `backend/tests/conftest.py` (fixture `jeton`) ; `backend/tests/test_api_profil.py`.
- **Tests :**
  - `test_profil_renvoie_le_compte_du_jeton` (AC-7 : A et B, chacun reçoit le sien, sans haché) ;
  - `test_profil_sans_jeton_renvoie_401` (paramétré : pas d'en-tête, `Basic …`, `Bearer` vide) (AC-8) ;
  - `test_profil_jeton_refuse_renvoie_401` (paramétré : expiré, altéré, autre clé, malformé, compte supprimé, `sub` non numérique, `"+1"`, `"１"`, au-delà de BIGINT) [rF1, m2] (AC-9) — jetons fabriqués comme dans `test_tokens.py` (S5) ;
  - `test_profil_base_injoignable_renvoie_503` (AC-16).
- **AC couverts :** AC-7, AC-8, AC-9 ; AC-16 (profil).
- **Vérification :** suite du backend ; `curl` `GET /users/me` avec et sans jeton (200, 401).

### Étape 4 — `feat(frontend): client des comptes, cookie de session et CSRF`

- **Objectif :** le frontend sait appeler les trois routes, poser et effacer ses cookies, et vérifier un jeton anti-CSRF, sans encore de page.
- **Fichiers :** `frontend/requirements.txt` (`python-multipart`, épinglé, justifié) ; `frontend/app/config.py` (`cookie_secure: bool`, `COOKIE_SECURE`, défaut vrai, T8) ; `frontend/app/api_client.py` (`inscrire`, `se_connecter`, `lire_profil` : résultats typés selon le statut ; `BackendIndisponible` pour une erreur réseau **ou un 503 de l'API**) ; `frontend/app/session.py` (cookie de session ; CSRF, T9) ; `frontend/tests/conftest.py` (`COOKIE_SECURE` fixée dans `pytest_configure`) ; `docker-compose.yml` (`COOKIE_SECURE: "${COOKIE_SECURE:-true}"`) ; `.env.example` (`COOKIE_SECURE=false`, avertissement) ; `frontend/tests/test_session.py` ; `frontend/tests/test_api_client_comptes.py` ; `frontend/tests/test_config.py`.
- **Tests :**
  - `test_cookie_de_session_attributs` (paramétré : `COOKIE_SECURE` vrai → `Secure` ; faux → absent ; toujours `HttpOnly`, `SameSite=Lax`, `Path=/`, sans `Max-Age`) ;
  - `test_effacer_le_cookie_de_session` (même `Path`, expiration immédiate) ;
  - `test_cookie_secure_vrai_par_defaut` (`monkeypatch.delenv`) [rF1, m7] ;
  - `test_csrf_valide_accepte` / `test_csrf_refuse` (paramétré : champ absent, cookie absent, valeurs différentes) ;
  - `test_client_envoie_le_jeton_en_bearer`, `test_client_envoie_du_json` (requêtes enregistrées par `BackendSimule`) ;
  - `test_client_traduit_les_statuts` (201/409/422 ; 200/401/422/500 ; 200/401 ; 503 → `BackendIndisponible`).
- **AC couverts :** préparation d'AC-10 à AC-14 (règles communes) ; AC-16 (relais du 503).
- **Vérification :** suite du frontend ; `pip check` ; `docker compose up --build -d --wait` → trois `healthy`.

### Étape 5 — `feat(frontend): pages d'inscription et de connexion`

- **Objectif :** un visiteur peut s'inscrire puis se connecter depuis le navigateur.
- **Fichiers :** `frontend/app/main.py` (`GET`/`POST /inscription`, `GET`/`POST /connexion`) ; `frontend/app/templates/inscription.html`, `connexion.html`, `erreur_interne.html` ; `frontend/app/templates/base.html` (liens) ; `frontend/tests/test_inscription.py` ; `frontend/tests/test_connexion.py`.
- **Tests :**
  - `test_page_inscription_contient_un_jeton_csrf` (200, champ caché égal au cookie) ;
  - `test_inscription_reussie_redirige_vers_la_connexion` (303, `Location: /connexion?inscrit=1`, JSON envoyé à l'API) (AC-11) ;
  - `test_page_connexion_affiche_la_confirmation` (paramétré : `inscrit=1` → message ; autre valeur → aucun message, valeur jamais réaffichée) [rF1, m4] (AC-11) ;
  - `test_inscription_refusee_reaffiche_le_formulaire` (paramétré : 409, 422 → même statut, message fixe, e-mail conservé, **mot de passe absent de la page**) (AC-11) ;
  - `test_post_sans_csrf_renvoie_403_sans_appel_au_backend` (paramétré : inscription, connexion ; jeton absent, jeton différent, **jeton et autres champs absents** ; `BackendSimule.requetes` vide ; aucun cookie de session) [rF1, I4] (AC-10) ;
  - `test_connexion_reussie_pose_le_cookie_et_redirige` (303 vers `/profil`, attributs du cookie, jeton anti-CSRF renouvelé) (AC-12) ;
  - `test_connexion_refusee_reaffiche_avec_400` et `test_connexion_invalide_reaffiche_avec_422` (AC-12) ;
  - `test_connexion_erreur_interne_de_l_api` (500 → 502, page générique, aucun cookie) (AC-12) ;
  - `test_post_api_indisponible_renvoie_503` (paramétré : inscription, connexion ; 503 de l'API ou erreur réseau → page 503 de S4) [rF1, m4, I5] (AC-16) ;
  - `test_page_ne_contient_jamais_le_jeton`.
- **AC couverts :** AC-10 (inscription, connexion), AC-11, AC-12 ; AC-16 (frontend).
- **Vérification :** suite du frontend ; sur la pile, avec `COOKIE_SECURE=false` dans `.env` : inscription puis connexion par `curl -c/-b`.

### Étape 6 — `feat(frontend): profil et déconnexion`

- **Objectif :** un étudiant connecté voit son profil et peut se déconnecter ; sans session valide, il est renvoyé vers la connexion.
- **Fichiers :** `frontend/app/main.py` (`GET /profil`, `POST /deconnexion`) ; `frontend/app/templates/profil.html` ; `frontend/tests/test_profil.py` ; `frontend/tests/test_deconnexion.py`.
- **Tests :**
  - `test_profil_sans_cookie_redirige_vers_la_connexion` (303, aucun appel au backend) (AC-13) ;
  - `test_profil_jeton_refuse_efface_le_cookie_et_redirige` (401 de l'API → 303 + cookie effacé) (AC-13) ;
  - `test_profil_affiche_l_email` (200 ; `Authorization: Bearer <cookie>` envoyé ; formulaire de déconnexion avec jeton anti-CSRF) (AC-13) ;
  - `test_deconnexion_efface_le_cookie_et_redirige` (303 vers `/`, jeton anti-CSRF renouvelé) (AC-14) ;
  - `test_apres_deconnexion_le_profil_redirige` (même `TestClient`, cookies conservés : connexion → déconnexion → `/profil` → 303) [rF1, m4] (AC-14) ;
  - `test_deconnexion_sans_session_redirige` (idempotente) (AC-14) ;
  - `test_deconnexion_par_get_renvoie_405` (AC-14) ;
  - `test_deconnexion_sans_csrf_renvoie_403` (cookie de session conservé) (AC-10) ;
  - `test_profil_backend_indisponible_renvoie_503` (AC-16).
- **AC couverts :** AC-10 (déconnexion), AC-13, AC-14 ; AC-16 (profil).
- **Vérification :** suite du frontend ; parcours complet par `curl -c/-b` sur la pile (inscription → connexion → profil → déconnexion → profil redirige).

### Étape 7 — `docs: ADR-007, parcours du compte, architecture, runbook`

- **Fichiers :** `doc/adr/ADR-007-session-frontend-et-csrf.md` (O2, T8, T9 : contexte, options, décision, limites, dont I6) ; `doc/user-flows/gerer-son-compte.md` (parcours, variantes, erreurs, cas limites, **matrice d'autorisation du § 5 bis**) [rF1, m13] ; `doc/architecture/backend-donnees.md` et `architecture.md` (premières couches service/repository, `get_current_user`, gestionnaires globaux) ; `doc/runbook.md` (`COOKIE_SECURE`, migration `0002` et mise en garde sur son `downgrade`, dépannage) ; `doc/README.md` (index) ; ce plan (§ 8) ; journal.
- **Vérification :** liens relatifs vérifiés ; aucune donnée personnelle ni secret.

### Étape 8 — Vérification de bout en bout et depuis un clone propre

- Parcours réel sur la pile de travail (`curl -c/-b` sur le frontend) : chaque étape d'AC-11 à AC-14, sorties collées dans le journal.
- Clone propre selon la variante a1 de PLAN-SOCLE-S5 (projet `gearshare-verif`, ports 18000/18080, `.env` copié de `.env.example`, jamais le projet `gearshare`) : trois `healthy`, `0002 (head)`, suites backend et frontend, parcours du compte, puis `down -v --rmi local` du seul projet `gearshare-verif`.
- **Couvre :** non-régression ; métrique du § 2 de la fiche (100 % des scénarios d'acceptation réussis).

### Étape 9 — Revue de la PR

Le `reviewer` relit `main...HEAD` ; revue recopiée dans `doc/reviews/PR-FEATURE-001-review.md`. **STOP.**

## 5 bis. Matrice d'autorisation [rF1, m13]

| Qui | Action | Résultat attendu | Test |
|---|---|---|---|
| Visiteur | `POST /users` | 201 | `test_inscription_renvoie_201_sans_hache` |
| Visiteur | `POST /auth/login` | 200 (bons identifiants) / 401 | `test_connexion_renvoie_un_jeton_bearer`, `test_connexion_refusee_meme_reponse` |
| Visiteur (sans jeton) | `GET /users/me` | 401 | `test_profil_sans_jeton_renvoie_401` |
| Jeton refusé ou compte absent | `GET /users/me` | 401 | `test_profil_jeton_refuse_renvoie_401` |
| Connecté A | `GET /users/me` | 200, compte de A seulement | `test_profil_renvoie_le_compte_du_jeton` |
| Navigateur sans session | `GET /profil` | 303 vers `/connexion` | `test_profil_sans_cookie_redirige_vers_la_connexion` |
| Tout navigateur sans jeton anti-CSRF valide | `POST /inscription`, `/connexion`, `/deconnexion` | 403, aucun appel au backend | `test_post_sans_csrf_renvoie_403_sans_appel_au_backend`, `test_deconnexion_sans_csrf_renvoie_403` |

Aucune route ne permet d'agir sur le compte d'un autre : pas de ligne « connecté B sur la ressource de A » dans ce MVP (fiche, § 4).

## 6. Traçabilité AC → tests

| AC | Tests | Vérification réelle |
|---|---|---|
| AC-1 Inscription | `test_inscrire_cree_un_compte_avec_hache_argon2`, `test_inscription_renvoie_201_sans_hache` | `curl` étape 3a |
| AC-2 Doublon sans casse | `test_email_unique_sans_casse_en_base`, `test_inscrire_email_deja_utilise_sans_casse`, `test_inscription_email_deja_utilise_renvoie_409` | `curl` étape 3a |
| AC-3 Inscription invalide | `test_inscription_invalide_renvoie_422`, `test_inscription_mot_de_passe_aux_limites_est_acceptee`, `test_422_ne_renvoie_jamais_la_saisie` | `curl` étape 3a |
| AC-4 Connexion | `test_authentifier_renvoie_le_compte_casse_indifferente`, `test_connexion_renvoie_un_jeton_bearer` | `curl` étape 3a |
| AC-5 Connexion refusée | `test_authentifier_refuse_email_inconnu_et_mauvais_mot_de_passe`, `test_connexion_refusee_meme_reponse`, `test_connexion_invalide_renvoie_422`, `test_422_ne_renvoie_jamais_la_saisie` | `curl` étape 3a |
| AC-6 Haché illisible | `test_authentifier_hache_illisible_leve_hache_illisible`, `test_connexion_hache_illisible_renvoie_500_sans_detail` | — (exige de corrompre une ligne en base : couvert par les tests seulement) |
| AC-7 Profil | `test_profil_renvoie_le_compte_du_jeton` | `curl` étape 3b |
| AC-8 Non authentifié | `test_profil_sans_jeton_renvoie_401` | `curl` étape 3b |
| AC-9 Jeton refusé | `test_profil_jeton_refuse_renvoie_401`, `test_profil_compte_supprime_renvoie_401`, `test_obtenir_compte_absent_renvoie_none` | clone `gearshare-verif`, étape 3b : jeton altéré, expiré, compte supprimé → 401 |
| AC-10 CSRF | `test_csrf_refuse`, `test_post_sans_csrf_renvoie_403_sans_appel_au_backend`, `test_deconnexion_sans_csrf_renvoie_403`, `test_ancien_jeton_csrf_refuse_apres_deconnexion` | clone `gearshare-verif`, étapes 5 et 6 : 403 ×5 |
| AC-11 Page d'inscription | `test_page_inscription_contient_un_jeton_csrf`, `test_inscription_reussie_redirige_vers_la_connexion`, `test_page_connexion_affiche_la_confirmation`, `test_inscription_refusee_reaffiche_le_formulaire` | clone `gearshare-verif`, étape 5 ; parcours de l'étape 8 |
| AC-12 Page de connexion | `test_connexion_reussie_pose_le_cookie_et_redirige`, `test_connexion_refusee_reaffiche_avec_400`, `test_connexion_invalide_reaffiche_avec_422`, `test_connexion_erreur_interne_de_l_api`, `test_cookie_de_session_attributs`, `test_connexion_securisee_pose_un_cookie_secure` | clone `gearshare-verif`, étape 5 ; parcours de l'étape 8 |
| AC-13 Profil protégé | `test_profil_sans_cookie_redirige_vers_la_connexion`, `test_profil_jeton_refuse_efface_le_cookie_et_redirige`, `test_profil_affiche_l_email`, `test_profil_n_affiche_que_l_identifiant_et_l_email` | clone `gearshare-verif`, étape 6 ; parcours de l'étape 8 |
| AC-14 Déconnexion | `test_deconnexion_efface_le_cookie_et_redirige`, `test_apres_deconnexion_le_profil_redirige`, `test_deconnexion_sans_session_redirige`, `test_deconnexion_par_get_renvoie_405`, `test_effacer_le_cookie_de_session` | clone `gearshare-verif`, étape 6 ; parcours de l'étape 8 |
| AC-15 Migration | `test_migration_0002_aller_retour`, `test_colonnes_users_non_nulles`, `test_password_hash_obligatoire_en_base` | `alembic current` → `0002 (head)` |
| AC-16 Base injoignable | `test_base_injoignable_renvoie_503`, `test_profil_base_injoignable_renvoie_503`, `test_client_traduit_les_statuts`, `test_post_api_indisponible_renvoie_503`, `test_profil_backend_indisponible_renvoie_503` | clone `gearshare-verif`, étapes 3b, 4, 5 et 6 : base arrêtée → 503 |

Aucune ligne sans test.

## 7. Migrations et retour arrière

- **`0002_users` (créatrice) :** `create_table("users", …)` avec `pk_users`, puis `create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)`. Les noms suivent la convention de `Base` (ADR-004).
- **Retour arrière :** `drop_index("uq_users_email_lower")` puis `drop_table("users")`. **Destructif** : tous les comptes sont perdus. Testé seulement sur la base de test ; jamais appliqué à la base de travail sans notre accord (§ 4, point 2).
- **Données existantes :** aucune (première table) ; l'application de `0002` à la base de travail au démarrage du backend est sans risque.
- **Relecture :** fichier écrit à la main (pas d'autogénération aveugle), relu, relecture notée dans le journal ; concordance avec le modèle vérifiée par test si possible (étape 1).

## 8. Risques et limites

- Risques F1-R1 à F1-R11 : fiche, § 6.3 ; leur traitement est dans T1 à T12.
- **Nouvelles dépendances :** `email-validator` (backend) et `python-multipart` (frontend), plus leurs dépendances transitives ; versions résolues dans l'image, épinglées, `pip check`, justifiées dans le message de commit. Risque d'avertissement sous `filterwarnings = error`. Comportements d'`email-validator` à confirmer à l'installation (domaines à usage spécial, forme « Nom <adresse> », longueur maximale) [rF1, m14].
- **`COOKIE_SECURE` :** vrai par défaut ; `false` dans `.env.example` depuis l'étape 4, et dans le `.env` de travail (ajouté par l'agent avec l'autorisation de l'équipe). **Toujours non vérifié** à l'étape 7 : l'effet réel d'un cookie `Secure` sur `http://localhost` dans un navigateur (certains navigateurs traitent `localhost` comme sûr) [rF1, m7]. Les tests vérifient l'attribut, pas un navigateur.
- **L'inscription révèle les adresses** (409) : limite acceptée par nous (I6), documentée dans la fiche et dans ADR-007.
- **CSRF non signé** (T9) et **jeton non révocable après la déconnexion** (ADR-005) : limites assumées, documentées dans ADR-007. La seconde a été constatée sur un clone de vérification (étape 6 : jeton copié → 200 après la déconnexion).
- **Réseau :** depuis ADR-008, le frontend ne peut plus joindre la base (constaté sur un clone, puis sur la pile de travail).
- La vérification depuis un clone propre réutilise le cache de construction Docker du poste.

## 9. Avancement (rempli pendant l'implémentation)

| Étape | Commit | Vérification réelle |
|---|---|---|
| 0 — fiche, plan, revue | `9d6691f` | — |
| 1 — table `users`, migration `0002` | `6b10560` | rouge `7 failed, 86 passed`, puis `93 passed` ; 6 mutations détectées ; base de travail `0001` → `0002 (head)`, table vide, trois `healthy`, volume intact |

**Écarts à l'étape 1 :**
- test ajouté, non prévu : `test_created_at_renseignee_par_la_base` (valeur par défaut fournie par la base) ;
- `test_modele_et_migration_concordent` était prévu « à essayer » : il ne produit aucun avertissement et il détecte les divergences (mutations), donc il est gardé ;
- `test_base_remise_a_zero_entre_tests` est paramétré sur deux passages (`premier`, `second`) : c'est le second qui prouve la remise à zéro ;
- `client` dépend désormais de `base_vide` (prévu par T7 pour `client` et `session` ; `session` arrive à l'étape 2).

| Étape | Commit | Vérification réelle |
|---|---|---|
| 2 — repository et service des comptes | `baf0f24` | rouge global (modules absents, collecte interrompue), puis `107 passed`, couverture 99 % (`repositories/users.py` et `services/accounts.py` à 100 %) ; 6 mutations détectées ; frontend `35 passed` |

**Écarts à l'étape 2 :**
- **fixture `session`** : le plan prévoyait une validation au démontage si le test réussit. Elle ne valide jamais d'elle-même ; un test qui veut prouver que la transaction reste valide appelle `session.commit()` (cas du doublon et des autres erreurs de persistance). Au démontage, `close()` seul : un `rollback()` explicite faisait fuir une connexion après un test en échec (constaté par mutation, voir le journal) ;
- **type `SessionBD`** (`app/repositories/__init__.py`), non prévu : un alias de `sqlalchemy.orm.Session`, qui permet aux services d'annoter la session qu'ils transmettent sans importer SQLAlchemy ;
- **tests** :
  - `test_creer_autre_integrity_error_n_est_pas_un_doublon` est devenu `test_creer_autre_erreur_de_persistance_n_est_pas_un_doublon`. Il couvre aussi une `DataError` (e-mail de plus de 254 caractères) et vérifie que la session reste utilisable ;
  - tests ajoutés : `test_par_email_ignore_la_casse`, `test_obtenir_compte_existant` et `test_le_detecteur_trouve_les_imports_interdits` (le détecteur est lui-même testé, comme celui de `get_db`) ;
- la règle d'architecture interdit aussi `starlette` et `psycopg` dans `app/services/`.

| Étape | Commit | Vérification réelle |
|---|---|---|
| 3a — inscription et connexion | `661f2d7` | rouge `29 failed, 107 passed`, puis `136 passed` ; 10 mutations détectées ; `pip check` sans erreur ; `curl` sur la pile : 201, 409, 422 sans la saisie, 200, 401 + `WWW-Authenticate` |

**Écarts à l'étape 3a :**
- **gestionnaires d'erreurs** dans un module `app/errors.py` (fonction `installer(app)`, appelée par `app/main.py`), et non directement dans `main.py` ;
- **fichier de tests `test_api_erreurs.py`**, non prévu : il regroupe `test_422_ne_renvoie_jamais_la_saisie`, `test_base_injoignable_renvoie_503` et un test ajouté, `test_erreur_de_programmation_reste_une_500` (une `RuntimeError` ou une `ProgrammingError` donne 500, ni 409, ni 422, ni 503), pour la consigne « ne pas transformer les erreurs de programmation en erreurs métier » ;
- **adresse « Nom <a@exemple.org> »** : `EmailStr` l'accepte (constaté avec email-validator 2.4.0). Le validateur prévu sous condition par T6 est donc ajouté (`AdresseEmail`, partagé par l'inscription et la connexion) ;
- **cas de 422 commun aux deux routes** : un mot de passe de 129 caractères, et non un mot de passe trop court. Un mot de passe de 7 caractères est valide à la connexion (T6) ;
- **vérification par `curl` sur la pile de travail** : un compte de test (`verif-3a@exemple.org`) a été créé dans la base de travail, puis supprimé (cette seule ligne). Pour les étapes suivantes, l'agent propose de faire ces vérifications sur le clone `gearshare-verif` ;
- le cas « base injoignable » n'a pas été vérifié sur la pile, pour ne pas arrêter la base de travail : il est couvert par les tests.

| Étape | Commit | Vérification réelle |
|---|---|---|
| 3b — `get_current_user` et profil | `aa4e8d5` (code et tests), puis commit de documentation | rouge `17 failed, 136 passed`, puis `153 passed`, couverture 99 % (`dependencies.py` 100 %) ; 5 mutations sur 6 détectées (la 6ᵉ est équivalente) ; frontend `35 passed` ; **clone `gearshare-verif` de `aa4e8d5`** : trois `healthy`, `0002 (head)`, suites 153 et 35, `curl` 201 / 200 / 401 ×4 / 503 ×3, projet supprimé, projet de travail intact |

**Décision de l'équipe du 2026-12-17 (après l'étape 3a) :** toute vérification réelle qui crée, modifie ou supprime des données se fait sur le clone `gearshare-verif`, jamais sur la base de travail.

**Écarts à l'étape 3b :**
- **tests ajoutés**, non prévus : cas `sub_zero` et `bearer_sans_espace`, et `test_profil_compte_supprime_renvoie_401` (le plan rangeait « compte supprimé » dans le test paramétré ; il est séparé, car il supprime une ligne existante) ;
- la fixture `base_injoignable` est déplacée de `test_api_erreurs.py` vers `conftest.py`, pour servir aussi au test du profil ;
- **mutation équivalente** : renvoyer l'objet du modèle au lieu de `UserRead.model_validate(...)` ne change rien, puisque `response_model=UserRead` filtre la réponse. Aucun test ne peut la détecter, et ce n'est pas un défaut. L'exposition du haché par le schéma reste détectée (étape 3a) ;
- **deux commits pour l'étape** : le code et les tests (`aa4e8d5`), puis la documentation. La vérification sur un clone exige un code déjà commité.

| Étape | Commit | Vérification réelle |
|---|---|---|
| 4 — client des comptes, cookie de session et CSRF | `5dca366` (code et tests), puis commit de documentation | rouge `4 failed, 38 passed, 2 errors` (collecte), puis `94 passed`, couverture 98 % (`session.py` 100 %) ; 14 mutations sur 14 détectées, plus 2 sur les garde-fous d'architecture ; `pip check` sans erreur ; **clone `gearshare-verif` de `5dca366`** : trois `healthy`, suites 153 et 94, client réel contre le backend, 503 relayé, `COOKIE_SECURE` (défaut `true`, valeur invalide → code 1) |

**Écarts à l'étape 4 :**
- **`python-multipart` n'est pas ajoutée** : aucun formulaire n'est lu à cette étape. Elle est reportée à l'étape 5, où `Form("")` en a besoin (une dépendance arrive avec le code qui l'utilise) ;
- **tests ajoutés**, non prévus :
  - `test_lire_profil_jeton_mal_forme_sans_appel` : un cookie qui n'a pas la forme d'un JWT n'est jamais placé dans un en-tête, et vaut « pas de session » ;
  - `test_client_erreurs_de_l_api` : réseau, 500, statut inconnu, corps non JSON ou hors contrat, pour les trois appels ;
  - `test_client_ne_journalise_ni_mot_de_passe_ni_jeton` ;
  - `test_assurer_csrf_*` et `test_renouveler_csrf_change_le_jeton` ;
  - cas `champ_non_ascii` (le CSRF le refuse sans lever d'exception) ;
  - `test_cookie_secure_est_lue` et `test_check_config_signale_cookie_secure_invalide` ;
- **`frontend/tests/test_architecture.py`**, non prévu : il répond à la consigne de l'étape « vérifier que le frontend ne peut pas accéder directement à la base ». Il couvre les imports du code, les dépendances et les variables de configuration. Ces trois tests passaient avant le code : ce sont des garde-fous sur un état déjà conforme, et deux mutations prouvent qu'ils détectent une violation ;
- `check_config` donne un motif propre à `COOKIE_SECURE` (« booléen attendu »), et non le motif des URL ;
- le renouvellement du jeton anti-CSRF est vérifié au niveau du module (`renouveler_csrf`). Son appel effectif à la connexion et à la déconnexion sera vérifié par les tests des pages (étapes 5 et 6) ;
- **constat réseau, non corrigé à cette étape** : sur le clone, le conteneur frontend peut ouvrir une connexion TCP vers `db:5432`, car les trois services partagent le réseau Compose par défaut. Il n'a cependant ni pilote, ni identifiants, ni variable de base. Isoler le réseau changerait `docker-compose.yml` hors du plan : la question est soumise à l'équipe. **Suite :** option (b) retenue par l'équipe (voir ci-dessous).

| Étape | Commit | Vérification réelle |
|---|---|---|
| Hors plan — isolation réseau de la base (ADR-008) | `7680533` (Compose), puis commit de documentation | `docker compose config -q` valide ; **clone `gearshare-verif` de `7680533`** : réseau `donnees` interne (db, backend), réseau `application` (backend, frontend) ; frontend → `db` : nom non résolu, adresse IP injoignable ; backend → base : joignable, `/health` 200 ; frontend → backend : client réel OK ; suites 153 et 94 ; trois `healthy` sans redémarrage ; base arrêtée → page 503 |

**Décision de l'équipe du 2026-12-17 (après l'étape 4) :** option (b), deux réseaux. Le frontend ne doit plus pouvoir joindre PostgreSQL ; le backend garde l'accès aux deux réseaux.

**Écarts et suites :**
- modification **hors du plan initial**, autorisée explicitement par l'équipe ; un commit séparé des étapes de la feature ;
- **pas de test pytest** : c'est de l'infrastructure pure, prouvée par commande réelle (CLAUDE.md). L'agent propose de rejouer le contrôle « frontend → db injoignable » à l'étape 8 *(corrigé à l'étape 7 : « étape 9 » à l'origine ; l'étape 9 est la revue de la PR)* ;
- à l'étape 7, `doc/architecture/` et `doc/runbook.md` devront décrire les deux réseaux, ainsi que le réseau `gearshare_default` resté inutilisé sur le poste de travail ;
- la **pile de travail** n'a pas été recréée : ses conteneurs tournent encore sur l'ancien réseau, en attendant l'accord de l'équipe. **Suite :** recréée le 2026-12-17 avec l'accord de l'équipe (`up --build -d --wait`, sans `down` ni suppression de volume). Données identiques avant et après ; trois `healthy` ; frontend → `db` injoignable.

| Étape | Commit | Vérification réelle |
|---|---|---|
| 5 — pages d'inscription et de connexion | `187ea87` (code et tests), puis commit de documentation | rouge `35 failed, 94 passed`, puis `129 passed`, couverture 99 % (`pages_comptes.py` 100 %) ; 14 mutations sur 16 détectées une par une ; les 2 autres, équivalentes isolément, sont détectées combinées (4 failed) ; `pip check` sans erreur ; **clone `gearshare-verif` de `187ea87`** : parcours complet par `curl` (201 → 303, 409, 422, 400, 303 et cookies, jeton anti-CSRF renouvelé, 403 ×3, 503), journaux sans mot de passe ni e-mail |

**Écarts à l'étape 5 :**
- **routes dans un module `frontend/app/pages_comptes.py`** (un `APIRouter` inclus par `main.py`), et non directement dans `main.py` : les routes de compte restent regroupées, et l'étape 6 y ajoutera le profil et la déconnexion ;
- **fichiers ajoutés** :
  - `test_formulaires.py` : règles communes aux deux formulaires (403 CSRF, 503, absence de validation HTML, échappement, journaux) ;
  - `tests/aides_formulaires.py` : aides de test ;
  - `pytest.ini` : `pythonpath = . tests`, pour importer ces aides ;
  - gabarits `interdit.html` (403) et `_champs_compte.html` (champs communs) ;
- **tests ajoutés**, non prévus :
  - `test_page_connexion_contient_un_jeton_csrf`, `test_inscription_erreur_interne_de_l_api` ;
  - `test_connexion_securisee_pose_un_cookie_secure` (client en `https`) ;
  - `test_formulaires_sans_validation_html`, `test_email_reaffiche_est_echappe` (XSS) et `test_mot_de_passe_jamais_journalise` ;
  - cas `cookie_absent` du 403 (requête venue d'un autre site) ;
  - cas `valeur_html` et `parametre_repete` de la confirmation ;
- **champ du mot de passe nommé `mot_de_passe`** dans les formulaires. Le client d'API l'envoie sous le nom `password`, attendu par l'API ;
- le champ e-mail est en `type="text"` : `type="email"` déclencherait une validation par le navigateur, contraire à T10 ;
- **la connexion réussie redirige vers `/profil`, qui répond 404 jusqu'à l'étape 6** : c'est conforme au plan, mais le parcours n'est complet dans le navigateur qu'après l'étape 6 ;
- l'attribut `Secure` n'a pas été observé sur la pile, qui tourne avec `COOKIE_SECURE=false` du `.env` de démonstration. Il est couvert par les tests (client `https`).

| Étape | Commit | Vérification réelle |
|---|---|---|
| 6 — profil et déconnexion | `0a62b82` (code et tests), puis commit de documentation | rouge `16 failed, 129 passed`, puis `145 passed`, couverture 99 % (`pages_comptes.py` 100 %) ; 12 mutations distinctes : 10 détectées, dont une après le renforcement d'un test, et 2 équivalentes ; **clone `gearshare-verif` de `0a62b82`** : parcours complet en 16 points par `curl` avec un fichier de cookies |

**Écarts à l'étape 6 :**
- **la page de profil affiche l'identifiant et l'e-mail** (consigne de l'équipe pour l'étape 6). AC-13 ne nommait que l'e-mail ; les deux champs sont ceux de `UserRead` ;
- **`Cache-Control: no-store` sur la page de profil** : choix secondaire de l'agent, non prévu, pour que des données personnelles ne restent pas en cache (bouton Précédent après la déconnexion). Il est testé ;
- **la déconnexion n'appelle pas l'API**, ce que le plan n'écrivait pas explicitement. Elle efface seulement le cookie, puisque le jeton n'est pas révocable (ADR-005). Sur le clone, un jeton copié avant la déconnexion est encore accepté par l'API (200) : c'est la limite connue, rappelée dans AC-14 ;
- **tests ajoutés**, non prévus :
  - `test_profil_n_affiche_que_l_identifiant_et_l_email` (champ en trop renvoyé par l'API) ;
  - `test_profil_reponse_inattendue_renvoie_502` ;
  - `test_ancien_jeton_csrf_refuse_apres_deconnexion` ;
  - cas `cookie_mal_forme` du profil ;
  - cas `jeton_different` et `cookie_csrf_absent` de la déconnexion sans CSRF ;
  - cas `reseau` du 503 ;
- avec la base indisponible, le profil renvoie 503 et **garde** le cookie de session, car la session n'est pas en cause. Ce comportement est testé ;
- un **lien « Mon profil »** est ajouté à la navigation de `base.html`. Il est toujours visible, car le frontend ne connaît pas l'état de la session sans appeler l'API.

| Étape | Commit | Vérification réelle |
|---|---|---|
| 7 — documentation technique | `139422e` | 60 liens relatifs résolus, aucun cassé ; aucun JWT, haché, adresse hors `exemple.org` ni valeur du `.env` local dans les documents modifiés ; commandes nouvelles du runbook exécutées sur un clone `gearshare-verif` de `de95974` (démonstration `curl` : 201 puis 200 ; réseaux ; valeurs de `COOKIE_SECURE`) ; aucun code applicatif modifié |

**Écarts à l'étape 7 :**
- **documents ajoutés ou modifiés au-delà de la liste du plan :**
  - ADR-005 : une ligne « Suite » sur la révocation ;
  - ADR-008 : correction du numéro d'étape ;
  - la fiche : précision d'AC-13, qui affiche l'identifiant et l'e-mail sur consigne de l'équipe à l'étape 6 ;
  - la colonne « vérification réelle » du § 6 de ce plan, mise à jour avec les vérifications faites sur les clones ;
- **incohérences documentaires corrigées** :
  - `backend-donnees.md` disait que le **service** traduisait l'`IntegrityError` : faux depuis la décision I2 (c'est le repository) ;
  - l'architecture décrivait un réseau unique, `gearshare_default` ;
  - le runbook était à l'état « S4 » et annonçait `0001 (head)` ;
  - ADR-008 et ce plan renvoyaient à l'« étape 9 » pour le contrôle réseau, au lieu de l'étape 8 ;
- **incohérence non corrigée, dans le code** : le commentaire d'en-tête de `frontend/app/session.py` annonce « ADR-007, à écrire à l'étape 8 ». ADR-007 est écrit à l'étape 7. C'est un commentaire sans effet sur le comportement ; conformément à la consigne (ne pas modifier le code applicatif), il est signalé à l'équipe sans être corrigé ;
- **aucun problème réel de comportement** n'a été trouvé en comparant la fiche, le plan, les ADR et l'architecture au code et aux vérifications réelles.

| Étape | Commit | Vérification réelle |
|---|---|---|
| Correction du commentaire de `session.py` (autorisée par l'équipe) | `6db7fcf` | `git diff` : 1 ligne de commentaire ; dépôt propre |
| 8 — vérification de bout en bout et depuis un clone propre | commit de documentation de cette étape (voir `git log`) | **clone `gearshare-verif` de `6db7fcf`, images construites sans cache** : **86 contrôles OK, 0 KO** ; backend `153 passed`, frontend `145 passed` ; pile de travail : contrôles en lecture seule, données identiques |

**Résultat par critère d'acceptation (métrique du § 2 de la fiche) :** les 16 critères sont vérifiés en conditions réelles sur le clone, en plus de leurs tests.

| AC | Vérifié sur le clone (étape 8) |
|---|---|
| AC-1 | 201 `{"id","email"}`, haché `$argon2id$` en base |
| AC-2 | doublon en majuscules → 409, un seul compte |
| AC-3 | 7 et 129 caractères → 422 sans la saisie ; « Nom <adresse> » et JSON tronqué → 422 ; 8 caractères → 201 |
| AC-4 | 200, `access_token` et `token_type: bearer`, claims `exp`, `iat`, `sub` |
| AC-5 | même 401 pour un mot de passe faux et une adresse inconnue, `WWW-Authenticate: Bearer` |
| AC-6 | haché corrompu dans la base du clone → 500 `{"detail":"Erreur interne"}`, une ligne `hache_illisible`, ni haché ni e-mail dans le journal |
| AC-7 à AC-9 | profil 200 ; sans jeton ou schéma `Basic` → 401 ; jeton altéré, expiré ou signé par une autre clé → 401 |
| AC-10 | 403 dans 6 cas (déconnexion sans jeton ou jeton différent, autre site, formulaire vide, ancien jeton avant connexion et avant déconnexion) ; session conservée ; aucun compte créé |
| AC-11 à AC-14 | parcours complet : inscription, confirmation, 409, 422, saisie HTML échappée, 400, 422, 502 (haché illisible) sans cookie, connexion et cookie, profil (identifiant et e-mail, `no-store`), 405, déconnexion, profil redirigé, idempotence, cookie altéré ou expiré |
| AC-15 | `0002 (head)` ; sur la base du clone : `downgrade 0001` (table supprimée), `upgrade head`, index recréé |
| AC-16 | base arrêtée : 503 sur les trois routes de l'API et sur les pages de connexion et de profil (cookie conservé) ; après redémarrage, `GET /users/me` → 200 |

**Écarts et limites de l'étape 8 :**
- **le parcours n'a pas été fait sur la pile de travail**, contrairement au texte du plan : la décision de l'équipe du 2026-12-17 (après l'étape 3a) interdit d'y créer des données. Le parcours complet a été fait sur le clone ; la pile de travail n'a reçu que des contrôles en lecture seule (données identiques avant et après : volume, `0002`, tables, 0 compte, même empreinte) ;
- **images construites sans cache** (`build --no-cache`) : cela lève la limite « le clone réutilise le cache » du § 8. Les images de base (`python:3.12.14-slim`, `postgres:17.12`) restent celles du poste ;
- **AC-6 et AC-15 vérifiés en conditions réelles** pour la première fois, en modifiant la base du clone ;
- **deux contrôles du script, plus faibles que leur libellé :**
  - « AC-16 journal : lignes fixes, sans adresse de base » ne cherchait l'adresse que dans les lignes `base_indisponible`, sans vérifier qu'elles existaient. Le contrôle complet du journal a été fait à l'étape 3b (trois lignes fixes, sans traceback ni adresse) ;
  - « backend `healthy` après le redémarrage de la base » : la base n'a été arrêtée que quelques secondes, moins que le délai du healthcheck (10 s × 5). Le service n'est donc jamais passé `unhealthy` ; la reprise est prouvée par `GET /users/me` → 200 ;
- **non vérifié :** le comportement d'un vrai navigateur, dont les cookies `Secure` sur `http://localhost`. `curl` avec un fichier de cookies joue le navigateur.
- **sortie complète du script :** dans le journal (entrée de l'étape 8).
