# Parcours : rechercher du matériel (FEATURE-003)

Fiche : [FEATURE-003](../features/FEATURE-003-rechercher-du-materiel.md). Plan : [PLAN-FEATURE-003](../implementation-plans/PLAN-FEATURE-003-rechercher-du-materiel.md).

Ce document décrit ce que nous avons implémenté et testé sur la branche `feature/rechercher-materiel`. **« Disponible » (D1) :** tant que les réservations n'existent pas, toute annonce publiée est considérée comme disponible. C'est une décision métier prise par délégation, à valider par l'équipe ; l'interface n'emploie donc pas le mot « disponible ».

## Parcours nominal

1. L'étudiant connecté clique sur « Rechercher du matériel » dans la navigation : `GET /materiel`.
2. Le frontend appelle `GET /items?limit=21&offset=0` avec `Authorization: Bearer <jeton>` et affiche les 20 annonces les plus récentes : titre (lien vers `/materiel/{id}`) et début de la description.
3. L'étudiant saisit un mot-clé et valide le formulaire (méthode `GET`) : `GET /materiel?q=perceuse`. L'API renvoie les annonces dont le titre **ou** la description contient le mot-clé, sans tenir compte de la casse, de la plus récente à la plus ancienne.
4. S'il existe plus de 20 résultats (l'API en a renvoyé 21), un lien « Résultats suivants » mène à `/materiel?q=perceuse&page=2` ; à partir de la page 2, un lien « Résultats précédents » ramène en arrière.
5. Un clic sur un titre ouvre l'annonce (parcours de FEATURE-002).

## Erreurs et refus

| Situation | API (`GET /items`) | Page (`/materiel`) |
|---|---|---|
| Pas de jeton, jeton altéré ou expiré | 401 + `WWW-Authenticate: Bearer` | cookie effacé s'il existait, 303 `/connexion` |
| Aucun résultat, ou aucune annonce | 200 `[]` | message « Aucune annonce ne correspond à votre recherche. » |
| Mot-clé vide ou fait d'espaces | 200, toutes les annonces | idem |
| Mot-clé de plus de 100 caractères (espaces de bord exclus) ou contenant le caractère NUL | 422, sans la saisie | page réaffichée en 422 avec la saisie échappée et « Recherche refusée… » |
| `limit` hors de 1..50, `offset` hors de 0..10 000, ou non entiers | 422 | — (le frontend envoie toujours `limit=21` et un décalage ≤ 9 980) |
| `page` qui n'est pas un entier de 1 à 500 | — | traitée comme la page 1 |
| `%` ou `_` dans le mot-clé | cherchés littéralement | idem |
| Base injoignable | 503 | page 503 |
| Réponse de l'API hors contrat | — | page 502 |

Pas de 403 : toute annonce est lisible par tout étudiant connecté (D2 de FEATURE-002, validée).

## Matrice d'autorisation

| Action | Anonyme | Étudiant connecté |
|---|---|---|
| Rechercher, parcourir les annonces | 401 / redirection vers la connexion | oui, toutes les annonces, les siennes comprises |

## Limites connues

- **Accents :** la recherche est sensible aux accents (« velo » ne trouve pas « vélo ») ; la casse des lettres accentuées est repliée (« VÉLO » trouve « vélo »), grâce à la locale de la base (`en_US.utf8` dans l'image `postgres:17.12`).
- **Mot-clé d'un seul bloc :** « perceuse sans fil » cherche cette suite exacte, pas les trois mots séparément.
- **Performance :** `ILIKE '%…%'` parcourt toute la table ; suffisant au volume du projet. Un index trigramme (`pg_trgm`) serait l'évolution, non retenue.
- **Pagination par décalage :** une annonce publiée pendant qu'on parcourt les pages décale les résultats d'un rang.
- **Ses propres annonces** apparaissent dans les résultats ; la règle « on n'emprunte pas son propre objet » relève de la réservation (FEATURE-004).
