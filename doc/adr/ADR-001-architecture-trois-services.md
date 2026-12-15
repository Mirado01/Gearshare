# ADR-001 — Architecture à trois services et backend en couches

- **Date :** 2026-12-15
- **Statut :** accepté. Le principe est une **exigence officielle** ; les choix marqués [Décision agent] sont des choix secondaires délégués à l'agent, révisables.

## Contexte

La structure est imposée par le cahier des charges (§3-4) et par le cours (séance 4, p. 8-9) : frontend Python distinct, backend FastAPI, PostgreSQL 17, communication HTTP/JSON uniquement, et backend seul à accéder à la base. Il reste à fixer les choix d'organisation que le cours ne tranche pas.

## Décision

```
Navigateur ──HTML──> frontend (FastAPI + Jinja2) ──HTTP/JSON──> backend (FastAPI) ──SQL──> db (PostgreSQL 17)
                      ne lit jamais la base                      Router → Service → Repository → Model
```

- **Monorepo** : `backend/`, `frontend/`, `docker-compose.yml`, `doc/`. *[Décision agent]* Un seul dépôt, plus simple pour une petite équipe et pour le démarrage depuis un clone unique.
- **Communication** : les services se joignent par leur nom DNS Compose (`http://backend:8000`, `db:5432`), jamais par IP (cours, p. 3). La base n'est pas publiée sur la machine hôte (cours, p. 8 : la base ne doit pas « être exposée directement à l'extérieur »).
- **Couches du backend** (cours, p. 9). Les couches service et repository naîtront avec la première fonctionnalité (F1), à leur premier usage réel, et non vides dans le socle.
- **FastAPI synchrone** *[Décision agent]*. Le cours demande un « usage pertinent de `async` » (p. 5). Nos traitements sont de simples requêtes SQL. Le mode synchrone avec une session SQLAlchemy classique est plus simple à comprendre et à tester, et évite les pièges du mode asynchrone (sessions async, pilote async).
- **Pas de rôle global au MVP** *[Décision agent]*. Aucune fonctionnalité officielle ne nécessite d'administrateur. L'autorisation repose sur la propriété de la ressource (propriétaire d'un objet, emprunteur d'une réservation), ce qui correspond à l'exemple du cours « Alice peut modifier son objet, pas celui de Bob » (p. 10). Un rôle admin serait une fonctionnalité supplémentaire, à valider.

## Conséquences

- Le frontend ne contient aucune règle métier. Toute vérification de confort y est refaite par le backend.
- Tout passe par l'API REST, ce qui la rend testable seule avec pytest et TestClient.
- Ajouter un rôle plus tard demandera une migration (colonne `role`) et des lignes supplémentaires dans la matrice d'autorisation.
