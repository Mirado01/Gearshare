# Parcours utilisateur : gérer son compte (FEATURE-001)

- **État :** 2026-12-17, fin de l'étape 6 du [plan](../implementation-plans/PLAN-FEATURE-001-gerer-son-compte.md). Ce document décrit le comportement **implémenté et vérifié**. Les critères d'acceptation sont dans la [fiche](../features/FEATURE-001-gerer-son-compte.md) ; les décisions de session et de CSRF dans [ADR-007](../adr/ADR-007-session-frontend-et-csrf.md).
- **Vérification :** le parcours complet a été rejoué le 2026-12-17 sur un clone `gearshare-verif`, avec `curl` et un fichier de cookies jouant le navigateur (journal, étape 6, points 1 à 16). Les statuts ci-dessous sont ceux qui ont été observés.

## Parcours nominal

```mermaid
sequenceDiagram
    actor E as Étudiant (navigateur)
    participant F as frontend :8080
    participant B as backend (API)
    participant D as PostgreSQL

    E->>F: GET /inscription
    F-->>E: 200, formulaire + champ caché csrf<br/>(Set-Cookie gearshare_csrf)
    E->>F: POST /inscription (csrf, email, mot_de_passe)
    Note over F: 1. jeton anti-CSRF vérifié en premier
    F->>B: POST /users {"email", "password"}
    B->>D: INSERT users (haché argon2)
    B-->>F: 201 {"id", "email"}
    F-->>E: 303 → /connexion?inscrit=1

    E->>F: GET /connexion?inscrit=1
    F-->>E: 200, « Compte créé. Vous pouvez vous connecter. »
    E->>F: POST /connexion (csrf, email, mot_de_passe)
    F->>B: POST /auth/login {"email", "password"}
    B-->>F: 200 {"access_token", "token_type": "bearer"}
    F-->>E: 303 → /profil<br/>Set-Cookie gearshare_session (HttpOnly, SameSite=Lax)<br/>Set-Cookie gearshare_csrf (renouvelé)

    E->>F: GET /profil (cookie de session)
    F->>B: GET /users/me, Authorization: Bearer <jeton>
    B-->>F: 200 {"id", "email"}
    F-->>E: 200, identifiant et e-mail, bouton « Se déconnecter »<br/>Cache-Control: no-store

    E->>F: POST /deconnexion (csrf)
    Note over F: aucun appel à l'API
    F-->>E: 303 → /<br/>cookie de session effacé (Max-Age=0), gearshare_csrf renouvelé
    E->>F: GET /profil (plus de cookie de session)
    F-->>E: 303 → /connexion
```

| # | Action de l'étudiant | Réponse | Ce qui change dans le navigateur |
|---|---|---|---|
| 1 | Ouvre « Créer un compte » (lien sous le formulaire de connexion, atteint par « Mon profil » sans session) | 200, formulaire | reçoit `gearshare_csrf` s'il ne l'a pas |
| 2 | Envoie son e-mail et un mot de passe de 8 à 128 caractères | 303 vers `/verification` (EVOL-001 ; avant : `/connexion?inscrit=1`) | reçoit `gearshare_verif_email` (adresse, `HttpOnly`, 30 min) |
| 3 | Saisit le code reçu par e-mail (voir « Vérification de l'adresse ») | 303 vers `/connexion?verifie=1`, « Adresse vérifiée : vous pouvez vous connecter. » | `gearshare_verif_email` effacé |
| 4 | Se connecte | 303 vers `/profil` | reçoit `gearshare_session` (le jeton) et un **nouveau** `gearshare_csrf` |
| 5 | Voit son profil | 200 : **identifiant et e-mail seulement** | — |
| 6 | Clique sur « Se déconnecter » | 303 vers `/` | `gearshare_session` effacé ; **nouveau** `gearshare_csrf` |
| 7 | Revient sur `/profil` | 303 vers `/connexion` | — |

> **Révision EVOL-001 (2026-12-18).** Le diagramme ci-dessus montre le parcours d'origine de FEATURE-001. Depuis EVOL-001, l'inscription mène à la vérification de l'adresse ([ADR-010](../adr/ADR-010-verification-email.md)) : le tableau ci-dessous et la section suivante décrivent le parcours actuel.

## Vérification de l'adresse (EVOL-001)

Vérifié le 2026-12-18 sur une pile isolée `gearshare-verif`, avec Mailpit (journal, EVOL-001, vérification réelle).

| Situation | Réponse du frontend | Réponse de l'API |
|---|---|---|
| Après l'inscription | 303 `/verification`, adresse préremplie ; « Saisissez le code de vérification reçu par e-mail… » | 201 ; un e-mail avec un code de 6 chiffres (valable 10 min) |
| Bon code | 303 `/connexion?verifie=1` | 204 |
| Code faux | 400, « Code incorrect : vérifiez-le et réessayez. », code saisi non réaffiché | 400, tentative comptée |
| 5 tentatives fausses, puis toute tentative | 400, « Trop de tentatives : demandez un nouveau code. » | 400 |
| Code expiré (plus de 10 min) | 400, « Ce code a expiré : demandez un nouveau code. » | 400 |
| Compte déjà vérifié (ou code réutilisé) | 409, « Cette adresse est déjà vérifiée : vous pouvez vous connecter. » | 409 |
| Code qui n'a pas 6 chiffres, adresse mal formée | 422, « Le code doit contenir 6 chiffres. » ou « L'adresse e-mail n'est pas valide. » | 422 |
| « Recevoir un nouveau code » | 303 `/verification?renvoye=1`, « Si un compte non vérifié correspond à cette adresse, un nouveau code a été envoyé. » (même message pour toute adresse) | 202 ; l'ancien code ne vaut plus rien |
| Renvoi moins de 60 s après le dernier envoi | 429, « Patientez une minute avant de demander un nouveau code. » | 429 + `Retry-After` |
| Envoi du courriel impossible | 503, « L'envoi du code a échoué : réessayez dans quelques instants. » | 503 (corps propre à l'envoi) |
| Connexion d'un compte non vérifié (mot de passe juste) | 303 `/verification?non_verifie=1`, adresse préremplie, **aucune session** | 403 |
| Session d'un compte non vérifié sur n'importe quelle page | session effacée, 303 `/verification?non_verifie=1` | 403 sur toute route protégée |
| Jeton anti-CSRF absent ou faux | 403, sans appel à l'API | — |

