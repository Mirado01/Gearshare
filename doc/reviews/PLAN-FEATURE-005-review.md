# Revue du plan FEATURE-005 — Consulter son historique de prêts

- **Date :** 2026-12-17.
- **Objet :** `doc/features/FEATURE-005-historique-des-prets.md` et `doc/implementation-plans/PLAN-FEATURE-005-historique-des-prets.md`, avant toute implémentation.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule, une passe. Ce n'est pas une review par un pair. Les suites ont été décidées par l'agent, par délégation de l'équipe (demande du 2026-12-17).

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau ; le texte est inchangé._

### Revue de la fiche et du plan FEATURE-005 (une passe, lecture seule)

**Verdict :** la fiche et le plan sont implémentables après deux corrections importantes : l'affirmation de D5 sur le tri, et la preuve de AC-8. Je n'ai trouvé aucun problème critique. L'isolation est garantie par construction : le compte vient du jeton, les routes n'ont aucun paramètre d'utilisateur, et `/users/{id}` n'existe pas, donc l'ordre des routes ne pose pas de problème. La règle de statut est bien placée dans le service, la date vient de la dépendance `Aujourdhui`, et aucune migration n'est nécessaire.

**Méthode :** lecture seule. Je n'ai lancé aucune sonde Docker ni aucun test, et je n'ai touché ni à la pile ni à la base. J'ai lu :
- `backend/app/{repositories,services,routers,schemas}/reservations.py`, `backend/app/dependencies.py`, `backend/app/routers/users.py` et les modèles ;
- `backend/tests/test_api_reservations.py` ;
- `frontend/app/api_client.py`, `frontend/app/main.py`, `frontend/app/pages_materiel.py` et `frontend/app/templates/base.html`.

#### Critique (C)

Aucune.

#### Important (I)

**I1 — L'affirmation de D5 sur le tri est fausse.**
- **Endroit :** fiche, § 7, D5 : « date de début décroissante, puis `id` décroissant : les réservations à venir en premier, puis en cours, puis terminées ».
- **Problème :** le tri par `start_date DESC` ne regroupe pas les statuts dès que les réservations portent sur des objets différents. C'est le cas courant pour les emprunts comme pour les prêts d'un étudiant qui a plusieurs objets. La contrainte d'exclusion n'empêche les chevauchements que sur un même objet.
- **Contre-exemple :** avec aujourd'hui = 10/03,
  - X, objet 1, du 01/03 au 31/03 → `en_cours` ;
  - Y, objet 2, du 05/03 au 06/03 → `terminee`.

  Le tri donne Y (terminée) avant X (en cours). Il place aussi les réservations à venir les plus lointaines avant les plus proches, ce qui ne sert pas l'objectif de US-1 (« organiser la remise »).
- **Preuve :** raisonnement sur le tableau de AC-3 et sur `excl_reservations_creneau`, qui porte sur `item_id`.
- **Correction (au choix, décision réversible) :**
  - (a) Garder le tri simple, retirer la promesse « à venir, puis en cours, puis terminées » de D5, et ajouter au test de tri un cas à cheval sur deux objets, pour que le comportement documenté soit celui qui est testé.
  - (b) Trier par groupe de statut puis par date. Ce tri dépend du jour : il doit alors être fait dans le service, pas dans le SQL, et être testé avec le contre-exemple ci-dessus.

  Dans les deux cas, le test de tri doit aussi contenir deux réservations avec le même `start_date` sur deux objets différents. C'est le seul moyen de vérifier le critère secondaire `id DESC` de AC-1.

**I2 — Le test prévu pour AC-8 ne prouve pas « une seule requête SQL ».**
- **Endroit :** plan, étape 2, `test_une_seule_requete_par_liste` (« même nombre de requêtes pour 1 et 3 réservations »).
- **Problème :**
  - Au niveau de l'API, le compte inclut aussi la lecture du compte courant (`accounts.obtenir_compte`) et tout ce que fait la dépendance de session.
  - Comparer 1 et 3 réservations détecte un N+1 linéaire. En revanche, le test ne vérifie pas l'énoncé de AC-8 (« une seule requête »), ni une deuxième requête fixe, par exemple un chargement différé du compte.
  - Si toutes les réservations portent sur le même objet et le même propriétaire, un chargement paresseux mis en cache par l'identity map donnerait aussi un compte constant et masquerait un N+1 par objet.
- **Correction :**
  - Compter au niveau du repository (`emprunts_de` et `prets_de`) et vérifier `== 1` exactement, avec des réservations sur au moins deux objets de deux propriétaires différents, et pour les prêts deux emprunteurs différents.
  - Facultatif : garder le test de l'API comme test de non-régression, sur la différence entre les deux comptages.

#### Mineur (m)

**m1 — Le plan n'impose pas d'assertion forte pour `test_parametre_utilisateur_ignore` (AC-4).**
- **Problème :** si B n'a aucune réservation, `?user_id=<id de B>` renvoie la liste de A, et le test passe même si le paramètre était pris en compte de travers.
- **Correction :** A et B ont chacun un historique non vide et différent. On vérifie que la réponse de A avec `?user_id=<B>` est strictement égale à sa réponse sans paramètre, et qu'elle ne contient aucun identifiant de réservation de B.

