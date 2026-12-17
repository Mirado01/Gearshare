# Revue de la PR FEATURE-004 — Réserver du matériel sur un créneau

- **Date :** 2026-12-17.
- **Objet :** `git diff main...feature/reserver-materiel`, commits `a4c7c67` à `85a70d3`.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule, une seule passe (consigne de l'équipe). Ce n'est pas une review par un pair. Suites décidées par l'agent par délégation ; l'équipe fera la validation finale.

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau ; le texte est inchangé._

### Revue de PR : FEATURE-004 « Réserver du matériel sur un créneau » (`feature/reserver-materiel`, a4c7c67..85a70d3)

**Nature :** critique automatisée du sous-agent `reviewer`, faite en lecture seule et en une passe, sur `git diff main...feature/reserver-materiel`. J'ai lu le diff en entier, suppressions comprises. Ce n'est pas une review par un pair. Je n'ai lancé aucune sonde Docker : l'agent avait déjà exécuté les deux suites de tests et la vérification sur le clone. Toutes les preuves ci-dessous viennent donc de la lecture du code.

#### Verdict

La PR peut être présentée à la validation de l'équipe. Je n'ai trouvé **aucun problème critique ni important**. Il y a deux remarques mineures, sur la force de deux tests. Aucune ne cache de défaut du code.

#### Contrôles faits sans remarque

- **Intégrité et concurrence.** `backend/app/repositories/reservations.py` écrit dans un point de sauvegarde (`begin_nested`) puis appelle `flush()`. Seule la violation de `excl_reservations_creneau` devient `CreneauDejaPris` ; toute autre `IntegrityError` remonte telle quelle. La contrainte n'est pas différée, donc la violation apparaît au `flush()` et jamais au commit de `get_db`. Aucun `commit()` n'est ajouté dans le code applicatif. Les invariants sont garantis en base : NOT NULL, deux clés étrangères, CHECK, EXCLUDE GiST `'[]'`.
- **Risque de 500.** Je n'en ai trouvé aucun :
  - les quatre exceptions métier sont toutes traduites par le router ;
  - `item_id` est borné à 1..2⁶³−1, dans le corps comme dans le chemin ;
  - une date après l'an 9999 est refusée par pydantic ;
  - `9999-12-31` est testée et acceptée ;
  - aucune route ne supprime d'objet ou de compte, donc une clé étrangère ne peut pas être violée après la vérification d'existence.
- **Autorisation.**
  - L'emprunteur vient toujours du jeton, et `extra="forbid"` refuse un `borrower_id` envoyé dans le corps.
  - Le 403 est réservé au propriétaire de l'objet.
  - `PeriodeRead` n'expose pas l'emprunteur (D7).
  - Le 401 passe avant la validation du corps (dépendance `CompteCourant`).
- **CSRF et XSS.**
  - `POST /materiel/{id}/reservations` vérifie le jeton anti-CSRF en premier ; le test prouve qu'il n'y a alors aucun appel à l'API.
  - La saisie réaffichée est échappée : le test injecte `<b>2030</b>`.
  - La redirection n'utilise que l'identifiant validé par `_IDENTIFIANT`, et les messages sont fixes.
  - `MESSAGES_RESERVATION[resultat]` couvre tous les `Refus` qui peuvent arriver jusque-là ; SESSION_REFUSEE et INTROUVABLE sont traités avant.
- **Couches.** Le router ne contient ni règle métier ni SQL. Le service n'importe ni HTTP ni SQLAlchemy (le type `SessionBD` est réexporté). Le frontend ne porte aucune règle : il n'a ni `min`, ni `max`, ni `required`, et `test_reserver_transmet_les_dates_telles_quelles` vérifie le corps JSON exact. Il n'y a pas de N+1.
- **Migration 0004.** Elle ne fait qu'ajouter des objets. La descente détruit les réservations ; c'est dit dans la docstring, le runbook et `backend-donnees.md`, et c'est testé par `test_migration_0004_aller_retour`. Garder l'extension est cohérent avec `IF NOT EXISTS`.
- **Suites données à ma critique du plan** (`doc/reviews/PLAN-FEATURE-004-review.md`), toutes réellement traitées :
  - **I1 :** dépendance `Aujourdhui` dans `backend/app/dependencies.py`, fixée par la fixture autouse `jour_fixe` dans `backend/tests/test_api_reservations.py`, et `test_aujourd_hui_est_la_date_de_paris` (passages hiver et été) ;
  - **I2 :** `test_reservations_simultanees_une_seule_reussit` (voir m1 ci-dessous) ;
  - **m1 :** `test_definition_de_la_contrainte_d_exclusion` compare `pg_get_constraintdef` mot pour mot ;
  - **m2 :** traité dans la documentation (fiche AC-1, limites du parcours utilisateur) ;
  - **m3 :** le corps du 422 « passé » est testé mot pour mot ;
  - **m4 :** `test_reserver_identifiant_au_dela_de_bigint_404` ;
  - **m5 :** la limite est documentée (D9 et parcours utilisateur) ;
  - **m6 :** `9999-12-31` accepté, `test_cle_etrangere_violee_remonte_telle_quelle` (23503), et une réservation qui se termine aujourd'hui est bien listée (service et API).
- **AC-1 à AC-13.** Chaque AC est relié à au moins un test pytest réel. Le seul cas qui n'a pas de test automatique, « la nouvelle période apparaît dans la liste » (AC-11), a été vérifié sur le clone. Avec le backend simulé du frontend, on ne peut pas le prouver autrement.
- **Documentation.** `doc/architecture/backend-donnees.md`, `doc/user-flows/reserver-du-materiel.md` et le runbook correspondent au code : noms des contraintes, statuts, ordre des contrôles, révision 0004 (head).

#### Critique (C)

Aucune.

#### Important (I)

Aucune.

#### Mineur (m)

**m1 — Le test de concurrence ne prouve pas que B a réellement attendu A**

- **Endroit :** `backend/tests/test_reservations_service.py`, `test_reservations_simultanees_une_seule_reussit` (`time.sleep(0.5)` puis `assert fil.is_alive()`). Ce test est cité comme preuve dans `doc/architecture/backend-donnees.md` (« Vérifié par … ») et dans `doc/user-flows/reserver-du-materiel.md`.
- **Problème :** `fil.is_alive()` est vrai aussi quand B n'a pas encore atteint son `INSERT` : démarrage du fil, ouverture d'une connexion, lecture de l'objet. Dans ce cas, B insère après le commit de A, voit une ligne déjà validée et reçoit 23P01 par le chemin séquentiel. Le test passe donc dans les deux scénarios et ne les distingue pas. Dans des conditions normales, 0,5 s suffit, et la vérification réelle par l'API sur le clone (201 et 409, une seule ligne) complète ce test. Le risque porte donc sur la force de la preuve, pas sur le code.
- **Preuve :** lecture du test. Aucune assertion n'observe l'attente de B sur un verrou.
- **Correction proposée :** avant `session_a.commit()`, attendre (boucle bornée à quelques secondes) que `SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()` vaille 1, en le lisant depuis une troisième connexion. On peut aussi interroger `pg_locks WHERE NOT granted`. On remplace ainsi `sleep(0.5)` par une condition observée.

**m2 — Assertion faible sur le 404 de `GET /items/{id}/reservations`**

- **Endroit :** `backend/tests/test_api_reservations.py`, `test_periodes_liste_vide_et_refus`, deuxième assertion.
- **Problème :** seul le corps `{"detail": "Objet introuvable"}` est vérifié, pas le statut 404 que l'AC-7 exige. Les tests du service (`ObjetIntrouvable`) et le code du router couvrent le comportement, mais le statut HTTP de cet AC n'est vérifié par aucune assertion.
- **Preuve :** lecture du test : `client.get(...).json() == {"detail": "Objet introuvable"}` sans `status_code`.
- **Correction proposée :** `assert (r.status_code, r.json()) == (404, {"detail": "Objet introuvable"})`, sur le modèle des autres tests du fichier.

#### Fichiers relus

- /home/mirado/Projets/GearShare/backend/alembic/versions/0004_reservations.py
- /home/mirado/Projets/GearShare/backend/app/models/reservation.py
- /home/mirado/Projets/GearShare/backend/app/repositories/reservations.py
- /home/mirado/Projets/GearShare/backend/app/services/reservations.py
- /home/mirado/Projets/GearShare/backend/app/routers/reservations.py
- /home/mirado/Projets/GearShare/backend/app/schemas/reservations.py
- /home/mirado/Projets/GearShare/backend/app/dependencies.py
- /home/mirado/Projets/GearShare/backend/tests/test_api_reservations.py
- /home/mirado/Projets/GearShare/backend/tests/test_reservations_service.py
- /home/mirado/Projets/GearShare/backend/tests/test_reservations_table.py
- /home/mirado/Projets/GearShare/backend/tests/test_migrations.py
- /home/mirado/Projets/GearShare/frontend/app/api_client.py
- /home/mirado/Projets/GearShare/frontend/app/pages_materiel.py
- /home/mirado/Projets/GearShare/frontend/app/templates/materiel.html
- /home/mirado/Projets/GearShare/frontend/tests/test_reserver.py
- /home/mirado/Projets/GearShare/frontend/tests/test_annonce.py
- /home/mirado/Projets/GearShare/frontend/tests/test_api_client_reservations.py
- /home/mirado/Projets/GearShare/frontend/tests/aides_formulaires.py
- /home/mirado/Projets/GearShare/doc/features/FEATURE-004-reserver-du-materiel.md
- /home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-004-reserver-du-materiel.md
- /home/mirado/Projets/GearShare/doc/reviews/PLAN-FEATURE-004-review.md
- /home/mirado/Projets/GearShare/doc/architecture/backend-donnees.md
- /home/mirado/Projets/GearShare/doc/architecture/architecture.md
- /home/mirado/Projets/GearShare/doc/user-flows/reserver-du-materiel.md
- /home/mirado/Projets/GearShare/doc/runbook.md
- /home/mirado/Projets/GearShare/doc/README.md
- /home/mirado/Projets/GearShare/doc/agent/journal.md

## Suites données (agent, par délégation)

| Remarque | Suite | Où |
|---|---|---|
| m1 | Retenue : `sleep(0.5)` remplacé par une condition observée (B en attente de verrou dans `pg_stat_activity`, lue dans une nouvelle transaction à chaque essai, limite 5 s). Relancé 3 fois : 3 succès. | `backend/tests/test_reservations_service.py` |
| m2 | Retenue : statut 404 vérifié avec le corps. | `backend/tests/test_api_reservations.py` |
