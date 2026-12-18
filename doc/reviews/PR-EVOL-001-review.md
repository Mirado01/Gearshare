# Critique du diff final d'EVOL-001 par le sous-agent `reviewer`

- **Date :** 2026-12-18. Critique unique, demandée par l'équipe, limitée au diff `main...feature/evol-001-verification-email` (commit `0448842`).
- **Nature :** critique d'un sous-agent, en travail solo. Ce n'est pas une review par un pair (CLAUDE.md, point 5) ; la relecture humaine reste à faire.
- Le texte ci-dessous est recopié tel quel, sans reformulation. Les suites données sont à la fin.

---

## Revue finale d'EVOL-001 (diff `main...feature/evol-001-verification-email`)

J'ai lu tout le diff du code (backend, migration, Compose, `.env.example`, frontend) et les tests ajoutés ou modifiés. Je n'ai lancé aucune suite de tests.

**Verdict : aucun problème critique. Un problème important est à corriger ou à arbitrer avant le merge. Les autres points sont mineurs.**

### Ce qui est conforme
- **Code OTP :**
  - il est tiré par `secrets.randbelow` et stocké haché en argon2id ;
  - le journal ne contient que l'identifiant du compte ;
  - `EnvoiImpossible` est levée `from None` ;
  - le 422 ne recopie pas la saisie (testé).
- **Validité de 10 min :** la borne est incluse (`maintenant > expires_at`, ligne 87 du service) et testée à exactement 600 s.
- **Tentatives :** la 5e tentative fausse est validée en base malgré le refus, parce que la réponse est un `JSONResponse` renvoyé et non une exception levée (testé par HTTP en lisant la base). La concurrence est couverte par `FOR UPDATE` et le CHECK, avec un vrai test à deux threads qui échouerait sans le verrou.
- **Renvoi :**
  - la borne de 60 s est correcte et `Retry-After` vaut au moins 1 ;
  - l'ancien code est remplacé ;
  - après un échec SMTP au renvoi, la transaction est annulée, ce qu'un renvoi immédiat accepté prouve ;
  - un échec SMTP à l'inscription donne 201 et supprime le code.
