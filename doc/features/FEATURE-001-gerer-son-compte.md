# FEATURE-001 — Gérer son compte

- **Statut :** proposée par l'agent le 2026-12-17 ; **validée par nous le 2026-12-17** : périmètre et décisions O1 a, O2 b, O3 b, Q1 à Q5 ; puis, après la critique du `reviewer` ([PLAN-FEATURE-001-review](../reviews/PLAN-FEATURE-001-review.md)), **décisions I5, I6 et I7 du 2026-12-17** : AC-16 ajouté ; limite du 409 acceptée ; les cinq règles proposées par l'agent validées. Les mentions *(proposition de l'agent, validée, validée)* indiquent l'origine de chaque règle.
- **Fonctionnalité officielle :** n° 1 du cahier des charges (§ 2, « Gérer leur compte »).
- **Branche :** `feature/comptes` (depuis `main` `be6270b`).
- **Décisions déjà prises qui s'appliquent :**
  - [ADR-001](../adr/ADR-001-architecture-trois-services.md) : trois services, couches Router → Service → Repository → Model, **aucun rôle global** dans le MVP ;
  - [ADR-002](../adr/ADR-002-frontiere-socle-authentification.md) : le socle ne fournit que les primitives ; **la table `users`, l'inscription, la connexion, `get_current_user` et le profil appartiennent à FEATURE-001**. C'est la plus grosse fonctionnalité : elle crée les premières couches service et repository et le passage exception → HTTP ;
  - [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) : session par requête (`SessionDep`), `commit()` seulement dans `get_db`, `flush()` dans les repositories, migrations Alembic au démarrage ;
  - [ADR-005](../adr/ADR-005-hachage-et-jwt.md) : primitives livrées en S5, **réutilisées telles quelles** (voir § 6.1).
- **Cours :** séance 5, §6.1 à 6.6, p. 10-11 (identification, authentification, autorisation ; 401/403/404 ; flow de connexion ; `get_current_user` ; cookies et CSRF) ; séance 6, §7.3-7.5, p. 11-12 (hypothèse, modèle de fiche) ; cahier de cadrage, § 4, p. 17 (parcours « Gérer son compte »).

## 1. Problème et signal

**Problème.** Aujourd'hui, personne ne peut s'identifier sur GearShare. Or les autres fonctionnalités officielles (publier, réserver, historique, avis) supposent toutes de savoir **qui** agit : qui publie un objet, qui le réserve, qui laisse un avis. Sans compte, l'application ne peut ni attribuer une action à un étudiant, ni vérifier qu'il a le droit de la faire.

**Signal.** Exigence officielle : cahier des charges, § 2, fonctionnalité n° 1 (« Gérer leur compte »), et cahier de cadrage du professeur, § 4, p. 17 (parcours « Inscription/connexion → authentification JWT → profil → historique et actions autorisées »). **Aucun retour d'utilisateur n'a été recueilli** ; nous n'en inventons pas.

## 2. Hypothèse et métrique (fournies par l'équipe le 2026-12-17)

- **Hypothèse :** permettre aux utilisateurs de créer un compte, de se connecter et de retrouver leur profil leur donnera une identité persistante pour accéder aux futures fonctionnalités de GearShare.
- **Métrique (technique) :** 100 % des scénarios d'acceptation du parcours de compte (AC-1 à AC-16) réussissent. **Ce n'est pas une mesure d'adoption réelle** : le projet n'a pas d'utilisateurs ; la métrique vérifie que le parcours fonctionne, pas que des étudiants l'adoptent.

## 3. Utilisateurs

| Rôle | Ce qu'il cherche à accomplir |
|---|---|
| Visiteur (étudiant sans compte) | Créer un compte pour pouvoir prêter ou emprunter. |
| Étudiant inscrit | Se connecter, consulter son profil, se déconnecter. Le même compte sert à prêter et à emprunter : il n'y a **aucun rôle global** (ADR-001). |

## 4. User stories et critères d'acceptation

**US-1.** En tant que visiteur, je veux créer un compte, afin de pouvoir ensuite prêter ou emprunter du matériel.
**US-2.** En tant qu'étudiant inscrit, je veux me connecter, afin d'agir en mon nom sur GearShare.
**US-3.** En tant qu'étudiant connecté, je veux consulter mon profil, afin de vérifier les informations de mon compte.
**US-4.** En tant qu'étudiant connecté, je veux me déconnecter, afin que personne n'utilise mon compte depuis ce navigateur.

**Règles validées (Q2 à Q5) :** le profil contient seulement l'adresse e-mail ; les e-mails sont comparés **sans tenir compte de la casse**, sans restriction de domaine ; le mot de passe fait **de 8 à 128 caractères**, sans règle de composition ; un haché illisible donne une **erreur 500**, distincte d'un mot de passe incorrect, sans haché ni détail sensible dans la réponse ou les journaux.

### API (backend) — HTTP/JSON

| Route | Succès | Refus |
|---|---|---|
| `POST /users` | 201 | 409 doublon ; 422 donnée invalide ; 503 base injoignable (AC-16) |
| `POST /auth/login` (corps JSON, O3 b) | 200 | 401 identifiants refusés ; 422 donnée invalide ; 500 haché illisible ; 503 base injoignable (AC-16) |
| `GET /users/me` | 200 | 401 non authentifié ou jeton refusé ; 503 base injoignable (AC-16) |

- **AC-1 Inscription.**
  - Given : aucun compte n'utilise l'adresse fournie ; l'e-mail est valide et le mot de passe fait de 8 à 128 caractères.
  - When : le visiteur envoie `POST /users` avec `{"email", "password"}`.
  - Then : **201** ; la réponse contient l'identifiant et l'e-mail, **jamais le mot de passe ni son haché** ; en base, le mot de passe est stocké sous forme de haché argon2 (`hash_password` de S5) ; la connexion avec ce mot de passe réussit (AC-4).
- **AC-2 Doublon d'e-mail, sans tenir compte de la casse.**
  - Given : un compte existe avec l'adresse `a@exemple.org`.
  - When : un visiteur s'inscrit avec `a@exemple.org` ou `A@Exemple.ORG`.
  - Then : **409** ; aucun second compte. L'unicité sans casse est aussi garantie **en base**, y compris si deux inscriptions arrivent en même temps (cours, § 8.4, p. 14) : une violation de contrainte donne 409, jamais 500.
  - **Limite acceptée par nous le 2026-12-17 (revue du plan, I6) :** ce 409 révèle qu'une adresse possède déjà un compte, ce qu'AC-5 évite à la connexion. Nous l'acceptons pour le MVP ; ne rien révéler demanderait une vérification de l'adresse par courriel, hors de cette fonctionnalité. En conséquence, aucune protection du temps de réponse n'est ajoutée à la connexion.
- **AC-3 Inscription invalide.**
  - Given : un champ manque, l'e-mail est mal formé, ou le mot de passe fait 7 ou 129 caractères (cas limites : 8 et 128 sont acceptés).
  - When : `POST /users`.
  - Then : **422** ; aucun compte créé ; la réponse ne contient **ni le mot de passe reçu ni le corps envoyé** (y compris si l'e-mail manque ou si le JSON est tronqué).
- **AC-4 Connexion réussie.**
  - Given : un compte existe pour `a@exemple.org`.
  - When : `POST /auth/login` avec `{"email": "A@Exemple.org", "password": <bon mot de passe>}` (casse indifférente).
  - Then : **200** et `{"access_token": <jeton>, "token_type": "bearer"}` ; le jeton est créé par `create_access_token(str(user.id))` (S5, ADR-005) et ne contient que `sub`, `iat`, `exp`.
- **AC-5 Connexion refusée.**
  - Given : l'e-mail est inconnu, **ou** le mot de passe est faux.
  - When : `POST /auth/login`.
  - Then : **401**, en-tête `WWW-Authenticate: Bearer` *(proposition de l'agent, validée : la RFC 9110 l'exige pour un 401)*, et **le même corps dans les deux cas** : la réponse ne révèle pas si l'adresse a un compte (voir la limite d'AC-2). Un corps mal formé (champ manquant, e-mail invalide, mot de passe de plus de 128 caractères) donne **422**, sans le mot de passe reçu.
- **AC-6 Haché illisible à la connexion (Q5).**
  - Given : un compte dont le haché stocké est illisible (donnée corrompue, préparée par le test).
  - When : `POST /auth/login` avec cet e-mail.
  - Then : **500** avec un corps générique fixe, **distinct du 401** d'un mot de passe faux ; ni le haché ni le détail de l'erreur n'apparaissent dans la réponse ni dans les journaux du backend.
- **AC-7 Consulter son profil.**
  - Given : deux étudiants A et B, chacun avec un jeton valide.
  - When : A envoie `GET /users/me` avec `Authorization: Bearer <jeton de A>`.
  - Then : **200** et **les données de A** (identifiant, e-mail), sans haché ; B reçoit les siennes, jamais celles de A.
- **AC-8 Non authentifié.**
  - Given : aucun en-tête `Authorization`, ou un en-tête qui n'est pas de la forme `Bearer <jeton>`.
  - When : `GET /users/me`.
  - Then : **401**, en-tête `WWW-Authenticate: Bearer`.
- **AC-9 Jeton refusé.**
  - Given : un jeton expiré, altéré, signé par une autre clé, malformé, ou valide mais dont le compte n'existe pas (ressource absente).
  - When : `GET /users/me`.
  - Then : **401**, en-tête `WWW-Authenticate: Bearer`, jamais 404 ni 500 ; la cause n'est pas détaillée dans la réponse.
- **Pas le droit (403) côté API :** dans ce MVP, **aucune route ne donne accès au compte d'un autre** : le profil passe uniquement par `/users/me`, qui ne désigne que le titulaire du jeton ; le compte n'est jamais choisi par un identifiant envoyé par le client. Il n'y a donc pas de 403 côté API ; AC-7 vérifie qu'un étudiant ne voit jamais les données d'un autre. Le 403 de l'API apparaîtra avec la propriété des ressources (publication, réservation). Le seul 403 de ce MVP est celui du **frontend** pour un jeton anti-CSRF invalide (AC-10).

- **AC-16 Base injoignable** *(proposé par l'agent après la revue du plan, I5 ; validé par nous le 2026-12-17)*.
  - Given : la base de données ne répond pas.
  - When : `POST /users`, `POST /auth/login` ou `GET /users/me` (avec un jeton valide).
  - Then : **503** avec un corps fixe, sans détail ; jamais 500 (CLAUDE.md : « jamais de 500 pour une dépendance indisponible ») ; le frontend affiche alors sa page 503 (S4).

### Frontend — pages, cookie de session et CSRF (O2 b)

**Règles communes :**
- Le jeton d'accès est conservé dans un **cookie de session** posé par le frontend : `HttpOnly`, `SameSite=Lax`, `Path=/` ; l'attribut **`Secure` est activé par configuration**, obligatoire en production (HTTPS), désactivé seulement pour le poste de développement en HTTP. Le jeton n'apparaît jamais dans une URL, dans une page ni dans les journaux du frontend.
- Chaque formulaire qui **modifie l'état** (inscription, connexion, déconnexion) porte un **jeton anti-CSRF** vérifié par le frontend **avant tout autre contrôle** et avant tout appel au backend. *(Proposition de l'agent : la connexion est incluse, contre la connexion forcée ; le jeton anti-CSRF est renouvelé à la connexion et à la déconnexion.)*
- Après un `POST` réussi : redirection **303** (Post/Redirect/Get). Le frontend ne vérifie **aucune règle métier** : il relaie les refus de l'API avec un message générique fixe par statut *(proposition de l'agent, validée)*.
- Backend injoignable, ou 503 de l'API : page 503 existante (S4, AC-12 du socle).

