# Journal de travail avec l'agent

Une entrée par commande ou demande significative. Nous y notons seulement ce qui s'est réellement passé.

---

## 2026-12-15 — Cadrage initial (prompts 1 et 2)

- **Demande :** cadrage sans écrire de fichier (prompt 1), puis révision après notre réponse « départ de zéro » (prompt 2). Voir `prompts/2026-12-15-cadrage.md`.
- **Ce qu'a fait l'agent :**
  - lecture de CLAUDE.md, du cahier des charges, des 21 pages du PDF et de `.claude/` ;
  - deux brouillons soumis au reviewer avant présentation ;
  - deux rapports présentés en conversation (synthèse dans `cadrage-initial.md`).
- **Décision humaine :** Q1, nous partons de zéro, sans socle de TP (ADR-000).
- **Erreurs de l'agent, détectées par le reviewer :** voir `cadrage-initial.md` §7 et `../reviews/CADRAGE-review-1.md` et `-2.md`. En résumé :
  - la question du socle était mal classée ;
  - des pistes facultatives étaient intégrées au MVP ;
  - il manquait un `flush()` avant le commit ;
  - le premier découpage du socle ne respectait pas « test avant code ».
- **Écart à la règle du journal :** pendant ces deux demandes, nous avions interdit toute création de fichier. Cette entrée a donc été écrite après coup, à l'étape 0, à partir de la conversation.

## 2026-12-15 — Étape 0 : initialisation (prompt 3)

- **Demande :** appliquer les corrections de configuration, consigner la décision, réaliser l'étape 0, préparer SOCLE-001 et le faire critiquer (prompt 3).
- **Vérification de l'environnement (commandes réelles) :**
  - `docker --version` donne 29.1.3, et le démon répond (`docker info`) ;
  - `docker compose version` échoue avec « unknown command: docker compose » : le plugin Compose v2 n'est pas installé ;
  - `docker-compose version` donne 1.29.2 : seul l'ancien Compose v1, obsolète, est présent ;
  - `python3 --version` donne 3.14.10 sur l'hôte. Le projet utilisera Python 3.12 dans les conteneurs.

  **Conséquence :** il faudra installer Compose v2 avant S1, car le scénario du professeur utilise `docker compose up`. Cela demande un `sudo` de notre part.
- **Commit initial sur `main` (`1a3281d`) :** les fichiers fournis (CLAUDE.md, `.claude/`, cahier des charges, PDF), plus `.gitignore` et `.gitattributes`. C'est l'exception autorisée par nous (prompt 3 : « Réalise l'étape 0 »).
  - Nous versionnons le PDF du cours, référencé comme source de vérité dans CLAUDE.md.
  - **Point ouvert :** avant tout push vers un dépôt public, vérifier que sa diffusion est permise.
- **Branche `chore/etape-0` :**
  - `967115a` : corrections de `.claude/` et de CLAUDE.md (détail dans le message de commit) ;
  - commit de documentation : ADR-000 à ADR-002, traces du cadrage, index, ce journal.
- **Décisions de l'agent (choix secondaires délégués) :**
  - pas de rôle global au MVP (ADR-001) ;
  - FastAPI synchrone (ADR-001) ;
  - frontière d'authentification, option A (ADR-002) ;
  - un seul plan pour tout le socle, avec une PR par étape.
- **Pas de dépôt distant pour l'instant :** les « PR » seront préparées sous forme de branche et de description dans `doc/reviews/`. Le merge reste fait par nous.

## 2026-12-15 — SOCLE-001 : fiche et plan (prompt 3, suite)

- **Fiche :** `doc/features/SOCLE-001-socle-technique.md`, avec 15 AC. Hypothèse et métrique sont marquées « non applicables » plutôt qu'inventées.
- **Plan :** `doc/implementation-plans/PLAN-SOCLE-001.md`, découpé en S1, S2, S3a, S3b, S4 et S5.
- **Choix secondaires tranchés par l'agent** (fiche §7) :
  - tests lancés dans le conteneur ;
  - remise à zéro par `TRUNCATE` dès la première table ;
  - pydantic-settings, argon2-cffi, PyJWT ;
  - `requirements.txt` épinglés.
- **Critique du reviewer :** `doc/reviews/PLAN-SOCLE-001-review.md`, avec 3 points critiques, 5 importants et 9 mineurs. Les 17 sont intégrés.
- **Erreurs de l'agent dans la première version du plan, repérées par le reviewer :**
  - `entrypoint.sh` aurait lancé uvicorn même pour `docker compose run backend pytest` ;
  - `env.py` aurait migré la base de l'application pendant les tests ;
  - `-e DATABASE_URL=` ne prouvait pas l'AC-4 ;
  - les commandes `psql` utilisaient des variables inexistantes dans le shell hôte ;
  - `run` sans `--build` aurait pu tester une image périmée ;
  - la base de test était mise en place après le code qu'elle devait tester.
- **Erreur de manipulation de l'agent :** une première tentative d'écriture dans le dossier temporaire a échoué, car le dossier n'existait pas. Aucun fichier du projet n'a été modifié par cette tentative ; elle a été refaite après création du dossier.
- **Vérifications :** aucune exécution de code à ce stade, puisque le livrable est documentaire.
- **STOP :** la fiche et le plan attendent notre validation. Compose v2 est à installer avant S1.
