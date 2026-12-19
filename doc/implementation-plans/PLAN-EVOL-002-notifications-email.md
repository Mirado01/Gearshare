# PLAN-EVOL-002 — Notifications par e-mail à la confirmation d'une réservation

- **Statut :** rédigé par l'agent le 2026-12-19, exécuté sans arrêt intermédiaire (autorisation de l'équipe du 2026-12-19). Critique du `reviewer` : [PLAN-EVOL-002-review](../reviews/PLAN-EVOL-002-review.md). Les 7 remarques (I1 à I3, m1 à m4) sont intégrées et marquées [revue, …].
- **Fiche :** [EVOL-002](../features/EVOL-002-notifications-email.md).
- **Branche :** `feature/evol-002-notifications-email` (depuis `main` `2aab732`).
- **Dépendances :** aucune (bibliothèque standard : `threading`, `smtplib`, `email`). Aucune image ni aucun service Compose ajouté.
- **Cours :** séance 3, p. 8 (unité de travail) ; séance 4, p. 9 (couches, configuration) ; séance 6, § 7.6, p. 12 (découpage du bas vers le haut).

## Avancement (2026-12-19)

Toutes les suites sont lancées dans le projet Compose isolé `gearshare-evol002` (base de test dans son propre volume), jamais sur `gearshare_pgdata`.

| Étape | Commit | Vérification |
|---|---|---|
| Fiche, plan, revue du plan | `8a3ea3d` | 7 remarques intégrées |
| 1. Migration 0007 et modèle | `4c360cb` | tests vus au rouge (15 échecs), puis `25 passed` |
| 2. Configuration et envoi générique | `fc3c737` | tests vus au rouge (11 échecs), puis `60 passed` |
| 3. Repository, service, réservation | `4e34663` | rouge (module absent), puis `16 passed` ; mutation : sans `skip_locked`, `test_ligne_verrouillee_sautee` échoue ; fichiers voisins `94 passed` |
| 4. Reprise et tâche périodique | `2aa4aa3` | rouge (module absent), puis `44 passed` ; suite complète : 1 échec d'un test existant (voir écarts), corrigé, puis `586 passed` |
| 5. Compose, ADR-011, vérification de bout en bout | `bd84dc2` | `docker compose config --quiet` ; E2E réel (journal) ; backend `586 passed`, frontend `465 passed` |
| Corrections de la revue du code | voir le journal | backend `587 passed`, frontend `465 passed` |

Écarts au plan :
- **Configuration au démarrage :** le `lifespan` lisait d'abord `get_settings()`. Le test existant `test_db.py::test_creation_du_client_de_test_sans_configuration` (configuration paresseuse, EA-2) a échoué. Correction : classe `ReglagesOutbox` (deux variables), seule lue par le `lifespan` ; `Settings` en hérite. Le test existant n'a pas été modifié.
- Les tests HTTP d'AC-1 et AC-2 (`test_api_reservations.py`) ont été écrits après le code de l'étape 3 : ils n'ont pas été vus au rouge.
- `docker-compose.yml` : `stop_grace_period: 20s` (revue du code, m2), non prévu au plan.

## Choix techniques secondaires (agent)

- **T1 — Table `email_outbox`** (migration 0007) :
  - `id` BIGINT identité ; `kind` TEXT, CHECK dans (`confirmation_emprunteur`, `confirmation_proprietaire`) ; `reservation_id` BIGINT NOT NULL, FK `reservations` ;
  - `status` TEXT NOT NULL, CHECK dans (`en_attente`, `envoye`, `abandonne`) ; `attempts` SMALLINT NOT NULL, CHECK 0 à 5 ;
  - `next_attempt_at` timestamptz NOT NULL ; `lease_until` timestamptz NULL ; `sent_at` timestamptz NULL ; `created_at` timestamptz défaut `now()` ;
  - CHECK `(status = 'envoye') = (sent_at IS NOT NULL)` ; CHECK `status = 'en_attente' OR lease_until IS NULL` ;
  - UNIQUE (`reservation_id`, `kind`) : anti-doublon, et index de la FK (colonne de tête) ;
  - index partiel sur `next_attempt_at` WHERE `status = 'en_attente'` : la recherche du travail dû ne lit que les lignes en attente.
