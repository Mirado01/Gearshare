# Critique de la fiche et du plan FEATURE-004 — Réserver du matériel sur un créneau

- **Date :** 2026-12-17.
- **Objet :** fiche et plan de FEATURE-004, avant implémentation.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule ; ce n'est pas une review par un pair. Suites décidées par l'agent par délégation ; l'équipe fera la validation finale.

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau ; le texte est inchangé._

Revue de la fiche et du plan de FEATURE-004 (lecture seule)

Fichiers relus :
- /home/mirado/Projets/GearShare/doc/features/FEATURE-004-reserver-du-materiel.md
- /home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-004-reserver-du-materiel.md

J'ai aussi lu le code existant : repositories/users.py, errors.py, routers/items.py, schemas/items.py, models/__init__.py, models/item.py, 0003_items.py, tests/conftest.py, test_migrations.py, et côté frontend pages_materiel.py et api_client.py.

### Verdict

Le plan est bon et peut être exécuté après deux corrections importantes (I1, I2). Je n'ai trouvé aucun problème critique. Les choix d'intégrité tiennent, et je l'ai vérifié par une sonde, pas seulement par lecture :
- la contrainte d'exclusion GiST avec `daterange(..., '[]')` refuse bien un jour commun et accepte les créneaux adjacents ;
- la traduction de l'erreur par le nom de la contrainte, sur le modèle de users.py, est possible ;
- les dates extrêmes et le fuseau horaire ne provoquent pas d'erreur 500.

#### Sondes exécutées

Toutes dans un conteneur `run --rm`, sur la base `*_test`, dans une transaction annulée, sans rien laisser en place :
- `ZoneInfo("Europe/Paris")` fonctionne dans l'image du backend (python:3.12.14-slim) et donne 2026-12-17. tzdata est présent, donc pas de 500 au calcul de « aujourd'hui ».
- J'ai créé une table de sonde avec CHECK `end_date >= start_date` et `ExcludeConstraint((item_id,'='),(daterange(start_date,end_date,'[]'),'&&'), using='gist')`, après `CREATE EXTENSION IF NOT EXISTS btree_gist`. Une réservation existe du 10 au 12 :
  - 12→12 : `IntegrityError`, sqlstate 23P01, `diag.constraint_name = excl_sonde`. La traduction par nom marche.
  - 13→15 (adjacent) : accepté.
  - 15→14 (dates inversées) : 23514, `ck_reservations_sonde_periode_ordonnee`. Le CHECK est évalué avant l'index d'exclusion, donc on n'obtient pas l'erreur 22000 de `daterange`. La convention de nommage préfixe bien `ck_reservations_`.
  - 9999-12-30 → 9999-12-31 : accepté (le risque R3 est donc écarté).
- `compare_metadata` avec cette table : `[]`, sans avertissement. `filterwarnings=error` ne fera donc pas échouer `test_modele_et_migration_concordent`. Mais Alembic ne compare ni les contraintes d'exclusion ni les CHECK (voir m1).
- Pydantic `date` (sans base) :
  - accepte `1798761600` et `"1798761600"` (timestamp Unix, donne 2027-01-01) ;
  - refuse `"20270110"`, `"2027-1-5"`, `""` et `"2027-02-30"` ;
  - accepte `"2027-01-10T00:00:00"` ;
  - dans tous les cas d'erreur, la saisie n'est pas recopiée par errors.py, qui ne garde que loc, type et msg.

### Important

#### I1 — Les tests de l'API dépendent de l'horloge réelle : ils casseront à une date fixe, ou par intermittence vers minuit

