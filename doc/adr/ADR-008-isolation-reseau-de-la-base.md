# ADR-008 — Isolation de la base au niveau réseau

- **Date :** 2026-12-17
- **Statut :** **accepté le 2026-12-17**. C'est une **décision de l'équipe** (option b), prise sur un constat réel de l'agent à l'étape 4 de FEATURE-001. L'agent a proposé les options ; il n'a pas tranché.
- **Portée :** `docker-compose.yml` seulement. Aucun code applicatif ni test pytest n'est modifié.
- **Décisions liées :** ADR-001 (trois services ; le frontend ne lit jamais la base) ; plan de FEATURE-001, § 9 (étape 4 et isolation réseau).
- **Note de numérotation :** ADR-007 reste réservé à l'ADR « session du frontend et CSRF » prévu à l'étape 7 du plan de FEATURE-001. Cette décision prend donc le numéro 008.

## Contexte

Le cahier des charges (§ 3) et ADR-001 imposent que seul le backend accède à la base. Jusqu'ici, cette règle était garantie par le **code** et par l'**image** du frontend :
- aucun import ni dépendance d'accès aux données (`frontend/tests/test_architecture.py`) ;
- aucun pilote dans l'image ;
- aucune variable de base ni identifiant.

À l'étape 4, sur le clone `gearshare-verif`, l'agent a constaté qu'une connexion TCP du conteneur frontend vers `db:5432` aboutissait. Les trois services partageaient le réseau par défaut créé par Compose. Le frontend ne pouvait pas s'authentifier auprès de PostgreSQL, mais rien au niveau réseau ne l'empêchait de joindre le port. Un frontend compromis aurait ainsi gardé un chemin direct vers la base.

## Options

- **(a) Garder tel quel**, en documentant la limite. Aucun coût ; l'isolation repose seulement sur le code et l'image.
- **(b) Deux réseaux** : un réseau interne entre la base et le backend, un autre entre le backend et le frontend. Petite modification de Compose ; la base devient injoignable depuis le frontend.
- **(c) Reporter** la décision à l'étape 8 (vérification de bout en bout). *Correction du 2026-12-17 (revue de la PR, m7) : la première version disait « étape 9 », qui est la revue de la PR ; la correction faite à l'étape 7 n'avait touché que la fin de cet ADR.*

## Décision

Option **(b)**, retenue par l'équipe :

| Réseau | Services | `internal` | Raison |
|---|---|---|---|
| `donnees` | `db`, `backend` | `true` | La base n'a besoin ni de sortir vers l'extérieur, ni d'un port publié (elle n'en a pas, cours p. 8). |
| `application` | `backend`, `frontend` | `false` | Les ports publiés sur `127.0.0.1` de l'hôte (8000, 8080) passent par ce réseau ; un réseau interne ne les publierait pas. |

Le backend est le seul service présent sur les deux réseaux. Les services se joignent toujours par leur nom DNS Compose (`db`, `backend`), mais un nom n'existe que sur un réseau partagé : sur `application`, le nom `db` n'existe pas.

## Vérification réelle (2026-12-17, clone `gearshare-verif` du commit `7680533`)

Le détail est dans `doc/agent/journal.md` (entrée du 2026-12-17 sur l'isolation réseau).

- `docker compose config -q` : valide. Répartition : `db → donnees`, `backend → application + donnees`, `frontend → application` ; `donnees` est interne.
- Réseaux créés : `gearshare-verif_donnees` (`internal=true`, membres db et backend) et `gearshare-verif_application` (`internal=false`, membres frontend et backend).
- **Frontend vers la base :** le nom `db` ne se résout pas (`gaierror`) ; l'adresse IP de `db`, relevée avec `docker inspect`, est injoignable (`TimeoutError`).
- **Backend vers la base :** `db:5432` joignable ; `GET /health` → 200 `{"status":"ok","database":"ok"}`.
- **Frontend vers le backend :** `verifier_api` réussit ; inscription, connexion et profil par le client réel ; `/` et `/health` du frontend → 200.
- **Suites de tests :** backend `153 passed`, frontend `94 passed`.
- **Trois services `healthy`**, toujours `healthy` 40 secondes plus tard, sans redémarrage.
- **Base arrêtée :** `/` du frontend → 503 (page de S4), comportement inchangé.

## Conséquences

- **Défense en profondeur :** la règle « seul le backend accède à la base » est garantie à trois niveaux : le code (tests d'architecture), l'image (pas de pilote) et maintenant le réseau.
- **Pile de travail existante :** au prochain `docker compose up`, Compose recrée les conteneurs sur les nouveaux réseaux, sans toucher au volume `gearshare_pgdata`. L'ancien réseau `gearshare_default` reste sur le poste, inutilisé, jusqu'à un `docker compose down` (sans `-v`, qui garde le volume).
- **Hors du périmètre de ce changement :**
  - la base reste accessible depuis l'hôte par `docker compose exec db psql`, qui ne passe pas par le réseau (dépannage, runbook) ;
  - `docker compose run backend pytest` rejoint les deux réseaux comme le service.
- **Limites :**
  - cette isolation vaut pour notre Compose. Un autre déploiement devra reproduire la même séparation ;
  - aucun test pytest ne la vérifie, puisque c'est de l'infrastructure : la preuve est la commande réelle ci-dessus (CLAUDE.md, Tests). Elle sera rejouée à l'étape 8 de FEATURE-001 (vérification de bout en bout). *Correction du 2026-12-17 (étape 7) : la première version disait « étape 9 », qui est la revue de la PR.*
