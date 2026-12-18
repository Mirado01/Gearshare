# Revue du plan FEATURE-006 — Laisser un avis après un emprunt

- **Date :** 2026-12-18.
- **Objet :** `doc/features/FEATURE-006-laisser-un-avis.md` et `doc/implementation-plans/PLAN-FEATURE-006-laisser-un-avis.md`, avant toute implémentation.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule, une passe. Ce n'est pas une review par un pair. Les suites ont été décidées par l'agent, par délégation de l'équipe (demande du 2026-12-18).

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau ; le texte est inchangé._

### Revue critique de la fiche FEATURE-006 et de son plan

Fichiers relus : `/home/mirado/Projets/GearShare/doc/features/FEATURE-006-laisser-un-avis.md` et `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-006-laisser-un-avis.md`, comparés au code backend (modèles, repositories et services des réservations, `schemas/items.py`, `errors.py`, `dependencies.py`) et frontend (`api_client.py`, `pages_historique.py`, `pages_materiel.py`, gabarits, tests de l'annonce et de l'historique).

Je n'ai trouvé aucun point critique : rien ne permet, tel que c'est conçu, de déposer un avis au nom d'un autre ni de produire un doublon. D5 (l'avis ne référence que la réservation) et l'UNIQUE en base ferment ces deux risques. En revanche, plusieurs trous mènent à une erreur 500 ou à une affirmation invérifiable.

#### Important

**I1 — Caractère NUL dans le commentaire : erreur 500**
- Où : fiche, AC-5 (l. 37) ; plan, étape 3 (l. 45).
- Problème : AC-5 ne mentionne pas le caractère `\x00`. PostgreSQL ne peut pas le stocker en TEXT, psycopg lève `DataError`, donc la réponse est une 500. Le projet a déjà corrigé ce piège pour les annonces (`backend/app/schemas/items.py`, `_sans_nul`, revue du plan F2 C1).
- Correction : ajouter « commentaire contenant NUL → 422 » à AC-5. Réutiliser `_sans_nul`, idéalement en le déplaçant dans un module commun des schémas. Ajouter cette valeur au test paramétré `test_deposer_avis_donnees_invalides_422`.

**I2 — Espaces de début et de fin du commentaire : règle non spécifiée**
- Où : fiche, AC-5 et AC-10 ; plan, étape 3.
- Problème : on ne sait pas si le commentaire est rogné. Les annonces utilisent `strip_whitespace=True` avant le contrôle de longueur. Sans décision, deux questions restent ouvertes :
  - 1 000 caractères visibles suivis d'espaces sont-ils acceptés ?
  - Le contrôle Python « au moins un caractère visible » concorde-t-il avec `~ '[^[:space:]]'` en base ? Si l'API acceptait une chaîne que le CHECK refuse, on aurait une IntegrityError, donc une 500.
- Correction : décider et écrire la règle (proposition : même type que `Description`, rognage puis `min_length=1`, `max_length=1000`). Ajouter deux tests API :
  - un commentaire de 1 000 caractères entouré d'espaces, avec le statut attendu ;
  - un commentaire fait uniquement d'espaces Unicode (U+00A0, U+3000) → 422, jamais 500.

**I3 — Vérification de bout en bout du dépôt : impossible telle qu'écrite**
- Où : plan, l. 71.
- Problème : l'API refuse toute réservation dans le passé (`DateDansLePasse`). Sur le clone `gearshare-verif`, aucune réservation terminée ne peut donc exister le jour même. Le « dépôt » et le cas « tiers » ne peuvent pas être joués tels quels.
- Correction : écrire la méthode dans le plan, par exemple une réservation insérée par SQL paramétré dans la base du clone, commande et sortie collées, en le présentant comme tel. Sinon, retirer le dépôt nominal du parcours manuel et le dire.
- Même question pour les tests API : préciser la stratégie de données. Par exemple, réserver avec un jour J fixé par `get_aujourd_hui`, puis remplacer la dépendance par J+n. Ne pas contourner le service sans le dire.