- **T2 — Prise d'une ligne (bail).** Une ligne à la fois, dans une transaction courte, validée AVANT l'envoi :
  1. les lignes `en_attente` à 5 essais dont le bail a expiré (processus mort pendant le 5e essai) passent à `abandonne` ;
  2. `SELECT id, attempts FROM email_outbox WHERE status='en_attente' AND attempts < 5 AND next_attempt_at <= :maintenant AND (lease_until IS NULL OR lease_until <= :maintenant) ORDER BY next_attempt_at, id LIMIT 1 FOR UPDATE OF email_outbox SKIP LOCKED`, **sans jointure** : seule la ligne d'outbox est verrouillée, jamais la réservation, l'objet ou les comptes [revue, I1] ;
  3. sur la ligne trouvée : `attempts += 1`, `lease_until = maintenant + 60 s`. La transaction est validée.
  - Le texte du message est construit ensuite, dans une transaction de **lecture** séparée (une requête : réservation, objet, deux comptes), sans verrou [revue, I1, m2].
  - Le verrou de ligne (`SKIP LOCKED`) empêche deux prises simultanées ; le bail validé empêche une deuxième prise pendant l'envoi, qui a lieu hors transaction ; après expiration (processus mort), la ligne redevient disponible.
  - **Limite** [revue, I3] : pendant l'envoi, seule `lease_until` protège la ligne ; elle est calculée par l'horloge de l'instance qui prend et comparée par celle des autres. L'exclusivité suppose des horloges synchronisées à mieux que 60 s près ; sinon un doublon est possible, couvert par la garantie « au moins une fois ».
- **T3 — Garde par numéro d'essai.** Le succès ou l'échec est écrit par `UPDATE … WHERE id = :id AND attempts = :essai AND status = 'en_attente'`. Si 0 ligne est touchée (bail expiré puis repris par un autre), rien n'est écrit et un `WARNING` est journalisé.
- **T4 — Après l'envoi.** Succès : `envoye`, `sent_at`, bail effacé. Échec : bail effacé, `next_attempt_at = maintenant + [1, 5, 15, 60] min` selon l'essai ; au 5e échec, `abandonne` + `WARNING` (identifiant seul).
- **T5 — Transactions.** Le service (`services/notifications.py`) ne valide rien ; `app/reprise_outbox.py` (infrastructure, comme `db.py`) enchaîne pour chaque ligne : transaction « prendre » → envoi SMTP hors transaction → transaction « enregistrer ». Chaque transaction passe par `db.session_scope`, enveloppé par `contextlib.contextmanager` (c'est un générateur nu, utilisé par `get_db` avec `yield from`) [revue, m1] : un seul endroit valide (CLAUDE.md). Au plus 50 lignes par passage. Toute exception pendant la construction du texte ou l'envoi (pas seulement `EnvoiImpossible`) est enregistrée comme un échec, journalisée avec l'identifiant seul : une ligne défectueuse ne bloque pas la file [revue, m2].
- **T6 — Tâche périodique.** Un fil (`threading.Thread`, démon) démarré par le `lifespan` de FastAPI si `OUTBOX_ENABLED` ; il appelle `traiter_dus()` au démarrage puis toutes les `OUTBOX_POLL_SECONDS` (attente sur un `threading.Event`, arrêt immédiat). Toute exception d'un passage est journalisée (sans détail sensible) et la boucle continue. À l'arrêt, `join` borné (15 s : un échange SMTP en cours dure au plus 6 × 2 s) [revue, m4]. Plusieurs processus ou instances peuvent tourner : T2 et T3 suffisent.
- **T7 — Temps.** `maintenant` est un paramètre des fonctions du service et du repository ; `reserver(..., maintenant=None)` l'obtient de la dépendance `Maintenant` dans le router. Les tests fixent l'heure : aucun ne dort. Les tests de l'API qui lisent `next_attempt_at` fixent `Maintenant` en plus d'`Aujourdhui` [revue, m3].
- **T8 — Envoi.** `courriel.envoyer_message(destinataire, sujet, corps)` : même connexion SMTP qu'`envoyer_code` (fonction interne commune, comportement d'EVOL-001 inchangé et toujours couvert par `test_courriel.py`), même `EnvoiImpossible`. Le corps contient un titre saisi par un utilisateur : texte brut, l'objet du message reste fixe (aucun champ d'en-tête construit à partir d'une saisie).
- **T9 — Tests.** `OUTBOX_ENABLED=false` dans `pytest_configure` : aucun fil pendant les tests. Le faux SMTP d'EVOL-001 reste en place ; une fixture `messages` remplace `courriel.envoyer_message` par une capture, une variante la fait échouer. La concurrence est testée avec deux sessions réelles sur la base de test.

## Étapes

