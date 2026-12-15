# PR S1 — Conteneurs et réseau (`chore/socle-s1-docker` → `main`)

> **Nature de la review :** critique du sous-agent `reviewer` sur le diff complet, recopiée telle quelle ci-dessous, puis **relecture humaine à faire par nous** (section en bas). Ce n'est pas une review par un pair : l'équipe compte une seule personne à ce jour.

## Description de la PR

- **Problème :** le dépôt n'a aucune infrastructure (SOCLE-001 §1, ADR-000).
- **Ce que la PR apporte :** les trois services Compose. `db` (PostgreSQL 17.12) utilise un volume nommé et un healthcheck, sans aucun port publié. `backend` et `frontend` sont des images Python 3.12.14, sous un utilisateur non root, avec des applications FastAPI **sans route**. S'y ajoutent `.env.example` et le runbook.
- **Commits :**
  - `1f75b57` : service `db` ;
  - `d4a90d5` : images `backend` et `frontend`, runbook ;
  - `44b4ebd` : correctif issu de la review (droits sur `/app`, images figées) ;
  - commit de documentation : review, journal, plan, fiche, runbook.
- **AC couverts :**
  - AC-1, partiellement : `db` sain, les deux autres services démarrés ;
  - AC-2a ;
  - AC-3 ;
  - AC-5.
- **Commandes exécutées :** voir `doc/agent/journal.md`, entrée S1. Elles ont été rejouées intégralement après le correctif.
- **Hors périmètre :** les routes, les healthchecks HTTP (S2, S4), les migrations (S3a) et les tests pytest (à partir de S2).
- **À relire en priorité :**
  - `docker-compose.yml` : aucun `ports:` pour `db`, ports publiés sur 127.0.0.1 ;
  - les deux `Dockerfile` : `chown`, `USER`.

---

## Critique du reviewer (texte recopié tel quel)

## Revue du diff S1 (`main...chore/socle-s1-docker`, 1f75b57 et d4a90d5)

J'ai relu les 16 fichiers en entier. `docker compose config --quiet` passe. Le plan S1 est respecté pour les fichiers, les ports et le healthcheck. Je n'ai trouvé aucun secret : `.env` est ignoré et `.env.example` est explicitement marqué « démo ».

### Critique
Aucun point.

### Important
1. **La fiche et le plan restent en désaccord avec la vérification réellement utilisée.** La fiche (AC-3, l.47) et la matrice du plan (l.347) disent toujours « `docker compose port db 5432` ne renvoie rien ». L'écart n'est noté qu'en l.74. De plus, `docker port gearshare-db-1` dépend du nom du projet, donc du nom du dossier cloné. Correction : utiliser `docker port $(docker compose ps -q db)`, puis mettre à jour l'AC-3 et la matrice. La modification de la fiche doit être validée par nous.
2. **`backend/Dockerfile` l.15-19, `COPY . .` suivi de `USER appuser`.** `/app` appartient à root. En S2, pytest ne pourra pas écrire `.pytest_cache`, ce qui donnera un `PytestCacheWarning`. En S3, `alembic revision` ne pourra pas écrire dans `/app/alembic/versions`. Sans bind mount, le fichier créé resterait de toute façon dans le conteneur. Correction : `COPY --chown=appuser:appuser . .`, et une procédure de création des migrations à prévoir dans le plan S3 (bind mount ou `docker compose cp`). Il faut aussi garantir le bit exécutable de `entrypoint.sh`, ou l'appeler par `ENTRYPOINT ["sh", "./entrypoint.sh"]`.
3. **Reproductibilité.** `postgres:17` et `python:3.12-slim` ne sont pas figés en version mineure. Les dépendances transitives (starlette, pydantic, etc.) ne sont pas épinglées non plus. Correction : `postgres:17.x` et `python:3.12.x-slim`, ou au minimum consigner ce compromis comme une décision de l'agent à valider. Le runbook l'assume pour pip, mais pas pour les images.

