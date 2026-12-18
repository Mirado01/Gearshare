# FEATURE-002 — Publier du matériel à prêter

- **Statut :** rédigée par l'agent le 2026-12-17, dans le cadre de l'autorisation de bout en bout donnée par l'équipe le même jour, puis corrigée après la critique du `reviewer` ([PLAN-FEATURE-002-review](../reviews/PLAN-FEATURE-002-review.md) : C1, I1 à I3, m1 à m10, toutes retenues). Les décisions marquées *(agent)* sont des choix ordinaires et réversibles pris par délégation ; **aucune n'a été validée individuellement par l'équipe**. Elles sont à relire lors de la validation finale. **Validation de l'équipe du 2026-12-17 : voir § 10.**
- **Fonctionnalité officielle :** n° 2 du cahier des charges (§ 2, « Publier du matériel à prêter »).
- **Branche :** `feature/publier-materiel`, depuis `main` `6971c00` (qui contient FEATURE-001, fusionnée par l'équipe).
- **Décisions déjà prises qui s'appliquent :**
  - [ADR-001](../adr/ADR-001-architecture-trois-services.md) : trois services, couches Router → Service → Repository → Model, aucun rôle global ;
  - [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) : `SessionDep`, `commit()` seulement dans `get_db`, `flush()` dans les repositories, migrations au démarrage, classification des erreurs de base (503 ou 500) ;
  - [ADR-005](../adr/ADR-005-hachage-et-jwt.md) et FEATURE-001 : `get_current_user` (`CompteCourant`) est la seule porte des routes protégées ;
  - [ADR-007](../adr/ADR-007-session-frontend-et-csrf.md) : cookie de session HttpOnly, CSRF par double soumission vérifié en premier, PRG ;
  - [ADR-008](../adr/ADR-008-isolation-reseau-de-la-base.md) : le frontend ne peut pas joindre la base.
- **Cours :**
  - séance 2, p. 5 : ressources au pluriel (`/items`), `ItemCreate` / `ItemRead`, 404 pour une ressource absente ;
  - séance 4, p. 8-9 : table `items` avec `owner_id` clé étrangère vers `users` ;
  - séance 5, p. 10-11 : authentification et propriété de la ressource ;
  - cahier de cadrage, § 4, p. 17 : parcours « Publier un objet ».

## 1. Problème et signal

**Problème.** Un étudiant connecté ne peut encore rien proposer à prêter. Les fonctionnalités suivantes (rechercher, réserver, historique, avis) portent toutes sur un objet publié par un propriétaire : sans publication, elles n'ont rien à manipuler.

**Signal.** C'est une exigence officielle : cahier des charges, § 2, fonctionnalité n° 2. Le cahier de cadrage du professeur, § 4, p. 17, décrit le parcours « Connexion → formulaire d'annonce → validation des champs → publication → consultation de l'annonce ». **Aucun retour d'utilisateur n'a été recueilli.**

## 2. Hypothèse et métrique

- **Hypothèse :** non fournie par l'équipe. *Proposition de l'agent :* « si un étudiant connecté peut publier une annonce et la consulter, alors le catalogue de GearShare peut se remplir, ce qui rend possibles la recherche et la réservation ».
- **Métrique (technique, agent) :** 100 % des critères AC-1 à AC-12 sont reliés à des tests qui réussissent. Ce n'est pas une mesure d'adoption.

## 3. Utilisateurs

- **Étudiant connecté, propriétaire :** il publie un objet qu'il accepte de prêter.
- **Étudiant connecté, autre que le propriétaire :** il consulte une annonce ; la recherche relève de FEATURE-003.
- **Visiteur non connecté :** n'a accès ni à la publication ni à l'annonce *(agent, D2)*.

## 4. User stories et critères d'acceptation

- **US-1 :** en tant qu'étudiant connecté, je publie un objet (titre, description) pour le proposer au prêt.
- **US-2 :** en tant qu'étudiant connecté, je consulte l'annonce publiée, la mienne ou celle d'un autre.

### API (backend) — HTTP/JSON

- **AC-1 — Publication.**
  - **Given** un étudiant authentifié (jeton valide) ;
  - **When** il envoie `POST /items` avec un titre et une description valides ;
  - **Then** 201, avec un corps `ItemRead` qui contient `id`, `title`, `description`, `owner_id` et `created_at`. L'objet est enregistré, son propriétaire est **le titulaire du jeton**, et le titre et la description sont enregistrés sans espaces de début ni de fin.
- **AC-2 — Propriétaire imposé par le jeton.**
  - **Given** un étudiant authentifié ;
  - **When** le corps contient un champ non prévu, comme `owner_id` ou `id` ;
  - **Then** 422, et rien n'est enregistré. Il est impossible de publier au nom d'un autre *(agent, D3)*.
- **AC-3 — Non authentifié.**
  - **Given** aucun jeton, ou un jeton invalide ou expiré ;
  - **When** `POST /items`, avec un corps JSON bien formé (un JSON malformé est refusé en 422 avant toute authentification : comportement de FastAPI, [rF2, m5]) ;
  - **Then** 401 avec `WWW-Authenticate: Bearer` et le corps fixe de FEATURE-001 ; rien n'est enregistré.
- **AC-4 — Données invalides.**
  - **Given** un étudiant authentifié ;
  - **When** le titre est absent, vide, fait d'espaces seulement ou dépasse 100 caractères ; ou la description est absente, vide, faite d'espaces seulement ou dépasse 2 000 caractères ; ou un champ n'est pas une chaîne ; ou le titre ou la description contient le caractère NUL, que PostgreSQL ne peut pas stocker [rF2, C1] ;
  - **Then** 422 au format de FEATURE-001 : `loc`, `type` et `msg`, sans la saisie (depuis le 2026-12-18, plus `ctx` réduit aux bornes de longueur : [ADR-009](../adr/ADR-009-messages-d-erreur-precis.md)). Rien n'est enregistré.
  - Les limites sont **acceptées** : un titre de 100 caractères et une description de 2 000 caractères *(agent, D1)*.
- **AC-5 — Consultation.**
  - **Given** un objet publié et un étudiant authentifié, propriétaire ou non ;
  - **When** `GET /items/{id}` ;
  - **Then** 200 avec `ItemRead`.
  - Sans jeton valide : 401 *(agent, D2)*.
- **AC-6 — Objet absent ou identifiant invalide.**
  - Un identifiant valide mais inexistant donne **404** `{"detail":"Objet introuvable"}`.
  - Un identifiant que FastAPI ne peut pas convertir en entier, ou hors de l'intervalle de 1 au maximum de BIGINT, donne **422**, jamais 500 [rF2, m1]. FastAPI accepte des formes comme `1.0` ou `+1`, qui désignent l'objet 1 : c'est sans danger.
- **AC-7 — Invariants en base et migration.**
  - Table `items` : toutes les colonnes NOT NULL ; `owner_id` est une clé étrangère vers `users(id)` ; des contraintes CHECK refusent, même par une écriture SQL directe, un titre ou une description qui ne contiennent aucun caractère visible (`~ '[^[:space:]]'` : espaces, tabulations et sauts de ligne refusés [rF2, I1]), ainsi qu'une description de plus de 2 000 caractères. `VARCHAR(100)` borne le titre.
  - La migration `0003` est réversible ; sa descente n'est testée que sur la base de test.
- **AC-8 — Base indisponible.** `POST /items` et `GET /items/{id}` répondent 503 `{"detail":"Service indisponible"}`, comme toute route (ADR-004).

### Frontend — pages

- **AC-9 — Formulaire de publication.**
  - `GET /materiel/nouveau` :
    - sans session → 303 vers `/connexion` ;
    - session refusée par l'API (vérifiée par `GET /users/me`, la seule route qui valide une session sans rien créer [rF2, I3]) → cookie de session effacé et 303 vers `/connexion` ;
    - sinon, formulaire avec le jeton anti-CSRF.
  - `POST /materiel` :
    - jeton anti-CSRF vérifié **en premier** : s'il est refusé, 403 sans appel à l'API ;
    - en cas de succès, Post/Redirect/Get : 303 vers `/materiel/{id}`.
- **AC-10 — Erreurs à la publication.**
  - 422 de l'API → formulaire réaffiché en 422, avec la saisie (échappée) et un message fixe ;
  - pas de session, ou 401 de l'API → cookie effacé s'il y en avait un, 303 vers `/connexion` ;
  - 503 ou réseau → page 503 ; réponse hors contrat → page 502.
- **AC-11 — Page de l'annonce.** `GET /materiel/{id}` :
  - avec session : titre et description affichés, échappés par Jinja2, avec les sauts de ligne conservés par CSS ; `Cache-Control: no-store`, comme `/profil` [rF2, m8, m9] ;
  - 404 ou 422 de l'API (identifiant hors de BIGINT [rF2, I2]), ou identifiant mal formé (sans appel à l'API) → page 404 en HTML ;
  - sans session ou session refusée → comme AC-9.
