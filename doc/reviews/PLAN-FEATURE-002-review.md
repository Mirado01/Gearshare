# Revue de la fiche et du plan FEATURE-002 par le sous-agent `reviewer`

- **Date :** 2026-12-17.
- **Objet :** `doc/features/FEATURE-002-publier-du-materiel.md` et `doc/implementation-plans/PLAN-FEATURE-002-publier-du-materiel.md`, avant toute ligne de code (branche `feature/publier-materiel`).
- **Nature :** critique automatisée par le sous-agent `reviewer`, en lecture seule. **Ce n'est pas une revue par un pair.**
- **Contexte :** l'équipe a autorisé l'agent à réaliser FEATURE-002 de bout en bout. Les suites données ci-dessous sont donc décidées par l'agent, par délégation, et restent à relire lors de la validation finale.
- Le texte ci-dessous est recopié tel quel.

---

# Revue du plan FEATURE-002 « Publier du matériel à prêter » (fiche et plan)

Fichiers relus :
- /home/mirado/Projets/GearShare/doc/features/FEATURE-002-publier-du-materiel.md
- /home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-002-publier-du-materiel.md

## En bref

Le périmètre est juste : publier, puis consulter l'annonce, sans édition, liste ni catégorie. Les conventions de FEATURE-001 sont bien reprises (`CompteCourant`, `extra="forbid"`, 422 sans la saisie, `Form("")`, CSRF vérifié en premier, PRG, pages 502/503). Mais les sondes montrent trois défauts réels à corriger avant d'écrire le code :
- **un 500 sur une saisie invalide** : un caractère NUL dans le titre ou la description ;
- **un invariant « non vide » plus faible en base qu'en Python** : un titre fait d'une tabulation et d'un saut de ligne passe la contrainte CHECK ;
- **une page 502 au lieu de 404** côté frontend pour un identifiant de 19 chiffres supérieur au maximum de BIGINT.

Le reste relève de précisions et de petites corrections.

## Ce que j'ai vérifié en exécutant

Sondes lancées par `docker compose run --rm --no-deps -T backend python -`, sans base. Une seule requête en lecture, sur des littéraux, sans aucune table, a visé la base `gearshare_test`. Rien n'a été écrit.

**Versions :** pydantic 2.14.4, fastapi 0.168.1, sqlalchemy 2.0.59.

