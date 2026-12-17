# Critique de la fiche et du plan FEATURE-003 — Rechercher du matériel disponible

- **Date :** 2026-12-17.
- **Objet :** `doc/features/FEATURE-003-rechercher-du-materiel.md` et `doc/implementation-plans/PLAN-FEATURE-003-rechercher-du-materiel.md`, avant implémentation.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule ; ce n'est pas une review par un pair. Les suites ont été décidées par l'agent par délégation (autorisation de bout en bout de l'équipe du 2026-12-17) ; l'équipe fera la validation finale.

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau (`#` → `##`) ; le texte est inchangé._

## Revue de la fiche et du plan FEATURE-003 « Rechercher du matériel disponible »

Fichiers relus :
- /home/mirado/Projets/GearShare/doc/features/FEATURE-003-rechercher-du-materiel.md
- /home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-003-rechercher-du-materiel.md

### Verdict

Le plan peut être exécuté après quelques corrections ciblées. Je n'ai trouvé aucun point critique. Le périmètre est respecté, la solution est simple (une route, une requête, une page, aucune migration) et cohérente avec FEATURE-002. Les risques de 500 (caractère NUL, BIGINT) et la sécurité SQL (jokers `%` `_`) sont bien identifiés, et mes sondes confirment que les mécanismes prévus fonctionnent. Les vrais trous sont ailleurs :
- deux tests, en l'état, ne prouveraient pas ce que dit leur critère : le tri par `created_at` et la pagination ;
- le plan ne précise pas comment les liens de pagination encodent le mot-clé.

### Sondes réalisées (lecture seule)

Une seule sonde, `docker compose run --rm --no-deps -T backend python -c …`, sans base. Je n'ai touché ni la pile `gearshare` ni la base de travail.
- **Versions :** FastAPI 0.168.1, SQLAlchemy 2.0.59.
- **Paramètre `q` déclaré comme prévu à l'étape 2 du plan**, avec `Annotated[str | None, Query(max_length=100), AfterValidator(_sans_nul)]` :

| Requête | Résultat |
|---|---|
| `?q=%00` et `?q=a%00b` | 422 (le validateur est bien appliqué au paramètre de requête) |
| `?q=%ED%A0%80` et `?q=%FF` (UTF-8 invalide) | 200, valeur `'\ufffd…'` : Starlette remplace les octets invalides, donc pas de demi-caractère (surrogate) jusqu'à psycopg, pas de 500 |
| `?q=a&q=b` | prend `b` |
| `?q[]=x` | ignoré |
| `?limit=1.0` et `?limit=%201` | **200** : en mode souple, Pydantic accepte `"1.0"` et `" 1"` comme 1 (voir m3) |

- **Requête SQL produite par `icontains(..., autoescape=True)` pour PostgreSQL :** `items.title ILIKE '%%' || %(title_1)s || '%%' ESCAPE '/'`, avec le paramètre `'a/%/_//\\b'` pour l'entrée `a%_/\b`. Le paramètre est bien lié (pas de concaténation) et `%`, `_` et `/` sont échappés. La barre oblique inverse reste littérale parce que le caractère d'échappement est `/`.

### Important

**I1. Le test d'ordre (AC-3) ne distingue pas le tri par `created_at` du tri par `id`.**
- **Endroit :** plan, étape 1 (`test_rechercher_sans_texte_renvoie_tout_du_plus_recent`) et étape 2 (`test_recherche_triee_et_paginee`).
- **Problème :** `created_at` a pour valeur par défaut `func.now()` (fichier `/home/mirado/Projets/GearShare/backend/app/models/item.py`), et `now()` vaut l'heure de **début de transaction**.
  - Dans un test de service, les objets sont créés dans une seule session (fixture `session` de `conftest.py`) : ils ont tous le même `created_at`, donc seul le départage par `id` est testé.
  - Dans un test d'API, chaque `POST` est une transaction distincte : `created_at` et `id` augmentent ensemble.
  - Dans les deux cas, une mutation `order_by(Item.id.desc())` seule, ou `order_by(Item.created_at.desc())` sans départage, passe les tests. L'AC-3 n'est donc pas vérifié. Preuve : lecture du modèle et de `/home/mirado/Projets/GearShare/backend/tests/conftest.py` (lignes 133 à 150).
- **Correction :** dans le test de service, insérer des objets avec un `created_at` **explicite** qui contredit l'ordre des `id` (le plus ancien `id` porte la date la plus récente), plus deux objets de même `created_at` pour le départage par `id` décroissant. Ajouter au plan la vérification par mutation, comme pour `autoescape`.

**I2. Le test de pagination est trop vague pour couvrir AC-3.**
- **Endroit :** plan, étape 2 (`test_recherche_triee_et_paginee`).
- **Problème :** le plan ne fixe ni le jeu de données ni les assertions. Il faut prouver trois choses :
  - la valeur par défaut `limit=20`, ce qui demande au moins 21 annonces ;
  - l'absence de recouvrement et de trou entre deux pages ;
  - qu'un `offset` au-delà du nombre de résultats donne `[]` (liste vide, cas limite de la p. 18).
- **Correction :** préciser dans le plan :
  - 21 annonces sans paramètre : 20 renvoyées, les plus récentes ;
  - `limit=2&offset=0` puis `limit=2&offset=2` : la concaténation des deux pages égale les 4 premières du tri complet ;
  - `offset=10000` : 200 et `[]` ;
  - bornes acceptées `limit=1`, `limit=50`, `offset=10000` : 200. Aujourd'hui seules les valeurs refusées sont listées, pas les valeurs limites acceptées.

**I3. L'encodage du mot-clé dans les liens de pagination et dans l'appel à l'API n'est pas spécifié.**
- **Endroit :** fiche AC-11 ; plan, étapes 3 et 4.
- **Problème :** AC-11 écrit `/materiel?q=…&page=N+1` sans dire comment `q` est encodé. L'autoéchappement de Jinja2 neutralise `<` et `"`, mais **n'encode pas pour une URL**. Un mot-clé `a&page=400` ou `x#y` produirait un lien qui change la page ou tronque le mot-clé. C'est une injection de paramètre dans l'URL (sans XSS, mais le comportement est faux). Côté client, le plan ne dit pas non plus que `q` passe par `params=` de httpx plutôt que par une chaîne construite à la main.
- **Correction :**
  - étape 3 : `client.get("/items", params={...})` ;
  - étape 4 : construire le lien avec `urllib.parse.urlencode({"q": q, "page": n})` dans la vue, ou avec le filtre Jinja2 `urlencode` ;
  - ajouter un test frontend avec `q = 'a&page=9 #"<é'` qui vérifie que l'API a reçu exactement ce texte et que le lien « Résultats suivants » contient `q=a%26page%3D9+%23%22%3C%C3%A9&page=2`, ou l'équivalent produit par `urlencode`.

**I4. D1 (le sens de « disponible ») est une décision métier : il faut la signaler plus clairement et la rattacher à FEATURE-004.**
- **Endroit :** fiche, § 7 D1 et § 9 Q1 ; plan, § 2 (« Aucun [point d'arrêt] prévu : […] pas de choix structurant »).
- **Problème :** l'interprétation se défend. Le parcours de la p. 17 place la vérification de disponibilité après le choix du créneau, aucune réservation n'existe encore, et je l'ai vérifié dans le PDF (p. 17 et p. 5, `/items?disponible=true&limit=20`). Mais :
  - il s'agit de l'interprétation d'un intitulé **officiel** : CLAUDE.md, point d'arrêt 3, parle de « décision métier importante », pas de « choix technique secondaire » ;
  - la fiche ne dit pas ce qui se passera quand les réservations existeront. Une annonce réservée aujourd'hui disparaîtra-t-elle de la recherche ? Ou bien la recherche reste-t-elle sans notion de créneau, avec un filtre facultatif ? Si FEATURE-004 change le sens implicite de `GET /items` sans paramètre, le contrat de l'API change.
- **Correction :**
  - garder D1, mais la présenter dans le bilan final comme une **décision métier en attente de validation humaine**, et non comme une décision technique réversible ;
  - ajouter dans la fiche une phrase d'engagement : « FEATURE-004 devra décider si la recherche exclut les annonces réservées ou ajoute un filtre facultatif par créneau ; sans paramètre, `GET /items` continuera de renvoyer toutes les annonces » ;
  - éviter le mot « disponible » dans l'interface tant qu'il n'est vérifié par rien (le libellé « Rechercher » prévu va dans ce sens ; vérifier que le titre de la page ne promet pas plus).

### Mineur

**m1. La longueur de `q` est contrôlée avant le retrait des espaces, à l'inverse de la convention de FEATURE-002.**
- **Endroit :** plan, étape 2, et fiche AC-2 / AC-6.
- **Problème :** `Query(max_length=100)` s'applique au texte brut, et le service retire les espaces ensuite. Un mot-clé de 95 caractères entouré de 10 espaces donne 422, alors que `ItemCreate` retire les espaces **avant** de mesurer la longueur (`StringConstraints(strip_whitespace=True, …)`, constat du reviewer de FEATURE-002).
- **Correction (au choix) :** soit déclarer dans `schemas/items.py` un type `MotCle = Annotated[str, StringConstraints(strip_whitespace=True, max_length=TITRE_LONGUEUR_MAX), AfterValidator(_sans_nul)]`, utilisé par le router (le service ne fait plus que : vide → pas de filtre) ; soit documenter l'écart dans D4. La première option règle aussi m2.

**m2. Le router importe une fonction privée d'un autre module.**
- **Endroit :** plan, étape 2 (`AfterValidator(_sans_nul)` « réutilisé » dans le router).
- **Problème :** le nom souligné indique un usage interne au module, et la règle de validation se retrouve assemblée dans le router.
- **Correction :** exposer un type annoté public dans `schemas/items.py` (voir m1) ; le router n'écrit plus que `q: Annotated[MotCle | None, Query()] = None`. Vérifier par une sonde que la combinaison `Query` et `StringConstraints` produit bien un 422, comme le validateur NUL dans ma sonde.

**m3. AC-6 dit « `limit` non entier → 422 », mais `limit=1.0` et `limit=%201` sont acceptés (200).**
- **Endroit :** fiche AC-6 ; plan, `test_recherche_parametres_invalides`.
- **Preuve :** sonde ci-dessus.
- **Problème :** c'est sans danger, mais si l'équipe ajoute ces valeurs au test, il échouera ; si elle ne les ajoute pas, l'AC dit plus que le comportement réel.
- **Correction :** écrire « non numérique ou décimal non entier (`abc`, `1.5`) → 422 » et tester ces deux valeurs. Ne pas activer le mode strict pour si peu.

**m4. Aucun test ne fixe l'insensibilité à la casse des lettres accentuées.**
- **Endroit :** fiche AC-1 et Q2.
- **Problème :** `ILIKE` replie la casse selon la locale (`LC_CTYPE`) de la base. Avec l'image `postgres:17.12`, la locale par défaut est `en_US.utf8`, donc « VÉLO » doit trouver « vélo ». Une base initialisée en locale `C` ne le ferait pas.
- **Correction :** ajouter un cas « VÉLO » / « vélo » au test AC-1. Il documente la dépendance à la locale et la vérifie à moindre coût. Il complète Q2 (accents) sans élargir le périmètre.

**m5. La fiche ne justifie pas l'absence de 403.**
- **Endroit :** fiche § 4 (AC-7).
- **Problème :** CLAUDE.md demande de couvrir systématiquement « sans permission (403) ». Ici il n'y en a pas, par conception (D2 de FEATURE-002 : toute annonce est lisible par tout étudiant connecté), mais ce n'est écrit nulle part.
- **Correction :** une phrase dans AC-7 : « Pas de 403 : aucune annonce n'est restreinte à son propriétaire en lecture (D2 de FEATURE-002). »

**m6. La limite de D3 (page suivante vide) peut disparaître pour presque rien.**
- **Endroit :** fiche D3 et AC-11.
- **Problème :** quand il y a exactement 20 résultats, le lien « Résultats suivants » mène à une page vide.
- **Correction facultative :** le frontend demande `limit=21`, affiche 20 résultats et ne montre le lien que s'il en a reçu 21. Le contrat de l'API reste inchangé (liste nue) et il ne s'agit pas d'une règle métier. À ne retenir que si cela ne complique pas les tests ; sinon la limite actuelle est acceptable telle que documentée.

**m7. Le résultat attendu de l'AC-9 sur les liens et le cache doit être testé, pas seulement affirmé.**
- **Endroit :** plan, traçabilité AC-9.
- **Problème :** `Cache-Control: no-store` et le lien `/materiel/{id}` ne figurent pas explicitement dans les tests listés.
- **Correction :** préciser que `test_recherche_affiche_les_resultats_echappes` vérifie aussi l'en-tête `no-store`, la présence de `href="/materiel/<id>"` et l'échappement du mot-clé réaffiché dans `value="…"`.

### Points vérifiés sans remarque

- **Couches :**
  - le repository fait `select`, `or_`, `icontains`, `order_by`, `limit` et `offset` en une seule requête, sans N+1 ;
  - le service ne contient aucun import SQLAlchemy ni FastAPI (`test_architecture.py` le vérifie) ;
  - le router ne fait que traduire.
- **Routes :**
  - `GET /items` et `GET /items/{item_id}` ne se chevauchent pas ;
  - `GET /materiel` ne se chevauche ni avec `/materiel/nouveau` ni avec `/materiel/{identifiant}` ;
  - `GET /materiel` renvoie aujourd'hui 405, comme le dit la fiche.
- **Bornes :** `offset` ≤ 10 000 et `page` ≤ 500 avec 20 par page donnent un décalage d'au plus 9 980, ce qui est cohérent. Aucune valeur ne peut dépasser BIGINT.
- **Formulaire `GET` sans CSRF :** justifié, puisqu'il ne modifie rien.
- **Frontend :** aucune règle métier ; AC-14 (pas de `maxlength`) est cohérent avec FEATURE-002.
- **Exposition :** `ItemRead`, `owner_id` compris, a déjà été validé pour FEATURE-002 ; je ne le remets pas en cause.
- **Périmètre :** rien de superflu. Pas de migration, pas de dépendance nouvelle ; `pg_trgm` est écarté à raison.

## Suites données (agent, par délégation)

| Remarque | Suite | Où |
|---|---|---|
| I1 | Retenue : test de service avec des `created_at` explicites qui contredisent l'ordre des `id`, plus deux objets de même date ; mutations prévues sur l'ordre. | plan, étape 1 |
| I2 | Retenue : jeu de données et assertions de pagination précisés (21 annonces, deux pages contiguës, `offset` au-delà → `[]`, bornes acceptées). | plan, étape 2 |
| I3 | Retenue : `params=` côté client, liens construits par `urlencode` dans la vue ; test avec un mot-clé contenant `&`, `#`, `"`, `<` et `é`. | fiche AC-11 ; plan, étapes 3 et 4 |
| I4 | Retenue : D1 reste, présentée comme **décision métier en attente de validation de l'équipe** ; engagement pour FEATURE-004 ajouté ; le mot « disponible » n'apparaît pas dans l'interface. | fiche D1, § 9 ; plan § 2 |
| m1, m2 | Retenues : type public `MotCle` dans `schemas/items.py` (espaces retirés avant la mesure, NUL refusé) ; le service ne garde que « vide → pas de filtre ». | fiche AC-2, AC-6 ; plan, étapes 1 et 2 |
| m3 | Retenue : AC-6 reformulée (`abc`, `1.5` → 422 ; `1.0` accepté). | fiche AC-6 ; plan, étape 2 |
| m4 | Retenue : cas « VÉLO » / « vélo ». | plan, étape 2 |
| m5 | Retenue : absence de 403 justifiée. | fiche AC-7 |
| m6 | Retenue : le frontend demande 21 résultats et n'affiche le lien « Résultats suivants » que s'il en reçoit 21 ; contrat de l'API inchangé. | fiche AC-11, D3 ; plan, étapes 3 et 4 |
| m7 | Retenue : `no-store`, `href="/materiel/<id>"` et échappement du mot-clé réaffiché vérifiés explicitement. | plan, étape 4 |
