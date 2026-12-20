# SEC-003 — Durcissement des conteneurs applicatifs

- **Statut :** fiche proposée par l'agent le 2026-12-20, **non validée par l'équipe** ; implémentée sur `security/durcissement-conteneurs` (empilée sur `feature/evol-006-mot-de-passe`) ; ni push ni merge. Mêmes écarts de démarche que SEC-001.
- **Décision liée :** [ADR-016](../adr/ADR-016-durcissement-des-conteneurs.md). Constat : [`securite.md`](../securite.md), C-4.
- **Nature :** infrastructure pure. Selon `CLAUDE.md`, la vérification est **une commande réelle dont la sortie est collée**, pas un test pytest.

## Critères d'acceptation et vérifications

| AC | Énoncé | Vérification (commande réelle, 2026-12-20) |
|---|---|---|
| AC-1 | Le fichier Compose reste valide | `docker compose config -q` → `compose valide` |
| AC-2 | `backend` et `frontend` n'ont aucune capacité Linux et ne peuvent pas gagner de privilèges | `docker exec` : `CapEff: 0000000000000000`, `CapBnd: 0000000000000000`, `NoNewPrivs: 1` (les deux) ; `docker inspect` : `SecurityOpt=[no-new-privileges:true] CapDrop=[ALL]` |
| AC-3 | La pile démarre et reste saine | `docker compose ps` : backend, frontend, db, mailpit `healthy` ; `GET /health` → `{"status":"ok","database":"ok"}` ; frontend `/` → 200 |
| AC-4 | Le comportement fonctionnel est inchangé | parcours réel inscription → vérification → connexion → changement de mot de passe → verrou (voir journal) ; suites complètes sous restrictions (ci-dessous) |
| AC-5 | Le service tourne toujours en non root | `id -u` → `1000` dans les deux conteneurs |

## Résultats des suites sous restrictions

- Backend complet, conteneur sans capacités : `803 passed in 437.49s (0:07:17)` (identique au résultat avant le durcissement).
- Frontend complet : `653 passed in 16.48s`.
- **Parcours réel sur la pile** (script jetable, adresse de test créée puis laissée dans la base de développement locale) : migrations à `0011 (head)` ; inscription 201 ; code lu dans Mailpit ; vérification 204 ; connexion 200 ; changement de mot de passe 200 ; anciens jetons A et B → 401, nouveau jeton → 200 ; ancien mot de passe 401, nouveau 200 ; 5 échecs (401 ×5) puis 6e essai avec le bon mot de passe → 429 ; une adresse sans compte est verrouillée pareil, avec `retry-after: 900` ; en-têtes de sécurité présents et aucun en-tête `server`.
- Aucun test de mutation ; le parcours réel n'a pas été rejoué dans un navigateur.

## Hors périmètre / non fait

`read_only: true` (voir ADR-016, option c) ; limites de mémoire, de processus et de CPU ; analyse des vulnérabilités des images et des dépendances ; durcissement de `db` et `mailpit`.
