# FEATURE-003 — Rechercher du matériel disponible

- **Statut :** implémentée sur `feature/rechercher-materiel`, **validée par l'équipe le 2026-12-17** (Q1 et Q2 : voir § 10). Rédigée par l'agent le 2026-12-17, dans le cadre de l'autorisation de bout en bout donnée par l'équipe le même jour (« décisions techniques courantes et réversibles » déléguées). Les décisions marquées *(agent)* n'ont **pas** été validées individuellement par l'équipe ; elles sont à relire à la validation finale (§ 9).
- **Fonctionnalité officielle :** n° 3 du cahier des charges (§ 2), « Rechercher du matériel disponible ».
- **Dépend de :** FEATURE-001 (comptes, jeton, session du frontend) et FEATURE-002 (table `items`, `ItemRead`, page de l'annonce).

## 1. Problème et signal

Un étudiant qui veut emprunter un objet ne peut aujourd'hui atteindre une annonce que s'il connaît son adresse (`/materiel/{id}`) : aucune page ne présente les annonces publiées.

**Signal :** exigence n° 3 du cahier des charges (§ 2). Aucun retour d'utilisateur n'a été recueilli ; nous n'en inventons pas.

## 2. Hypothèse et métrique

Non renseignées par l'équipe.

## 3. Utilisateurs

Étudiants connectés qui cherchent un objet à emprunter.

## 4. User stories et critères d'acceptation

- **US-1 :** en tant qu'étudiant connecté, je cherche par mot-clé parmi les annonces publiées, pour trouver un objet à emprunter.
- **US-2 :** en tant qu'étudiant connecté, je parcours toutes les annonces, des plus récentes aux plus anciennes, et j'ouvre celle qui m'intéresse.

### API (backend) — `GET /items`

- **AC-1 — Recherche nominale.** Given des annonces publiées par plusieurs étudiants, When un étudiant authentifié appelle `GET /items?q=perceuse`, Then 200 et une liste d'`ItemRead` dont le titre **ou** la description contient « perceuse », sans tenir compte de la casse ; les annonces des autres étudiants comme les siennes y figurent.
- **AC-2 — Sans mot-clé.** Given des annonces, When `q` est absent, vide ou fait d'espaces, Then toutes les annonces sont renvoyées (dans la limite de la page). Les espaces de bord de `q` sont retirés **avant** la mesure de sa longueur et la recherche, comme pour le titre de FEATURE-002 [rF3, m1].
- **AC-3 — Ordre et pagination.** Then les résultats sont triés du plus récent au plus ancien (`created_at` décroissant, puis `id` décroissant pour départager) ; `limit` (1 à 50, défaut 20) et `offset` (0 à 10 000, défaut 0) paginent.
- **AC-4 — Aucun résultat.** Given aucune annonce correspondante (ou aucune annonce), Then 200 et une liste vide, jamais 404.
- **AC-5 — Caractères spéciaux pris littéralement.** Given un mot-clé contenant `%` ou `_`, Then ils sont cherchés comme des caractères ordinaires (pas comme des jokers SQL) : `q=%` ne renvoie que les annonces qui contiennent « % ».
- **AC-6 — Paramètres invalides.** `q` de plus de 100 caractères, `q` contenant le caractère NUL, `limit` hors de 1..50, `offset` hors de 0..10 000, ou l'un d'eux non numérique ou décimal non entier (`abc`, `1.5`) → 422 (`1.0` est accepté comme 1, sans danger) [rF3, m3], sans recopier la saisie (gestionnaire de FEATURE-001). Jamais 500.
- **AC-7 — Authentification.** Sans jeton, jeton altéré ou expiré → 401 + `WWW-Authenticate: Bearer` (D2 de FEATURE-002 : annonces réservées aux étudiants connectés). Pas de 403 : aucune annonce n'est restreinte à son propriétaire en lecture [rF3, m5].
- **AC-8 — Base indisponible.** → 503 `{"detail":"Service indisponible"}` (gestionnaire global existant).

### Frontend — page `/materiel`

- **AC-9 — Page de recherche.** Given un étudiant connecté, When il ouvre `/materiel` (lien « Rechercher » de la navigation), Then une page avec un champ de recherche (formulaire `GET`, sans CSRF : il ne modifie rien) et la liste des annonces, chacune avec son titre (lien vers `/materiel/{id}`) et le début de sa description ; le mot-clé saisi est réaffiché dans le champ ; titres, descriptions et mot-clé sont échappés ; `Cache-Control: no-store`.
- **AC-10 — Liste vide.** Then le message fixe « Aucune annonce ne correspond à votre recherche. »
- **AC-11 — Pages suivantes.** Given plus de 20 résultats à partir de la page courante (le frontend en demande 21 et n'en affiche que 20 [rF3, m6]), Then un lien « Résultats suivants » vers `/materiel?q=…&page=N+1`, le mot-clé étant **encodé pour l'URL** (`urlencode`) : un mot-clé contenant `&`, `#` ou `=` ne modifie pas les paramètres [rF3, I3] ; à partir de la page 2, un lien « Résultats précédents ». Un paramètre `page` qui n'est pas un entier de 1 à 500 est traité comme la page 1.
- **AC-12 — Session.** Sans cookie de session → 303 `/connexion` sans appel à l'API ; API 401 → cookie effacé et 303 `/connexion`.
- **AC-13 — Erreurs.** API 422 (mot-clé refusé) → page réaffichée en 422 avec la saisie et un message fixe, sans liste ; API 503 → page 503 ; réponse hors contrat → page 502.
- **AC-14 — Pas de règle métier dans le frontend.** Aucun attribut de validation HTML (`maxlength`…) ; la longueur du mot-clé est jugée par l'API seule.

## 5. Hors périmètre (cette version)

- **Disponibilité sur un créneau :** aucune réservation n'existe encore (FEATURE-004). Voir D1.
- Filtres par catégorie, localisation, état (pas de tels champs : D1 de FEATURE-002) ; tri choisi par l'utilisateur.
- Recherche insensible aux accents, recherche plein texte, correction orthographique.
- Exclusion de ses propres annonces : la règle « on n'emprunte pas son propre objet » appartient à la réservation (FEATURE-004).

## 6. Évaluation technique

- **Base :** aucune migration. Recherche par `ILIKE '%…%'` (via `icontains(..., autoescape=True)` de SQLAlchemy, paramètres liés : pas de SQL concaténé) sur `title` et `description`. Tri sur `created_at, id`.
  - Un index B-tree ne sert pas un `ILIKE '%…%'` : la recherche parcourt la table. Suffisant au volume d'un projet étudiant ; un index trigramme (`pg_trgm`, extension) serait l'évolution, non retenue (structurelle, sans besoin mesuré).
- **Métier (service) :** retrait des espaces de bord, mot-clé vide → pas de filtre.
- **API :** `GET /items` (collection et paramètres de requête : synthèse du cours, § 2.5, p. 5, exemple `/items?disponible=true&limit=20`), `response_model=list[ItemRead]`, `CompteCourant`.
- **Frontend :** `GET /materiel` (aujourd'hui 405, seul `POST /materiel` existe), client `api_client.rechercher`, gabarit `recherche.html`.
- **Risques :**
  - **R1 :** NUL dans `q` → `DataError` → 500 (même cause que C1 de FEATURE-002) : refusé en 422 par un validateur.
  - **R2 :** `offset` ou `limit` au-delà de BIGINT → erreur SQL : bornés.
  - **R3 :** jokers `%` `_` interprétés : `autoescape=True`.
  - **R4 :** XSS par un titre ou par le mot-clé réaffiché : autoescape Jinja2, testé.
- **Taille :** S. Une route, une requête, une page ; aucun changement de schéma.

## 7. Décisions prises par l'agent (par délégation, réversibles)

- **D1 — Sens de « disponible » : décision MÉTIER, prise par l'agent par délégation et en attente de validation de l'équipe** [rF3, I4]. Tant que les réservations n'existent pas, **toute annonce publiée est disponible** : la recherche porte sur toutes les annonces. Le parcours « Trouver et réserver » du cours (p. 17 : « Recherche → filtres → consultation d'une annonce → choix d'un créneau → **vérification de disponibilité** → confirmation ») place la vérification de disponibilité au moment du choix du créneau, donc dans FEATURE-004. Un filtre par créneau sur `GET /items` pourra y être ajouté sans casser ce contrat (paramètres optionnels).
  - **Engagement pour FEATURE-004 :** elle devra décider si la recherche exclut les annonces réservées ou ajoute un filtre facultatif par créneau ; sans paramètre, `GET /items` continuera de renvoyer toutes les annonces.
  - L'interface n'emploie pas le mot « disponible » tant que rien ne le vérifie (lien et titre : « Rechercher du matériel »).
  - *Option écartée :* un champ « disponible » géré par le propriétaire (ajout de schéma et de règles, piste « Gestion des annonces » du cours, hors périmètre officiel).
- **D2 — Correspondance :** sous-chaîne, sans casse, sur le titre **ou** la description ; le mot-clé est pris en un seul bloc (pas de découpage en mots).
- **D3 — Pagination par `limit`/`offset`,** réponse = liste nue (pas d'enveloppe avec un total) : le frontend demande 21 annonces, en affiche 20 et propose « Résultats suivants » seulement s'il en a reçu 21 [rF3, m6].
- **D4 — Bornes :** `q` ≤ 100 caractères (longueur d'un titre), `limit` ≤ 50, `offset` ≤ 10 000.
- **D5 — URL :** `GET /items` pour l'API ; `GET /materiel` pour la page (la collection, à côté de `POST /materiel`).

## 8. MVP et itérations

- **MVP (cette fiche) :** recherche par mot-clé, liste paginée, lien vers l'annonce.
- **Itération possible (FEATURE-004) :** filtre « disponible sur un créneau ».

## 9. Questions ouvertes (pour la validation finale)

- **Q1 (décision métier) :** l'interprétation D1 de « disponible » (toute annonce publiée, en attendant les réservations) convient-elle ?
- **Q2 :** la recherche par sous-chaîne sans casse, mais **sensible aux accents** (« velo » ne trouve pas « vélo »), suffit-elle ?

## 10. Validation de l'équipe (2026-12-17)

- **Q1 (décision métier) :** D1 confirmée. Dans FEATURE-003, toute annonce publiée est considérée comme disponible ; la vérification réelle de disponibilité sera traitée dans FEATURE-004, au moment du choix du créneau.
- **Q2 :** la recherche reste sensible aux accents. Limite acceptée pour le MVP ; aucune modification du code.
- Bilan technique et tests acceptés ; pas de nouvelle revue complète ni de correction secondaire.