- **Endroit :** plan, étapes 2 et 3. Fiche, AC-5 (« aujourd'hui accepté ») et AC-7 (« terminées exclues »).
- **Problème :** seul le service reçoit `aujourd_hui` en paramètre. Les tests de l'API passent par le router, qui utilise l'horloge réelle. Deux conséquences :
  - toute date écrite en dur dans les tests de l'API (10 au 12 janvier 2027, comme dans l'exemple de l'AC-2) deviendra « dans le passé » et donnera 422 à partir de janvier 2027. La suite cassera sans qu'aucune ligne de code ait changé ;
  - si un test calcule « aujourd'hui » avec `date.today()` (UTC dans le conteneur) alors que l'API utilise Paris, les tests « aujourd'hui accepté », « hier refusé » et « terminées exclues » échoueront entre 23 h et minuit, heure de Paris.
- **Preuve :** lecture du plan. L'étape 2 dit « passée en paramètre pour que les tests restent déterministes », mais l'étape 3 ne prévoit rien pour les tests HTTP.
- **Correction proposée :**
  - exposer « aujourd'hui » comme une dépendance FastAPI, par exemple `Aujourdhui = Annotated[date, Depends(aujourd_hui)]` ;
  - la fixer dans les tests de l'API avec `app.dependency_overrides`. Cela fixe une entrée ; ce n'est pas un mock de la règle testée ;
  - ajouter un test unitaire de la fonction de calcul qui prend l'instant en paramètre : par exemple `aujourd_hui(datetime(2026,12,31,23,30,tzinfo=UTC)) == date(2027,1,1)`. C'est le seul test qui prouve D4 (Paris et non UTC) ;
  - à défaut, exiger dans le plan des dates relatives à `aujourd_hui()` partout, et ne garder aucune date en dur dans les tests de l'API.

#### I2 — L'AC-2 « y compris pour deux demandes simultanées » n'a pas de test pytest

- **Endroit :** fiche, AC-2. Plan, § 4 (traçabilité) et étape 7.
- **Problème :** la seule preuve prévue pour le cas concurrent est une vérification manuelle sur le clone (étape 7). Or CLAUDE.md exige que chaque AC soit relié à au moins un test pytest. Les tests de la contrainte (`test_chevauchement_refuse_en_base`) sont séquentiels : ils ne prouvent pas que la seconde transaction, bloquée sur l'index puis débloquée par le commit de la première, reçoit 23P01 et non une autre erreur, puis qu'elle est traduite en 409 par le chemin réel (point de sauvegarde et `get_db`).
- **Preuve :** lecture du plan, § 4 : « vérification simultanée (étape 7) ».
- **Correction proposée :** ajouter un test de service déterministe à deux sessions :
  1. la session A réserve et fait `flush()`, sans commit ;
  2. un fil lance la réservation de B sur les mêmes jours ; B se bloque ;
  3. A fait `commit()` ;
  4. on vérifie que B lève `CreneauIndisponible`, que sa session reste utilisable (son commit passe) et qu'une seule ligne existe en base.

  Prévoir un `join(timeout=…)` pour ne jamais bloquer la suite, et fermer les deux sessions dans un `finally`. La vérification manuelle de l'étape 7 peut rester en complément.

### Mineur

#### m1 — Rien ne vérifie la définition de la contrainte d'exclusion dans le modèle

- **Endroit :** plan, étape 1, `test_noms_des_contraintes` et `test_modele_et_migration_concordent`.
- **Problème :** `compare_metadata` ignore les contraintes d'exclusion et les CHECK (sonde : `[]`). Le modèle peut donc diverger de la migration (`'[)'` au lieu de `'[]'`, colonne oubliée) sans qu'aucun test échoue. Les tests de comportement portent sur la base migrée, donc la base réelle reste protégée. Mais le modèle sert aussi de référence documentaire.
- **Correction proposée :** soit un test qui compare `pg_get_constraintdef` de `excl_reservations_creneau` avec un texte attendu, soit un commentaire explicite indiquant que les tests de comportement sur la base migrée font foi.

#### m2 — « Dates ISO AAAA-MM-JJ » n'est pas tout à fait vrai

- **Endroit :** fiche, AC-1 et AC-5.
- **Problème :** l'API acceptera aussi un timestamp Unix (`1798761600` ou `"1798761600"`, qui donnent 2027-01-01) et `"2027-01-10T00:00:00"` (sonde). Il n'y a pas de 500, mais le contrat écrit est faux.
- **Correction proposée :** soit documenter cette tolérance, soit ajouter un `BeforeValidator` qui exige une chaîne au format `^\d{4}-\d{2}-\d{2}$`. Ne pas utiliser `strict=True` : en mode Python, il refuserait aussi les chaînes ISO.

#### m3 — Deux formes de corps différentes pour un 422

- **Endroit :** plan, étapes 2 et 3.
- **Problème :** les 422 de pydantic (dates inversées, format) renvoient la liste `{loc, type, msg}`. Le 422 « date dans le passé », levé par le service puis traduit par le router, renverra une chaîne. Le frontend ne lit que le statut, donc il n'y a pas de bogue, mais le contrat de l'API est incohérent.
- **Correction proposée :** fixer le corps du 422 « passé » dans l'AC-5, par exemple `{"detail":"La réservation ne peut pas commencer dans le passé"}`, et le tester mot pour mot.

#### m4 — La fiche ne dit pas comment la page d'erreur est réaffichée dans le frontend

- **Endroit :** plan, étape 5. Fiche, AC-12.
- **Problème :** pour réafficher la page de l'annonce en 409, 422 ou 403, le POST doit relire l'annonce et ses périodes, ce qui fait deux appels de plus. Le plan ne dit pas ce qui se passe si ces lectures échouent. Un cas existe déjà : `_IDENTIFIANT` accepte jusqu'à 19 chiffres, donc des valeurs au-delà de 2⁶³−1. `POST /materiel/9300000000000000000/reservations` reçoit alors un 422 de l'API sur `item_id`, ce qui afficherait « Dates invalides », puis la relecture de l'annonce renvoie `INTROUVABLE`.
- **Correction proposée :**
  - préciser que si la relecture renvoie `INTROUVABLE`, on affiche la page 404 ; si elle renvoie `SESSION_REFUSEE`, on redirige vers `/connexion` ;
  - préciser que les erreurs 503 et 502 suivent le chemin commun ;
  - ajouter un test pour l'identifiant au-delà de BIGINT (résultat attendu : 404).

#### m5 — Le message de confirmation peut s'afficher avec un lien forgé

- **Endroit :** fiche, D9 et AC-11.
- **Problème :** `?reservation=confirmee` affiche « Votre réservation est confirmée. » à quiconque ouvre ce lien, même sans réservation. Il n'y a aucun risque de sécurité ni de fuite, mais le message peut tromper.
- **Correction proposée :** l'accepter et le noter comme limite du MVP dans la fiche. Pas de changement de code nécessaire.

#### m6 — Des cas limites listés dans la fiche n'ont pas de test

- **Endroit :** plan, étapes 2 et 3.
- **Problème :** trois cas ne sont pas couverts :
  - R3 : aucun test nominal avec `9999-12-31` au niveau de l'API (l'insertion en base est vérifiée par ma sonde) ;
  - le cas « toute autre erreur remonte » du repository : rien ne prouve qu'une violation de clé étrangère reste une `IntegrityError` et n'est pas déguisée en `CreneauDejaPris` ;
  - AC-7 : aucun test d'une réservation qui se termine exactement aujourd'hui (elle doit apparaître dans la liste).
