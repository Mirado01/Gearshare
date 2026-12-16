# SOCLE-S3a — Configuration, base de test, session et migrations

- **Statut :** **validée par nous le 2026-12-16** (relecture humaine, décisions D1 et D7, cinq corrections, puis précision EA-2 et acceptation de quatre critères complémentaires). Deux critères complémentaires restent à valider (§9).
- **Fiche parente :** [SOCLE-001](SOCLE-001-socle-technique.md). Cette fiche précise l'étape S3a ; elle n'ajoute aucun AC à SOCLE-001, elle précise ceux qui y figurent déjà.
- **Plan :** section S3a de [PLAN-SOCLE-001](../implementation-plans/PLAN-SOCLE-001.md)
- **Décisions liées :** ADR-000, ADR-001, [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) (proposé avec cette fiche)
- **Critique du reviewer :** [PLAN-SOCLE-S3a-review.md](../reviews/PLAN-SOCLE-S3a-review.md)

Comme pour SOCLE-001, les sections « hypothèse » et « métrique » sont sans objet pour de l'infrastructure.

## 1. Problème

Après S2, le backend répond sur `/health`, mais :

- il ne lit aucune configuration : l'URL de la base n'existe nulle part ;
- il n'a ni engine, ni session, ni frontière transactionnelle ;
- aucune migration n'existe, donc aucune fonctionnalité ne peut créer sa première table (`users`, FEATURE-001) ;
- la suite de tests n'a pas de base PostgreSQL : impossible de tester une contrainte (UNIQUE, CHECK, exclusion) sur une vraie base.

