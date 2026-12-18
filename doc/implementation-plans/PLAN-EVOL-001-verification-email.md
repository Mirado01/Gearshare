# PLAN-EVOL-001 — Vérification de l'adresse e-mail par code

- **Statut :** rédigé par l'agent le 2026-12-18, exécuté sans arrêt intermédiaire (autorisation de l'équipe du 2026-12-18). Critique du `reviewer` : [PLAN-EVOL-001-review](../reviews/PLAN-EVOL-001-review.md). Les 11 remarques (C1, I1 à I4, m1 à m6) sont intégrées et marquées [revue, …].
- **Fiche :** [EVOL-001](../features/EVOL-001-verification-email.md).
- **Branche :** `feature/evol-001-verification-email` (depuis `main` `7e13480`).
- **Dépendances :** aucune bibliothèque Python ajoutée (`smtplib`, `email.message` et `secrets` font partie de la bibliothèque standard). Une seule image ajoutée : `axllent/mailpit:v1.35.1`, version constatée par `docker run axllent/mailpit:latest version` le 2026-12-18.
- **Cours :**
  - séance 6, § 7.6, p. 12 : découpage du bas vers le haut ;
  - séance 4, p. 9 : configuration par l'environnement ;
  - séance 5, p. 10-11 : authentification et autorisation.

## Avancement (2026-12-18)

| Étape | Commit | Vérification |
|---|---|---|
| 1. Migration 0006 et modèles | `6dd89a0` | suite backend `453 passed` |
| 2. Configuration SMTP et envoi | `6c6d3e2` | fichiers ciblés `47 passed` |
| 3. Service de vérification | `4776317` | `test_verification_service.py` 22 tests verts ; suite `493 passed, 1 error` (échec intermittent `iat` antérieur, voir le journal) |
| 4. Routes et contrôle d'accès | `d77dce5` | `test_api_verification.py` 36 tests verts ; 3 doubles de `test_api_erreurs.py` adaptés à la nouvelle signature (`32 passed`) |
| 5. Mailpit | `380cc76` | `docker compose config --quiet` ; inscription réelle → message reçu dans Mailpit |
| 6. Client frontend | `3831a50` | suite frontend `444 passed` |
| 7. Pages | `8447db5` | suite frontend `462 passed` |
| 8. Documentation, vérification de bout en bout | ce commit | parcours réel sur la pile isolée (journal) |

Écarts au plan :
- `backend/tests/test_api_erreurs.py` : signature du double de `accounts.inscrire` élargie (`maintenant=None`). Ce fichier n'était pas listé dans le plan ; aucune assertion n'a changé.
- `backend/tests/test_users_table.py` : l'assertion sur les colonnes accepte la nouvelle colonne nullable `email_verified_at` (étape 1).

## Choix techniques secondaires (agent)

- **T1 — Temps.** Le service reçoit `maintenant` (datetime UTC) en paramètre. La couche HTTP l'obtient par une dépendance `get_maintenant` (`Maintenant`), que les tests remplacent : aucun test ne dépend de l'horloge ni ne dort.
- **T2 — Verrouillage.** La vérification et le renvoi verrouillent la ligne **du compte** (`SELECT … FOR UPDATE`), qui existe toujours, puis lisent la ligne de vérification. Deux requêtes simultanées pour la même adresse sont ainsi traitées l'une après l'autre (AC-14 ; renvoi : AC-9).
- **T3 — Échec d'envoi.**
  - `courriel.envoyer_code(destinataire, code)` lève `EnvoiImpossible` (exceptions `smtplib.SMTPException` et `OSError`, y compris le délai dépassé).
  - **Inscription :** le service l'intercepte, journalise `WARNING` « envoi du code de vérification impossible (compte %d) », **supprime la ligne de vérification** et le compte est validé. Un compte non vérifié **sans ligne** peut redemander un code immédiatement, sans délai de 60 s [revue, I2].
  - **Renvoi :** le service la laisse remonter ; le router répond 503, et l'exception passe par `session_scope`, qui **annule** la transaction : l'ancien code et `sent_at` restent intacts (AC-10).
  - L'envoi a lieu **avant** le commit. Si le commit échoue ensuite, un e-mail aura été envoyé pour rien. Ce risque est accepté : l'étudiant redemande un code.
