# Architecture : les trois services

État : FEATURE-001, étape 7 (2026-12-17) ; socle S4 pour l'accueil et la page 503.

Décisions :
- [ADR-001](../adr/ADR-001-architecture-trois-services.md) : trois services, backend en couches ;
- [ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md) : client HTTP du frontend ;
- [ADR-007](../adr/ADR-007-session-frontend-et-csrf.md) : session par cookie et CSRF ;
- [ADR-008](../adr/ADR-008-isolation-reseau-de-la-base.md) : isolation réseau de la base ;
- S4-D1 à S4-D5 dans le [plan S4](../implementation-plans/PLAN-SOCLE-S4-frontend-accueil.md), § 3.

Le détail du backend est dans [backend-donnees.md](backend-donnees.md). Le parcours du compte est dans [user-flows/gerer-son-compte.md](../user-flows/gerer-son-compte.md).

Notions du cours :
- séance 4, §5.1, p. 8 : trois services ; le frontend présente, appelle l'API et ne lit jamais la base ;
- séance 4, §5.2, p. 8 : rendu serveur avec Jinja2, client d'API ;
- p. 3 : services joints par leur nom DNS Compose.

## Vue d'ensemble

```mermaid
flowchart LR
    N["Navigateur<br/>cookies gearshare_session, gearshare_csrf"] -->|"HTTP, 127.0.0.1:8080"| F
    subgraph app["réseau « application »"]
        F["frontend<br/>FastAPI + Jinja2<br/>pages HTML, sans état"]
    end
    subgraph donnees["réseau « donnees » (internal)"]
        D[("db<br/>PostgreSQL 17<br/>volume pgdata")]
    end
    F -->|"HTTP/JSON, Authorization: Bearer<br/>http://backend:8000"| B["backend<br/>FastAPI, API REST<br/>Router → Service → Repository → Model<br/>(sur les deux réseaux)"]
    B -->|"SQL (psycopg 3)<br/>db:5432"| D
    O["Poste (outils, curl)"] -.->|"127.0.0.1:8000"| B
```

- **Le frontend ne connaît que l'URL du backend** (`BACKEND_URL`, fournie par Compose). Il n'a ni variable de base, ni pilote PostgreSQL, ni SQLAlchemy. C'est vérifié par `frontend/tests/test_architecture.py` (imports, dépendances, configuration) et dans l'image réelle (journal, étape 4).
- **Le backend est le seul à joindre la base** (ADR-008, 2026-12-17). Deux réseaux Compose :
  - `donnees`, interne : `db` et `backend` ;
  - `application` : `backend` et `frontend`.

  Depuis le frontend, le nom `db` ne se résout pas et l'adresse IP de la base est injoignable (vérifié sur un clone, puis sur la pile de travail). La base n'est pas publiée sur le poste.
- **Démarrage :**
  - `db` sain → `backend` (`depends_on: service_healthy`) ;
  - `backend` démarré → `frontend` (`depends_on: service_started`, S4-D1). Le frontend n'attend pas que le backend soit sain : sinon, une base en panne empêcherait le frontend de démarrer et d'afficher la page 503 (S3b-D6).

**Service de développement (EVOL-001, ADR-010) :** `mailpit` (`axllent/mailpit:v1.35.1`), sur le réseau `application`. Le backend lui envoie les codes de vérification en SMTP (`mailpit:1025`) ; Mailpit les capture sans les transmettre. Son interface web est publiée sur `127.0.0.1:8025`. En production, `SMTP_*` vise un vrai serveur et ce service est inutile.

**Notifications (EVOL-002, ADR-011) :** aucun service ajouté. Le backend écrit les notifications dans la table `email_outbox`, dans la transaction de la réservation ; un fil de fond du même processus les envoie toutes les 10 s par la même configuration SMTP (Mailpit en développement). Plusieurs instances du backend peuvent tourner : un bail en base empêche deux envois simultanés du même message (garantie « au moins une fois »).

## Responsabilités (CLAUDE.md, ADR-001)

| Composant | Fait | Ne fait jamais |
|---|---|---|
| **Frontend** | affiche les pages (Jinja2) ; appelle l'API en HTTP/JSON ; garde le jeton dans un cookie et le renvoie en `Bearer` ; protège ses formulaires contre le CSRF ; traduit les réponses de l'API en pages et en statuts (ADR-007, T12) ; applique Post/Redirect/Get | lire la base ; vérifier une règle métier (taille du mot de passe, format ou doublon d'e-mail) ; décoder le jeton ou juger de sa validité ; recopier un message de l'API |
| **Backend : router** (`app/routers/`) | traduit HTTP ↔ métier : URL, schémas Pydantic (`XxxCreate`, `XxxRead`), `response_model`, statuts ; transforme une exception métier en `HTTPException` (409, 401) ; obtient le compte courant par `get_current_user` | contenir une règle métier ou du SQL |
| **Backend : service** (`app/services/`) | porte les règles métier : hachage à l'inscription, même refus pour une adresse inconnue ou un mot de passe faux, lecture du compte ; lève des exceptions métier (`EmailDejaUtilise`, `IdentifiantsInvalides`) | connaître HTTP ou SQL : aucun import de `fastapi`, `starlette`, `sqlalchemy` ou `psycopg`, vérifié par `backend/tests/test_architecture.py` |
| **Backend : repository** (`app/repositories/`) | accès aux données seulement : requêtes, `flush()`, point de sauvegarde ; traduit la violation de l'index d'unicité en une exception neutre (`EmailDejaPris`) | décider d'une règle métier ; valider la transaction (`commit()` est réservé à `get_db`) |
| **Backend : model** (`app/models/`) | tables, colonnes et contraintes SQLAlchemy (`users`, index unique `uq_users_email_lower` ; `items`, clé étrangère vers `users` et trois CHECK : FEATURE-002) | — |
| **Base** | garantit les invariants : `NOT NULL`, clé primaire, unicité de l'e-mail sans casse ; pour `items` : propriétaire existant, titre et description non blancs et bornés ; pour `reservations` : aucun jour commun pour un même objet (contrainte d'exclusion GiST) | — |