- **AC-12 — Le frontend ne décide de rien.** Aucun attribut de validation HTML sur les champs, et aucune règle de longueur dans le frontend : l'API décide. Le frontend n'accède pas à la base (ADR-008, tests d'architecture existants).

## 5. Hors périmètre (cette version)

- Modifier, archiver ou supprimer une annonce ; photos ; catégories ; état ; localisation. Ce sont des « pistes » du cahier de cadrage (p. 17), **pas des exigences**.
- Liste ou recherche des annonces (FEATURE-003), et liste « mes annonces ».
- Disponibilité et créneaux (FEATURE-004).
- Annonce visible sans compte.

## 6. Évaluation technique

- **Base :**
  - nouvelle table `items` (`id` BIGINT identity, `owner_id` clé étrangère, `title` VARCHAR(100), `description` TEXT, `created_at`) ;
  - contraintes CHECK ;
  - index sur `owner_id`, en prévision de la recherche et de l'historique : la clé étrangère n'est pas indexée automatiquement par PostgreSQL ;
  - migration `0003`, uniquement créatrice à la montée.
- **Métier :** service `items` (`publier`, `obtenir`). Le propriétaire est fourni par la couche HTTP depuis `CompteCourant`, jamais par le corps.
- **API :** router `items`, schémas `ItemCreate` (`extra="forbid"`, chaînes nettoyées de leurs espaces) et `ItemRead`. Paramètre de chemin borné de 1 au maximum de BIGINT.
- **Autorisation :** aucune action réservée au propriétaire dans ce périmètre, donc pas de 403 dans cette version. C'est la première chose à ajouter si l'édition est retenue plus tard.
- **Frontend :**
  - pages `/materiel/nouveau`, `/materiel` (POST) et `/materiel/{id}` ;
  - fonctions `publier` et `lire_materiel` dans le client de l'API ;
  - nouvelle page HTML 404, lien de navigation.
- **Risques :**
  - **R1 :** publication au nom d'un autre (assignation de masse) → `extra="forbid"` et propriétaire pris dans le jeton ;
  - **R2 :** injection HTML dans le titre ou la description → échappement automatique de Jinja2, testé ;
  - **R3 :** identifiant de chemin hors BIGINT → 500 → bornes du paramètre ;
  - **R4 :** divergence entre le modèle et la migration → le test de concordance existant compare les colonnes et les index, **mais pas les CHECK** (vérifié par le reviewer). Un test vérifie donc les noms des CHECK en base [rF2, m2] ;
  - **R5 :** caractère NUL → 500 → refusé par le schéma en 422 [rF2, C1] ;
  - **Limite acceptée :** les caractères invisibles qui ne sont pas des espaces (`\u200b`, `\x1c` à `\x1f`) passent : ni pydantic ni PostgreSQL ne les voient comme des espaces. Un titre invisible reste donc possible ; il ne provoque aucune erreur [rF2, I1].
- **Taille : M.** Une table, deux routes, trois pages. Les fondations (authentification, session, CSRF, erreurs) existent déjà.

## 7. Décisions prises par l'agent (par délégation, réversibles)

- **D1 — Champs :**
  - `title` de 1 à 100 caractères et `description` de 1 à 2 000, sans espaces de début ni de fin ;
  - description obligatoire : une annonce sans description n'aide pas l'emprunteur ;
  - **aucune catégorie**, qui serait un ajout facultatif lié à la recherche.
- **D2 — Visibilité :** l'annonce est réservée aux étudiants connectés, comme le reste de l'application. L'autre option, une annonce publique, reste possible plus tard sans casser l'API.
- **D3 — `extra="forbid"`** sur `ItemCreate` : un champ inconnu donne 422 au lieu d'être ignoré, ce qui rend la tentative visible et testable.
- **D4 — `ItemRead` expose `owner_id`,** mais **pas l'e-mail** du propriétaire : c'est une donnée personnelle, qui sera inutile tant qu'il n'y a pas de réservation.
- **D5 — URL :** `/items` pour l'API, comme dans le cours ; pages en français (`/materiel`), comme `/inscription` et `/profil`.

## 8. MVP et itérations

- **MVP (cette fiche) :** publier, puis consulter l'annonce.
- **Itérations possibles,** à valider par l'équipe avant d'être faites : édition et suppression par le propriétaire (avec 403 pour un autre étudiant), liste « mes annonces », catégories.

## 9. Questions ouvertes (pour la validation finale)

- **Q1 :** D2, l'annonce réservée aux étudiants connectés, convient-elle ?
- **Q2 :** les limites de D1 (100 et 2 000 caractères) conviennent-elles ?

## 10. Validation de l'équipe (2026-12-17)

Décisions de l'équipe, prises après la livraison de l'agent (rapport final, revue de la PR) :

- **FEATURE-002 validée.**
- **D1 confirmée :** titre de 1 à 100 caractères, description de 1 à 2 000 caractères, sans catégorie (réponse à Q2).
- **D2 confirmée :** annonces accessibles uniquement aux étudiants connectés (réponse à Q1).
- **D3, D4 et D5 acceptées.**
- **Conversion des sauts de ligne CRLF** (revue de la PR, m3) : reportée ; aucune correction nécessaire maintenant.
- **Espaces invisibles et autres limites mineures** (espace insécable accepté par la base, `GET /materiel` en JSON) : acceptés, documentés dans le [parcours](../user-flows/publier-du-materiel.md).
- **m5** (regroupement des fonctions communes des pages du frontend) : reporté.
- Les vérifications et la revue sont jugées suffisantes : pas de nouvelle revue complète.
