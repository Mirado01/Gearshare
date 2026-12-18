# ADR-007 — Session du frontend par cookie et protection CSRF

- **Date :** 2026-12-17
- **Statut :** **accepté le 2026-12-17**. C'est une **décision de l'équipe** : O2 b dans la [fiche FEATURE-001](../features/FEATURE-001-gerer-son-compte.md), § 7. Les règles de détail (T8, T9, T12 du [plan](../implementation-plans/PLAN-FEATURE-001-gerer-son-compte.md)) ont été proposées par l'agent et validées par l'équipe avec le plan, puis avec les décisions I6 et I7 de la [revue du plan](../reviews/PLAN-FEATURE-001-review.md). Cet ADR a été rédigé par l'agent à l'étape 7, **après** l'implémentation : il décrit ce qui a été décidé **et** ce qui a été construit et vérifié.
- **Portée :** le frontend (`frontend/app/session.py`, `frontend/app/pages_comptes.py`, `frontend/app/api_client.py`, `frontend/app/config.py`) et la variable `COOKIE_SECURE`. Le backend n'est pas concerné : il reste une API sans état qui lit `Authorization: Bearer` (ADR-005).
- **Décisions liées :** ADR-001 (le frontend ne contient aucune règle métier), ADR-005 (JWT sans révocation), ADR-008 (isolation réseau de la base).

## Contexte

Avec FEATURE-001, un étudiant se connecte depuis le navigateur. L'API (`POST /auth/login`) renvoie un JWT en JSON, et toute route protégée l'attend dans `Authorization: Bearer` (ADR-005, cours séance 5, §6.4, p. 10). Le frontend est une application à rendu serveur : c'est lui, et non du JavaScript, qui appelle l'API. Il doit donc **garder le jeton entre deux pages** pour le compte du navigateur.

Le cours (séance 5, §6.6, p. 11) rappelle que le cookie qui porte une session a des attributs qui comptent, et qu'un cookie joint automatiquement par le navigateur expose au CSRF : un autre site peut faire soumettre un formulaire à GearShare avec les cookies de l'étudiant.

## Options (fiche, § 7, O2)

- **(a) Cookie `HttpOnly`, `SameSite=Lax`, posé par le frontend**, qui rappelle l'API avec `Authorization: Bearer`. Simple ; la protection contre le CSRF repose sur `SameSite` seul.
- **(b) (a) + un jeton anti-CSRF dans chaque formulaire qui modifie l'état.** C'est une défense en profondeur ; elle demande plus de code et de tests.
- **(c) Session côté serveur du frontend** (identifiant opaque dans le cookie, jeton gardé par le frontend). Rien de sensible dans le navigateur, mais le frontend devient un service à état (stockage, expiration, nettoyage).

## Décision

**Option (b)**, retenue par l'équipe le 2026-12-17.

### Cookie de session (T8)

| Attribut | Valeur | Raison |
|---|---|---|
| Nom | `gearshare_session` | — |
| Valeur | le JWT renvoyé par l'API, **opaque pour le frontend** (il ne le décode pas) | l'API seule décide de sa validité |
| `HttpOnly` | oui | illisible par JavaScript : un XSS ne peut pas le voler |
| `SameSite` | `Lax` | non envoyé par les `POST` venus d'un autre site ; envoyé lors d'une navigation `GET` de premier niveau, qui ne modifie rien |
| `Path` | `/` | une seule portée, la même pour la pose et l'effacement |
| `Secure` | selon **`COOKIE_SECURE`**, **vrai par défaut** | un oubli de configuration en production reste sûr ; `false` seulement sur un poste de développement en HTTP (`.env.example`) |
| Durée | **aucune** (ni `Max-Age` ni `Expires`) | cookie de session du navigateur ; l'expiration réelle est celle du jeton (30 min par défaut, ADR-005) |

- Une valeur de `COOKIE_SECURE` qui n'est pas un booléen arrête le conteneur au démarrage (code 1). Le message est `Configuration invalide : COOKIE_SECURE — booléen attendu (true ou false)`, sans la valeur reçue.
- Compose transmet `${COOKIE_SECURE:-true}`.
- **Validité de la session.** Une page protégée (`GET /profil`) appelle `GET /users/me` avec le jeton :
  - 401 → le cookie est **effacé** et le navigateur est redirigé vers `/connexion` (303) ;
  - cookie qui n'a pas la forme d'un JWT (trois segments base64url) → traité de la même façon, **sans appel à l'API** : une valeur fournie par le navigateur n'est jamais placée dans un en-tête HTTP ;
  - API indisponible → page 503, et le cookie est **conservé** : la session n'est pas en cause.

