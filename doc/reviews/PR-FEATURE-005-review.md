# Revue de la PR FEATURE-005 — Consulter son historique de prêts

- **Date :** 2026-12-17.
- **Objet :** `git diff main...feature/historique-prets`, commits `ad7c0be` à `50acdc6`.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule, une seule passe. Ce n'est pas une review par un pair. Les suites ont été décidées par l'agent, par délégation ; l'équipe fera la validation finale.

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau ; le texte est inchangé._

### Revue de la PR `feature/historique-prets` (FEATURE-005), une passe, lecture seule

**Verdict : favorable, à fusionner après validation humaine.** Je n'ai trouvé aucun problème critique ni important. Il reste deux écarts mineurs dans la documentation et une remarque mineure sur un test.

**Méthode :**
- J'ai lu en entier `git diff main...feature/historique-prets`, sur les 21 fichiers, suppressions comprises.
- J'ai aussi lu `pages_comptes._formulaire`, `_vers_la_connexion`, `session.lire_session`, `dependencies.get_aujourd_hui`, ainsi que les migrations 0003 et 0004 (index).
- Je n'ai lancé aucune sonde Docker ni aucun test. Je me fonde sur les résultats déjà obtenus par l'agent (backend 322, frontend 302). Je n'ai touché ni à la pile ni à la base.

#### Critique (C)

Aucun.

#### Important (I)

Aucun.

#### Mineur (m)

**m1 — La traçabilité de AC-12 dans le plan cite le mauvais test.**
- **Endroit :** `doc/implementation-plans/PLAN-FEATURE-005-historique-des-prets.md`, § 4, ligne AC-12.
- **Problème :** la ligne cite `test_historique_affiche_les_deux_parties` (« le libellé suit le statut reçu, même incohérent avec les dates »). Or ce test utilise des dates cohérentes avec le statut. Le test qui vérifie vraiment AC-12 est `test_historique_libelle_suit_le_statut_recu` (`frontend/tests/test_historique.py`) : statut `a_venir` sur des dates de l'an 2000.
- **Preuve :** lecture.
- **Correction :** remplacer le nom du test dans le tableau. Le § 3, étape 4, ne liste pas non plus ce test, il faut l'y ajouter.

**m2 — La liste des gabarits dans l'architecture n'est pas à jour.**
- **Endroit :** `doc/architecture/architecture.md`, ligne `app/templates/`.
- **Problème :** `historique.html` n'y figure pas, alors que le diff ajoute bien la ligne `app/pages_historique.py`.
- **Preuve :** lecture du diff.
- **Correction :** ajouter `historique.html` à la liste.

**m3 — Le critère secondaire « id décroissant » n'est pas vérifié indépendamment dans le service.**
- **Endroit :** `backend/app/services/reservations.py`, `_historique`, clé `-e.id`.
- **Problème :** le SQL trie déjà par `start_date DESC, id DESC`, et `sorted` est stable. Sans `-e.id`, `test_ordre_par_statut_puis_date` passerait encore. Le comportement promis par AC-1 et D5 reste garanti dans les deux cas, donc ce n'est pas un défaut fonctionnel : le test vérifie le résultat, pas la ligne.
- **Preuve :** raisonnement sur la stabilité du tri (aucune sonde lancée).
- **Correction :** aucune n'est nécessaire. Au plus, une phrase dans le plan : « à début égal, l'ordre vient du SQL, le service le conserve ».

#### Points vérifiés, sans problème

**Isolation (AC-4) :**
- Les deux routes ne prennent que `CompteCourant`. `emprunts_de` filtre sur `Reservation.borrower_id == compte_id`, et `prets_de` sur `Item.owner_id == compte_id`.
- Les alias sont corrects : propriétaire joint sur `Item.owner_id` pour les emprunts, emprunteur sur `Reservation.borrower_id` pour les prêts.
- `/users/me/borrowings` ne peut pas entrer en conflit avec `GET /users/me`, et aucune route `/users/{id}` n'existe.
- Les tests sont à trois comptes, dans les deux sens. Le test `?user_id=` compare à l'égalité stricte des historiques non vides et différents.