### Mineur
4. **`runbook.md`.** Le nom de volume `gearshare_pgdata` et le nom de réseau `gearshare_default` dépendent du nom du dossier. Le préciser.
5. **`.dockerignore`.** Il n'exclut ni `Dockerfile` ni `.dockerignore`, d'où des reconstructions inutiles. C'est sans gravité.
6. **`docker-compose.yml`, `frontend`.** Aucun `depends_on` n'est déclaré. C'est conforme au plan, puisqu'il arrive en S4, mais il faut le signaler dans le statut d'AC-1 partiel.
7. **`.env.example` l.3.** Le caractère « ⚠️ » est un emoji, à remplacer par « ATTENTION ».
8. **Une seule image pour l'exécution et les tests.** C'est acceptable et documenté. En revanche, la mention « décision » dans le plan (l.39) laisse croire qu'elle a été validée par nous, alors que le runbook dit à juste titre « décisions de l'agent ». Harmoniser les deux.

Je n'ai pas relevé de sur-ingénierie. Les guillemets autour de `${VAR:?...}` corrigent bien l'erreur YAML signalée.

Fichiers : `/home/mirado/Projets/GearShare/backend/Dockerfile`, `/home/mirado/Projets/GearShare/frontend/Dockerfile`, `/home/mirado/Projets/GearShare/docker-compose.yml`, `/home/mirado/Projets/GearShare/doc/runbook.md`, `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-SOCLE-001.md`, `/home/mirado/Projets/GearShare/doc/features/SOCLE-001-socle-technique.md`

---

## Suites données (par l'agent)

| Point | Suite |
|---|---|
| 1 | AC-3 vérifié avec `docker port $(docker compose ps -q db)` dans le plan (commande et matrice), le runbook et la fiche. **Modification de la fiche à valider par nous** : seule la méthode de vérification change, pas le critère. |
| 2 | **Défaut reproduit avant correction** : `touch /app/essai` donnait `Permission denied`. Corrigé en `44b4ebd` (`chown /app`, `COPY --chown`). Après reconstruction : `ecriture_ok`, et `/app` appartient à `appuser`. Pour `entrypoint.sh` et la création des migrations, une note est ajoutée au plan S3a (`ENTRYPOINT ["sh", ...]`, commande avec montage de `alembic/versions`). |
| 3 | Images figées : `python:3.12.14-slim` et `postgres:17.12` (`44b4ebd`). Les dépendances transitives restent non épinglées : c'est une **décision de l'agent**, assumée dans le runbook et soumise à notre relecture. |
| 4 | Runbook précisé : noms de volume et de réseau en `<projet>_...`. |
| 5 | `Dockerfile` et `.dockerignore` sont exclus du contexte de construction. |
| 6 | Statut de l'AC-1 partiel complété dans le plan. |
| 7 | L'emoji est remplacé par « ATTENTION ». |
| 8 | Le plan dit désormais « Décision de l'agent (choix secondaire délégué) ». |

---

## Relecture humaine

### Relecture humaine — 15 décembre 2026

**Éléments examinés**

Nous avons examiné les éléments suivants :
- `docker-compose.yml` : présence des trois services, configuration du réseau, volume PostgreSQL et absence de port publié pour la base de données.
- `backend/Dockerfile` et `frontend/Dockerfile` : versions des images Python, utilisateur non root et permissions sur `/app`.
- `.env.example` et `.gitignore` : configuration d'exemple et absence de versionnement des secrets.
- `doc/runbook.md` : instructions de démarrage et de vérification.

Nous avons également pris connaissance des vérifications techniques rejouées par l'agent après ses corrections, notamment le démarrage des trois conteneurs, l'état sain de PostgreSQL, la persistance des données et les permissions d'écriture.

**Remarques et décisions**

1. **AC-3 :** nous acceptons la modification de la méthode de vérification. La commande `docker port $(docker compose ps -q db)` permet de vérifier les ports publiés du conteneur PostgreSQL sans dépendre du nom du projet. Le critère initial reste inchangé.
2. **Dépendances transitives :** nous acceptons de reporter leur épinglage. Les dépendances directes sont fixées et les dépendances transitives pourront faire l'objet d'une décision ultérieure sur la reproductibilité complète du projet.
3. **Permissions Docker :** nous acceptons le correctif `COPY --chown` après la reproduction du problème de permissions et la vérification de sa résolution.
4. **Périmètre :** nous confirmons que l'absence de routes HTTP, de migrations et de tests pytest est volontaire à cette étape. Ces éléments seront traités dans les étapes suivantes.

**Décision**

Nous validons la PR S1 et autorisons sa fusion dans `main`.

La relecture a été effectuée à partir des fichiers du projet, de la critique du reviewer et des résultats de vérification consignés dans le journal. Les vérifications techniques détaillées ont été exécutées par l'agent et leurs résultats ont été examinés dans le cadre de cette relecture.