**I4 — Anonymat seulement partiel vis-à-vis du propriétaire, non dit**
- Où : fiche, D3 et AC-7 ; limites (l. 89-91).
- Problème : le propriétaire voit dans « Mes prêts » l'e-mail de chaque emprunteur et ses dates (FEATURE-005, D3). Un avis daté juste après la fin d'un emprunt l'identifie donc presque à coup sûr, surtout s'il y a peu d'emprunts. D3 n'est pas à remettre en cause, mais présenter l'avis comme « anonyme » sans réserve est inexact.
- Correction : ajouter une « limite assumée » : l'auteur est anonyme pour les autres étudiants, mais déductible par le propriétaire. Option facultative à soumettre à l'équipe : exposer seulement la date (déjà prévu), sans heure.

**I5 — Conversion de la note dans le frontend : 500 possible**
- Où : fiche, AC-13 (l. 48) ; plan, étape 4.
- Problème : AC-13 dit seulement que la note est transmise comme entier « si elle a la forme d'un nombre ». Avec un test naïf (`isdigit`, `int()`), une chaîne de plus de 4 300 chiffres lève `ValueError` (limite de conversion de Python 3.12), donc une 500 côté frontend. Par ailleurs `"４"` (chiffre pleine chasse) passe `isdigit()`.
- Correction : définir la forme par une expression régulière ASCII bornée, par exemple `-?[0-9]{1,3}`, sinon transmettre la chaîne telle quelle. Ajouter un test avec une valeur très longue et une avec un chiffre non ASCII.

**I6 — Saisie conservée en 422 : ligne non désignée**
- Où : fiche, AC-14 ; plan, étape 5.
- Problème : l'historique peut afficher plusieurs formulaires. Le plan ne dit pas comment la note et le commentaire reviennent dans le formulaire de la bonne réservation, ni ce que deviennent les autres formulaires.
- Problème lié : réafficher l'historique après un refus relance `lire_emprunts` et `lire_prets`, qui peuvent eux-mêmes renvoyer 401 ou 503. Ces chemins ne sont pas testés.
- Correction : passer au gabarit une saisie associée à `reservation_id`. Tester avec deux emprunts `can_review`, en vérifiant que la saisie n'apparaît que dans le bon formulaire. Ajouter un test « refus 409 puis relecture 401 → connexion ».

**I7 — « Une seule requête » pour les avis : ambigu**
- Où : plan, l. 37-38 (`test_lecture_des_avis_une_seule_requete`, AC-7).
- Problème : le service fait `items.par_id` (404) puis `de_l_objet`, soit deux requêtes.
- Correction : viser le repository `de_l_objet` (une requête, accès à tous les champs après `expire_all`, comme `test_une_seule_requete_par_liste`). Ou bien affirmer « 2 requêtes, quel que soit le nombre d'avis » avec plusieurs avis présents. Sinon le test échouera, ou il sera affaibli pour passer.

**I8 — Arrondi de la moyenne non défini**
- Où : fiche, AC-7 et D9 ; plan, `moyenne(notes)`.
- Problème : `round()` de Python arrondit au pair : `round(4.25, 1)` donne `4.2`, alors qu'on attend sans doute 4,3 (notes 4, 4, 4, 5). L'exemple 4, 5, 5 → 4.7 ne départage pas.
- Correction : écrire la règle (proposition : arrondi « demi vers le haut » avec `Decimal` et `ROUND_HALF_UP`). Ajouter le cas 4, 4, 4, 5 → 4.3 à `test_moyenne_arrondie`.

#### Mineur

**m1 — Nom des CHECK.** Plan, étape 1 (l. 27). La convention `ck_%(table_name)s_%(constraint_name)s` ajoute déjà le préfixe. Le modèle doit donc déclarer `name="note_bornee"` et `name="commentaire_valide"` ; la migration, `op.f("ck_reviews_note_bornee")`, comme `item.py` et la migration 0004. Sinon on obtient `ck_reviews_ck_reviews_…`. `test_noms_des_contraintes` le détectera, mais autant l'écrire.

