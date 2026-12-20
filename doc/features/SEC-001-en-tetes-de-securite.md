# SEC-001 — Durcissement HTTP : en-têtes de sécurité

- **Statut :** fiche et plan proposés par l'agent le 2026-12-20, à la demande de l'équipe (« revoir la sécurité sans changer les fonctionnalités »). **Non validés par l'équipe.** Implémentés sur `security/en-tetes-http` ; ni push ni merge.
- **Nature :** durcissement **transversal**, sans fonctionnalité nouvelle visible. Il n'ajoute aucune exigence au cahier des charges (§ 5 : « gestion sécurisée de l'authentification et des autorisations »).
- **Décision liée :** [ADR-013](../adr/ADR-013-en-tetes-de-securite.md). Constat de départ : [`securite.md`](../securite.md), C-1.
- **Écart de démarche, assumé :** la fiche et le plan sont réunis dans ce document, et aucune critique du sous-agent `reviewer` n'a eu lieu (consigne reçue : avancer seul). Les arrêts « fiche » et « plan » de `CLAUDE.md` n'ont pas été respectés : la validation humaine reste à faire.

## 1. Problème

Aucune réponse du frontend ni du backend ne porte d'en-tête de sécurité. La défense repose sur une seule couche (échappement, CSRF, cookie).

## 2. Critères d'acceptation et tests

| AC | Énoncé (Given / When / Then abrégé) | Test |
|---|---|---|
| AC-1 | Toute réponse du frontend (JSON, statique, 404) porte les 7 en-têtes fixes | `frontend/tests/test_en_tetes_securite.py::test_en_tetes_presents_sur_chaque_reponse` |
| AC-2 | La CSP n'a ni `unsafe-*`, ni origine externe, interdit l'encadrement | `::test_csp_sans_unsafe_et_sans_cadre` |
| AC-3 | Aucun gabarit n'a de script ou de style en ligne ; la règle CSS remplaçante existe | `::test_gabarits_sans_script_ni_style_en_ligne`, `::test_css_porte_la_regle_multiligne` |
| AC-4 | HSTS absent si `COOKIE_SECURE=false`, présent si `true` | `::test_hsts_seulement_en_https` |
| AC-5 | Une page HTML sans règle propre reçoit `no-store`, y compris le 413 | `::test_cache_control_no_store_sur_les_pages_html_sans_ecraser_une_route` |
| AC-6 | Un en-tête posé par la route n'est pas écrasé | `::test_une_route_garde_son_cache_control` |
| AC-7 | Toute réponse de l'API (401, 404, 422) porte les en-têtes, la CSP stricte et `no-store` | `backend/tests/test_en_tetes_securite.py::test_en_tetes_sur_un_401_json`, `::test_en_tetes_sur_un_404_et_un_422` |
| AC-8 | `/docs` et `/redoc` restent utilisables (pas de CSP bloquante) | `::test_la_documentation_interactive_reste_utilisable` |
| AC-9 | Un en-tête posé par une route de l'API (photos) est conservé | `::test_un_en_tete_pose_par_la_route_n_est_pas_ecrase` |
| AC-10 | Les réponses n'ont plus d'en-tête `server: uvicorn` | **Aucun test pytest** (option de lancement) : vérification par commande, voir ci-dessous |

## 3. Plan d'implémentation (réalisé)

1. Middleware `frontend/app/en_tetes.py`, branché dans `main.py` en dernier (donc le plus externe : il couvre aussi le 413 de `LimiteCorps`).
2. Remplacement du style en ligne de `materiel.html` par `.texte-multiligne` (CSS) ; test existant ajusté (voir ADR-013).
3. Middleware `backend/app/en_tetes.py`, branché dans `main.py`.
4. `--no-server-header` dans les deux Dockerfiles.
5. Tests, puis documentation.

## 4. Vérifications réelles (2026-12-20)

- **Frontend, suite complète :** `637 passed` (628 avant, 9 ajoutés), lancée avec Python 3.13 hors Docker (voir `securite.md`, § environnement).
- **Backend, middleware seul :** vérifié par un script jetable (en-têtes, CSP absente de `/docs`, `Cache-Control` conservé) : `OK`. **Les tests pytest du backend n'ont PAS été exécutés** : l'image Docker ne se construit pas sur ce poste (erreur de certificat TLS vers PyPI). Ils sont écrits mais non vérifiés.
- **AC-10 et rendu navigateur : non vérifiés.** À faire : `docker compose up --build -d`, puis `curl -sI http://127.0.0.1:8080/` (en-têtes attendus, pas de `server:`), puis ouvrir le site et lire la console du navigateur (aucune violation CSP, aperçu de photo fonctionnel).
