# Backend : accès aux données, transactions et migrations

État : FEATURE-001, étape 7 (2026-12-17) ; socle S3a et S3b. Décisions : [ADR-005](../adr/ADR-005-hachage-et-jwt.md) (hachage et JWT), [ADR-001](../adr/ADR-001-architecture-trois-services.md) (couches), [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) (accès aux données). Notions du cours : séance 3, p. 8 (transactions ACID) ; séance 4, p. 9 (engine, session injectée, Alembic, configuration 12-factor, base de test isolée ; couches router / repository) ; p. 18 (healthchecks, « erreur de dépendance »).

## Vue d'ensemble

```mermaid
flowchart LR
    subgraph backend["conteneur backend"]
        EP["entrypoint.sh<br/>1. check_config<br/>2. alembic upgrade head (si uvicorn)<br/>3. exec uvicorn"]
        R["Routers users, auth<br/>schémas, statuts"] -->|"SessionDep"| S["services/accounts.py<br/>règles métier"]
        GCU["dependencies.get_current_user<br/>jeton → compte"] --> S
        R -.->|"CompteCourant"| GCU
        S --> REP["repositories/users.py<br/>requêtes, flush, savepoint"]
        REP --> SES["Session SQLAlchemy<br/>(une par requête)"]
        ERR["errors.py<br/>gestionnaires globaux<br/>422, 500, 503"]
        RH["Router santé<br/>GET /health"] -->|"SessionDep<br/>(sans service, S3b-D2)"| REPH["repositories/health.py<br/>SELECT 1"]
        REPH --> SES
        CFG["config.get_settings()<br/>(au premier besoin)"] --> ENG["db.get_engine() → creer_engine()<br/>pool_pre_ping, hide_parameters,<br/>connect_timeout=2"]
        SES --> ENG
    end
    ENG -->|"SQL (psycopg 3)"| DB[("db : PostgreSQL 17<br/>gearshare + gearshare_test")]
    EP -->|"migrations"| DB
```

Le frontend n'apparaît pas : il ne parle qu'à l'API HTTP, jamais à la base (ADR-001).

## Configuration

- `app/config.py` : `Settings` (pydantic-settings) lit `DATABASE_URL` dans l'environnement du processus. L'URL doit utiliser le pilote `postgresql+psycopg`.
- `get_settings()` construit la configuration **au premier appel**, puis la garde en cache. Importer l'application, ou créer un `TestClient`, ne lit rien. Deux tests le vérifient (EA-2).
- `app/check_config.py` est appelé au démarrage du conteneur : code 1 et une ligne par variable en défaut, sans la valeur reçue (AC-4).
- Compose construit `DATABASE_URL` à partir de `POSTGRES_*` (ADR-004, D4).

## Session et frontière transactionnelle

```
requête HTTP ──> get_db() ouvre une session
                  │
                  ├─ la route réussit ─────────> commit()   puis close()
                  └─ une exception remonte ────> rollback() puis close(), et l'exception continue
                     (y compris HTTPException)
```

- **`get_db` (dans `app/db.py`) est le seul endroit du backend qui appelle `commit()`.** Ni les services ni les repositories ne valident eux-mêmes.
- **Les routes reçoivent la session par `SessionDep`** (`Annotated[Session, Depends(get_db, scope="function")]`), jamais par `Depends(get_db)` directement. Avec la portée par défaut de FastAPI 0.168.1 (`"request"`), le code qui suit le `yield`, donc le `commit()`, s'exécute **après** l'envoi de la réponse : un commit qui échoue laisserait partir un 201 pour une écriture annulée. Ce défaut a été relevé par le reviewer (revue PR S3a, C1), reproduit, puis corrigé : rouge `assert 201 == 500`, puis vert.
- **Règle pour les repositories (appliquée dans FEATURE-001) :** appeler `session.flush()` après une écriture. Une violation de contrainte (`UNIQUE`, `CHECK`, exclusion) lève alors `IntegrityError` **pendant l'appel au repository** ; sans `flush()`, elle n'apparaîtrait qu'au `commit()` de `get_db`. **C'est le repository qui la traduit**, en une exception neutre sans SQLAlchemy (`EmailDejaPris`). Le service la traduit ensuite en exception métier (`EmailDejaUtilise`), et le router en 409.
  *Correction du 2026-12-17 :* ce document disait que le service traduisait lui-même l'`IntegrityError`. La revue du plan de FEATURE-001 (I2) l'a écarté, puisque le service ne connaît pas SQL.