## Frontend

| Élément | Rôle |
|---|---|
| `app/config.py`, `app/check_config.py`, `entrypoint.sh` | `BACKEND_URL` obligatoire, vérifiée au démarrage : `http` ou `https`, hôte, sans identifiants, requête, fragment ni chemin (S4-D5). `COOKIE_SECURE`, booléen, vrai par défaut (ADR-007) |
| `app/api_client.py` | Client `httpx2` synchrone, créé et fermé à chaque requête ; délai 5 s ; redirections non suivies. `verifier_api` (S4) ; `inscrire`, `se_connecter`, `lire_profil` (FEATURE-001) ; `verifier_email`, `renvoyer_code` (EVOL-001 : 503 de l'envoi reconnu par son corps exact ; 403 « non vérifié » d'une requête authentifiée → `CompteNonVerifie`) ; `publier`, `lire_materiel` (FEATURE-002) ; `envoyer_photo`, `supprimer_photo`, `lire_photo` et `envoyer_avatar`, `supprimer_avatar`, `lire_avatar` (EVOL-003, EVOL-004 : fonctions internes paramétrées par cible, c'est-à-dire chemin et statuts du contrat ; octets et type relayés sans jugement, au plus 2 097 153 octets ; seuls trois types d'image relayés au navigateur) ; `reserver`, `lire_periodes` (FEATURE-004 : dates transmises telles quelles) ; `lire_emprunts`, `lire_prets` (FEATURE-005 : statut inconnu → hors contrat ; FEATURE-006 : indicateurs d'avis des emprunts) ; `deposer_avis`, `lire_avis` (FEATURE-006 : note convertie en entier seulement pour `-?[0-9]{1,3}`, CRLF → LF) ; `rechercher` (FEATURE-003 : `params=`, 21 annonces demandées pour savoir s'il existe une page suivante) : résultats typés selon le statut (`Refus`, `Profil`) ; 503 ou erreur réseau → `BackendIndisponible` ; réponse hors contrat → `ReponseInattendue`. Journaux d'une ligne fixe, sans corps, mot de passe ni jeton |
| `app/session.py` | Cookie de session (pose, effacement, lecture) et jeton anti-CSRF par double soumission (création, réutilisation, renouvellement, vérification en temps constant) : ADR-007. Cookie `gearshare_verif_email` (EVOL-001 : adresse à vérifier, `HttpOnly`, 30 min, jamais dans l'URL) |
| `app/pages_verification.py` | `GET /verification`, `POST /verification`, `POST /verification/renvoi` (EVOL-001, [ADR-010](../adr/ADR-010-verification-email.md)) : CSRF d'abord, messages fixes par refus, code jamais réaffiché, 303 vers `/connexion?verifie=1` après succès |
| `app/pages_comptes.py` | `GET`/`POST /inscription`, `GET`/`POST /connexion`, `GET /profil`, `POST /deconnexion` ; `GET /profil/photo` (relais, `no-store`), `POST /profil/photo`, `POST /profil/photo/suppression` (EVOL-004) : CSRF vérifié en premier, champs `Form("")`, messages fixes par statut, 303 après succès |
| `app/pages_materiel.py` | `POST /materiel/{id}/reservations`, périodes réservées et disponibilités suggérées (EVOL-005, préremplissage par `?debut&fin`) sur la page de l'annonce (FEATURE-004 ; parcours : [user-flows/reserver-du-materiel.md](../user-flows/reserver-du-materiel.md)), `GET /materiel` (recherche, FEATURE-003 : formulaire `GET` sans CSRF, liens de pagination construits par `urlencode`, `no-store` ; parcours : [user-flows/rechercher-du-materiel.md](../user-flows/rechercher-du-materiel.md)), `GET /materiel/nouveau` (session vérifiée par `GET /users/me`), `POST /materiel`, `GET /materiel/{id}` (FEATURE-002) ; `GET /materiel/{id}/photo` (relais de l'image), `POST /materiel/{id}/photo`, `POST /materiel/{id}/photo/suppression` et champ photo de la publication (EVOL-003, [ADR-012](../adr/ADR-012-photos-annonces.md)) : mêmes mécanismes que les pages des comptes ; identifiant mal formé ou annonce introuvable → page 404 ; annonce en `Cache-Control: no-store`. Parcours : [user-flows/publier-du-materiel.md](../user-flows/publier-du-materiel.md) |
| `app/pages_historique.py` | `GET /historique` (FEATURE-005) : mes emprunts et mes prêts, libellé du statut reçu de l'API, `no-store` ; `POST /historique/emprunts/{id}/avis` (FEATURE-006 : formulaire affiché selon `can_review`, PRG, CSRF). Parcours avis : [user-flows/laisser-un-avis.md](../user-flows/laisser-un-avis.md). Parcours : [user-flows/historique-des-prets.md](../user-flows/historique-des-prets.md) |
| `app/photos.py` | Communs aux pages de photo (EVOL-003, EVOL-004) : messages des refus d'image, lecture bornée du fichier (`LIMITE_RELAIS`), `reponse_image(…, cache)` |
| `app/limite_corps.py` | Middleware ASGI (EVOL-003) : toute requête de plus de 2 Mo + 64 Kio reçoit une page 413 (`trop_volumineux.html`) avant l'analyse du formulaire, taille annoncée ou constatée en recevant |
| `app/main.py` | `GET /` (accueil, `def`), `GET /health` (santé du frontend seul, `async def`) ; gestionnaires `BackendIndisponible` → page 503, `ReponseInattendue` → page 502 et `CompteNonVerifie` → session effacée et 303 vers `/verification?non_verifie=1` (EVOL-001) ; inclusion de `pages_comptes`, `pages_materiel` et `pages_historique` ; montage de `/static` |
| `app/static/` | `gearshare.css` : feuille de style unique (identité visuelle, 2026-12-18), servie en `/static` par `StaticFiles` de Starlette, sans session ni appel à l'API ; polices système, aucune ressource externe. `photo-par-defaut.svg` (EVOL-003), `avatar-par-defaut.svg` (EVOL-004) ; `apercu-photo.js` : seul script du site, aperçu local de la photo choisie (`URL.createObjectURL`), sans appel réseau ; le site fonctionne sans lui |
| `app/templates/` | `base.html` (navigation, en-tête, pied ; viewport mobile et lien vers la feuille de style), `accueil.html`, `erreur.html` (503), `erreur_interne.html` (502), `interdit.html` (403), `inscription.html`, `connexion.html`, `verification.html`, `_champs_compte.html`, `profil.html`, `publier.html`, `materiel.html`, `introuvable.html`, `historique.html` (404), `recherche.html` |