- **Compte non vérifié :** il reçoit un 403 via `get_current_user`, la seule porte (11 routes testées, avec « rien d'écrit » vérifié). Le login répond 403 seulement après un mot de passe juste.
- **Frontend :**
  - le 403 est traité centralement, uniquement pour les requêtes avec `Authorization` ;
  - le CSRF est vérifié sur les deux POST ;
  - le cookie d'adresse est `HttpOnly`, `SameSite=Lax`, d'une durée de 30 min, et l'adresse n'apparaît pas dans l'URL ;
  - le 503 d'envoi est distingué de celui de la base par l'égalité exacte du corps.
- **Migration 0006 :** l'upgrade et le downgrade sont testés, et les comptes existants sont marqués vérifiés.
- **Configuration :** aucun secret n'est commité.

### Critique
Aucun.

### Important

**I1 — Délai SMTP du backend (10 s par opération) plus long que le délai HTTP du frontend (5 s) : une inscription réussie s'affiche comme un échec.**
- **Où :**
  - `backend/app/courriel.py:18` (`DELAI_SMTP_S = 10`) et `:220`, où `timeout` s'applique à chaque opération : connexion, EHLO, STARTTLS, login, DATA, QUIT. Le total peut donc dépasser largement 10 s.
  - `frontend/app/api_client.py:24` (`DELAI_SECONDES = 5`).
- **Scénario :**
  1. Le serveur SMTP est lent ou injoignable sans refus (paquets perdus) : la connexion attend 10 s.
  2. Le frontend abandonne à 5 s : `ReadTimeout`, puis `BackendIndisponible`, puis la page « service indisponible ».
  3. Pendant ce temps, le backend termine : `demarrer` attrape `EnvoiImpossible` et valide le compte (201 perdu).
  4. L'étudiant réessaie l'inscription : 409 « adresse déjà utilisée ». Le compte existe mais l'étudiant ne le sait pas.
- **Même problème au renvoi :** le frontend affiche « indisponible » alors que le backend peut finir par envoyer le code et valider. L'essai suivant reçoit alors un 429.
- **Écart avec la fiche :** son R5 (« délai de 10 s, puis échec traité, AC-10 ») n'est donc pas vrai de bout en bout.
- **Effet aggravant :** la connexion à la base, et le verrou `FOR UPDATE` au renvoi, restent tenus pendant tout l'échange SMTP. Une quinzaine de requêtes bloquées sur un SMTP muet épuisent le pool, et toute l'API répond `PoolEpuise`.
- **Correction minimale :**
  - ramener `DELAI_SMTP_S` nettement sous le délai du frontend, par exemple 2 s, en notant dans le commentaire qu'il s'applique à chaque opération ;
  - ou passer un délai plus long au client httpx pour `POST /users` et `POST /verification-codes`.
- **Test à ajouter :** un test qui vérifie `courriel.DELAI_SMTP_S * k < DELAI_SECONDES`, ou au minimum une phrase dans la fiche qui documente la limite.

### Mineur

**m1 — Le code part par e-mail avant le commit.** (`backend/app/services/verification.py:769` et `:809`)
- Si le commit de `session_scope` échoue après l'envoi, ou si le `QUIT` SMTP répond autre chose que 221 après un envoi réussi (`smtplib` lève alors `SMTPResponseException`, que nous traduisons en `EnvoiImpossible`), l'étudiant reçoit un code qui n'est pas en base :
  - au renvoi, l'annulation de la transaction garde l'ancien code ;
  - à l'inscription, le compte peut ne pas exister.
- L'effet est rare et récupérable par un renvoi, mais il n'est pas documenté. Correction : ajouter une ligne aux limites de l'ADR-010 (contrepartie de A1, sans outbox).

**m2 — Identifiants SMTP acceptés sans TLS, et la valeur par défaut de Compose désactive STARTTLS.** (`backend/app/config.py:158-162` ; `docker-compose.yml:824`)
- `SMTP_STARTTLS: "${SMTP_STARTTLS:-false}"` remplace la valeur par défaut sûre (`True`) de `config.py`.
- Un déploiement qui fixe `SMTP_HOST`, `SMTP_USERNAME` et `SMTP_PASSWORD` sans `SMTP_STARTTLS` envoie le mot de passe SMTP et les codes en clair.
- Correction : dans `identifiants_smtp_ensemble`, refuser des identifiants avec `smtp_starttls=False`, ou documenter explicitement ce choix.

**m3 — Un test promet plus qu'il ne vérifie.** (`backend/tests/test_api_verification.py:184-205`)
- `test_renvoi_echec_smtp_503_ancien_code_valable_et_nouvel_essai_permis` n'appelle jamais `POST /email-verifications` avec l'ancien code après le 503. La partie « l'ancien code reste valable » d'AC-10 n'est prouvée qu'indirectement.
- Le test de service (`test_verification_service.py:224`) se contente de `pytest.raises`.
- Correction : après le 503, vérifier `_verifier(client, code).status_code == 204` (dans un test distinct, puisque le renvoi suivant remplace le code).

**m4 — Une assertion de confidentialité est faible.** (`backend/tests/test_verification_service.py:205-207`)
- `not any(c.isdigit() and len(c) == 6 ...)` ne vérifie pas le code réellement tiré, que le test ne connaît pas. Elle laisserait aussi passer un code journalisé collé à de la ponctuation (`code=123456`).
- Correction : fixer le code avec `monkeypatch.setattr(verification, "_nouveau_code", lambda: "424242")`, puis vérifier `"424242" not in caplog.text`.

**m5 — La documentation affirme des choses fausses.**
- `doc/adr/ADR-010-verification-email.md:47` affirme « aucune énumération des comptes » pour `POST /verification-codes`. Or les 429 et 503 (et le temps de réponse : argon2 puis SMTP) révèlent un compte non vérifié, comme le reconnaît la fiche (R3). Correction : aligner l'ADR sur la fiche.
- La fiche (R2) annonce des tests `caplog` « sur l'inscription, la vérification et l'échec SMTP ». Seul l'échec SMTP à l'inscription en a un. Correction : corriger la phrase, puisque le chemin de vérification ne journalise rien.

### Points relevés mais non retenus comme défauts
- Ces limites sont documentées et arbitrées dans la fiche et l'ADR, et restent à trancher à la validation finale :
  - force brute dans la durée (environ 7 200 essais par jour) ;
  - énumération par le 409.
- Couches, statuts, `response_model`, frontière transactionnelle et absence de SQL concaténé : conformes à CLAUDE.md.

---

## Suites données (agent, 2026-12-18)

Toutes les remarques sont retenues : ce sont de vrais défauts, chacun corrigé simplement et dans le périmètre.

- **I1 — corrigé, par les deux moyens proposés à la fois.**
  - `DELAI_SMTP_S` passe de 10 à 2 s ; le commentaire précise qu'il s'applique à chaque opération SMTP.
  - Le frontend accorde un délai de 15 s (`DELAI_ENVOI_SECONDES`) aux seules requêtes qui envoient un e-mail (`POST /users`, `POST /verification-codes`). Ce délai couvre les six opérations SMTP au pire (6 × 2 s) et le hachage argon2.
  - Tests : `test_delai_smtp_court` (backend) ; `test_requetes_avec_envoi_ont_un_delai_allonge` (frontend : délai lu dans la requête envoyée).
  - Limite restante, documentée dans ADR-010 : la connexion à la base reste tenue pendant l'échange SMTP, au plus une douzaine de secondes, ce qui reste une contrepartie de A1.
- **m1 — documenté** dans les limites d'ADR-010.
- **m2 — corrigé.** `config.py` refuse des identifiants SMTP sans STARTTLS (le mot de passe SMTP partirait en clair). Test ajouté dans `test_config.py`.
- **m3 — corrigé.** Nouveau test `test_renvoi_echec_smtp_ancien_code_toujours_accepte`.
- **m4 — corrigé.** Le code est fixé à `424242` par `monkeypatch`, et le test vérifie son absence du journal.
- **m5 — corrigé.** ADR-010, § 5 : l'énumération possible par les 429 et 503 et par le temps de réponse est reconnue ; fiche R2 : la couverture réelle est décrite.