Limites (ADR-010) : force brute répartie dans le temps (5 essais par code, un code par minute) ; le 409 révèle qu'une adresse a un compte vérifié ; un courriel dont l'envoi échoue n'est pas rejoué.

## Changer son mot de passe (EVOL-006, SEC-002)

Évolutions facultatives de l'agent du 2026-12-20, **non validées par l'équipe** : [fiche EVOL-006](../features/EVOL-006-changer-son-mot-de-passe.md), [ADR-014](../adr/ADR-014-limitation-des-connexions.md), [ADR-015](../adr/ADR-015-revocation-des-jetons.md).

1. Depuis son profil, l'étudiant ouvre « Changer mon mot de passe » (`/profil/mot-de-passe`).
2. Il saisit son mot de passe actuel et le nouveau, puis envoie. Le navigateur envoie le formulaire avec le jeton anti-CSRF.
3. Le frontend appelle `PUT /users/me/password` avec le jeton de session. L'API vérifie le mot de passe actuel, enregistre le nouveau haché et augmente la version des jetons du compte.
4. L'API renvoie un nouveau jeton ; le frontend remplace le cookie de session et renouvelle le jeton anti-CSRF, puis redirige (303) vers le profil avec la confirmation.
5. Tous les **autres** jetons du compte (autres appareils, jeton volé) sont refusés dès cet instant : ces appareils reviennent à la connexion.

| Situation | Résultat |
|---|---|
| Mot de passe actuel faux | page rendue en 400, « Le mot de passe actuel est incorrect. » ; l'échec compte pour le verrou |
| 5 échecs en 15 min (connexion et changement confondus) | 429, « Trop de tentatives de connexion… » ; la connexion est bloquée aussi (SEC-002) |
| Nouveau mot de passe trop court, trop long ou identique à l'actuel | 422, phrase précise |
| Jeton expiré ou déjà révoqué | cookie effacé, retour à la connexion |
| Sans jeton anti-CSRF valide | 403, aucun appel à l'API |

