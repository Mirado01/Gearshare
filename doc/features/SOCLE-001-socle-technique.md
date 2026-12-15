# SOCLE-001 — Socle technique

- **Statut :** proposé par l'agent, **en attente de notre validation**
- **Date :** 2026-12-15
- **Décisions liées :** ADR-000 (départ de zéro), ADR-001 (architecture), ADR-002 (frontière d'authentification)
- **Plan :** [`PLAN-SOCLE-001`](../implementation-plans/PLAN-SOCLE-001.md)

Cette fiche suit le modèle du cours (§7.4, p. 12), adapté à une fiche technique. Les sections « hypothèse » et « métrique » sont marquées non applicables plutôt qu'inventées.

## 1. Problème et signal

**Problème.** Le dépôt est vide. Aucune des six fonctionnalités ne peut être développée, testée ni démontrée sans une application à trois services qui démarre de façon reproductible, une base migrée, une suite de tests sur une vraie base PostgreSQL et des primitives de sécurité.

**Signal.** Ce sont des exigences officielles, pas des retours d'utilisateurs :
- le cahier des charges, §3 à §5 (trois services, stack, démarrage reproductible, tests) ;
- le cahier de cadrage du PDF, §6, p. 18 (scénario `git clone`, `cp .env.example .env`, `docker compose up` testé réellement) ;
- notre décision ADR-000.

## 2. Hypothèse et métrique

Non applicable : c'est de l'infrastructure, sans effet attendu sur le comportement des utilisateurs. Le critère de succès est la liste des AC ci-dessous, tous vérifiés par un test ou une commande réelle.

## 3. Utilisateurs

- **Nous, l'équipe, et le futur coéquipier :** nous voulons cloner, démarrer, tester et migrer avec des commandes documentées.
- **L'enseignant :** il veut démarrer l'application du premier coup depuis un clone propre.

## 4. User stories et critères d'acceptation

**US-1.** En tant que membre de l'équipe ou enseignant, je veux démarrer toute l'application avec `docker compose up`, afin de l'utiliser sans configuration manuelle.

- **AC-1 Démarrage**
  - Given : un clone propre où `.env` a été copié depuis `.env.example`.
  - When : nous lançons `docker compose up --build -d`.
  - Then : `db`, `backend` et `frontend` atteignent l'état `healthy`.
- **AC-2a Persistance**
  - Given : la base contient des données.
  - When : nous lançons `docker compose down` puis `up`.
  - Then : les données sont toujours là (volume nommé).
- **AC-2b Recréation**
  - Given : la pile tourne.
  - When : nous lançons `docker compose down -v` puis `up`.
  - Then : la base est recréée vide et migrée jusqu'à `head`.
- **AC-3 Isolation réseau**
  - Given : la pile tourne.
  - When : nous cherchons un port de l'hôte publié pour PostgreSQL.
  - Then : il n'y en a aucun (`docker port $(docker compose ps -q db)` ne renvoie rien ; méthode de vérification ajustée après S1, le critère reste inchangé), alors que le backend joint la base par le nom `db`.
- **AC-4 Configuration explicite**
  - Given : une variable obligatoire (`DATABASE_URL`, `JWT_SECRET`) est absente, mal formée ou trop courte.
  - When : le backend démarre.
  - Then : il s'arrête avec le code 1 et un message d'une ligne qui nomme la variable, sans trace de pile.
- **AC-5 Aucun secret versionné**
  - Given : le dépôt.
  - When : nous inspectons les fichiers suivis.
  - Then : `.env` est ignoré par Git et `.env.example` ne contient que des valeurs de démonstration, signalées comme telles.

**US-2.** En tant que membre de l'équipe, je veux une API minimale documentée et testée, afin de vérifier que le backend et sa base fonctionnent.

- **AC-6 Santé nominale**
  - Given : le backend et la base sont disponibles.
  - When : `GET /health`.
  - Then : 200 avec `{"status": "ok", "database": "ok"}`.
- **AC-7 Base indisponible**
  - Given : la base est injoignable.
  - When : `GET /health`.
  - Then : **503** avec `{"status": "degraded", "database": "unavailable"}`, et jamais 500.
- **AC-8 Contrat OpenAPI**
  - Given : le backend tourne.
  - When : `GET /openapi.json`.
  - Then : la route `/health` y figure avec son schéma de réponse, et `/docs` répond 200.

**US-3.** En tant que membre de l'équipe, je veux que le schéma de la base évolue uniquement par migrations, afin qu'il soit reproductible et réversible.

- **AC-9 Migrations automatiques**
  - Given : un volume neuf.
  - When : le backend démarre.
  - Then : `alembic current` indique `head`.
  - Et : `alembic downgrade base` puis `upgrade head` réussissent.
- **AC-10 Base de test isolée**
  - Given : la suite pytest.
  - When : elle s'exécute.
  - Then : elle utilise exclusivement la base `gearshare_test`, migrée au début de la session, et jamais la base de l'application.

**US-4.** En tant qu'utilisateur, je veux une interface web distincte qui passe par l'API, afin que la présentation soit séparée des données.

- **AC-11 Frontend vers API**
  - Given : le backend est disponible.
  - When : `GET /` sur le frontend.
  - Then : la page HTML indique que l'API est disponible. L'information vient d'un appel HTTP à `http://backend:8000/health`, sans accès à la base.
- **AC-12 Backend indisponible**
  - Given : le backend est injoignable ou en erreur.
  - When : `GET /` sur le frontend.
  - Then : une page lisible « service momentanément indisponible » avec le statut 503, sans trace de pile.

**US-5.** En tant que membre de l'équipe, je veux des primitives de sécurité testées, afin que FEATURE-001 repose sur des briques sûres.

- **AC-13 Hachage**
  - Given : un mot de passe.
  - When : nous le hachons.
  - Then : le résultat est un haché argon2, différent du mot de passe en clair.
  - Et : deux hachages du même mot de passe diffèrent (sel aléatoire).
  - Et : la vérification accepte le bon mot de passe et refuse un mauvais.
- **AC-14 JWT valide**
  - Given : un jeton créé pour un identifiant.
  - When : nous le décodons avant expiration.
  - Then : nous retrouvons l'identifiant, et le jeton contient `exp`.
- **AC-15 JWT refusé**
  - Given : un jeton expiré, dont la signature a été altérée, signé avec une autre clé, malformé, ou déclarant `alg: none`.
  - When : nous le décodons.
  - Then : une exception propre au projet (`InvalidAccessToken`) est levée.

## 5. Hors périmètre

- Aucune table métier, y compris `users` (ADR-002).
- Pas d'inscription, de connexion, de route protégée, ni de matrice d'autorisation : tout cela arrive avec FEATURE-001.
- Pas de couche service ou repository « vide » : elles naîtront avec leur premier usage.
- Pas de CI distante, de proxy HTTPS ni de déploiement en production.

## 6. Évaluation technique

| Domaine | Impact |
|---|---|
| Base | PostgreSQL 17, un volume nommé, une base `gearshare_test` créée à l'initialisation, une migration de départ vide. |
| Métier | Aucun. |
| API | `GET /health` seulement, et la documentation OpenAPI. |
| Autorisation | Aucune route protégée. Primitives JWT et hachage testées unitairement. |
| Frontend | Une page d'accueil, une page d'erreur et un client d'API. |
| Risques | Compose v2 absent du poste ; init script exécuté seulement sur un volume neuf ; dérive des versions de dépendances ; fins de ligne sous WSL. |

**Taille : L.** C'est le cumul de cinq petites étapes, chacune de taille S : beaucoup de fichiers d'infrastructure, mais peu de logique.

## 7. Options et compromis (tranchés par l'agent, sur notre délégation)

| Choix | Options | Retenu | Raison |
|---|---|---|---|
| Où lancer les tests | venv local ; conteneur backend | `docker compose run --rm backend pytest` | Même Python (3.12) et mêmes dépendances que l'application. Rien à installer sur le poste, qui a Python 3.14. |
| Remise à zéro entre tests | transaction annulée ; `TRUNCATE` | `TRUNCATE` des tables métier après chaque test, mis en place dès la première table (F1) | C'est le plus simple à comprendre et cela reste proche du réel : les commits ont vraiment lieu, ce qui est nécessaire pour tester les contraintes (cours, p. 9 : « nettoyer les données »). |
| Configuration | `os.environ` à la main ; `pydantic-settings` | `pydantic-settings` | Il valide les types et produit un message explicite si une variable manque (AC-4). Il appartient à l'écosystème Pydantic déjà vu au cours. |
| Hachage | `passlib` ; `pwdlib` ; `argon2-cffi` | `argon2-cffi` | Il implémente directement argon2 avec un sel aléatoire, ce qui correspond au « hachage dédié » du cours (p. 10). `passlib` n'est plus maintenu, et `pwdlib` est une surcouche inutile ici. |
| JWT | `python-jose` ; `PyJWT` | `PyJWT` | Il est maintenu, simple, et vérifie `exp` nativement. |
| Dépendances | `requirements.txt` ; uv ou poetry | `requirements.txt` épinglés, plus `requirements-dev.txt` | C'est le format du cours (p. 3) et il ne demande aucun outil de plus. |

## 8. MVP et itérations

Le MVP est le socle complet, S1 à S5 (voir le plan). Itérations possibles plus tard, toutes facultatives : CI sur GitHub Actions, image multi-stage, compose de développement avec rechargement automatique.

## 9. Questions ouvertes

- **Compose v2 :** il doit être installé sur le poste avant S1, ce qui demande une action de notre part (`sudo`).
- **Dépôt distant :** à créer (GitHub ?) pour ouvrir de vraies PR. En attendant, chaque étape est livrée comme une branche avec une description de PR dans `doc/reviews/`.