- **AC-10 Protection CSRF.**
  - Given : un formulaire d'inscription, de connexion ou de déconnexion soumis **sans** jeton anti-CSRF (y compris quand les autres champs manquent aussi), ou avec un jeton qui ne correspond pas.
  - When : le `POST` arrive au frontend.
  - Then : **403** ; **aucun appel au backend** n'est fait ; aucun cookie de session n'est posé ni supprimé.
- **AC-11 Formulaire d'inscription.**
  - Given : un visiteur sur la page d'inscription (`GET`, 200, formulaire avec jeton anti-CSRF).
  - When : il soumet le formulaire.
  - Then : succès (201 de l'API) → **303** vers la page de connexion, qui affiche une confirmation fixe *(proposition de l'agent, validée : `/connexion?inscrit=1`)* ; 409 ou 422 de l'API → le formulaire est réaffiché avec un message générique et le même statut (409 ou 422) *(proposition de l'agent, validée)*, l'e-mail saisi est conservé, **le mot de passe jamais**.
  - **Révision du 2026-12-18, demandée puis validée par l'équipe le 2026-12-18 ([ADR-009](../adr/ADR-009-messages-d-erreur-precis.md)) :** le message n'est plus générique. 409 → « Cette adresse e-mail possède déjà un compte. » ; 422 → une phrase par erreur reconnue (« L'adresse e-mail n'est pas valide. », « Le mot de passe doit contenir au moins N caractères. » ou « au plus N », N fourni par l'API), sinon l'ancien message général. Tests : `frontend/tests/test_messages_precis.py`.
  - **Navigation (révision validée le 2026-12-18) :** l'en-tête ne propose plus « Se connecter » ni « Créer un compte », mais le seul lien « Mon profil » : sans session, il mène à la connexion, dont le formulaire est suivi de « Pas encore de compte ? Créer un compte » ; avec une session, au profil, qui porte la déconnexion. Tests : `frontend/tests/test_identite_visuelle.py`.
- **AC-12 Formulaire de connexion.**
  - Given : un étudiant sur la page de connexion (`GET`, 200, formulaire avec jeton anti-CSRF).
  - When : il soumet des identifiants valides, puis invalides.
  - Then : valides → le cookie de session est posé avec les attributs des règles communes, puis **303** vers la page de profil ; invalides (401 de l'API) → la page est réaffichée avec **400** et le message unique d'AC-5 *(proposition de l'agent, validée : pas 401, qui exigerait `WWW-Authenticate` ; revue du plan, m1)* ; 422 de l'API → réaffichée avec 422 ; 500 de l'API (AC-6) → page d'erreur générique, statut 502, aucun cookie posé *(proposition de l'agent, validée)*.
- **AC-13 Page de profil protégée.**
  - Given : un navigateur sans cookie de session, ou avec un jeton que l'API refuse (401).
  - When : il demande la page de profil (`GET`).
  - Then : **303** vers la page de connexion ; un jeton refusé est **supprimé** du navigateur (cookie expiré). Avec un jeton valide : **200** et l'e-mail renvoyé par `GET /users/me`, avec un bouton de déconnexion (formulaire `POST` avec jeton anti-CSRF).
  - *Précision de l'équipe du 2026-12-17 (consigne de l'étape 6) :* la page affiche **l'identifiant et l'adresse e-mail**, et seulement eux.
- **AC-14 Déconnexion.**
  - Given : un étudiant connecté.
  - When : il soumet le formulaire de déconnexion (`POST`, jeton anti-CSRF valide).
  - Then : le cookie de session est supprimé (mêmes `Path` et attributs, expiration immédiate), **303** vers l'accueil ; la page de profil redirige ensuite vers la connexion. La déconnexion ne fonctionne **que par `POST`** (`GET` → 405) et réussit aussi sans session ouverte (303, idempotente) *(proposition de l'agent, validée)*. *Limite connue (ADR-005) : sans révocation, un jeton copié avant la déconnexion reste valide auprès de l'API jusqu'à son expiration.*

### Base

- **AC-15 Migration de la table des comptes.**
  - Given : une base à la révision `0001`.
  - When : `alembic upgrade head`, puis `downgrade 0001`, puis `upgrade head`.
  - Then : la table est créée avec ses contraintes (`NOT NULL` sur chaque colonne, unicité de l'e-mail sans casse, `password_hash NOT NULL` — m7 de la revue PR S5), puis supprimée, puis recréée ; l'aller-retour est testé, ainsi que chaque contrainte.

## 5. Hors périmètre (cette version)

- Modification du profil, changement du mot de passe, suppression du compte (O1 a, décision de l'équipe).
- Nom affiché ou autre champ de profil que l'e-mail (Q2).
- Restriction à un domaine d'établissement (Q3).
- Mot de passe oublié, vérification de l'adresse e-mail (pas d'envoi de courriel dans le projet).
  - **Révision du 2026-12-18 (EVOL-001, décidée par l'équipe dans le plan des évolutions) :** la vérification de l'adresse par un code envoyé par e-mail est désormais traitée par [EVOL-001](EVOL-001-verification-email.md) ([ADR-010](../adr/ADR-010-verification-email.md)). Conséquences sur cette fiche : après l'inscription, l'étudiant est dirigé vers `/verification` (et non plus vers `/connexion?inscrit=1`, AC-11 de cette fiche) ; un compte non vérifié reçoit 403 à la connexion et sur toute route protégée. Le mot de passe oublié reste hors périmètre. Le texte d'origine ci-dessus est conservé.
- Rafraîchissement et révocation des jetons, déconnexion de tous les appareils (ADR-005).
- Rôles (administrateur, modérateur) : aucun rôle global (ADR-001).
- Consultation du profil d'un autre étudiant.
- Limitation du nombre de tentatives de connexion (anti-force brute) : facultative, à proposer séparément si nous le souhaitons.
- Historique des prêts : fonctionnalité officielle n° 5, fiche distincte.

## 6. Évaluation technique

### 6.1 Ce que le socle fournit déjà (réutilisé, non réimplémenté)

| Brique livrée | Où | Usage dans FEATURE-001 |
|---|---|---|
| `hash_password`, `verify_password`, `HacheIllisible` | `app/security/passwords.py` (S5) | Inscription ; connexion. `HacheIllisible` → 500 (Q5, décision S5-T3) |
| `create_access_token`, `decode_access_token`, `InvalidAccessToken` | `app/security/tokens.py` (S5) | Connexion ; `get_current_user` traduit `InvalidAccessToken` en 401 (ADR-005) |
| `JWT_SECRET`, `JWT_EXPIRE_MINUTES` (1 à 1440) | `app/config.py`, `check_config` | Aucun changement prévu |
| `SessionDep`, `get_db` (seul `commit()`), règle du `flush()` | `app/db.py`, ADR-004 | Premières routes qui écrivent |
| `Base` avec convention de nommage ; migration `0001` vide | `app/models`, `alembic/` | Première table, migration `0002` |
| Base de test isolée, garde-fou, test d'aller-retour des migrations | `tests/conftest.py`, `tests/test_migrations.py` | Remise à zéro entre tests (`TRUNCATE`) **à créer** : prévue pour la première table (SOCLE-S3a) |
| Client HTTP du frontend, transport simulé dans les tests, page 503 | `frontend/app/api_client.py`, `main.py`, `tests/conftest.py` | Appels aux nouvelles routes |

### 6.2 Impacts par couche

- **Base :** une table `users` : identifiant, e-mail, haché `NOT NULL`, date de création. Unicité de l'e-mail **sans casse garantie en base** (forme exacte — e-mail normalisé en minuscules avec `UNIQUE`, ou index unique sur `lower(email)` — à choisir dans le plan). Migration `0002` dont le `downgrade()` supprime la table : **destructif** pour les comptes créés (point d'arrêt n° 4 de CLAUDE.md : relecture avant application).
- **Métier (service) :** inscription (doublon signalé par le repository → exception métier, hachage) ; authentification (e-mail inconnu et mot de passe faux → la même exception ; `HacheIllisible` laissée distincte) ; lecture du compte courant. Le service ne connaît ni HTTP ni SQL.
- **Repository :** création avec `flush()` dans un point de sauvegarde ; une violation de l'index d'unicité est traduite **par le repository** en une exception neutre, sans SQLAlchemy, que le service traduit en doublon (revue du plan, I2 : le service ne connaît pas SQL) ; lecture par e-mail (sans casse) et par identifiant.
- **API :** routers `users` et `auth` ; schémas distincts (`UserCreate`, `UserRead` sans haché, `LoginRequest`, `TokenRead`) ; `response_model` partout ; exceptions métier → 401/409 ; `HacheIllisible` → 500 générique ; base injoignable → 503 ; 422 sans la saisie ; dépendance `get_current_user` (cours, §6.4, p. 10).
- **Autorisation :** chaque route protégée passe par `get_current_user` ; le compte vient du jeton, jamais d'un identifiant envoyé par le client.
- **Frontend :** pages inscription, connexion, profil ; déconnexion ; Post/Redirect/Get ; cookie de session ; jeton anti-CSRF ; redirection vers la connexion sur 401 (cours, §6.6, p. 11) ; nouvelle variable de configuration pour `Secure`. Le traitement des formulaires par FastAPI demande vraisemblablement une **nouvelle dépendance** (`python-multipart`), et la validation d'e-mail côté API peut en demander une autre (`email-validator`) : à justifier dans le plan.
- **Prérequis absents :** remise à zéro de la base entre tests ; fixtures « compte existant » et « jeton valide » ; première couche service et repository.

### 6.3 Risques

| Id | Risque | Piste |
|---|---|---|
| F1-R1 | Deux inscriptions simultanées avec le même e-mail | Unicité en base + `flush()` → 409, pas 500 |
| F1-R2 | Révéler qu'une adresse a un compte | Corps unique à la connexion (AC-5). L'inscription le révèle (409, AC-2) : **limite acceptée par nous** (I6) ; pas de protection du temps de réponse, devenue inutile |
| F1-R3 | Jeton volé (XSS) ou requête forgée (CSRF) | Cookie `HttpOnly` + `SameSite=Lax` + jeton anti-CSRF (O2 b) |
| F1-R4 | Haché ou jeton exposé dans une réponse, une page ou un journal | Schémas distincts ; tests qui vérifient leur absence |
| F1-R5 | Mot de passe très long : hachage coûteux (déni de service) | 128 caractères au plus (Q4), vérifiés avant le hachage |
| F1-R6 | Casse de l'e-mail : deux comptes pour la même personne | Unicité sans casse en base (Q3) |
| F1-R7 | `downgrade` de la migration : perte des comptes | Relecture, mise en garde dans le runbook (déjà signalée en revue PR S3a) |
| F1-R8 | Haché illisible : confondu avec un mot de passe faux, ou divulgué | 500 générique distinct ; haché jamais journalisé (Q5) |
| F1-R9 | `Secure` oublié en production | Variable de configuration explicite, vraie par défaut, documentée dans le runbook ; test des deux valeurs |
| F1-R10 | Base injoignable : 500 au lieu de 503 sur les nouvelles routes | AC-16 |
| F1-R11 | Mot de passe ou corps renvoyé dans un 422 | Gestionnaire des erreurs de validation sans la saisie (AC-3) |

### 6.4 Taille : **L**

Justification : premières couches service et repository, première table et première migration non vide, première route protégée et `get_current_user`, premier passage exception → HTTP, première remise à zéro de la base entre tests, et trois pages avec formulaires, cookie de session et protection CSRF côté frontend. Chaque élément est simple, mais c'est la première fois pour tous (ADR-002 l'annonçait).

## 7. Options et compromis — **tranchés par nous le 2026-12-17**

| Id | Décision | Options écartées |
|---|---|---|
| O1 | **a) Inscription, connexion, profil en lecture, déconnexion** | b) + modification du profil ; c) + changement du mot de passe |
| O2 | **b) Cookie `HttpOnly`, `SameSite=Lax`, `Secure` en production, + protection CSRF** sur les formulaires qui modifient l'état | a) sans jeton anti-CSRF ; c) session côté serveur du frontend |
| O3 | **b) `POST /auth/login`, corps JSON** | a) `POST /auth/token`, formulaire OAuth2 |

