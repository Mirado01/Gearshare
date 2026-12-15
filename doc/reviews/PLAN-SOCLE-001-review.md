# Critique du reviewer — SOCLE-001 et PLAN-SOCLE-001 (2026-12-15)

Sous-agent `reviewer`, lancé sur la première version de la fiche et du plan. Texte recopié tel quel.

---

## Critique de SOCLE-001 et PLAN-SOCLE-001

Je n'ai modifié aucun fichier. Les deux documents ont été comparés à CLAUDE.md, au cahier des charges et aux ADR 000 à 002. Je n'ai pas ouvert le PDF du cours.

### Critique

1. **PLAN, S3, commandes `run`, et `entrypoint.sh` : `pytest`/`true` risquent d'être ignorés.** Si `entrypoint.sh` lance uvicorn en dur, `docker compose run backend pytest` démarre en fait le serveur. Il en va de même pour `run ... true`. Correction : `ENTRYPOINT ["./entrypoint.sh"]`, puis `CMD uvicorn ...`, avec un script qui se termine par `exec "$@"`. Il faut aussi préciser que chaque `run` migre la base de l'application.
2. **PLAN, S3 et fiche AC-4 : la vérification ne prouve pas l'AC.** `-e DATABASE_URL=` donne une chaîne vide. Or un champ `str` l'accepte : aucune erreur n'est levée. De plus, `alembic` (via `env.py`) plante le premier avec une trace de pile complète. Enfin, la partie « sans trace illisible » n'a aucun test, et le cas « invalide » non plus. Correction :
   - typer le champ (`PostgresDsn`) ou imposer `min_length=1` ;
   - ajouter un point d'entrée qui intercepte `ValidationError` et affiche le nom de la variable ;
   - ajouter un test pour une valeur absente et un test pour une valeur invalide.
3. **PLAN, S3, `env.py` et `conftest` : contradiction.** `env.py` lit « uniquement `Settings` », c'est-à-dire `DATABASE_URL`. Pourtant le `conftest` doit migrer `gearshare_test`. En l'état, la suite migrerait la base de l'application, ce qui viole l'AC-10. Correction : `env.py` prend en priorité `config.get_main_option("sqlalchemy.url")`, que le `conftest` renseigne avec `TEST_DATABASE_URL`.

### Important

