# Architecture : les trois services

État : fin de S4 (2026-12-16). Décisions : [ADR-001](../adr/ADR-001-architecture-trois-services.md) (trois services, backend en couches), [ADR-006](../adr/ADR-006-client-http-frontend-httpx2.md) (client HTTP du frontend) ; décisions S4-D1 à S4-D5 dans le [plan S4](../implementation-plans/PLAN-SOCLE-S4-frontend-accueil.md), § 3. Le détail du backend est dans [backend-donnees.md](backend-donnees.md).

Notions du cours :
- séance 4, §5.1, p. 8 : trois services ; le frontend présente, appelle l'API et ne lit jamais la base ;
- séance 4, §5.2, p. 8 : rendu serveur avec Jinja2, client d'API ;
- p. 3 : services joints par leur nom DNS Compose.

## Vue d'ensemble

```mermaid
flowchart LR
    N["Navigateur"] -->|"HTTP, 127.0.0.1:8080"| F
    subgraph compose["réseau Compose (gearshare_default)"]
        F["frontend<br/>FastAPI + Jinja2<br/>pages HTML"] -->|"HTTP/JSON<br/>http://backend:8000"| B["backend<br/>FastAPI, API REST<br/>Router → Service → Repository"]
        B -->|"SQL (psycopg 3)<br/>db:5432"| D[("db<br/>PostgreSQL 17<br/>volume pgdata")]
    end
    O["Poste (outils, curl)"] -.->|"127.0.0.1:8000"| B
```

- **Le frontend ne connaît que l'URL du backend** (`BACKEND_URL`, fournie par Compose). Il n'a ni variable de base, ni pilote PostgreSQL, ni SQLAlchemy (vérifié le 2026-12-16, journal).
- **Le backend est le seul à joindre la base.** La base n'est pas publiée sur le poste.
- **Démarrage :**
  - `db` sain → `backend` (`depends_on: service_healthy`) ;
  - `backend` démarré → `frontend` (`depends_on: service_started`, S4-D1). Le frontend n'attend pas que le backend soit sain : sinon, une base en panne empêcherait le frontend de démarrer et d'afficher la page 503 (S3b-D6).

## Frontend (S4)

| Élément | Rôle |
|---|---|
| `app/config.py`, `app/check_config.py`, `entrypoint.sh` | `BACKEND_URL` obligatoire, vérifiée au démarrage : `http` ou `https`, hôte, sans identifiants, requête, fragment ni chemin (S4-D5) |
| `app/api_client.py` | Client `httpx2` synchrone, créé et fermé à chaque requête ; délai 5 s ; redirections non suivies ; conversion des indisponibilités en `BackendIndisponible` |
| `app/main.py` | `GET /` (accueil, `def`), `GET /health` (santé du frontend seul, `async def`), gestionnaire de `BackendIndisponible` → page 503 |
| `app/templates/` | `base.html`, `accueil.html`, `erreur.html` (contenu fixe) |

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

- Authentification (S5), puis les pages des fonctionnalités (F1 et suivantes), qui réutiliseront le client d'API et la page d'erreur.
- Une page HTML pour les routes inconnues du frontend (T5 : 404 JSON par défaut conservée en S4).
- Modèle de données et matrice d'autorisation.