**m2 — Structures d'historique partagées.** Plan, étape 2. `LigneHistorique` et `EntreeHistorique` servent aux emprunts comme aux prêts.
- Il faut préciser comment `has_review` et `can_review` sont ajoutés sans toucher aux prêts : champs facultatifs, ou type dédié aux emprunts.
- Il faut vérifier par l'égalité stricte des clés que `GET /users/me/loans` ne gagne aucun champ (AC-8, « inchangé »).
- Côté frontend : `api_client.EntreeHistorique` et la macro `lignes` de `historique.html` sont communes aux deux listes. Le formulaire ne doit pas apparaître dans « Mes prêts » : ajouter un test.

**m3 — Avis créé : construction de `ReviewRead`.** Fiche, AC-1. Le modèle `Review` n'a pas de colonne `item_id`. Préciser que le service renvoie l'`item_id` de la réservation déjà chargée, par une dataclass ou un tuple, sans chargement paresseux après `flush()`.

**m4 — Date d'affichage de l'avis.** Fiche, AC-15. `created_at` est stocké en UTC. Un avis déposé à 00 h 30, heure de Paris, s'afficherait à la date de la veille. Convertir vers `Europe/Paris` à l'affichage (présentation, pas règle métier) et tester l'heure frontière.

**m5 — Identifiant au-delà de BIGINT dans le frontend.** Plan, étape 5. Pour `POST /historique/emprunts/9999999999999999999/avis`, l'URL a une forme valide, mais l'API répond 422 sur `reservation_id`. Le frontend afficherait alors « Avis invalide » au lieu de la page 404 (convention I2 de `pages_materiel.py`). Il faut soit traiter ce cas, soit l'accepter et l'écrire.

**m6 — Sauts de ligne CRLF.** Fiche, AC-5 et AC-13. Le navigateur envoie les sauts de ligne d'un `<textarea>` en CRLF : un commentaire de 1 000 caractères saisis avec des retours à la ligne dépasse la limite. Normaliser CRLF en LF côté frontend (traduction de format), ou documenter la limite.

**m7 — 404 avant 403.** Fiche, D6. Ordre 404 puis 403 : un tiers peut savoir si une réservation d'identifiant N existe (rien de plus). C'est cohérent avec FEATURE-004 ; à écrire comme limite assumée. L'ordre 403 avant 409 est correct : ne pas l'inverser.

**m8 — Traduction de l'unicité.** Le chemin 409 de AC-4 n'est testé que si le service ne fait aucune lecture préalable « avis existant ? ». Le préciser dans le plan pour qu'un ajout de vérification ne laisse pas la traduction du repository sans test. Ajouter un test du repository : la violation d'une autre contrainte (CHECK) remonte en `IntegrityError` et n'est pas traduite en `AvisDejaPris`.

**m9 — Moyenne entière.** Fiche, AC-15. L'affichage d'une moyenne entière (5.0 → « 5 / 5 » ou « 5,0 / 5 ») n'est pas spécifié. Côté client hors contrat, ajouter le cas `count != len(reviews)` → 502.

**m10 — Fichiers à vérifier.**
- `backend/alembic/env.py` importe seulement `Base` : il est inutile de le lister « si besoin ». En revanche `backend/app/models/__init__.py` doit importer `Review`, sinon la remise à zéro des tests et Alembic ignoreront la table.
- `frontend/tests/test_historique.py` et `frontend/tests/test_api_client_historique.py` : toutes les réponses simulées de `/users/me/borrowings` doivent gagner les deux indicateurs. Puisqu'un indicateur absent devient hors contrat (502), sinon la quasi-totalité de ces tests échoue. Le plan liste ces fichiers ; le dire explicitement.

**m11 — Taille des étapes.** L'étape 2 mêle le domaine des avis et la modification de la requête d'historique. On peut en faire deux commits (2a avis, 2b indicateurs d'historique) pour garder « une étape = un commit cohérent ».

#### Points vérifiés sans remarque

- L'auteur vient toujours du jeton, `extra="forbid"` est prévu, les avis publics n'exposent aucun champ d'identité (test d'égalité des clés).
- La frontière « fin = aujourd'hui » est testée avec une date fixée par la dépendance.
- L'indicateur `can_review` est calculé par l'API, et le frontend est testé sur un indicateur contraire au statut.
- Pas de conflit entre `/items/{item_id}/reviews` et les routes existantes.
- La migration 0005 est additive et sa descente est testée.
- L'adaptation des tests de l'annonce et de la réservation (troisième appel simulé) est prévue.