### Page d'accueil et page 503

```mermaid
sequenceDiagram
    participant N as Navigateur
    participant F as frontend
    participant B as backend
    N->>F: GET /
    F->>B: GET /health (délai 5 s)
    alt 200 et {"status": "ok", …}
        B-->>F: 200
        F-->>N: 200, page « API disponible »
    else autre statut (dont 503 si la base est indisponible), corps inattendu, réseau, délai dépassé
        B--xF: échec ou réponse non conforme
        F-->>N: 503, page « service momentanément indisponible »
        Note over F: une ligne dans les journaux du conteneur :<br/>« backend indisponible : <cause> »
    end
```

- **Règle (S4-D4 Q2 a, S4-D3 a) :** seule une réponse 200 dont le corps est un objet JSON avec `status == "ok"` signifie « disponible ». Tout le reste donne la page 503 (limite connue : un JSON très imbriqué donne une 500, voir le plan S4, § 9).
- **Erreurs interceptées :** seulement les erreurs de l'échange HTTP (`httpx2.RequestError` : réseau, délai, corps illisible) et le décodage JSON. Une erreur de programmation du frontend reste une 500 ; elle n'est jamais déguisée en indisponibilité.
- **Page 503 :** identique pour toutes les causes. Elle ne montre ni statut reçu, ni corps, ni URL du backend, ni exception.

### Santé du frontend

`GET /health` du frontend répond `{"status": "ok"}` **sans jamais appeler le backend**. Le healthcheck Docker du frontend ne dépend donc pas du backend.
- **Backend arrêté pendant 70 s :** le frontend reste `healthy`.
- **Backend figé (`pause`) :** les pages 503 arrivent en environ 5 s, et `/health` du frontend répond en quelques millisecondes.

Ce sont des observations du 2026-12-16 (journal), pas des garanties.

## Ce qui reste à faire

- **Pages HTML pour les erreurs du framework**, qui restent en JSON par défaut : routes inconnues du frontend (404, T5 de S4) et `GET /deconnexion` (405 `{"detail":"Method Not Allowed"}`).
- Les six fonctionnalités officielles sont livrées : `items` (FEATURE-002), `reservations` (FEATURE-004), `reviews` (FEATURE-006) ; FEATURE-005 n'a ajouté aucune table. La matrice d'autorisation du compte est dans [user-flows/gerer-son-compte.md](../user-flows/gerer-son-compte.md).