**`ItemCreate` (`StringConstraints(strip_whitespace=True, min_length=1, max_length=100)` et `extra="forbid"`) :**
- `"  " + "a"*100 + "  "` → **accepté**, longueur 100 : la suppression des espaces a lieu avant le contrôle de longueur ;
- `"\t"` et `"\u00a0"` → 422 `string_too_short` ;
- `"\x1c"` et `"\u200b"` → **acceptés** (longueur 1). pydantic-core supprime les espaces selon la règle de Rust (propriété Unicode White_Space), pas avec `str.strip()` de Python. Pour Python, `"\x1c".strip()` donne `""` ;
- `"a\x00b"` → **accepté** ;
- entier JSON pour `title` (avec `strict=True`) **et pour `description` (sans `strict`)** → 422 `string_type` dans les deux cas : le mode strict ne sert à rien ici ;
- `owner_id` en trop → 422 `extra_forbidden`, `loc=('owner_id',)`, message sans la saisie ;
- 100 emojis → accepté ; `"e\u0301"*60` → refusé (120 points de code). pydantic compte en points de code, comme `char_length` de PostgreSQL (vérifié : 1 pour un emoji, 2 pour e suivi d'un accent combinant).

**psycopg :** `Transformer().get_dumper("a\x00b", AUTO)` lève `psycopg.DataError: PostgreSQL text fields cannot contain NUL (0x00) bytes`, côté client. `DataError` n'est pas une sous-classe d'`OperationalError`.

**`Path(ge=1, le=2**63-1)` :**
| Valeur | Résultat |
|---|---|
| `0`, `-1`, `abc`, `9223372036854775808`, `١` | 422, au format attendu (`msg` sans la saisie) |
| `9223372036854775807` | 200 |
| `1.0`, `+1`, ` 1`, `1_0` | **200**, avec l'identifiant 1, 1, 1 et 10 |

**Ordre 401 / 422 (FastAPI 0.168.1, dépendance qui lève 401) :**
- sans jeton : un corps valide, un corps invalide, aucun corps ou un identifiant de chemin invalide donnent 401 ;
- **un JSON malformé donne 422**, car le corps est décodé avant les dépendances.

**PostgreSQL 17 (base `gearshare_test`, collation `en_US.utf8`) :**
- `btrim(E'\t\n') <> ''` → **vrai** ;
- `E'\t\n' ~ '[^[:space:]]'` → faux ;
- `U&'\00A0' ~ '[^[:space:]]'` → vrai.

**Autres vérifications :**
- `backend/entrypoint.sh` ne migre que si la commande est `uvicorn`. Les `docker compose run … pytest` des étapes 1 à 3 ne toucheront donc pas la base de travail.
- `alembic/autogenerate/compare/constraints.py` ne compare pas les `CheckConstraint`. Seul `util.py` les mentionne, pour la réflexion.

## Ce que j'ai seulement lu

- CLAUDE.md et le cahier des charges ;
- `backend/app/` : `errors.py`, `dependencies.py`, `db.py`, `models/__init__.py` (convention de nommage), `models/user.py`, `repositories/users.py`, `services/accounts.py`, `routers/users.py`, `routers/auth.py`, `schemas/` ;
- la migration 0002 ;
- les tests `conftest.py`, `test_migrations.py`, `test_architecture.py`, `test_api_erreurs.py` (début et liste des tests), `test_api_profil.py` (extrait) ;
- `frontend/app/` : `api_client.py`, `main.py`, `session.py`, `pages_comptes.py`, `templates/base.html`.

Je n'ai relu ni les ADR en détail, ni le PDF. Aucun test du projet n'a été lancé.

## Défauts

### Critique

**C1 — Un caractère NUL dans le titre ou la description donne une 500**
- **Fichiers :** PLAN, étape 3 (`ItemCreate`) ; FICHE, AC-4 et AC-7.
- **Constat :** pydantic accepte `"a\u0000b"`, mais psycopg refuse de l'envoyer et lève `psycopg.DataError`. SQLAlchemy l'enveloppe en `sqlalchemy.exc.DataError`, que `app/errors.py` ne traite pas (il ne traite que `OperationalError`, `PoolEpuise`, `HacheIllisible` et `RequestValidationError`).
- **Conséquence :**
  - tout étudiant connecté obtient une 500 avec une saisie invalide, `{"title":"x\u0000"}`, ce que CLAUDE.md interdit (une donnée invalide doit donner 422) ;
  - par le frontend, `%00` dans le formulaire donne la page 502 ;
  - aucun test prévu ne le détecterait. C'est le premier champ de texte libre stocké tel quel : l'e-mail était filtré par email-validator, et le mot de passe n'est stocké que haché.
- **Correction proposée :**
  - refuser NUL dans le schéma, par exemple avec `StringConstraints(..., pattern=r"^[^\x00]*$")` ou un `AfterValidator` à message fixe ;
  - ajouter les cas « NUL dans le titre » et « NUL dans la description » à `test_publier_donnees_invalides` : 422, rien n'est enregistré, la saisie n'est pas recopiée ;
  - éventuellement, un test frontend où le 422 de l'API réaffiche le formulaire.

### Important

**I1 — L'invariant « non vide » est plus faible en base que dans l'API, et AC-7 l'affirme à tort**
- **Fichiers :** PLAN, étape 1 (`ck_items_title_non_vide` et `ck_items_description_non_vide` : `btrim(x) <> ''`) ; FICHE, AC-7.
- **Constat :** sans second argument, `btrim` ne retire que l'espace U+0020. Vérifié : `btrim(E'\t\n') <> ''` est vrai, donc un titre fait d'une tabulation et d'un saut de ligne passe la contrainte CHECK. pydantic, lui, le refuse.
- **Conséquence :** l'invariant n'est garanti qu'en Python, contrairement à CLAUDE.md (« invariants aussi garantis en base »). AC-7 promet « même par une écriture SQL directe », ce qui n'est vrai que pour des espaces. Le test prévu (« titre d'espaces ») ne verra pas l'écart.
- **Correction proposée :**
  - écrire la contrainte `CHECK (title ~ '[^[:space:]]')`, et de même pour `description` (vérifié : `E'\t\n'` est alors refusé) ;
  - ajouter un cas `E'\t\n'` au test paramétré en base ;
  - documenter comme limite connue les caractères que ni pydantic ni PostgreSQL ne voient comme des espaces (`\x1c`-`\x1f`, `\u200b` : un titre invisible reste possible). Cela ne provoque pas de 500, et je ne propose pas d'aller plus loin.
- **Ce qui n'est pas un risque :** il n'y a aucun risque de 500 dans l'autre sens. pydantic retire un ensemble de caractères qui contient l'espace, et il compte la longueur comme `char_length` et `VARCHAR(n)`. Une valeur acceptée par l'API ne peut donc pas être refusée par ces contraintes.

**I2 — Frontend : un identifiant de 19 chiffres supérieur au maximum de BIGINT donne la page 502 au lieu de 404**
- **Fichiers :** PLAN, étape 5 (expression `[1-9][0-9]{0,18}`) et étape 4 (`lire_materiel` : 200, 401, 404).
- **Constat :** l'expression laisse passer les valeurs de `9223372036854775808` à `9999999999999999999`. L'API répond alors 422, car `le=2**63-1` (vérifié). Le client ne prévoit pas ce statut, il lève `ReponseInattendue`, et l'utilisateur voit la page 502.
- **Conséquence :** une page d'erreur serveur pour une simple URL erronée, ce qui contredit AC-11 (« identifiant mal formé → page 404 »).
- **Correction proposée :** le plus simple, sans dupliquer de règle, est que `lire_materiel` traduise un 422 de l'API en `Refus.INTROUVABLE`. À défaut, appliquer la même borne que `dependencies.py` (`int(x) > 2**63-1`). Ajouter `9223372036854775808` au test paramétré `test_annonce_identifiant_mal_forme_404_sans_appel`, ou en faire un test « 422 de l'API → 404 ».

**I3 — AC-9 et AC-11 : l'appel qui valide la session sur `GET /materiel/nouveau` n'est pas prévu**
- **Fichiers :** FICHE, AC-9 (« session refusée par l'API → cookie de session effacé ») ; PLAN, étapes 4 et 5.
- **Constat :** pour afficher le formulaire, aucune route `/items` ne permet de valider la session. Il faut appeler `GET /users/me` (`api_client.lire_profil`, qui renvoie `None` en cas de 401). Le plan ne liste que `publier` et `lire_materiel` et n'en dit rien.
- **Conséquence :** le test `test_formulaire_session_refusee_efface_le_cookie` ne peut pas s'écrire tel quel. L'implémentation risque d'inventer un appel, ou de supprimer silencieusement le critère.
- **Correction proposée :**
  - écrire explicitement dans le plan que le formulaire réutilise `lire_profil` (le backend simulé du test répond 401 sur `/users/me`), et accepter le coût d'un appel de plus ;
  - ou alors réduire AC-9 à « sans cookie → 303 » et laisser le POST gérer le 401. Dans ce cas, modifier l'AC, pas seulement le code.

### Mineur

**m1 — AC-6 affirme à tort qu'un identifiant non entier donne 422**
- **Fichier :** FICHE, AC-6.
- **Constat :** FastAPI accepte `1.0`, `+1`, ` 1` et `1_0` (200, identifiant 1 ou 10, vérifié).
- **Conséquence :** sans danger, mais l'AC est fausse, et un test paramétré qui y mettrait `1.0` échouerait.
- **Correction :** reformuler (« un identifiant que FastAPI ne peut pas convertir en entier, ou hors de 1 à 2^63-1 ») et garder les valeurs testées du plan (0, -1, 2^63, abc). Durcir comme `dependencies.py` n'est pas nécessaire.

**m2 — R4 surestime le test de concordance**
- **Fichiers :** FICHE, R4 ; PLAN, étape 1.
- **Constat :** `compare_metadata` ne compare pas les contraintes CHECK (vérifié dans le code source d'Alembic). Une divergence entre les CHECK du modèle et ceux de la migration passerait inaperçue.
- **Piège de nommage :** avec la convention `ck_%(table_name)s_%(constraint_name)s`, nommer `ck_items_title_non_vide` dans le modèle produirait `ck_items_ck_items_title_non_vide`.
- **Correction :**
  - dans le modèle, nommer les CHECK `title_non_vide` et `description_longueur`, et utiliser `op.f("ck_items_…")` dans la migration ;
  - ajouter une assertion sur les noms renvoyés par `inspect(engine).get_check_constraints("items")` ;
  - corriger le texte de R4.

**m3 — Le test 503 de `/items` ne teste rien de nouveau**
- **Fichier :** PLAN, étape 3, `test_base_injoignable_503`.
- **Constat :** avec un jeton valide, la base est d'abord touchée par `get_current_user`. Le 503 vient donc de la même ligne que `test_profil_base_injoignable_renvoie_503`, pas du dépôt `items`.
- **Correction :** garder un seul cas (par exemple POST), sans prétendre qu'il couvre le dépôt `items`. Le gestionnaire est global.

**m4 — Le mode strict est inutile**
- **Fichier :** PLAN, étape 3.
- **Constat :** un `str` non strict de pydantic 2.14 refuse déjà les nombres (vérifié). Le mode strict ajoute du bruit sans effet.
- **Correction :** le retirer, et garder un cas « entier » dans les tests.

**m5 — AC-3 et le JSON malformé**
- **Constat :** sans jeton, un JSON malformé donne 422 et non 401 (vérifié). Ce n'est pas un défaut, mais les tests AC-3 doivent envoyer un JSON valide.
- **Correction :** préciser dans l'AC « avec un corps JSON bien formé ».

**m6 — AC-7 n'a pas de test pour le titre trop long**
- **Constat :** AC-7 parle de titres « trop longs », mais aucun test en base ne vérifie le titre de 101 caractères (`VARCHAR(100)`).
- **Correction :** ajouter ce cas à `test_description_trop_longue_refusee_en_base`, en le renommant.

**m7 — Assertion trop faible sur `ItemRead`**
- **Correction :** `test_publier_renvoie_201_et_l_objet` doit vérifier l'ensemble exact des clés du corps (`{"id", "title", "description", "owner_id", "created_at"}`), pas seulement leur présence. Sinon, un champ interne ajouté plus tard passerait (CLAUDE.md : aucun champ interne exposé).

**m8 — Affichage des sauts de ligne de la description**
- **Fichier :** PLAN, étape 5, `materiel.html`.
- **Correction :** utiliser la règle CSS `white-space: pre-line`. Ne jamais passer par `|safe`, `Markup` ni un filtre de type nl2br. Le dire dans le plan, puisque R2 repose sur l'échappement automatique.

**m9 — Pas de `Cache-Control: no-store` sur l'annonce**
- **Constat :** D2 réserve l'annonce aux étudiants connectés, mais la page reste dans le cache du navigateur après la déconnexion (bouton Précédent).
- **Correction :** reprendre `Cache-Control: no-store` comme `/profil`, ou noter explicitement que ce n'est pas nécessaire (ce n'est pas une donnée personnelle).

**m10 — Traçabilité**
- **Constat :** l'en-tête du plan dit déjà « critiqué par le reviewer… remarques retenues intégrées [rF2, …] » alors que la revue n'existait pas.
- **Correction :** n'écrire cette mention qu'après l'intégration réelle, avec la liste exacte des remarques retenues et rejetées (règle d'authenticité de CLAUDE.md).

## Points positifs

- Le périmètre est strictement respecté. Les pistes de la p. 17 sont bien présentées comme non exigées. L'absence de 403 dans cette version est justifiée, et le premier ajout en cas d'édition est nommé.
- Le propriétaire vient du jeton, `extra="forbid"` est appliqué, et AC-2 est testé. Le risque d'assignation de masse est bien traité.
- L'identifiant de chemin est borné à BIGINT, ce qui évite la 500 que `dependencies.py` évitait déjà pour le sujet du jeton.
- La migration est uniquement créatrice. Sa descente n'est exécutée que sur la base de test ou sur le clone, et le plan dit bien que la base de travail n'est migrée qu'au prochain démarrage décidé par l'équipe. L'index sur `owner_id` est justifié. Les tests existants de migration (`aller_retour`, `0002_aller_retour`) restent compatibles, puisqu'Alembic défera 0003 avant 0002.
- Côté frontend : routes littérales avant routes paramétrées, `Form("")`, CSRF en premier, PRG, aucun attribut de validation HTML, et un identifiant mal formé refusé sans appel à l'API.
- Les AC sont reliés à des tests nommés, avec une table de traçabilité complète.

## Verdict

**À corriger avant l'implémentation, sans refonte.**

- C1 (NUL → 500), I1 (CHECK `[^[:space:]]`) et I2 (422 de l'API → 404 côté frontend) sont des corrections de quelques lignes, chacune avec son test.
- I3 demande de trancher explicitement comment le formulaire valide la session.
- Les mineurs peuvent être intégrés au fil des étapes ; m1, m2 et m10 portent sur la justesse des documents et méritent d'être corrigés dès maintenant.

Je ne valide pas le plan en l'état.

---

## Suites données (agent, par délégation, 2026-12-17)

**Toutes les remarques sont retenues.** Aucune n'élargit le périmètre.

| Remarque | Intégration |
|---|---|
| C1 | `ItemCreate` refuse le caractère NUL (validateur à message fixe) ; cas « NUL » ajoutés à `test_publier_donnees_invalides` ; AC-4 mise à jour |
| I1 | CHECK `title ~ '[^[:space:]]'` et `description ~ '[^[:space:]]'` ; cas `E'\t\n'` ajouté au test en base ; limite des caractères invisibles (`\u200b`, `\x1c`-`\x1f`) notée dans la fiche (§ 6) |
| I2 | `lire_materiel` traduit un 422 de l'API en `INTROUVABLE` ; test « 422 → 404 » ajouté (client et page) |
| I3 | Choix : le formulaire valide la session par `lire_profil` (`GET /users/me`) ; AC-9 conservée ; plan, étape 5 précisée |
| m1 | AC-6 reformulée |
| m2 | CHECK nommés par la convention (`title_non_vide`…, `op.f` dans la migration) ; assertion sur `get_check_constraints` ; R4 corrigé |
| m3 | Un seul cas 503 (POST), décrit comme vérifiant le gestionnaire global |
| m4 | Mode strict retiré ; cas « entier » gardé |
| m5 | AC-3 : « corps JSON bien formé » |
| m6 | Test en base renommé `test_longueurs_maximales_imposees_en_base`, avec le titre de 101 caractères |
| m7 | Ensemble exact des clés de `ItemRead` vérifié |
| m8 | `white-space: pre-line`, jamais `|safe` ni `Markup` ; écrit dans le plan |
| m9 | `Cache-Control: no-store` sur la page de l'annonce, comme `/profil` |
| m10 | En-tête du plan corrigé : la mention n'est écrite qu'après cette intégration |