**m2 — Une confusion d'alias dans la jointure doit être détectée.**
- **Problème :** la jointure sur `users` change de sens entre les deux listes (propriétaire pour les emprunts, emprunteur pour les prêts). Une erreur d'alias renverrait l'e-mail de l'utilisateur lui-même au lieu de celui de l'autre partie.
- **Correction :** dans `test_mes_emprunts_200_contenu_et_tri` et `test_mes_prets_200_contenu_et_tri`, comparer la liste complète (égalité stricte des dictionnaires, comme `test_periodes_d_un_objet` dans F4) et vérifier explicitement que `owner_email` et `borrower_email` sont différents de l'e-mail du titulaire du jeton.

**m3 — Le plan omet la convention existante du client frontend sur la forme du jeton.**
- **Endroit :** plan, étape 3.
- **Problème :** toutes les fonctions protégées de `frontend/app/api_client.py` (`publier`, `lire_materiel`, `rechercher`, `reserver`, `lire_periodes`) commencent par `if not _FORME_JETON.fullmatch(jeton): return Refus.SESSION_REFUSEE`, sans appel à l'API.
- **Correction :** l'appliquer à `lire_emprunts` et `lire_prets`, et ajouter le cas « cookie mal formé → connexion » aux tests du client et de la page.

**m4 — Le test 503 (AC-7) ne vérifie que le chemin de l'authentification.**
- **Problème :** avec la fixture `base_injoignable`, le 503 vient de `get_current_user`, qui lit la base avant toute requête de l'historique. C'est aussi vrai pour F4, et c'est acceptable puisque le mécanisme est commun (`errors.py`). Il faut seulement le dire : la fiche ne doit pas laisser croire que la requête de l'historique elle-même est couverte.
- **Correction :** une phrase dans le plan ou dans le test. Pas de test supplémentaire.

**m5 — La forme de « compte supprimé » (AC-6) n'est pas précisée.**
- **Problème :** il n'existe pas de suppression de compte dans le MVP, et les clés étrangères de `reservations` et `items` n'ont pas de `ondelete`. Supprimer en SQL un compte qui a des réservations échouerait.
- **Correction :** comme dans `test_base_injoignable_503`, utiliser un jeton valide dont le sujet ne correspond à aucun compte (`create_access_token` sur un identifiant absent), et le dire dans le plan.

**m6 — Méthode de création des réservations passées dans les tests de l'API.**
- **Endroit :** plan, étape 1 : « réservations du passé créées par le service avec un jour antérieur (aucune écriture SQL directe) ».
- **Problème :** ce choix convient au service. Pour les tests de l'API (`test_statuts_avec_jour_fixe`), F4 a inséré les réservations en SQL (`test_periodes_d_un_objet`).
- **Correction :** choisir une seule méthode et la dire. Je recommande de déplacer `app.dependency_overrides[get_aujourd_hui]` vers une date antérieure, de faire un `POST`, puis de revenir au jour de référence. Cela évite le SQL dans les tests de l'API et garde la règle « pas dans le passé » active.

#### Ce que j'ai vérifié et qui ne pose pas de problème

- **Isolation et 401/403 :** aucune ressource d'autrui n'est adressable, donc il n'y a ni 403 ni 404 à prévoir, et la fiche le justifie (§ 6). `PropreObjet` empêche qu'une même réservation apparaisse dans les deux listes d'un même compte.
- **Frontière de date :** `en_cours` inclut `end_date = jour`, ce qui est cohérent avec `periodes_non_terminees` (`end_date >= jour`) de F4.
- **Contrat de l'API :** un `status` typé `Literal` côté API et un statut inconnu → 502 côté frontend sont cohérents. AC-12 est bien testé par un statut volontairement incohérent avec les dates.
- **Périmètre :** pas de pagination, de filtre ni d'annulation. L'exposition de l'e-mail entre les deux parties est conforme à D3.

**Fichiers concernés :**
- /home/mirado/Projets/GearShare/doc/features/FEATURE-005-historique-des-prets.md
- /home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-005-historique-des-prets.md
- /home/mirado/Projets/GearShare/frontend/app/api_client.py (convention `_FORME_JETON`)
- /home/mirado/Projets/GearShare/backend/tests/test_api_reservations.py (modèles pour les tests 401, 503 et à égalité stricte)

## Suites données (agent, par délégation)

| Remarque | Suite | Où |
|---|---|---|
| I1 | Retenue, option (b) : le service trie par groupe de statut (en cours, puis à venir, puis terminées). Dans le groupe « à venir », du début le plus proche au plus lointain ; dans les autres, du plus récent au plus ancien ; à début égal, `id` décroissant. Le contre-exemple du reviewer et deux réservations de même début sont testés. | fiche (AC-1, D5), plan (étape 1) |
| I2 | Retenue : comptage au niveau du repository, `== 1` exactement, avec deux objets de deux propriétaires (emprunts) et deux emprunteurs (prêts). Pas de test de comptage dans l'API. | plan (étape 1, AC-8) |
| m1 | Retenue : A et B ont chacun un historique non vide ; égalité stricte avec la réponse sans paramètre. | plan (étape 2) |
| m2 | Retenue : comparaison de la liste complète, et e-mail de l'autre partie différent de celui du titulaire. | plan (étape 2) |
| m3 | Retenue : contrôle `_FORME_JETON` sans appel à l'API ; cas du cookie mal formé testé. | plan (étapes 3 et 4) |
| m4 | Retenue : le test 503 couvre le mécanisme commun (lecture du compte), ce qui est dit dans le plan. | plan (étape 2) |
| m5 | Retenue : « compte supprimé » = jeton valide dont le sujet n'existe pas. | fiche (AC-6), plan (étape 2) |
| m6 | Retenue : les réservations passées sont créées par `POST` avec un jour antérieur (dépendance remplacée), puis lues au jour de référence. Aucun SQL direct. | plan (étapes 1 et 2) |