- **Constaté avec FastAPI 0.168.1 :**
  - une `HTTPException` levée par la route atteint la dépendance, qui annule la transaction (`test_route_fastapi_valide_ou_annule_selon_la_reponse`) ;
  - avec `SessionDep`, un commit qui échoue (contrainte `UNIQUE` différée) donne une 500 et aucune ligne enregistrée (`test_echec_du_commit_ne_renvoie_pas_de_succes`).

  Cette règle est **vérifiée automatiquement** par `tests/test_architecture.py` (revue PR S3a, m2). Dans `backend/app`, aucun module autre que `app/db.py` ne doit faire référence à `get_db` (import, alias, attribut ou `Depends`). L'analyse est syntaxique, avec le module `ast`. Les tests, eux, peuvent remplacer `get_db`.
  *Une première version de ce document affirmait que le commit précédait la réponse avec `Depends(get_db)` : c'était faux. `TestClient` attend la fin de tout l'appel et ne pouvait pas le montrer.*
- `pool_pre_ping=True` : une connexion devenue invalide, par exemple après un redémarrage de `db`, est remplacée de façon transparente.
- `expire_on_commit=False` : les objets restent lisibles après le commit sans nouvelle requête. Avec `SessionDep`, la réponse est validée (`response_model`) **pendant** que la session est encore ouverte, donc avant le commit : une erreur de sérialisation provoque une 500 **et annule l'écriture**. Cela a été constaté par le reviewer lors de sa seconde revue, avec une sonde `/serialisation`.

## Santé de la base (S3b)

- **`app/repositories/health.py` est le premier repository :** `database_is_reachable(session)` exécute `SELECT 1`.
  - **Base joignable :** renvoie `True`.
  - **Base indisponible** : fait `session.rollback()` puis renvoie `False`. Deux cas : une `OperationalError` signifie « base indisponible » **seulement** si la connexion est perdue (`connection_invalidated`) ou si l'erreur n'a **pas de SQLSTATE** (connexion impossible) : fonction `db.est_indisponibilite`, décision de l'équipe du 2026-12-17 ; ou pool de connexions épuisé (`sqlalchemy.exc.TimeoutError`).
  - **`OperationalError` de fonctionnement d'une base disponible** (requête annulée, verrou indisponible, verrou mortel, sérialisation) : remonte telle quelle, jamais d'état « degraded ».
  - **Toute autre erreur** remonte telle quelle (S3b-D4). Par exemple, une transaction déjà en échec à cause d'une requête invalide donne `InternalError`. Elle n'est pas masquée en « base indisponible ».
- **Pourquoi le `rollback()` (EA-3)** : si la connexion est coupée **après** le début de la transaction, le commit de `get_db` lèverait `PendingRollbackError` (500). Constaté : rouge sans `rollback()` dans `test_depot_annule_la_transaction_si_la_connexion_est_coupee` (`pg_terminate_backend`). Si la connexion est impossible dès le départ, aucune transaction n'a commencé et le commit réussit de toute façon.
- **`app/routers/health.py`** reçoit la session par `SessionDep` et appelle **directement** le repository, sans service : exception limitée à `/health` (S3b-D2). Base indisponible → `response.status_code = 503`, avec un corps fixe toujours filtré par `response_model` ; OpenAPI déclare 200 et 503. « Indisponible » signifie : `OperationalError` **ou** pool épuisé (`sqlalchemy.exc.TimeoutError`) ; dans les deux cas, le corps reste `{"status":"degraded","database":"unavailable"}` (revue de la PR FEATURE-001).
- **`creer_engine(url)`** (`app/db.py`) : `create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 2})`, utilisé par `get_engine()` et par les tests. `hide_parameters` masque les paramètres des requêtes dans le texte des erreurs SQL : la trace d'une 500, journalisée par le serveur, ne contient ni e-mail ni haché (revue ciblée, I2).
  - Le délai borne **uniquement la tentative de connexion TCP** vers une adresse connue.
  - Il ne borne **ni la résolution DNS** du nom de la base, **ni une requête sur une connexion déjà établie** vers une base figée.
  - L'URL de l'engine ne change pas : `connect_args` n'y figure pas, donc le garde-fou de la base de test, qui compare des URL, n'est pas affecté.

## Comptes et authentification (FEATURE-001)

