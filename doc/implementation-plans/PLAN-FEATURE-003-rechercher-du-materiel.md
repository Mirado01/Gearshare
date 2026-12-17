# PLAN — FEATURE-003 Rechercher du matériel disponible

- **Fiche :** [FEATURE-003](../features/FEATURE-003-rechercher-du-materiel.md).
- **Statut :** rédigé par l'agent le 2026-12-17, par délégation (autorisation de bout en bout de l'équipe). Critique du `reviewer` : [PLAN-FEATURE-003-review](../reviews/PLAN-FEATURE-003-review.md) ; ses suites sont notées [rF3, …] là où elles modifient ce plan.
- **Branche :** `feature/rechercher-materiel`, depuis `main` `680aa25` (FEATURE-002 fusionnée par l'équipe).
- **Pas de migration :** la table `items` de FEATURE-002 suffit.

## 1. Notions du cours appliquées

- **Paramètres de requête pour filtrer et paginer une collection** (synthèse, § 2.5, p. 5 : `/items?disponible=true&limit=20`) → `GET /items?q=&limit=&offset=`.
- **SELECT : `WHERE` filtre, `ORDER BY` trie, `LIMIT/OFFSET` paginent** (synthèse, p. 7) → une seule requête, sans N+1.
- **Pas de SQL concaténé** (CLAUDE.md, sécurité) → `icontains(..., autoescape=True)`, paramètres liés.
- **Cas limites : listes vides, valeurs extrêmes** (synthèse, p. 18) → AC-4, AC-6.

## 2. Points d'arrêt

Aucun prévu : pas de migration ni de choix technique structurant. L'interprétation de « disponible » (D1) est une **décision métier** prise par délégation, réversible, et présentée comme telle à la validation finale [rF3, I4]. Arrêt à la livraison.

## 3. Étapes

### Étape 0 — `docs(f3): fiche, plan et revue du plan`

### Étape 1 — Repository et service de recherche

- **Fichiers :** `backend/app/repositories/items.py` (`rechercher`), `backend/app/services/items.py` (`rechercher`), `backend/tests/test_items_service.py`.
- **Repository :** `rechercher(session, texte: str | None, limite: int, decalage: int) -> list[Item]`. `select(Item)`, si `texte` : `where(or_(Item.title.icontains(texte, autoescape=True), Item.description.icontains(texte, autoescape=True)))` ; `order_by(Item.created_at.desc(), Item.id.desc())`, `limit`, `offset`.
- **Service :** `rechercher(session, texte, limite, decalage)` : texte vide ou `None` → pas de filtre (les espaces sont déjà retirés par le type `MotCle` [rF3, m1]).
- **Tests :** `test_rechercher_par_titre_ou_description_sans_casse`, `test_rechercher_sans_texte_renvoie_tout_du_plus_recent` (objets insérés avec des `created_at` **explicites** qui contredisent l'ordre des `id`, plus deux objets de même date pour le départage par `id` décroissant [rF3, I1]), `test_rechercher_jokers_pris_litteralement`.
- **Mutations :** `order_by(Item.id.desc())` seul, puis `order_by(Item.created_at.desc())` seul : chacune doit être détectée [rF3, I1].
- **Vérification :** suite backend verte.

### Étape 2 — `GET /items`

- **Fichiers :** `backend/app/routers/items.py`, `backend/tests/test_api_recherche.py`.
- Type public `MotCle = Annotated[str, StringConstraints(strip_whitespace=True, max_length=TITRE_LONGUEUR_MAX), AfterValidator(_sans_nul)]` dans `schemas/items.py` ; `q: Annotated[MotCle | None, Query()] = None` [rF3, m1, m2] ; `limit: Annotated[int, Query(ge=1, le=50)] = 20`, `offset: Annotated[int, Query(ge=0, le=10_000)] = 0`, `CompteCourant`, `response_model=list[ItemRead]`.
- **Tests :**
  - `test_recherche_par_mot_cle` (titre, description, casse, « VÉLO » trouve « vélo » [rF3, m4], annonces d'un autre) ;
  - `test_recherche_sans_mot_cle_renvoie_tout` (absent, vide, espaces) ;
  - `test_recherche_triee_et_paginee` [rF3, I2] : 21 annonces sans paramètre → les 20 plus récentes ; `limit=2&offset=0` puis `offset=2` → les 4 premières du tri complet, sans recouvrement ni trou ; `offset=10000` → `[]` ; bornes acceptées `limit=1`, `limit=50`, `offset=10000` → 200 ;
  - `test_recherche_sans_resultat_liste_vide` (base vide, aucun résultat) ;
  - `test_recherche_jokers_litteraux` ;
  - `test_recherche_parametres_invalides` (q de 101 caractères après retrait des espaces, q avec NUL, limit 0, 51, `abc` et `1.5`, offset -1, 10 001 et `abc` [rF3, m3]) : 422, saisie non recopiée ;
  - `test_recherche_sans_authentification` (sans jeton, altéré, expiré) ;
  - `test_recherche_base_injoignable_503` ;
  - `test_recherche_mot_cle_espaces_avant_longueur` (100 caractères entourés d'espaces → 200) [rF3, m1].
- **Vérification :** suite backend verte ; une mutation (retrait de `autoescape`) doit être détectée.

### Étape 3 — Client du frontend

- **Fichiers :** `frontend/app/api_client.py`, `frontend/tests/test_api_client_recherche.py`.
- `rechercher(client, jeton, texte, page) -> Resultats | Refus` : `GET /items` avec `params=` de httpx [rF3, I3] (`q` si non vide, `limit=21`, `offset=(page-1)*20`). 200 → `Resultats(materiels=les 20 premiers, suivants=len == 21)` [rF3, m6] ; 401 → `SESSION_REFUSEE` ; 422 → `DONNEES_INVALIDES` ; cookie mal formé → `SESSION_REFUSEE` sans appel ; corps hors contrat → `ReponseInattendue`.
- **Tests :** paramètres envoyés, refus prévus, hors contrat, cookie mal formé, 503.

### Étape 4 — Page `/materiel`

- **Fichiers :** `frontend/app/pages_materiel.py` (`GET /materiel`), `frontend/app/templates/recherche.html`, `base.html` (lien « Rechercher »), `frontend/tests/test_recherche.py`.
- `page` lu comme texte : `[1-9][0-9]{0,2}` et ≤ 500, sinon 1 (forme d'adresse, pas une règle métier). Liens de pagination construits par `urllib.parse.urlencode({"q": q, "page": n})` dans la vue [rF3, I3]. Description tronquée à l'affichage (filtre Jinja2 `truncate`), titre en lien vers `/materiel/{id}`. `Cache-Control: no-store`.
- **Tests :** `test_recherche_sans_session_redirige`, `test_recherche_session_refusee_efface_le_cookie`, `test_recherche_affiche_les_resultats_echappes` (vérifie aussi `no-store`, `href="/materiel/<id>"` et le mot-clé échappé dans `value=` [rF3, m7]), `test_recherche_mot_cle_encode_dans_les_liens` (mot-clé `a&page=9 #"<é` [rF3, I3]), `test_recherche_transmet_mot_cle_et_page`, `test_recherche_liste_vide`, `test_recherche_liens_de_pagination`, `test_recherche_page_invalide_vaut_1`, `test_recherche_422_reaffiche_la_saisie`, `test_recherche_erreurs_de_l_api` (503, réseau, 500 → 502), `test_recherche_sans_attribut_de_validation`, `test_navigation_propose_la_recherche`.

### Étape 5 — Documentation

Parcours `doc/user-flows/rechercher-du-materiel.md` ; `architecture.md`, `backend-donnees.md`, `runbook.md`, `README.md`.

### Étape 6 — Vérification proportionnée

Suites complètes ; parcours réel sur un clone `gearshare-verif` (ports 18000/18080) : publier deux annonces, rechercher, paginer, refus ; démontage du clone seul. La pile de travail n'est pas recréée.

### Étape 7 — Revue de la PR par le `reviewer` (une seule passe), corrections des vrais problèmes

## 4. Traçabilité AC → tests

| AC | Tests |
|---|---|
| AC-1 | `test_recherche_par_mot_cle`, `test_rechercher_par_titre_ou_description_sans_casse` |
| AC-2 | `test_recherche_sans_mot_cle_renvoie_tout`, `test_rechercher_sans_texte_renvoie_tout_du_plus_recent` |
| AC-3 | `test_rechercher_sans_texte_renvoie_tout_du_plus_recent` (ordre par date contre ordre des `id`), `test_recherche_triee_et_paginee` (pagination) |
| AC-4 | `test_recherche_sans_resultat_liste_vide` |
| AC-5 | `test_recherche_jokers_litteraux`, `test_rechercher_jokers_pris_litteralement` |
| AC-6 | `test_recherche_parametres_invalides`, `test_recherche_mot_cle_espaces_avant_longueur` |
| AC-7 | `test_recherche_sans_authentification` |
| AC-8 | `test_recherche_base_injoignable_503` |
| AC-9 | `test_recherche_affiche_les_resultats_echappes`, `test_recherche_affiche_le_debut_de_la_description`, `test_recherche_transmet_mot_cle_et_page`, `test_navigation_propose_la_recherche`, tests du client |
| AC-10 | `test_recherche_liste_vide` |
| AC-11 | `test_recherche_liens_de_pagination`, `test_recherche_page_invalide_vaut_1`, `test_recherche_mot_cle_encode_dans_les_liens` |
| AC-12 | `test_recherche_sans_session_redirige`, `test_recherche_session_refusee_efface_le_cookie` |
| AC-13 | `test_recherche_422_reaffiche_la_saisie`, `test_recherche_erreurs_de_l_api` |
| AC-14 | `test_recherche_sans_attribut_de_validation` |

## 5. Migration et retour arrière

Aucune migration. Retour arrière : annuler les commits de la branche.

## 6. Risques

R1 à R4 de la fiche (§ 6), chacun couvert par un test d'AC-5, AC-6 ou AC-9.

## 7. Avancement (rempli pendant l'implémentation)

| Étape | Commit | Résultat réel |
|---|---|---|
| 0 | `a46c7f4` | fiche, plan, critique du plan (0 C, 4 I, 7 m) et ses suites |
| 1 | `31bb5e6` | 3 failed ; puis backend `221 passed`. Mutations : tri sur `id` seul, tri sur date seule, sans `autoescape` → 1 échec chacune |
| 2 | `bdef059` | 21 failed ; puis `242 passed`. Mutations : `MotCle` sans refus du NUL → 1 échec ; sans retrait des espaces → 2 échecs |
| 3 | `61569bb` | erreur de collecte (`Resultats` absent) ; puis frontend `208 passed` |
| 4 | `de87a74` | 21 failed ; puis 2 échecs dus au test (le lien `/materiel/nouveau` de la navigation était compté), corrigé ; `229 passed`. Mutation : lien sans `urlencode` → 1 échec |
| 5 | `8be61a4` | parcours, architecture, runbook, README |
| 6 | — | clone `gearshare-verif` : voir journal |
| 7 | voir journal | revue de la PR : 0 C, 0 I, 3 m, toutes corrigées |