### Jeton anti-CSRF par double soumission (T9)

- **Cookie `gearshare_csrf`** : `secrets.token_urlsafe(32)`, 43 caractères, mêmes attributs que le cookie de session.
- **Champ caché `csrf`** : chaque page de formulaire (inscription, connexion, profil avec son bouton de déconnexion) y place la même valeur. Le jeton existant du navigateur est réutilisé s'il a la forme attendue, pour que plusieurs onglets restent valides ; sinon, un nouveau jeton est créé.
- **À chaque `POST`** (`/inscription`, `/connexion`, `/deconnexion`), la vérification est faite **en premier**, avant tout autre contrôle et avant tout appel à l'API :
  - comparaison en temps constant (`secrets.compare_digest`, sur des octets : un champ non ASCII est refusé sans exception) ;
  - un champ ou un cookie absent ou vide n'est jamais « égal » ;
  - refus → **403** (page fixe « Requête refusée »), **aucun appel à l'API**, aucun cookie de session posé ni supprimé.
- **Tous les champs des formulaires sont déclarés `Form("")`** (T10) : un formulaire vide reçoit 403, jamais un 422 du frontend.
- **La connexion est protégée**, contre la « connexion forcée » : un autre site ne peut pas connecter le navigateur à un compte choisi par l'attaquant. **La déconnexion aussi**, contre la déconnexion forcée.
- **Le jeton est renouvelé à la connexion et à la déconnexion** (I7 ; revue du plan, m12) : un jeton connu avant ne vaut plus pour ce navigateur.

### Déconnexion

- `POST /deconnexion` seulement ; un `GET` reçoit **405** (`Allow: POST`), si bien qu'un lien ou une image ne peut pas déconnecter.
- Après le contrôle CSRF : cookie de session effacé (même nom, `Path=/`, `Max-Age=0`, mêmes attributs), jeton anti-CSRF renouvelé, puis **303** vers `/`.
- Elle est **idempotente** : sans session ouverte, même réponse.
- **Elle n'appelle pas l'API** : il n'y a rien à révoquer (voir les limites).

### Statuts du frontend après une réponse de l'API (T12)

