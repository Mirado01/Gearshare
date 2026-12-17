# PLAN — FEATURE-004 Réserver du matériel sur un créneau

- **Fiche :** [FEATURE-004](../features/FEATURE-004-reserver-du-materiel.md).
- **Statut :** rédigé par l'agent le 2026-12-17, par délégation. Critique du `reviewer` : [PLAN-FEATURE-004-review](../reviews/PLAN-FEATURE-004-review.md) ; ses suites sont notées [rF4, …].
- **Branche :** `feature/reserver-materiel`, depuis `main` `b70831b` (FEATURE-003 fusionnée par l'équipe).

## 1. Notions du cours appliquées

- **409 Conflict : « conflit avec l'état métier (ex. réservation déjà prise) »** (synthèse, § 2.3, p. 4) → créneau pris.
- **Routers par domaine (`items`, `reservations`, `users`)** (synthèse, p. 5) → nouveau router `reservations`.
- **Invariants garantis en base, pas seulement en Python** (CLAUDE.md : « contrainte d'exclusion pour les créneaux ») → `EXCLUDE USING gist`.
- **Cas limites : dates, créneaux qui se chevauchent** (synthèse, p. 18) → tests de chevauchement partiel, inclus, englobant, d'un jour commun, adjacent.

## 2. Points d'arrêt

- Décisions métier D1 à D3 : prises par l'équipe avant la fiche.
- Migration 0004 : **créatrice** (extension et nouvelle table) ; sa descente supprime les réservations : testée seulement sur la base de test et sur le clone de vérification. Pas d'arrêt supplémentaire prévu.

## 3. Étapes

### Étape 0 — `docs(f4): fiche, plan et revue du plan`

### Étape 1 — Table `reservations` et migration 0004

- **Fichiers :** `backend/app/models/reservation.py`, `backend/app/models/__init__.py`, `backend/alembic/versions/0004_reservations.py`, `backend/tests/test_reservations_table.py`, `backend/tests/test_migrations.py`.
- **Colonnes :** `id` BIGINT identité ; `item_id` BIGINT FK `items.id` ; `borrower_id` BIGINT FK `users.id` (indexé) ; `start_date`, `end_date` DATE ; `created_at` timestamptz `now()` ; tout `NOT NULL`.
- **Contraintes :** CHECK `periode_ordonnee` (`end_date >= start_date`) ; `ExcludeConstraint` nommée `excl_reservations_creneau` : `(item_id WITH =, daterange(start_date, end_date, '[]') WITH &&)`, `USING gist`.
- **Migration :** `CREATE EXTENSION IF NOT EXISTS btree_gist` puis la table ; `downgrade` : supprime la table ; **ne supprime pas l'extension** (elle peut avoir été créée hors de nous ; la laisser est sans effet).
- **Tests :**
  - `test_colonnes_reservations_non_nulles` ;
  - `test_cles_etrangeres_imposees` (objet et compte inexistants → 23503) ;
  - `test_fin_avant_debut_refusee_en_base` (23514) ;
  - `test_chevauchement_refuse_en_base` (paramétré : partiel avant, partiel après, inclus, englobant, même jour de fin, même jour de début, identique → 23P01, contrainte `excl_reservations_creneau`) ;
  - `test_creneaux_compatibles_acceptes` (adjacent avant, adjacent après, mêmes jours sur un autre objet) ;
  - `test_noms_des_contraintes` ;
  - `test_definition_de_la_contrainte_d_exclusion` (`pg_get_constraintdef` comparé au texte attendu : `compare_metadata` ignore EXCLUDE et CHECK) [rF4, m1] ;
  - `test_migration_0004_aller_retour`.

### Étape 2 — Repository et service

- **Fichiers :** `backend/app/repositories/reservations.py`, `repositories/exceptions.py` (`CreneauDejaPris`), `services/reservations.py`, `services/exceptions.py` (`ObjetIntrouvable`, `PropreObjet`, `DateDansLePasse`, `CreneauIndisponible`), `backend/tests/test_reservations_service.py`.
- **Repository :** `creer(...)` dans un point de sauvegarde + `flush()` ; seule la violation de `excl_reservations_creneau` devient `CreneauDejaPris`, toute autre erreur remonte. `periodes_a_venir(session, item_id, aujourd_hui)` : `end_date >= aujourd_hui`, tri par `start_date`.
- **Service :** `reserver(session, emprunteur_id, item_id, debut, fin, aujourd_hui)` : objet absent → `ObjetIntrouvable` ; propriétaire → `PropreObjet` ; `debut < aujourd_hui` → `DateDansLePasse` ; puis insertion (`CreneauDejaPris` → `CreneauIndisponible`). `periodes(session, item_id, aujourd_hui)` : `ObjetIntrouvable` si l'objet n'existe pas. `aujourd_hui(instant=None)` : date à `Europe/Paris` (D4) ; la couche HTTP l'obtient par la dépendance `Aujourdhui = Annotated[date, Depends(get_aujourd_hui)]` (`app/dependencies.py`), que les tests de l'API fixent par `app.dependency_overrides` [rF4, I1].
- **Tests :** `test_aujourd_hui_est_la_date_de_paris` (31/12 23 h 30 UTC → 1er janvier) [rF4, I1], `test_reservations_simultanees_une_seule_reussit` (deux sessions, fil, `join` borné, `finally`) [rF4, I2], `test_cle_etrangere_violee_remonte_telle_quelle` [rF4, m6], `test_reserver_enregistre_la_reservation`, `test_reserver_conflit_leve_creneau_indisponible_et_session_utilisable`, `test_reserver_son_propre_objet_refuse`, `test_reserver_objet_absent`, `test_reserver_dans_le_passe_refuse_aujourd_hui_accepte`, `test_periodes_a_venir_triees_sans_les_terminees`.

### Étape 3 — API

- **Fichiers :** `backend/app/schemas/reservations.py`, `backend/app/routers/reservations.py`, `backend/app/main.py`, `backend/tests/test_api_reservations.py`.
- **Schémas :** `ReservationCreate` (`extra="forbid"`, `item_id: int` 1..2⁶³−1, `start_date: date`, `end_date: date`, validateur « fin ≥ début ») ; `ReservationRead` ; `PeriodeRead` (`start_date`, `end_date`).
- **Routes :** `POST /reservations` (201 ; 403, 404, 409, 422 traduits des exceptions) ; `GET /items/{item_id}/reservations` (`list[PeriodeRead]`).
- **Tests** (aujourd'hui FIXÉ par la dépendance ; aucune date dépendant de l'horloge réelle [rF4, I1]) : nominal (201, clés exactes, emprunteur = jeton, un jour, `9999-12-31` accepté [rF4, m6]) ; corps fixe du 422 « passé » [rF4, m3] ; réservation se terminant aujourd'hui listée [rF4, m6] ; conflit 409 et rien d'enregistré ; adjacent accepté ; autre objet accepté ; propre objet 403 ; objet absent 404 ; données invalides 422 (paramétré : fin < début, passé, date absente, `2027-02-30`, `item_id` 0, 2⁶³, texte, `borrower_id` en plus) sans recopie de la saisie ; 401 (sans jeton, altéré, expiré) ; périodes (200 trié, sans `borrower_id`, terminées exclues, vide, 404, 422, 401) ; 503.

### Étape 4 — Client du frontend

- **Fichiers :** `frontend/app/api_client.py`, `frontend/tests/test_api_client_reservations.py`.
- `reserver(client, jeton, item_id, debut: str, fin: str) -> None | Refus` (201 → `None` ; 401 `SESSION_REFUSEE` ; 403 `PROPRE_OBJET` ; 404 `INTROUVABLE` ; 409 `CRENEAU_PRIS` ; 422 `DONNEES_INVALIDES`). Les dates saisies sont envoyées **telles quelles** (texte), sans conversion ni contrôle.
- `lire_periodes(client, jeton, item_id) -> list[Periode] | Refus` (`Periode(debut: date, fin: date)` ; corps hors contrat → `ReponseInattendue`).

### Étape 5 — Page de l'annonce et formulaire de réservation

- **Fichiers :** `frontend/app/pages_materiel.py`, `templates/materiel.html`, `frontend/tests/test_reserver.py`, `frontend/tests/test_annonce.py` (adapté : la page appelle maintenant deux routes de l'API).
- `GET /materiel/{id}` : lit l'annonce puis ses périodes ; affiche le message fixe de confirmation si `reservation=confirmee`. `POST /materiel/{id}/reservations` : CSRF, session, `reserver`, puis 303 ou page réaffichée avec le statut et le message de l'AC-12.
- **Tests :** affichage des périodes et de « Aucune réservation à venir » ; formulaire avec CSRF, sans `min`/`max`/`required` ; CSRF absent → 403 sans appel ; succès → 303 et message affiché après redirection ; 409, 422, 403 réaffichés avec les dates échappées ; 404 ; session absente ou refusée ; 503, 502 ; identifiant mal formé → 404 sans appel ; identifiant au-delà de BIGINT en POST → 404 après relecture [rF4, m4].

### Étape 6 — Documentation

Parcours `doc/user-flows/reserver-du-materiel.md` ; `architecture.md`, `backend-donnees.md`, `runbook.md` (migration 0004), `README.md`.

### Étape 7 — Vérification proportionnée sur un clone `gearshare-verif`

Montée 0003 → 0004 avec des données existantes, descente et remontée ; suites ; parcours réel : publier, rechercher, réserver, conflit 409, adjacent accepté, propre objet 403 ; **deux réservations simultanées** sur le même créneau (une seule réussit). Démontage du clone seul.

### Étape 8 — Revue de la PR par le `reviewer` (une seule passe), corrections des vrais problèmes

## 4. Traçabilité AC → tests (complétée avec les noms réels pendant l'implémentation)

| AC | Tests |
|---|---|
| AC-1 | tests nominaux de l'API (étape 3), `test_reserver_enregistre_la_reservation` |
| AC-2 | `test_chevauchement_refuse_en_base`, `test_creneaux_compatibles_acceptes`, conflit et adjacent de l'API, `test_reserver_conflit_leve_creneau_indisponible_et_session_utilisable`, `test_reservations_simultanees_une_seule_reussit` ; vérification simultanée réelle en complément (étape 7) |
| AC-3 | `test_reserver_son_propre_objet_refuse`, 403 de l'API |
| AC-4 | `test_reserver_objet_absent`, 404 de l'API |
| AC-5 | 422 paramétré de l'API, `test_reserver_dans_le_passe_refuse_aujourd_hui_accepte`, `test_aujourd_hui_est_la_date_de_paris` |
| AC-6 | 401 de l'API |
| AC-7 | tests des périodes de l'API, `test_periodes_a_venir_triees_sans_les_terminees` |
| AC-8 | `test_reservations_table.py`, `test_migration_0004_aller_retour`, `test_modele_et_migration_concordent` |
| AC-9 | 503 de l'API |
| AC-10 à AC-13 | `test_reserver.py`, `test_annonce.py`, tests du client |

## 5. Migration et retour arrière

- **0004 :** crée l'extension `btree_gist` si absente, puis la table `reservations` et ses contraintes. Ne modifie ni `users` ni `items`.
- **Descente :** `alembic downgrade 0003` supprime la table et **toutes les réservations** (destructif) ; l'extension reste. Exécutée seulement sur la base de test et sur le clone.

## 6. Risques

R1 à R4 de la fiche, § 6.

## 7. Avancement (rempli pendant l'implémentation)

| Étape | Commit | Résultat réel |
|---|---|---|
| 0 | `a4c7c67` | fiche (après les réponses de l'équipe D1-D3), plan, critique (0 C, 2 I, 6 m) et suites |
| 1 | `f3b3b88` | 16 failed ; puis backend `258 passed` |
| 2 | `c7327a9` | erreur de collecte ; 1 échec dû au jeu de données du test (deux périodes qui se chevauchaient, refusées à juste titre par la base), corrigé ; `267 passed`. Mutations : toute erreur traduite en conflit, aujourd'hui refusé → détectées |
| 3 | `f037e02` | 31 failed ; puis `298 passed` |
| 4 | `3dcd2d3` | **écart :** code et tests écrits dans la même commande ; phase rouge rejouée contre le client précédent (erreur de collecte) ; frontend `250 passed` |
| 5 | `7b22fb3` | 16 failed ; 1 échec dû au test (apostrophe échappée par Jinja2), corrigé ; `265 passed`. Mutation : CSRF retiré → détectée |
| 6 | `85a70d3` | parcours, architecture, backend-donnees, runbook, README |
| 7 | — | clone `gearshare-verif` : voir journal |
| 8 | voir journal | revue de la PR : 0 C, 0 I, 2 m, corrigées |