Texte d'origine des options (conservé pour la traçabilité) :

- **O1 — Contenu du MVP.** a) inscription, connexion, profil en lecture, déconnexion : le plus petit ensemble qui débloque les autres fonctionnalités ; b) a + modification du profil (`PATCH /users/me`) ; c) b + changement du mot de passe (ancien mot de passe exigé ; jetons déjà émis qui restent valides) : nettement plus de tests.
- **O2 — Conservation du jeton par le frontend.** a) cookie `HttpOnly`, `SameSite=Lax`, posé par le frontend, qui appelle le backend avec `Authorization: Bearer` : simple, protection CSRF reposant sur `SameSite` seul ; b) a + jeton anti-CSRF dans chaque formulaire : défense en profondeur évoquée par le cours, plus de code et de tests ; c) session côté serveur du frontend : rien de sensible dans le navigateur, mais frontend à état.
- **O3 — Forme de la route de connexion.** a) `POST /auth/token`, formulaire OAuth2 : bouton « Authorize » de `/docs` utilisable, dépendance `python-multipart` côté backend, champ `username` qui contient l'e-mail ; b) `POST /auth/login`, corps JSON : cohérent avec le reste de l'API, pas de dépendance de plus côté backend, `/docs` ne peut pas obtenir le jeton seul.