| Réponse de l'API | Page du frontend |
|---|---|
| Succès | `303` (Post/Redirect/Get) : inscription → `/connexion?inscrit=1` ; connexion → `/profil` ; déconnexion → `/` |
| 409 (inscription) | formulaire réaffiché, **409**, « Cette adresse est déjà utilisée. » (depuis le 2026-12-18 : « Cette adresse e-mail possède déjà un compte. », [ADR-009](ADR-009-messages-d-erreur-precis.md)) |
| 422 | formulaire réaffiché, **422**, « Données invalides : vérifiez les champs du formulaire. » (à l'inscription, depuis le 2026-12-18 : message précis par erreur, ADR-009) |
| 401 (connexion) | formulaire réaffiché, **400**, « Adresse e-mail ou mot de passe incorrect. » ; pas 401, qui exigerait `WWW-Authenticate` (revue du plan, m1) |
| 401 (profil) | cookie effacé, `303` vers `/connexion` |
| 503, ou backend injoignable | page 503 de S4 |
| 500, statut imprévu, corps hors contrat | page générique « Une erreur est survenue », **502** |

Les messages sont **fixes** : le frontend ne recopie ni les règles ni le texte de l'API. L'e-mail saisi est réaffiché, échappé par Jinja2. Le mot de passe ne l'est **jamais**.

## Vérification

**Tests automatiques du frontend** (backend simulé) :
- `test_session.py` : attributs des cookies selon `COOKIE_SECURE`, effacement, création, réutilisation et renouvellement du jeton anti-CSRF, sept cas de refus ;
- `test_formulaires.py` et `test_deconnexion.py` : 403 sans appel à l'API dans tous les cas de jeton absent, différent, de cookie absent ou de formulaire vide ; 405 sur `GET /deconnexion` ;
- `test_connexion.py` : cookie posé avec ses attributs, `Secure` vérifié avec un client `https`, jeton anti-CSRF renouvelé ;
- `test_profil.py` : cookie refusé effacé, cookie mal formé jamais envoyé, `Cache-Control: no-store`.

Les règles ont été cassées volontairement une par une, dans une copie jetable du code, et chaque mutation **essayée** a été détectée par au moins un test (journal, étapes 4 à 6).
- *Correction du 2026-12-17, après la revue de la PR :* la première version disait « chaque règle a été cassée… », ce qui était inexact. Deux règles n'avaient pas été mutées et n'étaient couvertes par aucun test : **l'attribut `Secure` lors de l'effacement du cookie de session** (I1) et **la forme du jeton renvoyé par la connexion** (m1). Le reviewer a montré que leurs mutations passaient inaperçues (`145 passed`).
- Deux tests ont été ajoutés : `test_effacer_le_cookie_de_session`, paramétré sur `COOKIE_SECURE`, et `test_connexion_jeton_mal_forme_est_inattendu`. Les deux mutations sont maintenant détectées (1 et 4 échecs).

**Vérifications réelles** sur des clones `gearshare-verif`, avec `curl` et un fichier de cookies (journal, 2026-12-17, étapes 5 et 6) :
- **cookie de session à la connexion :** `gearshare_session=<jeton>; HttpOnly; Path=/; SameSite=lax`, sans durée, avec `COOKIE_SECURE=false` ;
- **cookie à la déconnexion :** `gearshare_session=""; expires=…; HttpOnly; Max-Age=0; Path=/; SameSite=lax` ;
- **jeton anti-CSRF :** renouvelé à la connexion et à la déconnexion ;
- **403 dans cinq cas :** ancien jeton réutilisé après la connexion ou la déconnexion ; `POST` sans cookie avec le champ recopié (requête venue d'un autre site) ; `POST` vide ; déconnexion sans jeton, qui laisse la session intacte ;
- **405 :** `GET /deconnexion` ; la session reste intacte.

## Limites (connues et acceptées)

1. **Pas de révocation du JWT après la déconnexion** (ADR-005 ; fiche, § 5 et AC-14). La déconnexion efface le cookie **du navigateur**. Un jeton copié avant reste accepté par l'API jusqu'à son expiration, soit 30 minutes par défaut et au plus 24 heures (`JWT_EXPIRE_MINUTES`).
   - **Constaté le 2026-12-17** sur le clone `gearshare-verif` (étape 6, point 14) : après la déconnexion, `GET /users/me` avec le jeton copié → **200**.
   - **Ce qui limite l'exposition :** le cookie est `HttpOnly`, donc illisible par JavaScript ; le jeton n'apparaît ni dans une URL, ni dans une page, ni dans les journaux du frontend (vérifié par des tests et sur le clone) ; sa durée de vie est courte.
   - **Ce qui la supprimerait :** une liste de révocation côté backend, ou des jetons courts avec rafraîchissement. Ces mécanismes sont hors périmètre (fiche, § 5) et feraient l'objet d'une fiche distincte.
2. **Jeton anti-CSRF non signé** (T9). Un attaquant capable d'**écrire** un cookie pour notre domaine (sous-domaine compromis, réseau non chiffré sans `Secure`) pourrait choisir la valeur du cookie et du champ, et contourner la protection. *Option écartée :* un jeton signé par une clé du frontend, qui ajouterait une variable secrète de plus. `SameSite=Lax` reste une seconde barrière pour le cookie de session.
3. **L'inscription révèle qu'une adresse a un compte** (409), alors que la connexion répond de la même façon pour une adresse inconnue et un mot de passe faux. Limite acceptée par l'équipe (I6), car ne rien révéler demanderait une vérification par courriel, hors périmètre.
4. **`COOKIE_SECURE=false` sur le poste de développement :** les cookies y circulent en HTTP, sans `Secure`. C'est acceptable sur `127.0.0.1` seulement. En production servie en HTTPS, la variable doit être absente ou valoir `true`.
   - **Non vérifié :** l'effet d'un cookie `Secure` sur `http://localhost` dans les navigateurs réels (plan, § 8). Les tests vérifient l'attribut, pas le comportement d'un navigateur.
5. **Pas de limitation des tentatives de connexion** (force brute) : hors périmètre, facultative (fiche, § 5).
6. **Le lien « Mon profil » est toujours affiché**, car le frontend ne connaît pas l'état de la session sans appeler l'API. Sans session, il mène à la page de connexion.

## Conséquences

- Le frontend reste **sans état** : aucun stockage de session, aucune règle métier. Il relaie l'API et protège ses formulaires.
- Toute future page protégée suit le modèle de `GET /profil` : lire le cookie, appeler l'API avec `Bearer`, effacer et rediriger sur 401.
- Tout futur formulaire qui modifie l'état utilise `assurer_csrf` à l'affichage et `csrf_valide` **en premier** à la soumission, avec des champs `Form("")`.