- **T4 — Faux expéditeur en test.** Une fixture autouse remplace `app.courriel.envoyer_code` par une capture (`courriels`, liste de `(destinataire, code)`). Le service appelle toujours `courriel.envoyer_code(...)` après `from app import courriel`, jamais un nom importé directement. En test, `SMTP_HOST=smtp-interdit.invalid`, et `smtplib.SMTP` est remplacé par un objet qui fait échouer le test s'il est appelé, sauf dans `test_courriel.py` [revue, m2]. Le vrai module est testé à part, avec un faux `smtplib.SMTP` (hôte, port, STARTTLS, authentification, en-têtes, corps).
- **T5 — Comparaison du code.** Elle passe par `verify_password(code, code_hash)`, la primitive S5 qui est à temps constant. Le code est validé par le schéma, avec le motif `^[0-9]{6}$` (chiffres ASCII seulement : `\d` accepterait d'autres chiffres Unicode).
- **T6 — Sémantique des tentatives** (AC-3, AC-4), une fois le compte verrouillé, dans cet ordre :
  1. compte absent, ou sans ligne de vérification alors qu'il n'est pas vérifié → 400 « Code incorrect » ;
  2. compte vérifié → 409 ;
  3. `attempts ≥ 5` → 400 « Trop de tentatives » ;
  4. `maintenant > expires_at` → 400 « Code expiré » ;
  5. code juste → vérifié, ligne supprimée ;
  6. sinon, `attempts += 1` : si `attempts == 5`, 400 « Trop de tentatives », sinon 400 « Code incorrect ».
  - L'incrément doit être **validé** malgré la réponse 400. Le service ne lève donc pas d'exception, qui annulerait la transaction : il **renvoie** un résultat (`Verification.REUSSIE`, `.INCORRECT`, `.TROP_DE_TENTATIVES`, `.EXPIREE`, `.DEJA_VERIFIEE`).
  - Le router **renvoie** une `JSONResponse(400, …)` et **ne lève jamais** `HTTPException` pour ces refus. `session_scope` annule en effet la transaction sur toute exception, y compris `HTTPException` (`test_db.py`), ce qui effacerait la tentative comptée [revue, C1].
- **T7 — Contrôle d'accès.**
  - `accounts.exiger_verifie(compte)` lève `CompteNonVerifie`.
  - `get_current_user` l'appelle et répond 403 (corps fixe), sans `WWW-Authenticate`.
  - `accounts.authentifier` lève `CompteNonVerifie` **après** la vérification du mot de passe ; `/auth/login` le traduit en 403.
- **T8 — Frontend.**
  - `_envoyer` du client lève `CompteNonVerifie` si un 403 a exactement le corps `{"detail":"Adresse e-mail non vérifiée"}`.
  - Il ne la lève **que pour une requête authentifiée** (en-tête `Authorization`). `se_connecter` traite elle-même le 403 de `/auth/login` en `Refus.NON_VERIFIE`, pour pouvoir poser le cookie de préremplissage [revue, I3].
  - `renvoyer_code` reconnaît le 503 de l'envoi par égalité exacte de son corps : il donne `Refus.ENVOI_IMPOSSIBLE`, tandis qu'un 503 « Service indisponible » reste `BackendIndisponible` [revue, I3].
  - Un gestionnaire dans `main.py` répond 303 `/verification?non_verifie=1` et efface la session.
  - La connexion traite ce cas avant les autres.
  - Le cookie `gearshare_verif_email` (HttpOnly, SameSite=Lax, Secure selon `COOKIE_SECURE`, 30 min) est posé après l'inscription et après ce refus de connexion. Il ne sert qu'à préremplir.
- **T9 — Corps de l'e-mail.**
  - Texte brut en français : « Votre code de vérification GearShare : 123456. Il est valable 10 minutes. Si vous n'êtes pas à l'origine de cette demande, ignorez ce message. »
  - Sujet : « Votre code de vérification GearShare ». Expéditeur : `SMTP_FROM`.

## Étapes

### Étape 1 — Schéma : migration 0006 et modèles

- **Objectif :** la base sait représenter un compte vérifié et un code en attente ; les comptes existants sont vérifiés.
- **Fichiers :**
  - `backend/alembic/versions/0006_verification_email.py` ;
  - `backend/app/models/user.py` (`email_verified_at`) ;
  - `backend/app/models/email_verification.py` (nouveau) ;
  - `backend/app/models/__init__.py` ;
  - `backend/tests/test_email_verifications_table.py` (nouveau) ;
  - `backend/tests/test_migrations.py` (cas de 0006).
- **Tests d'abord :**
  - `test_modele_et_migration_concordent` (existant, étendu automatiquement) ;
  - `test_comptes_existants_marques_verifies_par_la_migration` (upgrade 0005 → 0006 avec un compte inséré : `email_verified_at` non nul) ;
  - `test_downgrade_0006_puis_upgrade` ;
  - `test_tentatives_bornees_par_check`, avec 6 refusé et −1 refusé ;
  - `test_expiration_apres_envoi_par_check` ;
  - `test_suppression_du_compte_supprime_la_verification` (CASCADE) ;
  - `test_une_seule_verification_par_compte` (PK).
- **AC :** 15.
- **Vérification :** `docker compose run --build --rm backend pytest -v tests/test_email_verifications_table.py tests/test_migrations.py`.

### Étape 2 — Configuration SMTP et module d'envoi

- **Objectif :** le backend sait envoyer un code par SMTP, et une configuration invalide est refusée au démarrage.
- **Fichiers :**
  - `backend/app/config.py` (`smtp_host`, `smtp_port` de 1 à 65535, `smtp_from` validé comme adresse, `smtp_starttls` à vrai par défaut, `smtp_username` et `smtp_password` en `SecretStr`, facultatifs mais **ensemble** ou pas du tout) ;
  - `backend/app/check_config.py` (motifs) ;
  - `backend/app/courriel.py` (nouveau) ;
  - `backend/tests/conftest.py` (variables de test, fixture autouse `courriels`) ;
  - `backend/tests/test_courriel.py` (nouveau) ;
  - `backend/tests/test_config.py`.
- **Tests d'abord :**
  - `test_envoi_par_smtp_avec_starttls_et_authentification` ;
  - `test_envoi_sans_starttls_ni_authentification` (Mailpit) ;
  - `test_message_contient_le_code_et_la_duree` ;
  - `test_erreur_smtp_ou_reseau_devient_envoi_impossible`, paramétré : `SMTPException`, `OSError`, `TimeoutError` ;
  - `test_envoi_impossible_ne_contient_pas_le_code` ;
  - `test_config_smtp_obligatoire_et_bornee`, paramétré : hôte absent, port 0, port 70000, expéditeur invalide, identifiant sans mot de passe ;
  - `test_check_config_smtp_sans_valeur`.
- **AC :** 10 (partie envoi), 22 (configuration).
- **Vérification :** pytest sur ces trois fichiers.

### Étape 3 — Service de vérification et adaptation des tests existants

- **Objectif :** l'inscription crée un compte non vérifié et envoie un code ; le service vérifie et renvoie selon les règles ; la connexion d'un non vérifié est refusée par le service.
- **Fichiers :**
  - `backend/app/repositories/users.py` (`par_email_pour_maj`, `marquer_verifie`) ;
  - `backend/app/repositories/verifications.py` (nouveau) ;
  - `backend/app/services/verification.py` (nouveau) ;
  - `backend/app/services/accounts.py` (`inscrire(…, maintenant=None)` démarre la vérification ; `authentifier` ; `exiger_verifie`) ;
  - `backend/app/services/exceptions.py` (`CompteNonVerifie`, `RenvoiTropRapide`) ;
  - `backend/tests/comptes.py` (nouveau : `inscrire_verifie`) ;
  - `backend/tests/conftest.py` (`compte` vérifié) ;
  - `test_accounts_service.py` : seuls les tests d'**authentification** passent à `inscrire_verifie` ; les tests d'inscription gardent `inscrire` [revue, m1] ;
  - les tests existants qui créent un compte pour l'utiliser ensuite : `accounts.inscrire(` y devient `inscrire_verifie(`. Ce sont `test_items_service.py`, `test_reservations_service.py`, `test_reviews_service.py`, `test_historique_service.py`, `test_api_*.py` (sauf les cas propres à l'inscription) et `test_api_erreurs.py`. **Seul l'appel change, jamais une assertion.**
