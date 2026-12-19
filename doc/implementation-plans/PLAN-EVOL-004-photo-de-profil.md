# Plan d'implémentation — EVOL-004 Photo de profil

- **Fiche :** [EVOL-004](../features/EVOL-004-photo-de-profil.md). **Décision :** [ADR-012](../adr/ADR-012-photos-annonces.md), réutilisé et complété.
- **Statut :** rédigé par l'agent le 2026-12-19 ; revue ciblée du plan : [`reviews/PLAN-EVOL-004-review.md`](../reviews/PLAN-EVOL-004-review.md).
- **Isolation :** tests et vérification de bout en bout dans le projet Compose `gearshare-evol004` (ports 18000, 18080, 18025), démonté par `down -v` sur ce seul projet. `gearshare_pgdata` n'est jamais touché.

## Avancement

Toutes les étapes ont été réalisées le 2026-12-19, sur la branche `feature/evol-004-photo-profil`. Les tests ont été écrits d'abord et vus au rouge à chaque étape.

| Étape | Commit | Vérification |
|---|---|---|
| 1. Migration 0009, modèle, `has_avatar`, `UserRead` | `afab433` | tests de la table, de la migration (aller-retour) et de la colonne différée ; 2 tests de FEATURE-001 mis à jour en égalité stricte ; suite backend 711 passed |
| 2. Partage backend, repository, service, routes | `1e51a85` | 80 tests ciblés, dont ceux d'EVOL-003 inchangés ; suite backend 745 passed |
| 3. Client du frontend (cibles) | `28ac362` | suite frontend 589 passed (`has_avatar` ajouté aux profils simulés ; tests d'EVOL-003 inchangés) |
| 4. Pages, gabarit, image par défaut | `11727e9` | suite frontend 628 passed |
| 5. Documentation, E2E, revue du code, corrections | (commits de clôture) | voir le journal |

**Écarts par rapport au plan :**
- `app/photos.py` du frontend ne contient pas les messages complets, mais seulement les messages communs des refus ; chaque page garde les siens (revue du plan, I2).
- La traduction des refus d'image en statuts HTTP est partagée par un gestionnaire de contexte `refus_d_image_en_http` (`photos_communs.py`).
- Version de la feuille de style passée à `?v=3`, d'où l'adaptation de `test_identite_visuelle.py`.

## Intégration de la revue du plan

Toutes les remarques sont retenues ([`reviews/PLAN-EVOL-004-review.md`](../reviews/PLAN-EVOL-004-review.md)) :
- I1 : client paramétré par le chemin **et** la table des refus ;
- I2 : messages communs / propres ;
- I3 : 403 « non vérifié » testé ;
- I4 : `UserRead` et `test_api_profil.py` à l'étape 1 ;
- I5 : `no-store` ;
- m1 : colonne différée ;
- m3 : un test par refus via la route ;
- m4 : absence sur les autres pages ;
- m5 : `app/routers/photos_communs.py` ;
- m6 : trois méthodes sur `/users/{id}/avatar`.

Les points ci-dessous en tiennent compte.

## Choix techniques secondaires (agent)

- **T1 — Table `user_avatars`** (migration 0009) : copie conforme de `item_photos` avec `user_id` BIGINT clé primaire et FK `users` `ON DELETE CASCADE`. CHECK `ck_user_avatars_type_accepte`, `_taille_bornee`, `_dimensions_bornees`, constantes de `app/limites_photo.py`.
- **T2 — `User.has_avatar`** : `column_property(..., deferred=True)`, EXISTS corrélé, défini dans `app/models/user_avatar.py`. `UserRead.has_avatar: bool`, à l'étape 1 avec la mise à jour de `test_api_profil.py` et le test `POST /users → has_avatar: false` [revue, I4, m1].
- **T3 — Déplacements sans changement de comportement** (réutilisation demandée) :
  - `app/routers/photos_communs.py` (aucun `APIRouter`) : `corps_de_la_photo`, constantes de corps d'erreur et `reponse_image(contenu, media_type, cache)`. Le cache est `private, no-cache` pour l'annonce et `no-store` pour l'avatar [revue, I5, m5]. `routers/items.py` les importe.
  - `app/services/photos.py` : `normaliser(donnees)`, qui appelle `images.normaliser` et traduit ses exceptions en exceptions du service. `services/items.definir_photo` l'utilise.
- **T4 — Repository `app/repositories/avatars.py`** : `enregistrer` (`INSERT … ON CONFLICT (user_id) DO UPDATE`), `lire`, `supprimer`.
- **T5 — Service `app/services/avatars.py`** :
  - `definir(session, compte_id, donnees, maintenant)` : `photos.normaliser`, puis `enregistrer` ;
  - `supprimer(session, compte_id)` : `PhotoIntrouvable` s'il n'y en a pas ;
  - `lire(session, compte_id)`.

  Le compte vient toujours du router (compte du jeton) : il n'y a ni contrôle de propriété à faire, ni 404 « compte ».
- **T6 — Router `app/routers/users.py`** :
  - `PUT /users/me/avatar` : paramètres `_jeton: JetonValide`, puis `donnees` (corps borné), puis `compte: CompteCourant` ;
  - `DELETE` et `GET /users/me/avatar`.

  Statuts : 204, 401, 403 (non vérifié, après 415 et 413) [revue, I3], 415, 413, 422, 503 ; 404 `Photo introuvable`. Routes littérales, déclarées après `/users/me`.
- **T7 — Client du frontend (`api_client`)** :
  - `envoyer_photo`, `supprimer_photo` et `lire_photo` délèguent à trois fonctions internes paramétrées par le chemin, la table des refus et un drapeau « identifiant dans le chemin ». Pour l'avatar : 401, 413, 415, 422 au corps exact, 404 au corps exact ; tout le reste est hors contrat [revue, I1] ;
  - `envoyer_avatar`, `supprimer_avatar` et `lire_avatar` les réutilisent (`/users/me/avatar`) ;
  - `Profil` gagne `a_une_photo` (lecture stricte de `has_avatar`).
- **T8 — Pages (`pages_comptes`)** :
  - `/profil` reçoit `a_une_photo` et `message_photo` ;
  - nouvelles routes `GET /profil/photo` (relais), `POST /profil/photo` et `POST /profil/photo/suppression` (CSRF d'abord, PRG `/profil?photo=…`) ;
  - module partagé `app/photos.py` (messages communs des refus, `LIMITE_RELAIS`, `fichier_choisi`, `reponse_image(…, cache)`), importé aussi par `pages_materiel`. Chaque page garde ses messages propres [revue, I2].
- **T9 — Gabarit `profil.html`** : image ou `avatar-par-defaut.svg`, formulaires, aperçu (`apercu-photo.js`). Ajout de `static/avatar-par-defaut.svg` et de quelques lignes de CSS.

## Étapes (un commit chacune, tests d'abord)

1. **Schéma :** migration 0009, modèle, `has_avatar`. Tests : contraintes, CASCADE, aller-retour de la migration, concordance, et `has_avatar` sans charger les octets.
2. **Backend :**
   - déplacements T3 : les tests d'EVOL-003 doivent rester verts sans modification ;
   - repository, service et routes ;
   - tests `test_api_avatar.py`, `test_avatar_service.py` : AC-1 à AC-7, dont pool relevé pendant la réception, 401 avant 415, 415 et 413 sans SQL, et `/users/{id}/avatar` → 404.
3. **Client du frontend :** factorisation T7, `test_api_client_avatar.py`, et `has_avatar` ajouté aux profils simulés existants.
4. **Pages et gabarit :** `test_profil_photo.py` (AC-9 à AC-13), image par défaut servie.
5. **Clôture :**
   - documentation : ADR-012 (section EVOL-004), architecture, backend-donnees, user-flow « gérer son compte », runbook, README ;
   - vérification de bout en bout ;
   - revue du code ;
   - suites complètes ;
   - journal.

## Migration et retour arrière

0009 est additive. Le downgrade fait `DROP TABLE user_avatars` : **toutes les photos de profil sont perdues** (jamais les comptes). Il n'est exécuté que sur la base de test et sur la pile isolée.

## Traçabilité AC → tests

- AC-1 à AC-7 : `backend/tests/test_api_avatar.py`, `test_avatar_service.py` ; AC-3 s'appuie en plus sur `test_images.py` (module partagé, déjà couvert).
- AC-8 : `test_user_avatars_table.py`, `test_migrations.py::test_migration_0009_aller_retour`.
- AC-9 à AC-13 : `frontend/tests/test_profil_photo.py`, `test_api_client_avatar.py` ; AC-13 aussi par l'inchangé de `ItemRead` et des avis (tests existants verts).
- AC-14 : vérification réelle (journal).