**Connexion limitée (SEC-002) :** 5 échecs de connexion en 15 minutes pour une adresse (qu'elle ait un compte ou non) verrouillent la connexion de cette adresse 15 minutes ; la page affiche « Trop de tentatives de connexion. Patientez 15 minutes avant de réessayer. » (429).

## Variantes et erreurs

### Inscription

| Situation | Réponse du frontend | Réponse de l'API |
|---|---|---|
| Adresse déjà utilisée, même avec une autre casse (`A@Exemple.ORG`) | 409, « Cette adresse e-mail possède déjà un compte. », e-mail conservé, mot de passe vidé | 409 |
| Mot de passe de 7 caractères (ou vide) | 422, « Le mot de passe doit contenir au moins 8 caractères. » (borne fournie par l'API, ADR-009) | 422, `ctx.min_length`, sans la saisie |
| Mot de passe de 129 caractères | 422, « Le mot de passe doit contenir au plus 128 caractères. » | 422, `ctx.max_length` |
| E-mail mal formé, vide ou de la forme « Nom <adresse> » | 422, « L'adresse e-mail n'est pas valide. » (les deux phrases si les deux champs sont refusés) | 422, sans la saisie |
| Réponse imprévue de l'API | 502, « Une erreur est survenue » | 500 ou autre |
| Backend ou base indisponible | 503, page « service momentanément indisponible » | 503, ou pas de réponse |

Le frontend ne vérifie **aucune** règle lui-même : pas d'attribut `required`, `minlength` ou `type="email"` dans les formulaires. C'est l'API qui décide (ADR-001).

### Connexion

| Situation | Réponse du frontend | Réponse de l'API |
|---|---|---|
| Adresse inconnue **ou** mot de passe faux (même réponse) | 400, « Adresse e-mail ou mot de passe incorrect. », aucun cookie de session | 401 + `WWW-Authenticate: Bearer` |
| Champ vide, e-mail mal formé, mot de passe de plus de 128 caractères | 422, message générique | 422 |
| Haché du mot de passe illisible en base (donnée corrompue) | 502, page générique, aucun cookie | 500 `{"detail":"Erreur interne"}` |
| Backend ou base indisponible | 503 | 503 |

### Profil

| Situation | Réponse du frontend |
|---|---|
| Pas de cookie de session | 303 vers `/connexion`, sans appel à l'API |
| Jeton expiré, altéré, signé par une autre clé, ou compte supprimé (l'API répond 401) | cookie **effacé**, 303 vers `/connexion` |
| Cookie qui n'a pas la forme d'un jeton | cookie effacé, 303 vers `/connexion`, **sans appel à l'API** |
| Backend ou base indisponible | 503 ; le cookie de session est **conservé** |

### Photo de profil (EVOL-004)

Décision : [ADR-012](../adr/ADR-012-photos-annonces.md) (complément EVOL-004) ; fiche : [EVOL-004](../features/EVOL-004-photo-de-profil.md). La photo n'apparaît que sur `/profil`.

1. `/profil` affiche sa photo (`/profil/photo`, relayée par le frontend avec le jeton) ou l'image par défaut, et un formulaire « Ajouter / remplacer » (aperçu local si JavaScript est actif). S'il y a une photo, un bouton « Supprimer ma photo » s'affiche aussi.
2. Le frontend envoie le fichier tel quel : `PUT /users/me/avatar`. Le backend vérifie le contenu réel, retire toutes les métadonnées (EXIF, GPS…), applique l'orientation et réduit l'image à 1 600 px.
3. Redirection (303) vers `/profil?photo=<code>`, qui choisit un message fixe.

| Situation | API (`/users/me/avatar`) | Page |
|---|---|---|
| Photo acceptée | `PUT` 204 | « Votre photo de profil a été enregistrée. » |
| Texte renommé `.jpg`, GIF, fichier tronqué | 422 `Image illisible…` | « Le fichier n'est pas une image JPEG, PNG ou WebP lisible. » |
| Type annoncé autre | 415 | « Format non accepté… » |
| Plus de 2 Mo | 413 | « La photo est trop volumineuse (2 Mo au plus). » ; au-delà de 2 Mo + 64 Kio, page 413 du frontend |
| Dimensions refusées | 422 `Dimensions…` | « Les dimensions de l'image ne sont pas acceptées. » |
| Suppression | `DELETE` 204 ; 404 `Photo introuvable` s'il n'y en a pas | « Votre photo de profil a été supprimée. » / « Vous n'avez pas de photo de profil. » |
| Formulaire sans fichier | — (aucun appel) | « Choisissez une photo avant d'envoyer. » |
| Sans session, jeton refusé | 401 | 303 vers `/connexion` |
| Compte non vérifié | 403 | session effacée, 303 vers `/verification?non_verifie=1` |

### Déconnexion

| Situation | Réponse du frontend |
|---|---|
| `POST` avec un jeton anti-CSRF valide | 303 vers `/`, cookie de session effacé, jeton anti-CSRF renouvelé |
| `POST` sans session ouverte | 303 vers `/` (idempotente) |
| `GET /deconnexion` (lien, image, préchargement) | **405**, `Allow: POST` ; la session n'est pas touchée |

## Protection CSRF : cas refusés

Pour `POST /inscription`, `POST /connexion` et `POST /deconnexion` : **403** « Requête refusée », **sans appel à l'API**, sans cookie de session posé ni supprimé, quand :
- le champ `csrf` est absent, vide ou différent du cookie ;
- le cookie `gearshare_csrf` est absent : c'est le cas d'un formulaire soumis depuis un autre site, qui ne peut pas lire ce cookie ;
- le formulaire est entièrement vide : 403, jamais 422 ;
- le jeton date d'**avant** une connexion ou une déconnexion, puisqu'il a été renouvelé entre-temps.

**Remède pour l'étudiant :** recharger la page du formulaire.

## Cas limites

- **Mot de passe de 8 et de 128 caractères :** acceptés à l'inscription ; 7 et 129 sont refusés (AC-3).
- **E-mail :** comparé sans tenir compte de la casse, à l'inscription comme à la connexion. L'unicité est garantie en base, y compris pour deux inscriptions simultanées (index unique `uq_users_email_lower`).
- **Paramètre `?inscrit=` :** la confirmation ne s'affiche que pour la valeur exacte `1`. Une autre valeur, ou un paramètre répété, n'affiche rien ; aucune valeur reçue n'est réaffichée.
- **Saisie contenant du HTML** (`"><script>…`) : réaffichée échappée, jamais interprétée.
- **Plusieurs onglets :** ils partagent le même jeton anti-CSRF tant qu'il n'est pas renouvelé. Après une connexion ou une déconnexion dans un onglet, un formulaire resté ouvert dans un autre reçoit 403 ; il suffit de le recharger.
- **Bouton Précédent après la déconnexion :** la page de profil est servie avec `Cache-Control: no-store`, ce qui demande au navigateur de ne pas la garder en cache.

## Matrice d'autorisation (plan, § 5 bis, complétée avec le frontend)

| Qui | Action | Résultat | Test |
|---|---|---|---|
| Visiteur | `POST /users` | 201 | `test_inscription_renvoie_201_sans_hache` |
| Visiteur | `POST /auth/login` | 200 avec de bons identifiants ; 401 sinon | `test_connexion_renvoie_un_jeton_bearer`, `test_connexion_refusee_meme_reponse` |
| Sans jeton | `GET /users/me` | 401 | `test_profil_sans_jeton_renvoie_401` |
| Jeton refusé ou compte absent | `GET /users/me` | 401, jamais 404 ni 500 | `test_profil_jeton_refuse_renvoie_401`, `test_profil_compte_supprime_renvoie_401` |
| Connecté A (et B) | `GET /users/me` | 200, son propre compte seulement | `test_profil_renvoie_le_compte_du_jeton` |
| Connecté | `PUT`/`GET`/`DELETE /users/me/avatar` | sa propre photo seulement (EVOL-004) | `test_api_avatar.py::test_chaque_compte_ne_voit_que_sa_photo` |
| Quiconque | `/users/{id}/avatar` (toute méthode) | 404 : la route n'existe pas | `test_api_avatar.py::test_aucune_route_vers_la_photo_d_un_autre` |
| Compte non vérifié | `/users/me/avatar` | 403, sans écriture ni décodage | `test_api_avatar.py::test_compte_non_verifie_403_sans_ecriture_ni_decodage` |
| Navigateur sans session | `GET /profil` | 303 vers `/connexion` | `test_profil_sans_cookie_redirige_vers_la_connexion` |
| Navigateur avec un jeton refusé | `GET /profil` | cookie effacé, 303 | `test_profil_jeton_refuse_efface_le_cookie_et_redirige` |
| Navigateur connecté | `GET /profil` | 200, identifiant et e-mail du titulaire | `test_profil_affiche_l_email`, `test_profil_n_affiche_que_l_identifiant_et_l_email` |
| Tout navigateur sans jeton anti-CSRF valide | `POST /inscription`, `/connexion`, `/deconnexion` | 403, aucun appel à l'API | `test_post_sans_csrf_renvoie_403_sans_appel_au_backend`, `test_deconnexion_sans_csrf_renvoie_403` |
| Tout navigateur | `GET /deconnexion` | 405 | `test_deconnexion_par_get_renvoie_405` |

- **Aucune route ne permet d'agir sur le compte d'un autre :** le compte vient toujours du jeton, jamais d'un identifiant envoyé par le client, et il n'existe pas de route `/users/{id}`. L'API n'a donc pas de 403 dans ce MVP (fiche, § 4).
- **Limite connue (ADR-005, ADR-007) :** après la déconnexion, un jeton **copié avant** reste accepté par l'API jusqu'à son expiration (30 min par défaut). Constaté sur le clone : `GET /users/me` → 200. **Depuis EVOL-006**, un changement de mot de passe révoque tous les jetons du compte (voir ci-dessous).
