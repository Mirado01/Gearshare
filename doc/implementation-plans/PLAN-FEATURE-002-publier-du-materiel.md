# PLAN-FEATURE-002 — Publier du matériel à prêter (MVP)

- **Fiche :** [FEATURE-002](../features/FEATURE-002-publier-du-materiel.md).
- **Branche :** `feature/publier-materiel`, depuis `main` `6971c00`.
- **Statut :** rédigé par l'agent le 2026-12-17 dans le cadre de l'autorisation de bout en bout. Critiqué ensuite par le `reviewer` ([PLAN-FEATURE-002-review](../reviews/PLAN-FEATURE-002-review.md)) : les 14 remarques (C1, I1 à I3, m1 à m10) ont toutes été retenues, et sont intégrées ci-dessous avec la mention [rF2, …] [rF2, m10].

## 1. Notions du cours appliquées

- **Séance 2, p. 5 :**
  - ressource au pluriel (`/items`) ;
  - schémas distincts `ItemCreate` et `ItemRead`, avec `response_model` ;
  - 201 à la création, 404 pour une ressource absente ;
  - routers par domaine.
- **Séance 2, p. 6 :** tests écrits d'abord, au format Given / When / Then ; base de test isolée.
- **Séance 4, p. 8-9 :** table `items` avec une clé étrangère `owner_id` ; invariants garantis par la base ; migration Alembic relue.
- **Séance 5, p. 10-11 :** l'identité vient du jeton (`CompteCourant`), jamais du corps ; autorisation vérifiée par le backend.
- **Cahier de cadrage, § 4, p. 17 :** parcours « Publier un objet » (formulaire → validation des champs → publication → consultation de l'annonce).

## 2. Points d'arrêt

Autonomie accordée de bout en bout par l'équipe le 2026-12-17. L'agent s'arrête seulement dans les cas suivants :
- une décision d'architecture structurelle qui n'est pas couverte par les ADR ;
- une opération destructive sur des données non jetables ;
- une modification hors du périmètre ;
- une exigence officielle compromise ;
- et à la fin, pour la validation humaine.

Aucun push ni merge.

## 3. Étapes (un commit chacune, du bas vers le haut)

### Étape 0 — `docs(f2): fiche, plan et revue du plan`

### Étape 1 — `feat(db): table items et migration 0003`

- **Objectif :** une table `items` dont les invariants sont garantis par la base.
- **Fichiers :**
  - `backend/app/models/item.py` ;
  - `backend/app/models/__init__.py` (enregistrement) ;
  - `backend/alembic/versions/0003_items.py` ;
  - `backend/tests/test_items_table.py` ;
  - `backend/tests/test_migrations.py`.
- **Changements :**
  - **colonnes :** `id` BIGINT identity, clé primaire ; `owner_id` BIGINT NOT NULL, clé étrangère `fk_items_owner_id_users` vers `users(id)` (pas de cascade : aucune suppression de compte n'existe) ; `title` VARCHAR(100) NOT NULL ; `description` TEXT NOT NULL ; `created_at` TIMESTAMPTZ NOT NULL DEFAULT now() ;
  - **contraintes CHECK `ck_items_title_non_vide`** et **`ck_items_description_non_vide`** : `x ~ '[^[:space:]]'`, et non `btrim`, qui ne retire que l'espace U+0020 [rF2, I1] ;
  - **contrainte CHECK `ck_items_description_longueur` :** `char_length(description) <= 2000` (VARCHAR(100) borne déjà le titre) ;
  - **nommage [rF2, m2] :** dans le modèle, les CHECK portent les noms courts `title_non_vide`, `description_non_vide` et `description_longueur`, que la convention transforme en `ck_items_…` ; dans la migration, `op.f("ck_items_…")` ;
  - **index** `ix_items_owner_id`.
- **Tests à écrire d'abord :**
  - `test_colonnes_items_non_nulles` ;
  - `test_owner_id_doit_designer_un_compte` (clé étrangère, 23503) ;
  - `test_titre_ou_description_vide_refuse_en_base` (paramétré : titre d'espaces, titre `E'\t\n'` [rF2, I1], description vide) ;
  - `test_longueurs_maximales_imposees_en_base` (titre de 101 caractères, description de 2 001) [rF2, m6] ;
  - `test_noms_des_contraintes_check` (`inspect(engine).get_check_constraints("items")`) [rF2, m2] ;
  - `test_created_at_renseignee_par_la_base` ;
  - `test_migration_0003_aller_retour`.
  - La concordance avec le modèle est couverte par le test existant `test_modele_et_migration_concordent`.
- **AC :** AC-7.
- **Vérification :** `docker compose run --build --rm backend pytest -q`.

### Étape 2 — `feat(items): repository et service des objets`

- **Fichiers :**
  - `backend/app/repositories/items.py` (`creer`, `par_id`) ;
  - `backend/app/services/items.py` (`publier`, `obtenir`) ;
  - `backend/tests/test_items_service.py`.
- **Changements :**
  - `creer` ajoute l'objet puis fait `flush()` ;
  - le service ne connaît ni SQLAlchemy ni FastAPI : c'est vérifié par le test d'architecture existant ;
  - le propriétaire est un paramètre du service.
- **Tests :**
  - `test_publier_enregistre_l_objet_du_proprietaire` ;
  - `test_obtenir_renvoie_none_si_absent`.
- **AC :** AC-1 (partie service).

### Étape 3 — `feat(api): publication et consultation d'un objet`

- **Fichiers :**
  - `backend/app/schemas/items.py` ;
  - `backend/app/routers/items.py` ;
  - `backend/app/main.py` ;
  - `backend/tests/test_api_items.py`.
- **Changements :**
  - **`ItemCreate` :** `model_config = ConfigDict(extra="forbid")`. `title` et `description` sont de type `Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=…), AfterValidator(sans NUL, message fixe)]` [rF2, C1]. Pas de mode strict : un `str` pydantic refuse déjà les nombres [rF2, m4] ;
  - **`ItemRead` :** `id`, `owner_id`, `title`, `description`, `created_at` ;
  - **`POST /items`** répond 201 ; **`GET /items/{item_id}`** utilise `Path(ge=1, le=2**63-1)` et répond 404 `{"detail":"Objet introuvable"}` ;
  - les deux routes utilisent `CompteCourant` ; 401 est documenté dans OpenAPI.
- **Tests,** tous écrits d'abord :
  - **nominal et propriété :**
    - `test_publier_renvoie_201_et_l_objet` (ensemble **exact** des clés [rF2, m7]) ;
    - `test_le_proprietaire_est_le_titulaire_du_jeton` ;
    - `test_champ_non_prevu_refuse` (paramétré : `owner_id`, `id`) ;
  - **authentification :** `test_publier_sans_authentification_refuse` (paramétré : sans jeton, jeton altéré, jeton expiré ; corps JSON bien formé [rF2, m5] ; rien n'est enregistré) ;
  - **données invalides :**
    - `test_publier_donnees_invalides` (paramétré sur les cas utiles d'AC-4, dont NUL dans le titre et dans la description [rF2, C1] et un entier ; rien n'est enregistré, la saisie n'est pas recopiée) ;
    - `test_limites_acceptees` (100 et 2 000 caractères) ;
    - `test_espaces_retires` ;
  - **consultation :**
    - `test_consulter_l_objet_d_un_autre` ;
    - `test_consulter_sans_authentification_refuse` ;
    - `test_objet_absent_404` ;
    - `test_identifiant_invalide_422` (paramétré : 0, -1, 2^63, `abc`) ;
  - **base indisponible :** `test_base_injoignable_503` (POST seulement, fixture `base_injoignable` existante). Il vérifie que le gestionnaire global s'applique aussi à cette route ; le 503 vient de `get_current_user`, qui lit la base en premier [rF2, m3].
- **AC :** AC-1 à AC-6, AC-8.

### Étape 4 — `feat(frontend): client des objets`

- **Fichiers :**
  - `frontend/app/api_client.py` ;
  - `frontend/tests/test_api_client_objets.py`.
- **Changements :**
  - `Refus.SESSION_REFUSEE` (401) et `Refus.INTROUVABLE` (404) ;
  - dataclass `Materiel(id, titre, description)` ;
  - `publier(client, jeton, titre, description) -> int | Refus` ;
  - `lire_materiel(client, jeton, identifiant) -> Materiel | Refus` : 200 → `Materiel` ; 401 → `SESSION_REFUSEE` ; **404 et 422 → `INTROUVABLE`** (un identifiant hors de BIGINT est refusé en 422 par l'API [rF2, I2]) ;
  - un cookie mal formé donne `SESSION_REFUSEE` sans appel à l'API ;
  - un corps hors contrat lève `ReponseInattendue`.
- **Tests :**
  - `test_publier_envoie_le_jeton_et_le_corps` ;
  - `test_publier_statuts` (paramétré : 201, 401, 422) ;
  - `test_publier_reponse_hors_contrat` ;
  - `test_lire_materiel_statuts` (200, 401, 404, 422) ;
  - `test_lire_materiel_hors_contrat` ;
  - `test_cookie_mal_forme_sans_appel`.
- **AC :** AC-10, AC-11 (partie client).

### Étape 5 — `feat(frontend): pages de publication et d'annonce`

- **Fichiers :**
  - `frontend/app/pages_materiel.py` ;
  - `frontend/app/main.py` ;
  - gabarits `publier.html`, `materiel.html`, `introuvable.html` et `base.html` (lien de navigation) ;
  - `frontend/tests/test_publier.py` ;
  - `frontend/tests/test_annonce.py`.
- **Changements :**
  - la route littérale `/materiel/nouveau` est déclarée **avant** `/materiel/{identifiant}` ;
  - l'identifiant est reçu comme chaîne : s'il ne correspond pas à `[1-9][0-9]{0,18}`, page 404 sans appel à l'API. Ce n'est pas une règle métier, mais la forme d'une URL ;
  - **le formulaire valide la session par `api_client.lire_profil` (`GET /users/me`)** : un appel de plus, mais c'est la seule route qui valide une session sans rien créer [rF2, I3] ;
  - la description est affichée avec la règle CSS `white-space: pre-line`, **jamais** avec `|safe`, `Markup` ni un filtre de type nl2br [rF2, m8] ;
  - la page de l'annonce envoie `Cache-Control: no-store` [rF2, m9] ;
  - tous les champs sont déclarés `Form("")` ;
  - le CSRF est vérifié en premier ;
  - aucun attribut de validation HTML.
- **Tests :**
  - **page du formulaire :**
    - `test_formulaire_sans_session_redirige` ;
    - `test_formulaire_session_refusee_efface_le_cookie` ;
    - `test_formulaire_affiche_le_jeton_csrf` ;
  - **envoi du formulaire :**
    - `test_publier_sans_csrf_403_sans_appel` ;
    - `test_publier_redirige_vers_l_annonce` ;
    - `test_publier_422_reaffiche_la_saisie` ;
    - `test_publier_session_refusee_redirige` (sans cookie, et 401) ;
    - `test_publier_api_indisponible_503` ;
    - `test_publier_reponse_inattendue_502` ;
    - `test_formulaire_sans_attribut_de_validation` ;
  - **page de l'annonce :**
    - `test_annonce_affiche_titre_et_description_echappes` ;
    - `test_annonce_absente_404` (404, et 422 de l'API [rF2, I2]) ;
    - `test_annonce_identifiant_mal_forme_404_sans_appel` (paramétré) ;
    - `test_annonce_sans_session_redirige`.
- **AC :** AC-9 à AC-12.

### Étape 6 — `docs(f2): parcours, architecture, runbook`

- Contenu : `doc/user-flows/publier-du-materiel.md`, `architecture.md`, `backend-donnees.md`, `runbook.md` et `README.md`.
- Pas d'ADR, sauf si une décision structurelle apparaît en cours de route.

### Étape 7 — Vérification de bout en bout sur le clone `gearshare-verif`

- Le clone est créé depuis la branche, avec des ports distincts et les images reconstruites.
- **À vérifier :**
  - montée 0002 → 0003, puis descente et remontée **sur la base du clone** ;
  - les suites complètes ;
  - le parcours réel : inscription, connexion, publication, annonce, CSRF ;
  - les refus : 401, 422 et 404 ;
  - l'isolation réseau.
- Démontage du **clone seulement**. La base de travail n'est jamais touchée.

### Étape 8 — Revue de la PR par le `reviewer`, corrections des vrais problèmes, rapport dans `doc/reviews/PR-FEATURE-002-review.md`

## 4. Traçabilité AC → tests

| AC | Tests |
|---|---|
| AC-1 | `test_publier_renvoie_201_et_l_objet`, `test_le_proprietaire_est_le_titulaire_du_jeton`, `test_espaces_retires`, `test_publier_enregistre_l_objet_du_proprietaire` |
| AC-2 | `test_champ_non_prevu_refuse` |
| AC-3 | `test_publier_sans_authentification_refuse` |
| AC-4 | `test_publier_donnees_invalides`, `test_limites_acceptees` |
| AC-5 | `test_consulter_l_objet_d_un_autre`, `test_consulter_sans_authentification_refuse` |
| AC-6 | `test_objet_absent_404`, `test_identifiant_invalide_422`, `test_obtenir_renvoie_l_objet_ou_none` (nom réel ; prévu : `test_obtenir_renvoie_none_si_absent`) |
| AC-7 | `test_colonnes_items_non_nulles`, `test_owner_id_doit_designer_un_compte`, `test_titre_ou_description_vide_refuse_en_base`, `test_longueurs_maximales_imposees_en_base` (nom réel), `test_noms_des_contraintes_check`, `test_index_sur_le_proprietaire`, `test_created_at_renseignee_par_la_base`, `test_migration_0003_aller_retour`, `test_modele_et_migration_concordent` |
| AC-8 | `test_base_injoignable_503` |
| AC-9 | `test_formulaire_sans_session_redirige`, `test_formulaire_session_refusee_efface_le_cookie`, `test_formulaire_affiche_le_jeton_csrf`, `test_publier_sans_csrf_403_sans_appel`, `test_publier_redirige_vers_l_annonce` |
| AC-10 | `test_publier_422_reaffiche_la_saisie`, `test_publier_session_refusee_redirige`, `test_publier_erreurs_de_l_api` (503, réseau, 502 : un seul test paramétré au lieu des deux prévus), `test_publier_sans_session_redirige_sans_appel`, `test_publier_envoie_le_jeton_et_le_corps`, `test_publier_refus_prevus`, `test_publier_reponse_hors_contrat`, `test_publier_api_indisponible`, `test_cookie_mal_forme_sans_appel` |
| AC-11 | `test_annonce_affiche_titre_et_description_echappes`, `test_annonce_absente_404`, `test_annonce_identifiant_mal_forme_404_sans_appel`, `test_annonce_sans_session_redirige`, `test_annonce_session_refusee_efface_le_cookie`, `test_lire_materiel_envoie_le_jeton`, `test_lire_materiel_refus_prevus`, `test_lire_materiel_hors_contrat` |
| AC-12 | `test_formulaire_sans_attribut_de_validation`, `test_navigation_propose_la_publication`, tests d'architecture existants (frontend sans accès à la base) |

## 5. Migration et retour arrière

- **`0003_items` :**
  - **montée :** crée la table, ses contraintes et l'index. Elle est créatrice uniquement et ne touche pas `users` ;
  - **descente :** supprime l'index puis la table. Elle est **destructive** : toutes les annonces sont perdues.
- **Où la descente est exécutée :** sur la base de test (`test_migration_0003_aller_retour`) et sur la base du clone de vérification seulement. Jamais sur la base de travail sans l'accord de l'équipe.
- **Application à la base de travail :** la montée s'appliquera au prochain démarrage de la pile de travail (entrypoint). L'agent ne recrée pas la pile de travail : c'est à l'équipe de le décider.

## 6. Risques et limites

- **R1 à R4 :** voir la fiche, § 6.
- **Limites acceptées par conception :**
  - pas de modification ni de suppression ;
  - l'annonce n'est visible qu'une fois connecté ;
  - pas de liste « mes annonces » : l'étudiant retrouve son annonce par l'URL de redirection, puis par la recherche (FEATURE-003).

## 7. Avancement (rempli pendant l'implémentation)

| Étape | Commit | Résultat réel |
|---|---|---|
| 0 | `15c8824` | fiche, plan, critique du plan et ses suites |
| 1 | `0cdc2c0` | tests écrits d'abord : 11 failed ; puis backend `186 passed` |
| 2 | `981b70e` | erreur de collecte (module absent) ; puis `188 passed` |
| 3 | `6ba0c34` | 29 failed ; puis `217 passed`. Mutations : refus du NUL retiré → 2 failed ; `extra="forbid"` retiré → 2 failed |
| 4 | `8b81639` | erreur de collecte (`Materiel` absent) ; puis frontend `169 passed` |
| 5 | `3a7a4d4` | 19 failed, 7 passed ; puis `195 passed`. Mutation : contrôle CSRF retiré → 3 failed |
| 6 | `7580c79` | parcours, architecture, runbook, README, traçabilité |
| 7 | — (aucun fichier) | clone `gearshare-verif` de `7580c79`, images sans cache : voir journal du 2026-12-17 |
| 8 | voir journal | revue de la PR : 0 C, 1 I, 7 m ; corrections I1, m1, m2, m4, m6, m7 ; m3 et m5 reportés |