**Exposition de données :**
- `EmpruntRead` et `PretRead` n'exposent que les sept champs prévus. Ni `borrower_id`, ni `owner_id`, ni `password_hash` ne sont exposés.
- `test_aucun_champ_interne` compare l'ensemble exact des clés.
- `validation_alias` n'affecte pas le nom sérialisé (`status`, `owner_email`, `borrower_email`), et les tests en égalité stricte le confirment.

**Revue du plan, remarques réellement traitées :**
- **I1 :** tri par groupe dans le service. Le contre-exemple (en cours sur b1, terminée sur b2 commençant plus tard) et l'ordre des réservations à venir sont testés. Le test est discriminant : le SQL renvoie « loin » avant « proche ».
- **I2 :** comptage au niveau du repository, `== 1` exactement, après `expire_all()`. Il porte sur deux objets, deux propriétaires et deux emprunteurs. Le test n'est pas vide de sens : un écouteur muet donnerait 0, donc un échec.
- **m1 à m6 :** tous présents, aux endroits indiqués dans la table des suites.

**Frontières de date (AC-3) :**
- `statut` suit exactement le tableau de la fiche. Les cinq frontières sont testées.
- « Aujourd'hui » est la date de Paris, via `get_aujourd_hui`, et il est fixé dans les tests de l'API.

**Erreurs 500 possibles :**
- **Backend :** colonnes `NOT NULL`, jointures internes sur des FK `NOT NULL`, et aucune suppression d'objet ou de compte dans le MVP. Aucune ligne ne peut être perdue ni valoir `None`.
- **Frontend :** `_entree` vérifie le type de chaque champ. `KeyError`, `TypeError` et `ValueError` deviennent 502. Un statut inconnu donne 502 avant que le gabarit cherche son libellé, donc `libelles[e.statut]` ne peut pas lever d'erreur.

**XSS :**
- Le titre et l'e-mail sont échappés par l'échappement automatique de Jinja2, et le test d'échappement porte sur le titre.
- Le `href` n'utilise qu'un `item_id` dont `_entier` a vérifié que c'est un entier.

**Frontend :**
- Aucune comparaison de dates.
- Sans cookie : 303 sans effacement. Avec un cookie mal formé ou un 401 sur l'une ou l'autre liste : 303 avec effacement du cookie, ce qui est conforme au parcours.
- `no-store` est testé.
- `_formulaire` pose un cookie anti-CSRF inutile sur une page sans formulaire. C'est sans effet et identique à `/profil`, donc je ne le compte pas comme un défaut.

**Documentation :**
- `backend-donnees.md`, le runbook et `user-flows/historique-des-prets.md` correspondent au code : routes, ordre D5, table des erreurs.
- Les index cités existent : `ix_items_owner_id` (0003) et `ix_reservations_borrower_id` (0004).

**Fichiers concernés :**
- `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-005-historique-des-prets.md` (m1)
- `/home/mirado/Projets/GearShare/doc/architecture/architecture.md` (m2)
- `/home/mirado/Projets/GearShare/backend/app/services/reservations.py` (m3)
- `/home/mirado/Projets/GearShare/frontend/tests/test_historique.py` (le test qui vérifie réellement AC-12)

## Suites données (agent, par délégation)

| Remarque | Suite | Où |
|---|---|---|
| m1 | Retenue : AC-12 est relié à `test_historique_libelle_suit_le_statut_recu`, ajouté aussi à l'étape 4. | plan (§ 3 et § 4) |
| m2 | Retenue : `historique.html` ajouté à la liste des gabarits. | `doc/architecture/architecture.md` |
| m3 | Retenue sous la forme proposée : une phrase dans le plan. Le code n'est pas modifié, car le comportement promis est garanti et testé. | plan (étape 1) |