- **Tests d'abord** (`backend/tests/test_verification_service.py`, nouveau ; temps fixé) :
  - `test_inscription_cree_un_compte_non_verifie_et_envoie_un_code` (AC-1 : un e-mail, 6 chiffres, haché ≠ code, `verify_password` vrai) ;
  - `test_verification_reussie_marque_verifie_et_supprime_le_code` (AC-2) ;
  - `test_code_incorrect_incremente` (AC-3) ;
  - `test_cinquieme_tentative_fausse_bloque_meme_le_bon_code` · `test_cinquieme_tentative_juste_reussit` (AC-4) ;
  - `test_code_expire_refuse` · `test_code_accepte_a_exactement_dix_minutes` (AC-5) ;
  - `test_code_reutilise_deja_verifie` · `test_compte_existant_deja_verifie` (AC-6) ;
  - `test_adresse_inconnue_code_incorrect` (AC-7) ;
  - `test_renvoi_invalide_l_ancien_code_et_remet_a_zero` (AC-8) ;
  - `test_renvoi_adresse_inconnue_ou_verifiee_sans_envoi` (AC-8) ;
  - `test_renvoi_avant_60_s_refuse_avec_delai` · `test_renvoi_a_exactement_60_s_accepte` (AC-9) ;
  - `test_echec_smtp_a_l_inscription_compte_cree_et_journal_sans_code` (AC-10, R2 : `caplog` sans le code ni l'adresse) ;
  - `test_echec_smtp_a_l_inscription_puis_renvoi_immediat` (AC-10 : renvoi **au même instant** → nouvel e-mail) [revue, I2] ;
  - `test_authentifier_non_verifie_leve_compte_non_verifie` · `test_authentifier_mauvais_mot_de_passe_reste_identifiants_invalides` (AC-11) ;
  - `test_tentatives_simultanees_comptees_sans_depasser_cinq` (AC-14) : deux **threads** et deux sessions, sur le modèle de `test_reservations_simultanees_une_seule_reussit`, puis `attempts == 2` [revue, m3].
- **AC :** 1 à 11 et 14 (service).
- **Vérification :** `docker compose run --build --rm backend pytest -v` (suite complète, qui couvre R1).

### Étape 4 — Routes et contrôle d'accès (API)

- **Objectif :** l'API expose la vérification et le renvoi, et ferme toutes les routes protégées au non vérifié.
- **Fichiers :**
  - `backend/app/routers/users.py` (`maintenant: Maintenant` transmis à `inscrire`) [revue, I1] ;
  - `backend/app/routers/verification.py` (nouveau) ;
  - `backend/app/schemas/verification.py` (nouveau : `EmailVerificationCreate {email, code}` et `VerificationCodeCreate {email}`, `extra="forbid"`) ;
  - `backend/app/dependencies.py` (`get_maintenant`, `exiger_verifie` dans `get_current_user`) ;
  - `backend/app/routers/auth.py` (403) ;
  - `backend/app/main.py` ;
  - `backend/tests/test_api_verification.py` (nouveau) ;
  - `backend/tests/test_api_reservations.py` (cas 503 ajoutés au paramétrage existant).
- **Tests d'abord :**
  - `test_parcours_inscription_verification_connexion` (AC-1, AC-2 : POST `/users`, code capturé, 204, puis login 200) ;
  - `test_verification_refus_metier`, paramétré : incorrect, trop de tentatives, expiré, déjà vérifié, adresse inconnue (AC-3 à AC-7) ;
  - `test_tentatives_comptees_en_base_par_http` (AC-3, AC-4) : après un POST faux, `attempts == 1` est lu par une session neuve ; après 5 POST faux, le bon code reçoit 400 « Trop de tentatives » [revue, C1] ;
  - `test_verification_donnees_invalides_422_sans_compter`, paramétré : `12345`, `1234567`, `12a456`, `" 123456"`, `"١٢٣٤٥٦"`, code absent, champ inconnu (AC-13) ;
  - `test_422_ne_recopie_pas_le_code` (AC-13) ;
  - `test_renvoi_202_corps_identique_pour_tous` (AC-8) ;
  - `test_renvoi_trop_rapide_429_retry_after` (AC-9) ;
  - `test_renvoi_echec_smtp_503_ancien_code_valable_et_nouvel_essai_permis` (AC-10) ;
  - `test_login_non_verifie_403_sans_jeton` · `test_login_non_verifie_mauvais_mot_de_passe_401` (AC-11) ;
  - `test_routes_protegees_refusent_le_non_verifie`, paramétré sur `GET /users/me`, `GET /items`, `POST /items`, `GET /items/1`, `GET /items/1/reservations`, `GET /items/1/suggestions`, `POST /reservations`, `GET /users/me/borrowings`, `GET /users/me/loans`, `POST /reviews`, `GET /items/1/reviews` : 403 et rien d'écrit (AC-12) ;
  - `test_jeton_invalide_reste_401` (AC-12) ;
  - `test_base_injoignable_503[POST-/email-verifications]` et `[POST-/verification-codes]` (AC-16).
- **AC :** 1 à 13, 16.
- **Vérification :** suite complète du backend.

### Étape 5 — Mailpit et configuration Compose

- **Objectif :** `docker compose up` démarre Mailpit, et le backend y envoie ses codes.
- **Fichiers :** `docker-compose.yml` (service `mailpit`, variables `SMTP_*` du backend avec des valeurs par défaut qui visent Mailpit, dont `SMTP_STARTTLS` à `false`) ; `.env.example` (`SMTP_STARTTLS=false` écrit explicitement) [revue, m5].
- **Vérification (commandes réelles, sortie collée dans le journal) :** `docker compose config --quiet` ; démarrage d'une pile isolée ; `docker compose ps` ; inscription par l'API, puis lecture du message dans Mailpit (`GET /api/v1/messages`).
- **AC :** 22.

### Étape 6 — Client frontend et traitement central

- **Objectif :** le frontend sait appeler la vérification et le renvoi, et réagit partout au 403 « non vérifié ».
- **Fichiers :** `frontend/app/api_client.py` (`verifier_email`, `renvoyer_code`, `CompteNonVerifie`) ; `frontend/app/main.py` (gestionnaire) ; `frontend/tests/test_api_client_verification.py` (nouveau).
- **Tests d'abord :**
  - `test_verifier_email_204_et_refus`, paramétré : 400 ×3 corps, 409, 422, autre 400 ;
  - `test_renvoyer_code_202_429_503` : le 503 d'envoi donne `Refus.ENVOI_IMPOSSIBLE`, le 503 « Service indisponible » reste `BackendIndisponible` ;
  - `test_se_connecter_403_non_verifie_est_un_refus` ;
  - `test_403_non_verifie_leve_compte_non_verifie_partout`, paramétré sur `lire_profil`, `rechercher` et `reserver` ;
  - `test_autre_403_inchange` (le 403 « propre objet » reste un refus normal) ;
  - `test_gestionnaire_redirige_et_efface_la_session` (AC-20).
- **AC :** 18 à 20 (client).
- **Vérification :** pytest sur ces fichiers.

### Étape 7 — Pages : inscription, vérification, connexion

- **Objectif :** le parcours complet est utilisable dans le navigateur.
- **Fichiers :**
  - `frontend/app/pages_verification.py` (nouveau) ;
  - `frontend/app/pages_comptes.py` (redirection après l'inscription, 403 à la connexion, message `verifie=1`) ;
  - `frontend/app/session.py` (cookie de préremplissage) ;
  - `frontend/app/templates/verification.html` (nouveau) ;
  - `frontend/app/templates/connexion.html` ;
  - `frontend/app/main.py` (router) ;
  - `frontend/tests/test_verification.py` (nouveau) ;
  - `frontend/tests/test_inscription.py` : la redirection attendue après l'inscription change (`/connexion?inscrit=1` → `/verification`). C'est **le seul changement d'assertion existante**, imposé par AC-17.
- **Tests d'abord :**
  - `test_inscription_redirige_vers_la_verification_avec_cookie` (AC-17 : cookie HttpOnly, adresse absente de l'URL) ;
  - `test_page_verification_preremplie` ;
  - `test_verification_reussie_redirige_vers_la_connexion` (cookie de préremplissage effacé) [revue, m6] ;
  - `test_verification_refus_messages`, paramétré (AC-18) ;
  - `test_code_jamais_reaffiche` ;
  - `test_renvoi_messages`, paramétré : 202, 429, 503 ;
  - `test_connexion_non_verifie_redirige_sans_session` (AC-19) ;
  - `test_csrf_verification_et_renvoi`, paramétré (AC-21).
- **AC :** 17 à 21.
- **Vérification :** suite complète du frontend.

### Étape 8 — Documentation et vérification de bout en bout

- **Fichiers :**
  - [ADR-010](../adr/ADR-010-verification-email.md) (nouveau) ;
  - `doc/features/FEATURE-001-gerer-son-compte.md` (révision marquée de § 5) ;
  - `doc/architecture/architecture.md` et `backend-donnees.md` ;
  - `doc/user-flows/gerer-son-compte.md` ;
  - `doc/runbook.md` (Mailpit, `SMTP_*`, dépannage) ;
  - `doc/README.md` (index) ;
  - le journal.
  - `CLAUDE.md` n'est pas modifié : les commandes ne changent pas.
- **Vérification de bout en bout :** pile isolée `-p gearshare-verif` (ports distincts) :
  - inscription par le site ;
  - code lu dans Mailpit ;
  - code faux, puis code juste ;
  - connexion ;
  - page protégée ;
  - renvoi trop rapide ;
  - ancien code refusé après un renvoi.
  - Migration réelle : `alembic upgrade head`, puis `downgrade 0005`, puis `upgrade head`, sur cette pile uniquement.
  - Pile démontée **par son seul nom de projet** ; `gearshare_pgdata` n'est jamais touché.

## Migration et retour arrière

- **0006 upgrade :**
  - `ADD COLUMN users.email_verified_at TIMESTAMPTZ NULL` ;
  - `UPDATE users SET email_verified_at = now()` (comptes existants vérifiés) ;
  - `CREATE TABLE email_verifications` (AC-15).
- **0006 downgrade :** `DROP TABLE email_verifications`, puis `DROP COLUMN email_verified_at`.
  - Perte : les codes en cours et les dates de vérification.
  - Après un nouvel upgrade, **tous** les comptes, y compris ceux qui n'étaient pas vérifiés, seraient marqués vérifiés. C'est une limite signalée, jugée acceptable pour un retour arrière d'urgence.
- **Rien de destructif** pour les données existantes à l'upgrade.

## Traçabilité AC → tests

- **AC-1** : `test_inscription_cree_un_compte_non_verifie_et_envoie_un_code`, `test_parcours_inscription_verification_connexion`
- **AC-2** : `test_verification_reussie_marque_verifie_et_supprime_le_code`, `test_parcours_inscription_verification_connexion`
- **AC-3** : `test_code_incorrect_incremente`, `test_verification_refus_metier[incorrect]`, `test_tentatives_comptees_en_base_par_http`
- **AC-4** : `test_cinquieme_tentative_fausse_bloque_meme_le_bon_code`, `test_cinquieme_tentative_juste_reussit`, `test_verification_refus_metier[trop_de_tentatives]`, `test_tentatives_comptees_en_base_par_http`
- **AC-5** : `test_code_expire_refuse`, `test_code_accepte_a_exactement_dix_minutes`, `test_verification_refus_metier[expire]`
- **AC-6** : `test_code_reutilise_deja_verifie`, `test_compte_existant_deja_verifie`, `test_verification_refus_metier[deja_verifie]`
- **AC-7** : `test_adresse_inconnue_code_incorrect`, `test_verification_refus_metier[adresse_inconnue]`
- **AC-8** : `test_renvoi_invalide_l_ancien_code_et_remet_a_zero`, `test_renvoi_adresse_inconnue_ou_verifiee_sans_envoi`, `test_renvoi_202_corps_identique_pour_tous`
- **AC-9** : `test_renvoi_avant_60_s_refuse_avec_delai`, `test_renvoi_a_exactement_60_s_accepte`, `test_renvoi_trop_rapide_429_retry_after`
- **AC-10** : `test_echec_smtp_a_l_inscription_compte_cree_et_journal_sans_code`, `test_echec_smtp_a_l_inscription_puis_renvoi_immediat`, `test_renvoi_echec_smtp_503_ancien_code_valable_et_nouvel_essai_permis`, `test_erreur_smtp_ou_reseau_devient_envoi_impossible`
- **AC-11** : `test_authentifier_non_verifie_leve_compte_non_verifie`, `test_authentifier_mauvais_mot_de_passe_reste_identifiants_invalides`, `test_login_non_verifie_403_sans_jeton`, `test_login_non_verifie_mauvais_mot_de_passe_401`
- **AC-12** : `test_routes_protegees_refusent_le_non_verifie`, `test_jeton_invalide_reste_401`
- **AC-13** : `test_verification_donnees_invalides_422_sans_compter`, `test_422_ne_recopie_pas_le_code`
- **AC-14** : `test_tentatives_simultanees_comptees_sans_depasser_cinq`, `test_tentatives_bornees_par_check`
- **AC-15** : `test_comptes_existants_marques_verifies_par_la_migration`, `test_downgrade_0006_puis_upgrade`, `test_expiration_apres_envoi_par_check`, `test_suppression_du_compte_supprime_la_verification`, `test_une_seule_verification_par_compte`, `test_modele_et_migration_concordent`
- **AC-16** : `test_base_injoignable_503[POST-/email-verifications]`, `test_base_injoignable_503[POST-/verification-codes]`
- **AC-17** : `test_inscription_redirige_vers_la_verification_avec_cookie`, `test_page_verification_preremplie`
- **AC-18** : `test_verification_reussie_redirige_vers_la_connexion`, `test_verification_refus_messages`, `test_code_jamais_reaffiche`, `test_renvoi_messages`, `test_verifier_email_204_et_refus`, `test_renvoyer_code_202_429_503`
- **AC-19** : `test_connexion_non_verifie_redirige_sans_session`, `test_se_connecter_403_non_verifie_est_un_refus`
- **AC-20** : `test_403_non_verifie_leve_compte_non_verifie_partout`, `test_gestionnaire_redirige_et_efface_la_session`, `test_autre_403_inchange`
- **AC-21** : `test_csrf_verification_et_renvoi`
- **AC-22** : `test_config_smtp_obligatoire_et_bornee`, `test_check_config_smtp_sans_valeur`, `test_envoi_par_smtp_avec_starttls_et_authentification`, `test_envoi_sans_starttls_ni_authentification`, ainsi que la vérification réelle de l'étape 5 (commande collée)

## Risques

- **R1 — Régression générale** (beaucoup de tests créent des comptes). Remplacement mécanique de l'appel seulement ; les suites complètes sont exécutées à l'étape 3, puis à la fin.
- **R2 — Fuite du code.** Tests `caplog`, `EnvoiImpossible` sans le code, 422 sans l'entrée (`errors.py` ne recopie déjà jamais `input`).
- **R3 — Énumération des adresses (limite connue)** [revue, I4] : l'inscription révèle déjà l'existence d'un compte (I6). En plus :
  - la vérification révèle qu'un compte est **vérifié** (409) ;
  - le renvoi révèle qu'un compte est **non vérifié** (429 ou 503).
- **R4 — Course sur les tentatives ou le renvoi.** Verrou sur le compte (T2) et CHECK en base.
- **R4 bis — Force brute dans la durée (limite connue)** [revue, I4] : avec 5 essais par code et un code par minute, un attaquant qui a inscrit l'adresse d'un tiers dispose d'environ 7 200 essais par jour. Cela fait environ 0,7 % de réussite par jour et environ 19 % en 30 jours, pendant que le tiers reçoit un e-mail par minute. La limitation globale (par adresse ou par IP) est au backlog.
- **R5 — SMTP lent ou absent.** Délai de 2 s par opération (10 s dans la première version, corrigé après la revue de la PR, I1) ; frontend à 15 s pour l'inscription et le renvoi ; inscription maintenue, renvoi en 503.
- **R6 — `.env` des postes sans `SMTP_*`.** Les valeurs par défaut de Compose visent Mailpit.
- **R7 — Frontend : un 403 « non vérifié » lu comme une autre cause.** Il est reconnu en premier, dans `_envoyer`, par égalité exacte du corps (ADR-009).