## 8. MVP et itérations

- **MVP (validé) :** O1 a — AC-1 à AC-16.
- **Itération suivante possible (non décidée) :** modification du profil, changement du mot de passe.
- **Backlog, facultatif, à valider séparément :** nom affiché, suppression du compte (impact sur les prêts et avis), limitation des tentatives de connexion, révocation des jetons.

## 9. Questions — réponses de l'équipe du 2026-12-17

- **Q1 — Hypothèse et métrique :** fournies (§ 2) ; la métrique est technique, pas une mesure d'adoption.
- **Q2 — Profil :** limité à l'adresse e-mail ; pas de nom affiché dans ce MVP.
- **Q3 — E-mail :** comparaison insensible à la casse ; pas de restriction de domaine.
- **Q4 — Mot de passe :** de 8 à 128 caractères, sans règle de composition.
- **Q5 — Haché illisible :** erreur HTTP 500, distincte d'un mot de passe incorrect ; aucun haché ni détail sensible dans la réponse ou les journaux.

**Points de cohérence relevés par l'agent en révisant les critères** *(propositions de l'agent, validées par nous le 2026-12-17, I7)* :
- le seul 403 du MVP est celui du frontend (CSRF, AC-10) ; l'API n'en a pas (justifié au § 4) ;
- la connexion est aussi protégée contre le CSRF (une connexion forcée à l'insu de l'étudiant est une attaque connue) ;
- les 401 de l'API portent tous `WWW-Authenticate: Bearer`, y compris l'échec de connexion ;
- le frontend relaie le statut de l'API quand il réaffiche un formulaire d'inscription (409, 422) ; un échec de connexion est réaffiché avec 400 (revue du plan, m1) ; il répond 303 après un `POST` réussi ;
- la déconnexion par `GET` est refusée (405), sinon un simple lien externe pourrait déconnecter l'étudiant.
