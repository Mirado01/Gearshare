# Parcours : publier du matériel à prêter (FEATURE-002)

Fiche : [FEATURE-002](../features/FEATURE-002-publier-du-materiel.md). Plan : [PLAN-FEATURE-002](../implementation-plans/PLAN-FEATURE-002-publier-du-materiel.md).

Ce document décrit ce que nous avons réellement implémenté et testé sur la branche `feature/publier-materiel`. Les décisions D1 à D5 ont été prises par l'agent par délégation et restent à confirmer par l'équipe (questions Q1 et Q2 de la fiche).

## Parcours nominal

1. L'étudiant connecté clique sur « Publier du matériel » dans la navigation : `GET /materiel/nouveau`.
2. Le frontend vérifie la session auprès de l'API (`GET /users/me`), puis affiche le formulaire (titre, description, jeton anti-CSRF caché).
3. L'étudiant envoie le formulaire : `POST /materiel`. Le frontend vérifie d'abord le jeton anti-CSRF, puis appelle `POST /items` avec `Authorization: Bearer <jeton>`.
4. L'API crée l'objet. Le propriétaire est **le titulaire du jeton**, jamais un champ du corps. Elle répond 201 avec `ItemRead` (`id`, `owner_id`, `title`, `description`, `created_at`).
5. Le frontend redirige en 303 vers `/materiel/{id}` (Post/Redirect/Get). La page de l'annonce appelle `GET /items/{id}` et affiche le titre et la description, échappés, avec les sauts de ligne conservés.

## Erreurs et refus

| Situation | API (`/items`) | Page (`/materiel…`) |
|---|---|---|
| Pas de jeton, jeton altéré ou expiré | 401 + `WWW-Authenticate: Bearer` | cookie effacé s'il existait, 303 `/connexion` |
| Formulaire sans jeton anti-CSRF valide | — (aucun appel) | 403 « Requête refusée » |
| Titre ou description vides, faits d'espaces, trop longs (100 et 2 000 caractères), non textuels, ou contenant le caractère NUL | 422, sans la saisie | formulaire réaffiché en 422 avec la saisie échappée et un message fixe |
| Champ non prévu dans le corps (`owner_id`, `id`…) | 422 | — (le formulaire n'en envoie pas) |
| Annonce inexistante | 404 `{"detail":"Objet introuvable"}` | page 404 « Annonce introuvable » |
| Identifiant non entier, ≤ 0 ou au-delà de BIGINT | 422 | identifiant mal formé : page 404 sans appel ; 19 chiffres au-delà de BIGINT : l'API répond 422, la page affiche 404 |
| Base injoignable | 503 `{"detail":"Service indisponible"}` | page 503 |
| Réponse de l'API hors contrat (500…) | — | page 502 |

## Matrice d'autorisation

| Action | Anonyme | Étudiant connecté | Propriétaire |
|---|---|---|---|
| Publier un objet | 401 | oui, à son nom | — |
| Consulter une annonce | 401 (D2) | oui | oui |
| Publier au nom d'un autre | — | impossible : `owner_id` dans le corps → 422 | — |

L'édition et la suppression sont hors périmètre (fiche, § 5) : aucune route ne modifie un objet existant.

## Ce que garantit la base

`items` : toutes les colonnes `NOT NULL` ; clé étrangère `owner_id` → `users(id)` ; titre `VARCHAR(100)` ; description ≤ 2 000 caractères (CHECK) ; titre et description contiennent au moins un caractère non blanc (CHECK `~ '[^[:space:]]'`). Ces garanties sont vérifiées par des écritures SQL directes (`backend/tests/test_items_table.py`).

## Limites connues

- Les caractères invisibles qui ne sont pas des espaces pour pydantic ni pour PostgreSQL (`\u200b`, `\x1c`–`\x1f`) sont acceptés : un titre fait uniquement d'eux passe (fiche, limites).
- **Espace insécable (U+00A0) :** l'API refuse un titre fait seulement d'espaces insécables (pydantic les retire), mais la contrainte CHECK de la base l'accepterait par une écriture SQL directe, car `[:space:]` ne les compte pas comme blancs. La base est donc légèrement plus permissive que l'API, sans risque de 500 (revue de la PR, m4).
- **Sauts de ligne du navigateur :** une zone de texte envoie chaque saut de ligne en `\r\n`, soit 2 caractères. La limite de 2 000 caractères est donc atteinte plus tôt pour une description de nombreuses lignes, et la base stocke des `\r\n`. Normaliser `\r\n` en `\n` dans l'API serait possible : **point à arbitrer par l'équipe** (revue de la PR, m3).
- La liste et la recherche des annonces sont décrites dans le parcours [rechercher du matériel](rechercher-du-materiel.md) (FEATURE-003).