Parcours et statuts : [user-flows/gerer-son-compte.md](../user-flows/gerer-son-compte.md).

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/user.py` | table `users` : `id` (BIGINT, identité), `email` (254 caractères au plus), `password_hash` (texte), `created_at` (fixée par la base) ; tout est `NOT NULL`. Index unique **`uq_users_email_lower` sur `lower(email)`** : l'unicité sans casse est garantie par PostgreSQL, y compris pour deux inscriptions simultanées |
| Repository | `app/repositories/users.py` | `creer` : `add` et `flush()` dans un **point de sauvegarde** (`begin_nested`). Seule la violation de `uq_users_email_lower` devient `EmailDejaPris` ; toute autre erreur remonte. La session reste utilisable après un doublon (revue du plan, I3). `par_email` : `lower(email) = lower(:email)`, comparaison faite par PostgreSQL. `par_id` |
| Service | `app/services/accounts.py` | `inscrire` (hachage argon2 de S5, `EmailDejaPris` → `EmailDejaUtilise`) ; `authentifier` (adresse inconnue **et** mot de passe faux → la même `IdentifiantsInvalides` ; `HacheIllisible` remonte, distincte) ; `obtenir_compte`. Session typée par l'alias `SessionBD` : aucun import de SQLAlchemy |
| Dépendance | `app/dependencies.py` | **`get_current_user`**, seule porte des routes protégées (alias `CompteCourant`). Le compte vient du jeton, jamais d'un identifiant envoyé par le client. Tout refus donne le même 401 + `WWW-Authenticate: Bearer` : en-tête absent ou autre que `Bearer`, jeton refusé par `decode_access_token` (S5), sujet qui n'est pas un entier ASCII de 1 à 2⁶³−1, compte absent |
| Routers | `app/routers/users.py`, `app/routers/auth.py` | `POST /users` (201, 409), `GET /users/me` (200), `POST /auth/login` (200, 401). Les exceptions métier sont **levées** en `HTTPException`, jamais renvoyées comme réponse ; `response_model` sur chaque route |
| Schémas | `app/schemas/users.py`, `app/schemas/auth.py` | `UserCreate` (e-mail validé par `email-validator`, forme « Nom <adresse> » refusée ; mot de passe de 8 à 128 caractères), `UserRead` (`id`, `email` : **jamais le haché**), `LoginRequest` (mot de passe de 1 à 128 caractères), `TokenRead` |
| Gestionnaires globaux | `app/errors.py` | `RequestValidationError` → 422 limité à `loc`, `type` et `msg`, plus `ctx` réduit aux bornes de longueur entières `min_length` / `max_length` quand il y en a ([ADR-009](../adr/ADR-009-messages-d-erreur-precis.md)) (**jamais la saisie**) ; `HacheIllisible` → 500 `{"detail":"Erreur interne"}` ; `OperationalError` → **503** `{"detail":"Service indisponible"}` (AC-16) **seulement pour une vraie indisponibilité** : une `OperationalError` signifie « base indisponible » **seulement** si la connexion est perdue (`connection_invalidated`) ou si l'erreur n'a **pas de SQLSTATE** (connexion impossible) : fonction `db.est_indisponibilite`, décision de l'équipe du 2026-12-17. Cela couvre, d'après le diagnostic réel : connexion refusée, nom inconnu, délai dépassé, serveur en démarrage ou en arrêt, trop de connexions, arrêt du serveur ou `pg_terminate_backend` en cours de session, plantage. Les autres `OperationalError` (requête annulée 57014, verrou indisponible 55P03, verrou mortel 40P01, échec de sérialisation 40001 : la base est disponible) sont **relancées** et restent une 500 ordinaire. Le texte des messages n'est jamais analysé. Limites : une erreur de configuration à la connexion (mot de passe, base absente) arrive aussi sans SQLSTATE et donne 503 ; ce comportement de psycopg 3.3 pour un refus du serveur est vérifié par `test_refus_du_serveur_a_la_connexion_renvoie_503`, et non par les tests sur un port fermé ; une coupure par `idle_in_transaction_session_timeout` (non utilisé) lève une `InternalError` et donnerait 500. L'épuisement du pool de connexions (`sqlalchemy.exc.TimeoutError`, levée par le seul pool quand aucune connexion ne se libère dans le délai) n'est pas une `OperationalError` : il a son propre gestionnaire, qui répond aussi **503** `{"detail":"Service indisponible"}` avec la ligne de journal `pool_epuise : …` (revue de la PR, correction du 2026-12-17 ; il donnait 500 auparavant). La `TimeoutError` intégrée à Python, homonyme, n'est pas interceptée et reste une 500. Le 422 donne un message fixe, « Adresse e-mail invalide », pour une adresse refusée (revue de la PR, m4). Journal `gearshare.api` : une ligne fixe (`hache_illisible : …`, `base_indisponible : …`, `pool_epuise : …`), sans `exc_info`, sans haché, e-mail ni adresse de base. Toute autre exception reste une 500 ordinaire : une erreur de programmation n'est jamais déguisée en erreur métier ni en indisponibilité (`test_erreur_de_programmation_reste_une_500`) |

## Vérification de l'adresse e-mail (EVOL-001)

Décision : [ADR-010](../adr/ADR-010-verification-email.md) ; fiche : [EVOL-001](../features/EVOL-001-verification-email.md).

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/user.py`, `app/models/email_verification.py` | `users.email_verified_at` (TIMESTAMPTZ, nulle = non vérifié). Table `email_verifications` : `user_id` (clé primaire **et** clé étrangère `ON DELETE CASCADE` : une ligne par compte au plus), `code_hash` (argon2id), `expires_at`, `attempts` (SMALLINT), `sent_at` ; CHECK `ck_email_verifications_tentatives_bornees` (`attempts BETWEEN 0 AND 5`) et `ck_email_verifications_expiration_apres_envoi` |
| Repository | `app/repositories/verifications.py`, `app/repositories/users.py` | `par_compte`, `enregistrer` (remplace le code, remet `attempts` à 0), `compter_tentative`, `supprimer` ; `users.par_email_pour_maj` (`SELECT … FOR UPDATE` sur le compte : sérialise les vérifications et renvois concurrents), `marquer_verifie` |
| Service | `app/services/verification.py`, `app/services/accounts.py` | `demarrer` (à l'inscription ; échec SMTP → avertissement avec l'identifiant seul, ligne supprimée) ; `verifier` (compte absent → incorrect ; déjà vérifié ; 5 tentatives ; expiré au-delà de 10 min ; juste → compte vérifié, ligne supprimée ; faux → +1) ; `renvoyer` (rien pour une adresse inconnue ou vérifiée ; `RenvoiTropRapide` avant 60 s ; sinon nouveau code). `accounts.exiger_verifie` → `CompteNonVerifie`. Code tiré par `secrets.randbelow`, jamais journalisé |
| Envoi | `app/courriel.py` | `envoyer_code` : `smtplib` (bibliothèque standard), STARTTLS et identifiants selon la configuration, délai de 2 s par opération SMTP (le frontend attend 15 s pour l'inscription et le renvoi) ; identifiants refusés sans STARTTLS ; toute erreur SMTP ou réseau → `EnvoiImpossible`, au message fixe |
| Dépendances | `app/dependencies.py` | `get_current_user` répond **403** `{"detail":"Adresse e-mail non vérifiée"}` pour un compte non vérifié (le 401 est inchangé) ; `Maintenant` (horloge injectée, remplacée dans les tests) |
| Router | `app/routers/verification.py`, `app/routers/auth.py` | `POST /email-verifications` : 204, 400 **renvoyé** (et non levé) pour que la tentative comptée soit validée par `session_scope`, 409, 422. `POST /verification-codes` : 202 (corps identique pour toute adresse), 429 + `Retry-After`, 503 si l'envoi échoue. `POST /auth/login` : 403 pour un compte non vérifié, après un mot de passe juste |
| Configuration | `app/config.py`, `app/check_config.py` | `SMTP_HOST`, `SMTP_FROM` (requis), `SMTP_PORT` (587), `SMTP_STARTTLS` (vrai), `SMTP_USERNAME`/`SMTP_PASSWORD` (ensemble ou pas du tout), vérifiés au démarrage |
| Migration | `alembic/versions/0006_verification_email.py` | Ajoute la colonne, **marque vérifiés les comptes existants**, crée la table ; retour arrière : table puis colonne |

Tests : la vraie connexion SMTP est interdite par `conftest.py` (`SMTPInterdit`) ; la fixture `courriels` capture les envois, sauf dans `test_courriel.py` (faux serveur SMTP local).

## Notifications par e-mail (EVOL-002)

Décision : [ADR-011](../adr/ADR-011-outbox-notifications.md) ; fiche : [EVOL-002](../features/EVOL-002-notifications-email.md).

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/email_outbox.py` | table `email_outbox` : `id`, `kind` (`confirmation_emprunteur`, `confirmation_proprietaire`), `reservation_id` (FK), `status` (`en_attente`, `envoye`, `abandonne`), `attempts` (0 à 5), `next_attempt_at`, `lease_until` (bail), `sent_at`, `created_at`. CHECK `ck_email_outbox_type_connu`, `_statut_connu`, `_essais_bornes`, `_date_si_envoye`, `_bail_si_en_attente` ; UNIQUE `uq_email_outbox_reservation_id` (`reservation_id`, `kind`) ; index partiel `ix_email_outbox_dues` (lignes en attente) |
| Repository | `app/repositories/outbox.py` | `ajouter` ; `prendre` (`FOR UPDATE OF email_outbox SKIP LOCKED`, sans jointure, puis `attempts + 1` et bail) ; `abandonner_baux_epuises` ; `marquer_envoye`, `replanifier`, `abandonner`, gardés par `id + attempts + status` ; `contexte` (une requête, sans verrou) |
| Service | `app/services/notifications.py`, `app/services/reservations.py` | `prevoir_confirmation`, appelé par `reserver` dans la transaction de la réservation ; `prendre` (bail de 60 s), `rediger` (texte construit à l'envoi), `enregistrer_succes`, `enregistrer_echec` (1, 5, 15, 60 min ; abandon au 5e échec, `WARNING` avec l'identifiant seul) |
| Infrastructure | `app/reprise_outbox.py`, `app/main.py`, `app/courriel.py` | `traiter_dus` : pour chaque ligne, transactions courtes par `session_scope` (prendre → rédiger → envoi SMTP hors transaction → enregistrer) ; toute exception de rédaction ou d'envoi compte comme un échec. `TacheDeReprise` : fil démon démarré par le `lifespan` (passage au démarrage puis toutes les `OUTBOX_POLL_SECONDS`), arrêt borné à 15 s. `courriel.envoyer_message` partage la connexion SMTP d'`envoyer_code` |
| Configuration | `app/config.py`, `app/check_config.py` | `ReglagesOutbox` : `OUTBOX_ENABLED` (vrai), `OUTBOX_POLL_SECONDS` (10, de 1 à 3600) ; seule classe lue par le `lifespan`, `Settings` en hérite |
| Migration | `alembic/versions/0007_email_outbox.py` | crée la table ; retour arrière : la supprime (notifications en attente perdues, réservations intactes) |

Tests : `OUTBOX_ENABLED=false` dans la suite ; la fixture `messages` capture `courriel.envoyer_message`. La concurrence (bail, garde, `SKIP LOCKED`, absence de blocage avec une réservation en cours) est testée avec deux sessions réelles et `lock_timeout`.

## Photos des annonces (EVOL-003)

Décision : [ADR-012](../adr/ADR-012-photos-annonces.md) ; fiche : [EVOL-003](../features/EVOL-003-photos-annonces.md).

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/item_photo.py` | table `item_photos` : `item_id` (clé primaire `pk_item_photos` et clé étrangère `fk_item_photos_item_id_items`, `ON DELETE CASCADE`), `content` (`BYTEA`), `media_type`, `width`, `height`, `updated_at`. CHECK `ck_item_photos_type_accepte`, `_taille_bornee` (`octet_length` de 1 à 2 097 152), `_dimensions_bornees` (1 à 1 600). `Item.has_photo` : `column_property` `EXISTS`, calculée dans la requête de l'annonce ou de la recherche (pas de N+1) |
| Infrastructure | `app/images.py`, `app/limites_photo.py` | `normaliser(octets)` → `ImageNormalisee` ou `ImageInvalide`, `ImageDimensionsRefusees`, `ImageTropVolumineuse`, `ServiceOccupe` : lecteurs JPEG/PNG/WebP seuls, dimensions de l'en-tête avant décodage, sémaphore de 2 décodages (attente bornée à 10 s), image neuve sans métadonnées, ré-encodage, 1 600 px au plus. `limites_photo.py` : constantes partagées, sans dépendance (le modèle n'importe pas Pillow) |
| Repository | `app/repositories/items.py` | `enregistrer_photo` (`INSERT … ON CONFLICT (item_id) DO UPDATE` : deux envois simultanés se suivent sans violation de clé), `photo`, `supprimer_photo` |
| Service | `app/services/items.py` | `definir_photo` (404, puis 403 **avant** tout décodage, puis `images.normaliser`, exceptions traduites en exceptions du service), `supprimer_photo`, `lire_photo` |
| Router | `app/routers/items.py` | `PUT` (204), `DELETE` (204) et `GET /items/{item_id}/photo`. Dépendance `corps_de_la_photo` : type annoncé (415), `Content-Length` (413 sans lecture), lecture par morceaux arrêtée à 2 097 153 octets (413). `JetonValide` (jeton décodé **sans base**) déclaré avant le corps, `CompteCourant` après : 401 d'abord, et aucune connexion prise pendant la réception (revue du code, I1). 503 `Service occupé…` si le décodage attend plus de 10 s |
| Schémas | `app/schemas/items.py` | `ItemRead.has_photo` (booléen) |
| Migration | `alembic/versions/0008_item_photos.py` | crée la table ; retour arrière : la supprime (photos perdues, annonces intactes) |