## Suites données (décidées par l'agent, par délégation)

Toutes les remarques sont retenues ; aucune n'est écartée. Une remarque (m5) est traitée comme une limite écrite plutôt que par du code.

| Remarque | Suite | Où |
|---|---|---|
| I1 | Commentaire avec NUL → 422 ; `_sans_nul` réutilisé depuis `schemas/items.py` (pas de déplacement : refactorisation secondaire évitée). | Fiche AC-5 ; plan étape 3 |
| I2 | Règle écrite : espaces de bord retirés **avant** la mesure (comme `Description`), puis 1 à 1 000 caractères ; la valeur stockée est la valeur rognée. Tests : 1 000 caractères entourés d'espaces → 201 ; espaces Unicode seuls → 422. | Fiche AC-5 ; plan étape 3 |
| I3 | Tests : réservation créée par `POST /reservations` au jour J fixé par `get_aujourd_hui`, puis avis déposé au jour J+n (comme FEATURE-005). Clone : la réservation est créée par l'API, puis ses dates sont reculées par une requête SQL dans la base du **clone**, commande et sortie collées, présentée comme telle. | Plan étapes 2, 3, vérification |
| I4 | Limite assumée ajoutée : anonyme pour les autres étudiants, déductible par le propriétaire. Seule la date (sans heure) est affichée. | Fiche § 7 |
| I5 | Forme `-?[0-9]{1,3}` (ASCII, bornée) → entier ; sinon chaîne transmise telle quelle. Tests : valeur très longue, chiffre pleine chasse. | Fiche AC-13 ; plan étape 4 |
| I6 | Saisie associée au `reservation_id`, rendue seulement dans ce formulaire ; tests à deux formulaires et « refus 409 puis relecture 401 → connexion ». | Fiche AC-14 ; plan étape 5 |
| I7 | Requête unique vérifiée au niveau du repository `de_l_objet`, `== 1`, avec plusieurs avis. | Plan étape 2a |
| I8 | Arrondi au dixième « demi vers le haut » (`Decimal`, `ROUND_HALF_UP`) ; cas 4, 4, 4, 5 → 4.3. | Fiche AC-7, D9 ; plan étape 2a |
| m1 | Noms courts dans le modèle (`note_bornee`, `commentaire_valide`), `op.f(...)` dans la migration. | Plan étape 1 |
| m2 | Type dédié aux emprunts dans le repository et le service ; égalité stricte des clés de `/users/me/loans` ; test « pas de formulaire dans Mes prêts ». | Plan étapes 2b, 3, 5 |
| m3 | Le service renvoie une dataclass `AvisDepose` construite avec l'`item_id` de la réservation déjà lue. | Plan étape 2a |
| m4 | Date affichée convertie en `Europe/Paris` par le frontend ; test de l'heure frontière (23 h 30 UTC). | Fiche AC-15 ; plan étape 5 |
| m5 | Limite écrite : un identifiant au-delà de BIGINT dans l'URL affiche « Avis invalide » (422) au lieu de 404 ; sans donnée exposée. | Fiche § 7 |
| m6 | Le frontend remplace CRLF par LF avant l'envoi (traduction de format) ; test. | Fiche AC-13 ; plan étape 4 |
| m7 | Limite écrite (existence d'un identifiant de réservation déductible par un tiers). | Fiche § 7 |
| m8 | Le service ne fait aucune lecture préalable « avis existant ? » ; test du repository : une violation de CHECK n'est pas traduite en `AvisDejaPris`. | Plan étape 2a |
| m9 | Moyenne toujours affichée avec une décimale (« 5,0 / 5 ») ; `count != len(reviews)` → 502. | Fiche AC-15 ; plan étapes 4, 5 |
| m10 | `models/__init__.py` importe `Review` ; `env.py` retiré ; mise à jour explicite des réponses simulées de l'historique. | Plan étapes 1, 4, 5 |
| m11 | Étape 2 coupée en 2a (avis) et 2b (indicateurs de l'historique). | Plan |