**Sources des exigences** (et non hypothèses de l'agent) :

- cours, séance 4, §5.4 et §5.6, p. 9 : engine et session injectée par dépendance FastAPI, Alembic avec relecture des migrations, configuration par l'environnement (12-factor), base PostgreSQL de test isolée avec session de test et nettoyage ;
- cours, séance 3, §4.4, p. 8 : transaction, `COMMIT` ou `ROLLBACK` ;
- cahier de cadrage, §6, p. 18 : « Lancer les migrations Alembic automatiquement ou documenter une procédure fiable et intégrée au démarrage » et « les erreurs de configuration sont explicites » ;
- CLAUDE.md : session injectée, frontière transactionnelle centralisée, migration relue avec retour arrière pensé, base de test isolée ;
- notre relecture humaine de S2 (point de vigilance) : la configuration et les migrations ne doivent pas s'exécuter à l'import de l'application ni à chaque création du client de test.

## 2. Utilisateurs

- **Nous, l'équipe :** nous voulons ajouter une table par migration et la tester sur une vraie base, sans jamais toucher aux données de l'application.
- **L'enseignant :** il veut que `docker compose up` sur un clone propre migre la base sans intervention et qu'une configuration fausse produise un message clair.

## 3. Critères d'acceptation de l'étape

Les AC ci-dessous sont ceux de SOCLE-001 qui relèvent de S3a. Les ajouts sont des **critères complémentaires** proposés par l'agent, qui ne viennent ni du professeur ni de SOCLE-001 [revue S3a, M1, M2]. Quatre ont été acceptés par nous le 2026-12-16 ; deux n'ont pas encore été validés explicitement (voir §9).

### AC-4 (partie `DATABASE_URL`) — Configuration explicite

- **Given :** `DATABASE_URL` est absente, ou présente mais mal formée (pas une URL PostgreSQL).
- **When :** le backend démarre (`python -m app.check_config`, appelé par le script de démarrage).
- **Then :** le processus s'arrête avec le code 1 et affiche un message d'une ligne qui nomme la variable, sans trace de pile.
- **[critère complémentaire, proposé par l'agent, accepté par nous le 2026-12-16] Et :** s'il y a plusieurs variables en défaut, une ligne par variable (reformulation de « un message d'une ligne » de SOCLE-001).
- **[critère complémentaire, proposé par l'agent, accepté par nous le 2026-12-16] Et :** une URL au mauvais pilote (`postgresql://`, `postgresql+psycopg2://`) est traitée comme mal formée, puisque l'application ne pourrait pas l'utiliser.
- **[critère complémentaire, proposé par l'agent, **validé par nous le 2026-12-16** après la seconde revue ; distinct des exigences du professeur] Et :** le message n'affiche jamais la valeur reçue (une URL de base contient un mot de passe).

La partie `JWT_SECRET` de l'AC-4 reste en S5.

### AC-9 — Migrations automatiques et réversibles

- **Given :** un volume neuf.
- **When :** le backend démarre.
- **Then :** `alembic current` indique la révision de tête (`0001 (head)`).
- **Et :** `alembic downgrade base` puis `alembic upgrade head` réussissent.
- **[critère complémentaire, proposé par l'agent, accepté par nous le 2026-12-16] Et :** il n'existe qu'une seule tête de migration (pas de branches divergentes).
- **Limite assumée :** avec une migration `0001` vide, l'aller-retour ne devient vraiment significatif qu'à partir de la première table (FEATURE-001).

### AC-10 — Base de test isolée

- **Given :** la suite pytest.
- **When :** elle s'exécute.
- **Then :** elle n'utilise que la base de test (`gearshare_test`), migrée jusqu'à `head` au début de la session, et jamais la base de l'application.
- **Remarque :** cet AC porte sur la suite pytest. Avec notre décision D7 (option b, ADR-004), la commande `docker compose run backend pytest` ne migre pas non plus la base de l'application : l'entrypoint ne migre que pour `uvicorn`.
- **[critère complémentaire, proposé par l'agent, **validé par nous le 2026-12-16** après la seconde revue ; distinct des exigences du professeur] Et :** si l'URL de test ne désigne pas une base dont le nom finit par `_test`, ou si elle est identique à `DATABASE_URL`, la suite s'arrête avant le premier test avec un message explicite.

### AC-2b — Recréation

- **Given :** la pile tourne.
- **When :** `docker compose down -v` puis `docker compose up -d`.
- **Then :** la base de l'application est recréée vide et migrée jusqu'à `head`.
- **Preuve de « vide »** [relecture humaine, correction 4] : une table témoin est créée dans la base de l'application avant `down -v` ; après `up`, la liste des tables du schéma `public` (`\dt`) ne contient que `alembic_version` : la table témoin a disparu et aucune table métier n'existe.
- **[critère complémentaire, proposé par l'agent, accepté par nous le 2026-12-16] Et :** la base de test existe.

## 4. Exigences d'architecture vérifiées (issues de CLAUDE.md, pas des AC de SOCLE-001)

Elles ne sont pas des AC nouveaux : ce sont des règles de CLAUDE.md, que nous vérifions par des tests parce que toutes les fonctionnalités en dépendront.

- **EA-1 Frontière transactionnelle centralisée :** la dépendance de session valide la transaction si la requête réussit, l'annule si une exception remonte (y compris une `HTTPException` levée par une route), et ferme la session dans les deux cas.
- **EA-2 Configuration paresseuse :** importer `app.main`, puis créer `TestClient(app)` et entrer dans son contexte **sans aucune requête HTTP**, ne lisent pas la configuration et n'ouvrent aucune connexion (point de vigilance de notre relecture S2). Aucun appel à `/health`, qui dépendra de la base après S3b [relecture humaine, correction 1 ; précision du 2026-12-16].

## 5. Relier les AC aux tests

| AC / EA | Test pytest (Given / When / Then) ou commande réelle |
|---|---|
| AC-4 | `test_config_database_url_absente_est_signalee`, `test_config_database_url_invalide_est_signalee`, `test_config_database_url_mauvais_pilote_est_signalee`, `test_check_config_affiche_la_variable_sans_trace_de_pile`, `test_check_config_n_affiche_pas_la_valeur_recue`, `test_check_config_accepte_une_configuration_valide` (6 tests) ; commande `docker compose run --rm -e DATABASE_URL=pas-une-url backend true` (code 1, une ligne) |
| AC-9 | `test_migrations_aller_retour`, `test_une_seule_tete_de_migration` ; commande `docker compose exec backend alembic current` après `down -v` / `up` |
| AC-10 | `test_garde_fou_refuse_une_base_sans_suffixe_test`, `test_garde_fou_accepte_une_base_de_test`, `test_garde_fou_refuse_l_url_de_l_application`, `test_garde_fou_refuse_une_url_sans_base_ou_illisible` (fonction) ; `test_la_suite_refuse_une_base_qui_n_est_pas_de_test` (sous-processus pytest), `test_la_session_de_l_application_vise_la_base_de_test` (câblage réel) et `test_alembic_config_pour_refuse_une_base_qui_n_est_pas_de_test` (garde-fou appliqué avant toute migration) ; la suite migre la base de test en début de session |
| AC-2b | Commandes : table témoin créée, `down -v`, `up -d`, `alembic current`, `psql -l`, puis `\dt` sur la base de l'application (seule `alembic_version`) ; vérification manuelle reproductible, sans test pytest |
| EA-1 | `test_session_valide_la_transaction_en_cas_de_succes`, `test_session_annule_la_transaction_en_cas_d_exception`, `test_route_fastapi_valide_ou_annule_selon_la_reponse`, `test_echec_du_commit_ne_renvoie_pas_de_succes` (ajouté après la revue PR, C1 : commit avant la réponse via `SessionDep`) (sur la vraie base de test, sans mock ; fermeture vérifiée par le pool) |
| EA-2 | `test_import_de_l_application_sans_configuration` et `test_creation_du_client_de_test_sans_configuration` (sous-processus Python sans `DATABASE_URL` ni `TEST_DATABASE_URL`, aucune requête HTTP) |

Cas à couvrir (CLAUDE.md, rubrique Tests), adaptés à une étape sans route ni donnée métier :

- **nominal :** configuration valide, migration aller-retour, transaction validée ;
- **données invalides :** URL absente, URL mal formée, mauvais pilote, URL de test illisible ou sans nom de base ;
- **conflit / erreur de dépendance :** exception pendant la transaction (rollback) ;
- **cas limite :** nom de base `gearshare_test_old` ou `test_gearshare` (le suffixe exact compte) ;
- **401, 403, ressource inexistante, créneaux :** sans objet en S3a (aucune route protégée, aucune ressource métier).

## 6. Hors périmètre

- `/health` ne consulte pas encore la base : c'est S3b (AC-6 complet, AC-7).
- Aucune table métier, aucun modèle, aucun repository (ADR-002 ; les couches naissent avec leur premier usage).
- La remise à zéro entre tests (`TRUNCATE`) arrive avec la première table, en FEATURE-001, comme prévu dans SOCLE-001.
- `JWT_SECRET` : S5.
- Pas de service Compose séparé pour les migrations, pas de CI distante.

## 7. Évaluation technique

| Domaine | Impact |
|---|---|
| Base | Création de la base de test au premier démarrage du volume ; table `alembic_version` ; migration `0001` vide. |
| Métier | Aucun. |
| API | Aucune route nouvelle. |
| Autorisation | Aucune. |
| Sécurité | Aucun secret dans le dépôt ; l'URL de la base (avec mot de passe) n'est jamais affichée dans un message d'erreur. |
| Dépendances | Quatre nouvelles : SQLAlchemy, Alembic, psycopg (pilote PostgreSQL), pydantic-settings (ADR-004). |
| Risques | Voir le plan, section S3a. |

**Taille : M** (six commits courts, peu de logique, mais beaucoup de câblage entre Compose, entrypoint, Alembic et pytest).

## 8. Décisions prises par nous (relecture humaine du 2026-12-16)

- **D1 :** SQLAlchemy **2.0.59**.
- **D7 :** option **b**, migrations uniquement lorsque l'entrypoint lance `uvicorn`.
- **D2 à D6 :** choix proposés acceptés, sous réserve des vérifications prévues.

## 9. Point resté ouvert, puis tranché

- Le 2026-12-16 (second prompt), nous avons accepté « les quatre critères complémentaires » que l'agent avait cités dans son résumé : une ligne par variable, mauvais pilote refusé, une seule tête de migration, base de test existante après `down -v`.
- **L'agent avait mal compté :** la fiche en contient six. Deux ne sont donc pas couverts par cette décision et restent à valider : « le message n'affiche jamais la valeur reçue » (AC-4) et « la suite s'arrête si l'URL de test ne finit pas par `_test` ou est identique à `DATABASE_URL` » (AC-10). Ils restent dans le plan, parce qu'ils découlent de la règle de CLAUDE.md « aucun secret » et du garde-fou de D6 (accepté), mais leur statut de critère attend notre décision.
- **Décision (2026-12-16, après la seconde revue) :** nous approuvons ces deux critères, conservés comme **critères complémentaires**, distincts des exigences initiales du professeur :
  - AC-4 : les messages d'erreur n'exposent jamais les valeurs reçues ;
  - AC-10 : la suite de tests refuse toute base qui n'est pas une base de test distincte de la base applicative.

  Ils sont prouvés par des tests automatiques (`test_check_config_n_affiche_pas_la_valeur_recue[3 cas]`, `test_la_suite_refuse_une_base_qui_n_est_pas_de_test[3 cas]`).