## Photo de profil (EVOL-004)

Décision : [ADR-012](../adr/ADR-012-photos-annonces.md) (complément EVOL-004) ; fiche : [EVOL-004](../features/EVOL-004-photo-de-profil.md). Même traitement que les photos d'annonces, mêmes limites et même sémaphore.

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/user_avatar.py` | table `user_avatars` : `user_id` (clé primaire `pk_user_avatars`, clé étrangère `fk_user_avatars_user_id_users`, `ON DELETE CASCADE`), mêmes colonnes et CHECK (`ck_user_avatars_*`) que `item_photos`. `User.has_avatar` : `column_property` `EXISTS` **différée** (calculée seulement quand elle est lue) |
| Partagé | `app/services/photos.py`, `app/routers/photos_communs.py` | `photos.normaliser` (appel d'`images.normaliser` et traduction des exceptions, utilisé aussi par `services/items.py`) ; lecture bornée du corps, corps d'erreur, `refus_d_image_en_http`, `reponse_image(…, cache)` (aucun `APIRouter`) |
| Repository | `app/repositories/avatars.py` | `enregistrer` (`ON CONFLICT (user_id) DO UPDATE`), `lire`, `supprimer` |
| Service | `app/services/avatars.py` | `definir`, `supprimer` (`PhotoIntrouvable`), `lire` : le compte vient toujours du router (compte du jeton) |
| Router | `app/routers/users.py` | `PUT` (204), `DELETE` (204), `GET /users/me/avatar` (`no-store`) ; même ordre que pour l'annonce (`JetonValide`, corps, puis `CompteCourant`) ; 403 pour un compte non vérifié |
| Schémas | `app/schemas/users.py` | `UserRead.has_avatar` (booléen) |
| Migration | `alembic/versions/0009_user_avatars.py` | crée la table ; retour arrière : la supprime (photos de profil perdues, comptes intacts) |

## Objets à prêter (FEATURE-002)

Parcours et statuts : [user-flows/publier-du-materiel.md](../user-flows/publier-du-materiel.md).

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/item.py` | table `items` : `id` (BIGINT, identité), `owner_id` (BIGINT, clé étrangère `fk_items_owner_id_users` vers `users.id`, sans cascade, indexée par `ix_items_owner_id`), `title` (`VARCHAR(100)`), `description` (texte), `created_at` (fixée par la base) ; tout est `NOT NULL`. CHECK `ck_items_title_non_vide` et `ck_items_description_non_vide` (`~ '[^[:space:]]'` : au moins un caractère qui n'est ni espace, ni tabulation, ni saut de ligne ; `btrim` n'aurait retiré que l'espace U+0020, revue du plan I1) et `ck_items_description_longueur` (`char_length(description) <= 2000`) |
| Repository | `app/repositories/items.py` | `creer` (`add` puis `flush()` pour obtenir `id` et `created_at`) ; `par_id`. Aucune exception traduite : une saisie acceptée par le schéma ne peut violer aucune contrainte, donc une `IntegrityError` serait une erreur de programmation et reste une 500 |
| Service | `app/services/items.py` | `publier(session, proprietaire_id, titre, description)` : le propriétaire est un paramètre fourni par le router (compte du jeton) ; `obtenir` → objet ou `None` |
| Router | `app/routers/items.py` | `POST /items` (201) et `GET /items/{item_id}` (200, 404 `{"detail":"Objet introuvable"}`), tous deux derrière `CompteCourant` (401 sinon). Identifiant de chemin borné à 1..2⁶³−1 (422 au-delà, jamais 500) |
| Schémas | `app/schemas/items.py` | `ItemCreate` en `extra="forbid"` (un `owner_id` envoyé donne 422) ; titre 1-100 et description 1-2000 caractères **après retrait des espaces de bord**, caractère NUL refusé (sinon `DataError` de psycopg → 500 : revue du plan C1). `ItemRead` : `id`, `owner_id`, `title`, `description`, `created_at` (pas l'e-mail du propriétaire, D4) |

**Recherche (FEATURE-003)** — parcours : [user-flows/rechercher-du-materiel.md](../user-flows/rechercher-du-materiel.md). Aucune migration.

| Couche | Contenu |
|---|---|
| Repository `rechercher` | une seule requête : `title` ou `description` `icontains(texte, autoescape=True)` (`ILIKE` avec paramètre lié ; `%` et `_` échappés, donc littéraux), tri `created_at DESC, id DESC` (l'`id` départage deux dates égales : ordre stable entre deux pages), `LIMIT`/`OFFSET` |
| Service `rechercher` | texte absent ou vide → aucun filtre. Porte la règle D1 : « disponible » = toute annonce publiée, tant que les réservations n'existent pas |
| Router `GET /items` | `q` (type `MotCle`), `limit` 1-50 (20 par défaut), `offset` 0-10 000 ; `response_model=list[ItemRead]` ; derrière `CompteCourant` ; 200 même pour une liste vide |
| Schéma `MotCle` | espaces de bord retirés **avant** la mesure, 100 caractères au plus, NUL refusé (sinon 500) |

Les tests du tri insèrent des `created_at` explicites : `now()` vaut l'heure de **début de transaction**, et des objets créés dans une même transaction auraient la même date (revue du plan F3, I1).

Les bornes 100 et 2 000 sont définies une seule fois (`TITRE_LONGUEUR_MAX`, `DESCRIPTION_LONGUEUR_MAX` dans `app/models/item.py`) et reprises par le schéma ; la migration 0003 les recopie en dur, comme toute migration figée.

## Réservations (FEATURE-004)

Parcours et statuts : [user-flows/reserver-du-materiel.md](../user-flows/reserver-du-materiel.md).

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/reservation.py` | table `reservations` : `id`, `item_id` (FK `items`), `borrower_id` (FK `users`, indexé), `start_date`, `end_date` (DATE, jours **inclus**), `created_at` ; tout `NOT NULL`. CHECK `ck_reservations_periode_ordonnee` ; contrainte d'exclusion `excl_reservations_creneau` `(item_id WITH =, daterange(start_date, end_date, '[]') WITH &&)` USING gist, qui exige l'extension `btree_gist` et dont l'index sert aussi la lecture des périodes d'un objet |
| Repository | `app/repositories/reservations.py` | `creer` dans un point de sauvegarde ; seule la violation de `excl_reservations_creneau` (23P01) devient `CreneauDejaPris` ; `periodes_non_terminees` (`end_date >= jour`, tri par début). FEATURE-005 : `emprunts_de` et `prets_de`, **une requête** chacune, avec jointures sur `items` et sur le compte de l'autre partie (alias de `users`) |
| Service | `app/services/reservations.py` | `reserver` : objet absent → `ObjetIntrouvable` ; propriétaire → `PropreObjet` ; début avant aujourd'hui → `DateDansLePasse` ; conflit → `CreneauIndisponible`. `aujourd_hui()` : date à `Europe/Paris`. FEATURE-005 : `statut` (fonction pure : à venir, en cours, terminée) ; `emprunts` et `prets` ajoutent le statut et font l'ordre D5, qui dépend du jour |
| Dépendance | `app/dependencies.py` | `Aujourdhui` (`get_aujourd_hui`) : la date du jour, fixée par `dependency_overrides` dans les tests de l'API |
| Router | `app/routers/reservations.py` | `POST /reservations` (201, 403, 404, 409, 422) ; `GET /items/{item_id}/reservations` (`list[PeriodeRead]`, sans emprunteur) ; EVOL-005 : `GET /items/{item_id}/suggestions` (`list[PeriodeRead]` : plages libres de J à J+59, 5 au plus, calculées par la fonction pure `plages_libres` du service ; 401, 404, 422) ; FEATURE-005 : `GET /users/me/borrowings` et `GET /users/me/loans` (200, 401), compte courant uniquement |
| Schémas | `app/schemas/reservations.py` | `ReservationCreate` (`extra="forbid"`, `item_id` 1..2⁶³−1, fin ≥ début) ; `ReservationRead` ; `PeriodeRead` ; FEATURE-005 : `EmpruntRead` (`owner_email`) et `PretRead` (`borrower_email`), `status` typé `Literal` |

**Historique (FEATURE-005) :** aucune migration. Index utilisés : `ix_reservations_borrower_id` (emprunts), `ix_items_owner_id` (prêts), l'index GiST de la contrainte d'exclusion (jointure par `item_id`). La lecture en une seule requête est vérifiée par `test_une_seule_requete_par_liste`. Parcours : [user-flows/historique-des-prets.md](../user-flows/historique-des-prets.md).

## Avis (FEATURE-006)

Parcours : [user-flows/laisser-un-avis.md](../user-flows/laisser-un-avis.md). Migration **0005** (additive).

| Couche | Fichier | Contenu |
|---|---|---|
| Model | `app/models/review.py` | table `reviews` : `id`, `reservation_id` (FK `reservations`, **UNIQUE** `uq_reviews_reservation_id` : un avis par emprunt), `rating` SMALLINT, `comment` TEXT nullable, `created_at`. CHECK `ck_reviews_note_bornee` (1 à 5) et `ck_reviews_commentaire_valide` (NULL, ou un caractère visible et 1 000 caractères au plus). **Ni auteur ni objet stockés** (D5) : ils se déduisent de la réservation |
| Repository | `app/repositories/reviews.py` | `creer` dans un point de sauvegarde ; seule la violation de l'UNIQUE devient `AvisDejaPris`. `de_l_objet` : une requête `reviews JOIN reservations WHERE item_id`, tri `created_at DESC, id DESC` |
| Repository | `app/repositories/reservations.py` | `par_id` ; `emprunts_de` gagne une jointure **externe** sur `reviews` (toujours une requête) et renvoie des `LigneEmprunt` (`avis_depose`) ; `prets_de` inchangé |
| Service | `app/services/reviews.py` | `deposer` : réservation absente → `ReservationIntrouvable` ; pas l'emprunteur → `PasVotreEmprunt` ; statut ≠ terminée → `EmpruntNonTermine` ; doublon (UNIQUE) → `AvisDejaDepose`. `moyenne` : au dixième, moitié vers le haut (`Decimal`). `avis_de_l_objet` : `ObjetIntrouvable` si l'objet manque |
| Service | `app/services/reservations.py` | `EntreeEmprunt` : `has_review`, `can_review` (terminé et sans avis) |
| Router | `app/routers/reviews.py` | `POST /reviews` (201, 401, 403, 404, 409, 422) ; `GET /items/{item_id}/reviews` (200, 401, 404, 422) |
| Schémas | `app/schemas/reviews.py` | `ReviewCreate` (`extra="forbid"`, note entier **strict** 1..5, commentaire rogné puis 1..1 000, NUL refusé) ; `ReviewRead` (avec l'`item_id` de la réservation) ; `AvisPublicRead` (sans identité) ; `AvisObjetRead` (`count`, `average`, `reviews`) |

**Limite :** la règle « emprunt terminé » dépend du jour et n'est vérifiée que par le service ; les autres invariants sont en base. **Concurrence :** deux dépôts simultanés pour un même emprunt : l'UNIQUE fait échouer le second (409).

**Concurrence :** la contrainte n'est pas différée ; une seconde transaction qui demande un jour déjà pris par une transaction en cours attend sa fin, puis reçoit 23P01 → 409. Vérifié par `test_reservations_simultanees_une_seule_reussit`.

## Modèles et migrations

- `app/models/__init__.py` : `Base`, avec une convention de nommage des contraintes (`uq_<table>_<colonne>`, `fk_…`, `ck_…`, `pk_<table>`). Les `downgrade()` peuvent ainsi supprimer une contrainte par son nom.
- `backend/alembic/` : `env.py` cible `Base.metadata` et lit l'URL de la configuration. La migration `0001_baseline` est vide.
- **`0002_users`** (FEATURE-001, écrite à la main) : crée `users` puis l'index `uq_users_email_lower`. **Son `downgrade()` supprime la table et tous les comptes** : il est destructif. Il n'est exécuté que sur la base de test, par `test_migration_0002_aller_retour`. `test_modele_et_migration_concordent` vérifie que le modèle et les migrations décrivent le même schéma.
- **`0003_items`** (FEATURE-002, écrite à la main) : crée `items`, sa clé étrangère, ses trois CHECK et l'index `ix_items_owner_id`. Elle ne modifie pas `users`. **Son `downgrade()` supprime la table et toutes les annonces** : il n'est exécuté que sur la base de test (`test_migration_0003_aller_retour`) et sur le clone de vérification. `compare_metadata` ne compare pas les CHECK : leurs noms sont vérifiés par `test_noms_des_contraintes_check`.
- **`0004_reservations`** (FEATURE-004, écrite à la main) : `CREATE EXTENSION IF NOT EXISTS btree_gist`, puis la table `reservations`, ses contraintes et l'index `ix_reservations_borrower_id`. **Son `downgrade()` supprime la table et toutes les réservations** ; il laisse l'extension. Exécuté seulement sur la base de test (`test_migration_0004_aller_retour`) et sur un clone. La définition réelle de la contrainte d'exclusion est vérifiée par `test_definition_de_la_contrainte_d_exclusion`.
- **`0007_email_outbox`** (EVOL-002, écrite à la main) : crée `email_outbox`. Son `downgrade()` supprime la table (notifications en attente perdues, jamais les réservations) ; exécuté seulement sur la base de test (`test_migration_0007_aller_retour`) et sur la pile isolée.
- **`0008_item_photos`** (EVOL-003, écrite à la main) : crée `item_photos`. Son `downgrade()` supprime la table et toutes les photos, jamais les annonces ; exécuté seulement sur la base de test (`test_migration_0008_aller_retour`) et sur la pile isolée.
- **`0009_user_avatars`** (EVOL-004, écrite à la main) : crée `user_avatars`. Son `downgrade()` supprime la table et toutes les photos de profil, jamais les comptes ; exécuté seulement sur la base de test (`test_migration_0009_aller_retour`) et sur la pile isolée.
- Les migrations sont appliquées **uniquement au démarrage du serveur** (ADR-004, D7). La procédure de création est dans le runbook.

## Tests et base de test

| Mécanisme | Où | Rôle |
|---|---|---|
| Base `<POSTGRES_DB>_test` | `db/init/01-create-test-db.sql` | Créée au premier démarrage d'un volume neuf |
| Garde-fou | `tests/db_guard.py`, `pytest_configure` du conftest | Refuse une base qui ne finit pas par `_test` ou qui est celle de l'application ; arrêt avant le premier test |
| Redirection | conftest | `DATABASE_URL` est remplacée par l'URL de test dans le processus pytest : l'application testée suit son chemin normal |
| Double vérification | fixture `engine`, `alembic_config_pour` | Le garde-fou est repassé sur l'engine réel et avant toute opération Alembic |
| Migration de la base de test | fixture de session autouse | `upgrade head` avant le premier test |
| Garde-fou avant toute requête | fixture `client` | Dépend de `engine` : le garde-fou est repassé avant qu'une requête de test touche la base (S3b) |
| Base injoignable réelle | fixtures `engine_injoignable` (conftest) et `base_injoignable` (conftest pour les routes de FEATURE-001 ; une variante locale dans `test_health.py`) | `creer_engine` vers `127.0.0.1:1` (port fermé : refus réel, immédiat, sans DNS) ; `dependency_overrides[get_db]` reçoit une **fonction génératrice** `yield from session_scope(...)`, retirée par `pop(get_db, None)` |
| Remise à zéro entre tests | fixture `base_vide` (conftest, FEATURE-001, T7) | non `autouse` : les fixtures `client`, `session` et `compte` en dépendent. Après le test, `TRUNCATE … RESTART IDENTITY CASCADE` des tables de `Base.metadata` présentes en base, noms quotés par le dialecte |
| Compte et jeton de test | fixtures `compte` et `jeton` (conftest) | un compte inscrit par le service, puis un jeton `create_access_token(str(id))` |
