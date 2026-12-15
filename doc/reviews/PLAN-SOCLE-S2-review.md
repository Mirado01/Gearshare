# Critique du reviewer — brouillon de fiche et plan S2 (2026-12-15)

Sous-agent `reviewer`, lancé sur le brouillon de S2. Ce brouillon était resté hors du dépôt, à la demande de l'équipe de ne rien modifier avant la présentation. Texte recopié tel quel.

---

Revue du brouillon S2 (fiche et plan). Fichier relu : /tmp/claude-1000/-home-mirado-Projets-GearShare/f6379791-3a77-456c-801c-ed44de270e24/scratchpad/S2-brouillon.md

**Critique**

1. **B.1, « Conséquence pour S4 ».** Le brouillon décide seul de passer le frontend à `httpx2`. Or le plan S4 validé repose sur `httpx.MockTransport`, et rien ne prouve que `httpx2` le fournit sous ce nom. C'est un choix structurant (point d'arrêt 3) présenté comme acquis. Correction : limiter `httpx2` à `requirements-dev.txt` du backend et laisser S4 ouverte, avec des options soumises à notre validation.
2. **B.1, provenance de `httpx2`.** Le nom ressemble à du typosquatting, et « maintenu par pydantic » est une affirmation qui n'est pas vérifiée. Correction : consigner la page PyPI, le dépôt source et le mainteneur avant d'épingler, puis justifier le tout dans le message de commit.

**Important**

3. **AC-S2-a.** C'est un AC ajouté hors de la fiche validée, et il ne teste que FastAPI. La règle « jamais 500 » vise les ressources absentes (`/items/{id}`), pas les routes inconnues. Correction : le soumettre à validation, ou le retirer en tant qu'AC et le garder comme simple test de contrat.
4. **Lot 1, rouge.** Rien n'exige que l'échec ait la bonne cause. Correction : vérifier dans la sortie collée une `AssertionError` (404 ≠ 200) ou une `KeyError` sur `paths["/health"]`, et non une `ImportError` ou un avertissement transformé en erreur par `filterwarnings`.
5. **Lot 3, contre-preuve.** `urlopen` sur `/inexistant` prouve seulement que urllib lève une exception, pas que Docker passe le service en `unhealthy`. Il existe une preuve peu coûteuse : `docker compose run -d --no-deps backend sleep 120`. Le healthcheck s'applique au conteneur, qui doit afficher `unhealthy` après environ 60 s (`docker inspect`).
6. **Dépendances transitives non épinglées** (pluggy, iniconfig, anyio, etc.). Cela contredit la reproductibilité visée par S1. Correction : constater ces versions par `pip freeze` dans le journal, ou les épingler.
7. **Impact sur S3a/S3b non signalé :**
   - le test d'égalité exacte `{"status": "ok"}` devra être réécrit en S3b (AC-6 complet) ;
   - `start_period: 10s` risque d'être trop court quand les migrations s'exécuteront au démarrage ;
   - `--no-deps` ne vaudra plus en S3a.

   Correction : l'écrire dans le plan.

**Mineur**

8. **B.4, pas de `tests/__init__.py`.** Avec le mode d'import par défaut (`prepend`), deux fichiers de test qui porteraient le même nom dans des sous-dossiers entreraient en collision. Correction : garder le fichier comme le prévoit le plan, ou ajouter `--import-mode=importlib`. Dans les deux cas, faire valider l'écart.
9. **B.7, healthcheck.** Viser `127.0.0.1` plutôt que `localhost` (uvicorn n'écoute qu'en IPv4) et préciser la forme exec `["CMD", "python", "-c", …]`.
10. **Lot 3, `curl`.** Le port est codé en dur : utiliser `${BACKEND_PORT:-8000}`. Préciser aussi que `run` exige un `.env`, à cause des `:?` sur `POSTGRES_*`, même avec `--no-deps`.
11. **`filterwarnings = error`.** Le choix est défendable, mais c'est une décision de l'agent, à présenter comme telle.
12. **`test_openapi`.** Le `$ref` seul est faible. Ajouter que `components.schemas.HealthRead.properties.status` existe.
13. **Lot 4.** Mettre à jour aussi :
    - l'« État actuel : S1 » du runbook ;
    - la docstring de `main.py`.

    Le plan prévoyait de compléter CLAUDE.md en S5 : le faire dès S2 est un écart à signaler.
14. **Points vérifiés et corrects :**
    - pas d'`ENTRYPOINT`, donc `run backend pytest -v` remplace bien la `CMD` ;
    - `.pytest_cache` est déjà exclu par `.dockerignore` et `.gitignore` ;
    - `/app` appartient à `appuser`.

---

## Suites données (par l'agent, puis validées par nous)

| Point | Suite |
|---|---|
| 1 | Le choix pour S4 est retiré et sera soumis à validation en S4. |
| 2 | Provenance vérifiée sur PyPI (auteur Tom Christie, dépôt `github.com/pydantic/httpx2`) et dans le code de starlette 1.10. Comparaison complète avec `httpx` faite à la demande de l'équipe, et **décision humaine** consignée dans l'ADR-003. |
| 3 | L'AC-S2-a n'est plus un AC, mais un test de contrat. |
| 4 | Le rouge est vérifié sur la cause de l'échec (voir le journal). |
| 5 | Contre-preuve `sleep 120` retenue. |
| 6 | `pip freeze` dans le journal. L'épinglage des transitives reste reporté (décision de l'équipe en S1). |
| 7 | Impacts inscrits dans le plan. |
| 8 | `tests/__init__.py` conservé. |
| 9 | Healthcheck sur `127.0.0.1`, en forme exec. |
| 10 | `${BACKEND_PORT:-8000}` ; exigence du `.env` notée. |
| 11 | Présenté comme une décision de l'agent, **validée par l'équipe**. |
| 12 | Le test vérifie aussi `properties.status`. |
| 13 | Runbook et docstring dans le plan ; CLAUDE.md complété en S5. |
