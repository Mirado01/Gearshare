# Parcours : publier du matériel à prêter (FEATURE-002)

Fiche : [FEATURE-002](../features/FEATURE-002-publier-du-materiel.md). Plan : [PLAN-FEATURE-002](../implementation-plans/PLAN-FEATURE-002-publier-du-materiel.md).

Ce document décrit ce que nous avons réellement implémenté et testé sur la branche `feature/publier-materiel`. Les décisions D1 à D5 ont été prises par l'agent par délégation et restent à confirmer par l'équipe (questions Q1 et Q2 de la fiche).

## Parcours nominal

1. L'étudiant connecté clique sur « Publier du matériel » dans la navigation : `GET /materiel/nouveau`.
2. Le frontend vérifie la session auprès de l'API (`GET /users/me`), puis affiche le formulaire (titre, description, jeton anti-CSRF caché).
3. L'étudiant envoie le formulaire : `POST /materiel`. Le frontend vérifie d'abord le jeton anti-CSRF, puis appelle `POST /items` avec `Authorization: Bearer <jeton>`.
4. L'API crée l'objet. Le propriétaire est **le titulaire du jeton**, jamais un champ du corps. Elle répond 201 avec `ItemRead` (`id`, `owner_id`, `title`, `description`, `created_at`).
5. Le frontend redirige en 303 vers `/materiel/{id}` (Post/Redirect/Get). La page de l'annonce appelle `GET /items/{id}` et affiche le titre et la description, échappés, avec les sauts de ligne conservés.

## Photo de l'annonce (EVOL-003)

Décision : [ADR-012](../adr/ADR-012-photos-annonces.md) ; fiche : [EVOL-003](../features/EVOL-003-photos-annonces.md).

1. Le formulaire de publication propose une **photo facultative** (JPEG, PNG ou WebP, 2 Mo au plus) ; un aperçu local s'affiche si JavaScript est actif.
2. Le frontend publie l'annonce (`POST /items`, JSON inchangé), puis envoie la photo : `PUT /items/{id}/photo`, corps brut, type annoncé par le navigateur.
3. Le backend vérifie le propriétaire, puis le contenu réel. Il retire toutes les métadonnées (EXIF, GPS, XMP, commentaires, profil ICC), applique l'orientation et réduit l'image à 1 600 px de côté au plus. Seuls les pixels ré-encodés sont stockés.
4. Redirection (303) vers l'annonce avec un code : `?photo=ajoutee`, ou le motif du refus (`trop_volumineuse`, `format_refuse`, `illisible`, `dimensions`). **L'annonce reste publiée** si la photo est refusée.
5. La page de l'annonce affiche la photo (`<img src="/materiel/{id}/photo">`, relayée par le frontend avec le jeton) ou l'image par défaut. Le propriétaire y voit les formulaires « changer » et « supprimer » ; les autres étudiants ne les voient pas.

| Situation | API (`/items/{id}/photo`) | Page |
|---|---|---|
| Photo acceptée | `PUT` 204 | 303 `?photo=ajoutee`, « La photo a été enregistrée. » |
| Fichier texte renommé `.jpg`, GIF, fichier tronqué | 422 `Image illisible ou format non accepté` | 303 `?photo=illisible` |
| Type annoncé autre (`text/plain`, `image/gif`…) | 415 | 303 `?photo=format_refuse` |
| Plus de 2 Mo | 413 | 303 `?photo=trop_volumineuse` ; au-delà de 2 Mo + 64 Kio, page 413 du frontend sans appel |
| Plus de 10 000 px de côté, ou plus de 40 Mpx (JPEG) ou 16 Mpx (PNG, WebP) | 422 `Dimensions de l'image non acceptées` | 303 `?photo=dimensions` |
| Autre étudiant | 403 | 303 `?photo=pas_proprietaire` |
| Suppression | `DELETE` 204 ; 404 `Photo introuvable` s'il n'y en a pas | 303 `?photo=supprimee`, image par défaut |
| Formulaire de photo sans fichier | — (aucun appel) | 303 `?photo=aucune` |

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
| Voir la photo | 401 | oui | oui |
| Ajouter, remplacer ou supprimer la photo (EVOL-003) | 401 | 403 | oui |

L'édition et la suppression de l'annonce sont hors périmètre (fiche, § 5) : seule sa photo peut changer (EVOL-003).

## Ce que garantit la base

`items` : toutes les colonnes `NOT NULL` ; clé étrangère `owner_id` → `users(id)` ; titre `VARCHAR(100)` ; description ≤ 2 000 caractères (CHECK) ; titre et description contiennent au moins un caractère non blanc (CHECK `~ '[^[:space:]]'`). Ces garanties sont vérifiées par des écritures SQL directes (`backend/tests/test_items_table.py`).

## Limites connues

- Les caractères invisibles qui ne sont pas des espaces pour pydantic ni pour PostgreSQL (`\u200b`, `\x1c`–`\x1f`) sont acceptés : un titre fait uniquement d'eux passe (fiche, limites).
- **Espace insécable (U+00A0) :** l'API refuse un titre fait seulement d'espaces insécables (pydantic les retire), mais la contrainte CHECK de la base l'accepterait par une écriture SQL directe, car `[:space:]` ne les compte pas comme blancs. La base est donc légèrement plus permissive que l'API, sans risque de 500 (revue de la PR, m4).
- **Sauts de ligne du navigateur :** une zone de texte envoie chaque saut de ligne en `\r\n`, soit 2 caractères. La limite de 2 000 caractères est donc atteinte plus tôt pour une description de nombreuses lignes, et la base stocke des `\r\n`. Normaliser `\r\n` en `\n` dans l'API serait possible : **point à arbitrer par l'équipe** (revue de la PR, m3).
- Photos (EVOL-003) : ré-encodage avec perte possible (qualité 85), animations réduites à la première image, profil ICC retiré ; pas de limite du nombre d'envois ; pas de miniature dans la liste de recherche ([ADR-012](../adr/ADR-012-photos-annonces.md), conséquences).
- La liste et la recherche des annonces sont décrites dans le parcours [rechercher du matériel](rechercher-du-materiel.md) (FEATURE-003).