- **Correction proposée :** ajouter ces trois tests. Ils sont courts, et le troisième dépend de I1.

### Points vérifiés sans remarque

- Ordre de validation et autorisation :
  - l'emprunteur vient du jeton et `extra="forbid"` refuse `borrower_id` ;
  - l'ordre « 404 puis 403 puis passé » est clair ;
  - l'erreur 401 passe avant la validation du corps (même mécanisme que `CompteCourant` dans items) ;
  - D7 ne renvoie pas l'identité de l'emprunteur.
- Intégrité et concurrence :
  - le point de sauvegarde et le `flush()` reprennent le modèle de users.py, et l'erreur se traduit par le nom de la contrainte ;
  - la contrainte n'est pas différée, donc la violation apparaît au `flush()` ;
  - deux demandes en conflit ne s'interbloquent pas : la seconde attend la première.
- Base et migration :
  - `_vider_les_tables` prend automatiquement en compte la nouvelle table, et TRUNCATE CASCADE gère la clé étrangère ;
  - la migration ne fait qu'ajouter des objets. La descente détruit les réservations, ce qui est dit. Garder l'extension est cohérent, et `IF NOT EXISTS` permet de remonter après une descente.
- Frontend :
  - AC-13 (aucun attribut `min`, `max` ou `required`, dates transmises telles quelles) respecte l'absence de règle métier dans le frontend ;
  - `item_id` est pris dans l'URL, pas dans le formulaire.

## Suites données (agent, par délégation)

| Remarque | Suite | Où |
|---|---|---|
| I1 | Retenue : dépendance FastAPI `Aujourdhui` (date de Paris) fixée par `dependency_overrides` dans les tests de l'API ; aucune date en dur relative à l'horloge réelle ; test de `aujourd_hui(instant)` à 23 h 30 UTC le 31 décembre → 1er janvier. | plan, étapes 2 et 3 |
| I2 | Retenue : test de service à deux sessions concurrentes (fil, `join` borné, sessions fermées dans `finally`). | plan, étape 2 ; § 4 |
| m1 | Retenue : test comparant `pg_get_constraintdef` de `excl_reservations_creneau` au texte attendu. | plan, étape 1 |
| m2 | Retenue sous forme documentaire : tolérance de pydantic (horodatage Unix, `T00:00:00`) notée dans l'AC-1 ; pas de validateur supplémentaire (sans danger, le frontend envoie l'ISO du champ date). | fiche AC-1 |
| m3 | Retenue : corps fixe `{"detail":"La réservation ne peut pas commencer dans le passé"}`, testé mot pour mot. | fiche AC-5 ; plan, étape 3 |
| m4 | Retenue : la relecture après un refus suit les mêmes traductions (`INTROUVABLE` → 404, `SESSION_REFUSEE` → connexion, 503/502 communs) ; test d'un identifiant au-delà de BIGINT → 404. | fiche AC-12 ; plan, étape 5 |
| m5 | Retenue : limite documentée. | fiche D9 |
| m6 | Retenue : `9999-12-31` accepté par l'API ; clé étrangère violée → `IntegrityError` qui remonte (pas `CreneauDejaPris`) ; réservation se terminant aujourd'hui listée. | plan, étapes 2 et 3 |