### Étape 1 — Migration 0007 et modèle
- Fichiers : `alembic/versions/0007_email_outbox.py`, `app/models/email_outbox.py`, `app/models/__init__.py`, `tests/test_email_outbox_table.py`, `tests/test_migrations.py`.
- Tests d'abord : CHECK (`kind`, `status`, `attempts`, cohérence `sent_at`, bail), UNIQUE (AC-3), aller-retour 0007 sans toucher `reservations` (AC-11), concordance modèle/migration (test existant).

### Étape 2 — Configuration et envoi générique
- Fichiers : `app/config.py`, `app/check_config.py`, `app/courriel.py`, `tests/test_config.py`, `tests/test_courriel.py`, `tests/conftest.py`.
- Tests d'abord : valeurs par défaut et bornes d'`OUTBOX_POLL_SECONDS`, `OUTBOX_ENABLED` (AC-10) ; `envoyer_message` (hôte, sujet, corps, `EnvoiImpossible`).

### Étape 3 — Repository, service, réservation
- Fichiers : `app/repositories/outbox.py`, `app/services/notifications.py`, `app/services/reservations.py`, `app/routers/reservations.py`, `tests/test_notifications_service.py`, `tests/test_reservations_service.py` (si besoin).
- Tests d'abord : AC-1, AC-2 (service), AC-4 à AC-8 (prise, succès, échec, abandon, bail, SKIP LOCKED, garde) ; une réservation non validée sur le même objet ne bloque pas la prise, et inversement [revue, I1].

### Étape 4 — Reprise et tâche périodique
- Fichiers : `app/reprise_outbox.py`, `app/main.py`, `tests/test_reprise_outbox.py`, `tests/test_api_reservations.py`.
- Tests d'abord : `traiter_dus` de bout en bout sur la base de test (succès, échec qui laisse la réservation intacte) ; boucle (appel au démarrage, erreur journalisée puis poursuite, arrêt) ; `POST /reservations` crée les deux lignes, un 409 n'en crée aucune (AC-1, AC-2, AC-9).

### Étape 5 — Compose, documentation, vérification de bout en bout
- `docker-compose.yml` et `.env.example` : `OUTBOX_ENABLED`, `OUTBOX_POLL_SECONDS` (valeurs par défaut).
- ADR-011 ; `architecture.md`, `backend-donnees.md`, `user-flows/reserver-du-materiel.md`, `runbook.md`, `doc/README.md`, journal.
- AC-12 : pile isolée `-p gearshare-evol002` (ports 18000, 18080, 18025), suites complètes lancées dans ce projet isolé, puis `down -v` de ce seul projet : `gearshare_pgdata` n'est jamais touché.

## Migration et retour arrière

- 0007 est additive (nouvelle table). Downgrade : `DROP TABLE email_outbox`, qui perd les notifications en attente et l'historique des envois, pas les réservations. Exécuté seulement sur la base de test et sur la pile isolée.

## Traçabilité AC → tests

- AC-1 : `test_notifications_service.py::test_reserver_prevoit_deux_notifications`, `test_api_reservations.py::test_reservation_prevoit_les_notifications`.
- AC-2 : `test_notifications_service.py::test_reservation_refusee_sans_notification` ; `test_api_reservations.py::test_conflit_ne_prevoit_aucune_notification`, `::test_echec_de_l_outbox_annule_la_reservation` (HTTP, session neuve) [revue, I2].
- AC-3 : `test_email_outbox_table.py::test_doublon_refuse`.
- AC-4 : `test_notifications_service.py::test_contenu_des_messages`, `test_reprise_outbox.py::test_traiter_dus_envoie_et_marque`.
- AC-5 : `test_reprise_outbox.py::test_echec_d_envoi_replanifie_sans_toucher_la_reservation`, `test_notifications_service.py::test_delais_croissants`.
- AC-6 : `test_notifications_service.py::test_abandon_apres_cinq_echecs`, `::test_bail_expire_au_cinquieme_essai_abandonne`.
- AC-7 : `test_notifications_service.py::test_bail_valide_empeche_une_seconde_prise`, `::test_bail_expire_reprise_et_garde`.
- AC-8 : `test_notifications_service.py::test_ligne_verrouillee_sautee`, `::test_prise_et_reservation_ne_se_bloquent_pas` [revue, I1].
- AC-9 : `test_reprise_outbox.py::test_tache_*`.
- AC-10 : `test_config.py::test_config_outbox_*`.
- AC-11 : `test_migrations.py::test_migration_0007_aller_retour`, `test_email_outbox_table.py`.
- AC-12 : vérification réelle (journal).

## Risques

- Voir la fiche, § 6. En plus : le `lifespan` ajouté à `main.py` s'exécute pour chaque `TestClient` ; avec `OUTBOX_ENABLED=false`, il ne fait rien.