4. **PLAN, S3 : ordre des commits.** L'infrastructure de test arrive au commit 4, après les commits 1 à 3 qu'elle doit tester. Le principe « test avant le code » n'est donc pas tenu. Correction : mettre le `conftest` et la base de test en premier. Je propose aussi de découper S3, trop grosse, en S3a (config, session, Alembic, base de test) et S3b (`/health` avec la base).
5. **PLAN, S2 à S5 : `docker compose run` sans `--build`.** Sans volume monté, la commande lance l'ancienne image. La sortie « en échec » collée dans le journal peut donc être fausse. Correction : `docker compose build backend && docker compose run --rm ...`, ou `run --build`.
6. **PLAN, S1, commandes `psql -U "$POSTGRES_USER"` : la commande échoue.** La variable est développée par le shell hôte, où elle n'existe pas. Correction : `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c ...'`.
7. **PLAN, S3, AC-7 : la transaction peut produire une 500.** `get_db` fait un `commit()` sur une session dont la connexion a échoué. Si le repository intercepte `OperationalError` sans `rollback()`, le commit peut à son tour produire une 500. Correction : le repository fait un `rollback()` et renvoie un booléen ; le test vérifie à la fois le 503 et l'absence d'exception. Ajouter aussi `pool_pre_ping=True` pour le scénario `stop`/`start db`.
8. **PLAN, S3, AC-10 : test tautologique.** `SELECT current_database()` interroge la fixture que le test a lui-même configurée. La vraie preuve est le garde-fou `_test` : il faut un test qui le vérifie, par exemple qu'une URL sans `_test` arrête la suite.

### Mineur

9. **AC-3, vérification par `localhost:5432` : faux positif possible.** Un PostgreSQL installé sur l'hôte fausserait le résultat. Utiliser plutôt `docker compose port db 5432` (sortie vide) ou `docker compose config`.
10. **Ports 8000/8080 publiés sur 0.0.0.0.** Les publier sur `127.0.0.1:` suffit pour le développement.
11. **`--cov` : dépendance non justifiée.** `pytest-cov` n'apparaît nulle part dans les choix justifiés. Soit le justifier, soit retirer `--cov`.
12. **AC-11 : l'origine de l'appel n'est pas vérifiée.** Le `MockTransport` doit contrôler que l'URL appelée est bien `BACKEND_URL + /health`. Le cas « backend à 503 parce que la base est dégradée » n'est pas spécifié.
13. **AC-15 : nom et cas manquants.**
    - `InvalidTokenError` porte le même nom que l'exception de PyJWT, ce qui prête à confusion.
    - Il manque deux cas utiles : un jeton malformé et `alg: none`. Il faut imposer `algorithms=["HS256"]`.
14. **503 : statut hors liste.** Le 503 ne figure pas dans la liste des statuts de CLAUDE.md. Il faut le signaler comme une décision, pas comme une évidence.
15. **Router qui appelle le repository sans service.** Cette exception à la règle des couches est acceptable, mais elle doit être tracée dans un ADR ou dans le plan validé par l'humain, pas seulement annoncée.
16. **`JWT_SECRET` devient obligatoire en S5.** Les `.env` existants cassent. Le runbook doit dire de recopier `.env.example`.
17. **AC-2 en S1 : partie non vérifiable à ce stade.** « Recréée vide et migrée » n'est vérifiable qu'en S3. Mieux vaut scinder l'AC ou retirer AC-2 de la couverture S1.

### Sur-ingénierie

Je n'en ai pas trouvé de significative.

---

## Suites données (par l'agent)

Les 17 remarques sont intégrées ; aucune n'est écartée. Les remarques sont repérées dans le plan par la mention « [revue, point N] ».

| Points | Où, et comment |
|---|---|
| 1 | S3a, commit 4 : `ENTRYPOINT` plus `CMD`, script terminé par `exec "$@"`. La migration de la base de l'application à chaque `run` est documentée. |
| 2 | S3a, commit 2 : `PostgresDsn`, point d'entrée `app.check_config`, trois tests. La fiche (AC-4) est précisée : code 1 et message d'une ligne. |
| 3 | S3a, commit 4 : `env.py` lit d'abord `sqlalchemy.url`, que le `conftest` renseigne. |
| 4 | S3 est découpée en S3a et S3b. Le commit 1 de S3a met en place la base de test et le garde-fou. |
| 5 | `run --build` dans toutes les commandes de test. |
| 6 | Commandes `psql` passées par `sh -c` dans le conteneur. |
| 7 | S3b : `rollback()` dans le repository ; le test vérifie le 503 et l'absence d'exception. `pool_pre_ping=True` en S3a. |
| 8 | Tests du garde-fou (`test_garde_fou_*`) à la place du test tautologique. |
| 9 | AC-3 vérifié avec `docker compose port db 5432`. La fiche est mise à jour. |
| 10 | Ports publiés sur `127.0.0.1`. |
| 11 | `pytest-cov` justifié (cours, p. 6) dans le plan et le message de commit. |
| 12 | Vérification de l'URL appelée ; un backend à 503 donne la page 503. |
| 13 | L'exception devient `InvalidAccessToken` ; `algorithms=["HS256"]` imposé ; 5 cas de test. |
| 14, 15 | Section « Décisions soumises avec ce plan » en S3b. Elles sont donc soumises à notre validation du plan. |
| 16 | Note dans le runbook, en S5. |
| 17 | AC-2 scindé en AC-2a (S1) et AC-2b (S3a), dans la fiche et la traçabilité. |
