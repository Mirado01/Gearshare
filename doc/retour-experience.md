# Retour d'expérience — GearShare

> **Préparé par l'agent le 2026-12-19 (commande `/retex`), puis complété avec nos réponses et nos consignes. En attente de notre relecture finale.**
> - Les faits ci-dessous viennent uniquement de `doc/agent/` (journal, cadrage, vérifications, prompts) et de `doc/reviews/`. Chaque fait renvoie à sa source.
> - Les blocs **« Analyse »** ont été rédigés par l'agent à notre demande, le 2026-12-19 :
>   - parties 6 à 9 : à partir des points que nous lui avons fournis ;
>   - parties 1 à 5 : à partir des seules traces et décisions consignées.
> - Nos réponses aux six questions de l'agent (2026-12-19) sont intégrées. Elles sont marquées **« Réponse de l'équipe »**.
>   - **Établi** : ce qui figure dans les traces.
>   - **Déclaré par nous** : ce que nous affirmons et qui n'a pas été consigné au moment des faits.
>   - **Inconnu** : ce que ni les traces ni nos réponses ne permettent d'établir.
> - Les comptes de tests sont recopiés des sorties consignées ; aucun n'a été relancé pour ce document.

## 1. Organisation et déroulement

- **Méthode suivie** (CLAUDE.md, cahier des charges § 6) : fiche → plan → critique du plan par le sous-agent `reviewer` → validation humaine → implémentation, tests d'abord → revue du diff par le `reviewer` → corrections → validation humaine et fusion manuelle par nous.
- **Chronologie** (commits de fusion sur `main`) :

| Date | Étape | Fusion |
|---|---|---|
| 2026-12-15 | Cadrage, étape 0, socle S1 (Docker), S2 (API, tests) | `de43c40`, `cc83485`, `64d106e` |
| 2026-12-16 | S3a (configuration, base, migrations), S3b (santé de la base), S4 (frontend) | `96823de`, `39b75ac`, `76fdda6` |
| 2026-12-17 | S5 (argon2, JWT) ; FEATURE-001 à FEATURE-005 ; correctif `fix/tests-execution-unique` | `be6270b` … `983135d` |
| 2026-12-18 | FEATURE-006 et vérification du MVP ; identité visuelle ; messages précis et navigation ; EVOL-005 ; EVOL-001 | `2ade741` … `2aab732` |
| 2026-12-19 | EVOL-002, EVOL-003 (et sa limite de pixels), EVOL-004 | `e5a4497`, `9b5fed4`, `7946248` |

- **Évolution de notre pilotage**, constatée dans le journal :
  - du socle à FEATURE-001 : un STOP à chaque étape, chaque commit autorisé un par un ;
  - à partir de FEATURE-002 : la feature entière en autonomie, STOP seulement pour une décision métier ou à la livraison ;
  - à partir d'EVOL-001 : une seule critique du plan et une seule revue du code par évolution.
- **Pas de dépôt distant** (journal, étape 0) : les « PR » sont des branches locales, et leur description est dans `doc/reviews/`.

**Répartition des rôles (réponse de l'équipe, conforme aux traces) :**
- **Nous (utilisateur, équipe) :** périmètre, décisions fonctionnelles et techniques, validation des propositions, arbitrages, validation des résultats, fusions manuelles sur `main`.
- **Claude Code :** analyse du dépôt, fiches et plans, implémentation, écriture et exécution des tests, documentation, commits sur les branches.
- **Sous-agent `reviewer` :** relecture ciblée des plans et du code final. Ce n'est pas une revue par un pair humain.
- **Inconnu :** le temps passé par chaque intervenant ; les traces ne permettent pas de le mesurer. Les traces ne nomment aucun relecteur humain, et nous n'en nommons pas.

**Analyse : du contrôle étape par étape à l'autonomie par feature** (rédigée par l'agent à partir des traces) :
- **Contrôle étape par étape (socle, FEATURE-001).**
  - *Fonctionnement :* chaque étape se terminait par un STOP, et chaque commit attendait notre autorisation.
  - *Avantages :* nous avons pu intervenir au fil de l'eau :
    - décisions D1 et D7 de S3a ;
    - secondes revues de S3a et S3b, demandées par nous ;
    - suites ajoutées après la revue de FEATURE-001 : pool épuisé, classification des `OperationalError`, revue ciblée des trois derniers commits.
  - *Limites :* une large part du journal enregistre des autorisations et des états intermédiaires plutôt que du travail : entrées « non commité, en attente de validation », report d'un hash dans S3b. FEATURE-001 a demandé neuf étapes, puis trois séries de suites.
- **Autonomie par feature (à partir de FEATURE-002).**
  - *Fonctionnement :* nous avons confié la feature entière, avec un STOP seulement pour une décision métier, structurante, destructive ou hors périmètre, et à la livraison. Dès FEATURE-003, la demande précise « pas de perfectionnisme, pas de revue complète répétée ».
  - *Avantages :* les fusions de FEATURE-002 à FEATURE-005 datent toutes du 2026-12-17. L'agent s'est encore arrêté quand il le fallait :
    - questions métier avant la fiche de FEATURE-004, FEATURE-005 et FEATURE-006 ;
    - correctif absent de `main` au démarrage de FEATURE-005.
  - *Limites :*
    - certains écarts ne sont plus vus en cours de route par nous, seulement tracés après coup par l'agent : client écrit avec ses tests (FEATURE-004), commit parti sans le plan puis amendé (FEATURE-006) ;
    - notre validation se fait une fois par feature, sur les résultats. C'est l'origine du manque de relecture humaine du code noté en partie 2.
- **Raison de l'arbitrage.** Le socle a fixé les mécanismes (base de test, gestion des erreurs, session, CSRF) dont dépend la suite. Ensuite, les features les réutilisaient, et le risque principal devenait métier : c'est sur ce point que nous avons gardé les arrêts.

## 2. Cadrage et socle technique

### Cadrage (2026-12-15)
- **Spécification initiale :** CLAUDE.md, cahier des charges, PDF du cours. Prompts dans `agent/prompts/2026-12-15-cadrage.md`.
- **Décision humaine :** départ de zéro, sans socle de TP (ADR-000).
- **Erreurs de l'agent repérées par le `reviewer`** (`agent/cadrage-initial.md` § 7, `reviews/CADRAGE-review-1.md` et `-2.md`) :
  - la question du socle était classée comme une simple « incohérence » ;
  - des pistes facultatives (filtres, pagination, édition) étaient intégrées au MVP ;
  - un commit centralisé sans `flush()` aurait fait d'une violation d'exclusion une 500 ;
  - dans le premier découpage, du code précédait son test (S1) et S4 créait des couches vides.
- **Écart tracé :** l'entrée du journal a été écrite après coup, car nous avions interdit la création de fichiers pendant le cadrage.

### SOCLE-001 : S1 à S5
- **Plan :** critique du `reviewer` (`PLAN-SOCLE-001-review.md`), 3 critiques, 5 importants, 9 mineurs, tous intégrés. Erreurs de l'agent dans ce plan :
  - `entrypoint.sh` aurait lancé uvicorn même pour `pytest` ;
  - `env.py` aurait migré la base de l'application pendant les tests ;
  - un `run` sans `--build` aurait pu tester une image périmée ;
  - la base de test était mise en place après le code qu'elle devait tester.
- **S1 (Docker) :**
  - erreur YAML d'un message `${VAR:?…}` sans guillemets, vue au premier `docker compose config` ;
  - `/app` non inscriptible par `appuser` (revue PR S1, point 2), reproduit puis corrigé ;
  - **erreur de l'agent :** sa re-vérification n'avait reconstruit que `db` et a montré l'ancien défaut. C'est le piège de l'image périmée qu'annonçait la revue du plan.
- **S2 (API, tests) :**
  - à notre demande, comparaison `httpx` / `httpx2` (ADR-003) ;
  - erreurs relevées par le `reviewer` : passage du frontend à `httpx2` décidé seul ; provenance affirmée sans vérification ;
  - revue de la PR : le plan affirmait « aucun écart » alors que la contre-preuve avait changé (`sleep 150`).
- **S3a (configuration, base, migrations) :**
  - critique du plan : 2 critiques. SQLAlchemy était utilisé avant d'être installé, et les caches `lru_cache` contournaient l'isolation de la base de test ;
  - nos décisions D1 et D7, plus 5 corrections demandées ;
  - **erreur la plus importante de l'étape** (revue PR, C1) : le journal affirmait que le commit précédait la réponse HTTP. C'était faux, car `TestClient` ne pouvait pas le montrer. Corrigé par un test avec une contrainte différée ;
  - seconde revue demandée par nous, mutations à l'appui ;
  - contre-épreuve ratée d'un test d'architecture : il serait toujours passé à cause de `_IncludedRouter` ;
  - cause du volume vide **restée inconnue**.
- **S3b (santé de la base) :**
  - erreur relevée par le `reviewer` (I4) : une citation du cours élargie, qui présentait notre extension comme une règle du professeur ;
  - revue PR, I2 : faux vert sur le type du délai de connexion, reproduit puis corrigé ;
  - seconde revue indépendante : m-b, autre faux vert avec `PGCONNECT_TIMEOUT`.
- **S4 (frontend) :**
  - notre décision S4-D2 : `httpx2` seul ;
  - critique du plan : l'ancienne signature de `TemplateResponse` lève une `TypeError`, pas un avertissement comme le plan le supposait ;
  - revue PR, I1 : `httpx2.DecodingError` produisait une 500. La hiérarchie des exceptions n'avait pas été vérifiée.
- **S5 (argon2, JWT) :**
  - critique du plan : 9 importants, dont une justification fausse (« 32 caractères = 256 bits ») et un risque de `down -v` sur le projet `gearshare` par collision de nom ;
  - revue PR, I1 : la durée configurable du jeton n'était testée par rien, et la mutation `minutes=30` passait ;
  - six mutations sur six détectées après correction ;
  - vérification depuis un clone propre.
- **Décision finale :** chaque étape fusionnée par nous. Relectures humaines consignées dans les revues de S1 à S3b (sections « Relecture humaine ») ; S4 et S5 validées selon le journal.

**Relectures humaines à partir de S4 (réponse de l'équipe) :** trois niveaux sont à distinguer.
- **Revue technique par le `reviewer`.** *Établi* : recopiée dans `doc/reviews/` pour chaque étape.
- **Examen des résultats et validations par nous.** *Établi* par les entrées « validation de l'équipe » du journal. *Déclaré par nous* : nous avons examiné les résultats, les décisions techniques, les anomalies signalées et les compromis, et nous avons validé ou refusé certains choix avant les fusions.
- **Relecture indépendante du code par un humain.** *Non établie.* Les traces ne permettent pas d'affirmer une relecture systématique du code à partir de S4. Les validations de l'équipe ne sont donc pas présentées comme des revues de code humaines.

**Analyse : un socle construit depuis zéro, et les secondes revues** (rédigée par l'agent à partir des traces) :
- **Pourquoi.** Nous ne disposions d'aucun socle de TP (décision du 2026-12-15, ADR-000). L'écart avec la p. 16 du cours est assumé. Le socle a été découpé en S1 à S5 selon les séances 0 à 5.
- **Avantages constatés.**
  - Chaque brique d'infrastructure a été vérifiée par une commande réelle : persistance du volume, DNS Compose, contre-preuve du healthcheck, base de test protégée par un garde-fou, migrations au démarrage.
  - Les primitives de sécurité (argon2, JWT) ont été testées par mutation avant toute feature. FEATURE-001 les a réutilisées sans les réimplémenter, comme demandé.
- **Coût.**
  - Les fusions du socle s'étendent du 2026-12-15 au 2026-12-17, avant la première fonctionnalité.
  - Les critiques de plan y ont été nombreuses : SOCLE-001 avec 3 critiques, S3a avec 2, S5 avec 9 importants.
- **Ce que les secondes revues ont apporté.** Aucun défaut de code nouveau ; des trous de preuve dans les tests :
  - **S3a :** deux importants qui étaient des trous de preuve (AC-10, cas « même base » ; AC-4, fuite dans la branche générique). L'agent les avait repérés de son côté. Les mutations ont ensuite confirmé que les tests complétés détectaient la faute. Le test m2 qui a suivi a montré qu'une approche « évidente » restait verte sur la vraie application (`_IncludedRouter`).
  - **S3b :** les importants concernaient la documentation. La sonde m-b a trouvé un faux vert (`PGCONNECT_TIMEOUT` masquant l'absence de délai).
  - **Bilan :** les secondes revues ont renforcé la confiance dans les tests, au prix d'itérations supplémentaires. Ce coût explique notre choix ultérieur d'une seule revue (partie 5).

## 3. Fonctionnalités officielles (MVP)

Rubriques pour chaque feature : (a) spécification initiale, (b) plan proposé et changements demandés, (c) première implémentation et tests, (d) défauts repérés en revue, (e) décision finale.

### FEATURE-001 — Gérer son compte
- **(a)** Fiche d'abord, seule : l'agent n'a pas rédigé le plan dans la même demande (STOP n° 1, cours p. 13). Options O1 à O3 et questions Q2 à Q4 soumises à nous.
- **(b)** Critique du plan : 0 critique, 7 importants, 14 mineurs, verdict « non prêt en l'état ». Erreurs de l'agent :
  - `hide_input_in_errors` n'empêchait pas le mot de passe d'apparaître dans un 422 ;
  - le service lisait `IntegrityError`, contrairement aux couches ;
  - des `Form(...)` obligatoires donnaient un 422 avant le CSRF ;
  - une base injoignable donnait une 500 ;
  - des règles de l'agent pouvaient passer pour validées.

  Changement principal : l'étape 3 a été découpée en 3a et 3b.
- **(c)** Neuf étapes, chacune STOP et autorisée. Erreurs relevées pendant l'implémentation :
  - fixture `session` défectueuse, révélée par une mutation ;
  - `pytest.skip` dans un test, retiré avant exécution ;
  - deux hypothèses fausses dans ses propres tests ;
  - une assertion manquante dans un test du profil ;
  - le décompte des mutations, faux d'abord ;
  - un code de sortie et un faux jeton dans la vérification, refaits sur un second clone ;
  - quatre défauts du script de l'étape 8, corrigés avant exécution.
- **(d)** Revue de la PR : 0 bloquant, I1 et m1 à m7.
  - I1 : `Secure` à l'effacement du cookie n'était pas testé, et la phrase d'ADR-007 « chaque règle cassée et détectée » était inexacte ;
  - m6 : deux décomptes « 13 cas » faux.

  Suites demandées par nous après la revue :
  - **pool épuisé** → 500 au lieu de 503 : diagnostic, puis correction. L'agent avait laissé tomber une réserve d'ADR-004 « à trancher dans le plan de F1 » ;
  - **classification des `OperationalError`** : sondes PostgreSQL réelles, règle validée par nous ;
  - **revue ciblée par l'agent lui-même** (pas le `reviewer`) : I1, une affirmation fausse sur psycopg ; I2, l'e-mail et le haché argon2 présents dans la trace d'une 500, d'où `hide_parameters`. Le premier test I2 a bloqué la suite plus de 6 minutes.
- **(e)** m3 (inscriptions concurrentes sans test automatique) reporté par nous. Fusion `6971c00`.
- Incident : le `reviewer` a lu la base de travail malgré la consigne. Il l'a déclaré, et le recontrôle a confirmé qu'aucune donnée n'avait changé.

### FEATURE-002 — Publier du matériel
- **(a, b)** Décisions D1 à D5 par délégation. Critique du plan : C1 (NUL dans le titre → 500), I1 (`btrim` ne retire que U+0020), I2 (identifiant de 19 chiffres → 502), I3. Erreur m10 : le plan se disait « intégré » avant que la revue existe.
- **(c)** Six étapes, tests d'abord, clone `gearshare-verif` ; backend `218 passed`, frontend `195 passed`.
  - Deux suppressions `rm -rf` sur des variables ont été bloquées par le contrôle de sécurité de l'outil.
- **(d)** Revue de la PR : I1, la migration se disait « testée sur le clone » avant le fait (même erreur que m10). Erreurs pendant les corrections :
  - premier correctif de m1 faux ;
  - un filtre `grep` masquait une mutation ;
  - **la première copie de la revue était reformatée, pas recopiée**, détectée par l'agent avant le commit.
- **(e)** Validée par nous : D1 à D5 confirmées ; m3 (CRLF compté double) et m5 reportés.

### FEATURE-003 — Rechercher du matériel
- **(a, b)** D1 (« disponible » = toute annonce publiée) est une décision métier prise par délégation, que le `reviewer` a demandé de nous présenter comme telle (I4). Autres points :
  - I1 : le test d'ordre ne distinguait pas `created_at` de `id` ;
  - I3 : le mot-clé n'était pas encodé dans les liens de pagination ;
  - pages du cours mal citées, corrigées avant le commit.
- **(c)** Backend `242 passed`, frontend `230 passed` ; clone avec 23 annonces.
- **(d)** Revue de la PR : 3 mineurs, tous corrigés.
- **(e)** Q1 (D1) confirmée ; Q2 : recherche sensible aux accents, acceptée comme limite.

### FEATURE-004 — Réserver sur un créneau
- **(a)** Questions métier posées avant la fiche. Nos réponses : créneaux à la journée, confirmation immédiate, pas d'annulation.
- **(b)** Critique du plan : I1, les tests dépendaient de l'horloge réelle ; I2, pas de test de concurrence.
- **(c)** Backend `298 passed`, frontend `265 passed`. Erreurs :
  - **étape 4 : client écrit dans la même commande que ses tests**, phase rouge rejouée après coup et signalée ;
  - jeu de données qui se chevauchait ;
  - apostrophe non échappée dans un test.
- **(d)** Revue de la PR : m1, le test de concurrence ne prouvait pas l'attente ; m2, le 404 n'était pas vérifié.
- **(e)** D4 à D9 validées par nous ; décalage de numérotation D7/D8 noté sans modifier notre texte.
- **Après la fusion :** nous avons signalé `12 failed, 275 passed, 11 errors`.
  - **Établi :** deux sessions pytest se chevauchaient sur `gearshare_test`, et l'une vidait la base pendant que l'autre testait. La reproduction a donné les mêmes symptômes. Notre décision : option B, un verrou consultatif (`fix/tests-execution-unique`, commit `c6f12ac`), qui arrête une seconde exécution avant tout test.
  - **Inconnu :** l'origine de la seconde session (18:31:31). Les traces ne permettent pas de dire si elle venait d'un membre de l'équipe ou d'un autre processus, et nous ne l'attribuons à personne.

### FEATURE-005 — Historique des prêts
- **(a)** Démarrage arrêté par l'agent : le correctif n'était pas encore dans `main`, et nous l'avons fusionné d'abord. Nos décisions métier D1 à D3 ont été prises avant la fiche.
- **(b)** Critique du plan : I1, l'ordre promis par D5 était faux avec plusieurs objets ; I2, requête unique vérifiée au niveau du repository.
- **(c)** Backend `322 passed`, frontend `302 passed`. Erreurs :
  - un test passait avant l'implémentation, car il comparait deux 404 ;
  - un `tail -1` masquait des mutations.
- **(d)** Revue de la PR : 3 mineurs de documentation.
- **(e)** D4 à D8 validées ; limites acceptées (pas de pagination ni de clôture).

### FEATURE-006 — Laisser un avis, et vérification du MVP
- **(a, b)** Nos décisions D1 à D4 ; D5 à D11 de l'agent. Critique du plan : 8 importants, dont NUL et rognage du commentaire, anonymat relatif et arrondi.
- **(c)** Erreurs :
  - **un commit parti sans le plan à jour, puis amendé** (non poussé) ;
  - une assertion affaiblie par un « ou » ;
  - un contrôle `or True` dans le script de bout en bout.
- **(d)** Revue de la PR : I1, `reservation_id` « 5 », 5.0 ou `true` acceptés ; I2, `count` non nul avec `average` nul → 500. Corrigés avec des tests vus au rouge.
- **(e)** Vérification du MVP (`agent/verification-FEATURE-006-et-MVP.md`) : backend `412 passed`, frontend `376 passed`, couverture 99 %, 50 / 50 contrôles sur le clone. Validé par nous, y compris la validation stricte de `reservation_id`.

**Analyse : bilan des revues sur le MVP** (rédigée par l'agent à partir des traces) :
- **Défauts évités par la critique du plan :** surtout des défauts de conception, de sécurité ou de robustesse, corrigés avant d'écrire le code :
  - mot de passe dans un 422, CSRF contrôlé après la validation des champs, 500 sur base injoignable, couches non respectées (FEATURE-001) ;
  - NUL dans un titre → 500, `btrim` incomplet, identifiant hors BIGINT (FEATURE-002) ;
  - paramètres de pagination non encodés (FEATURE-003) ;
  - tests liés à l'horloge réelle, absence de test de concurrence (FEATURE-004) ;
  - ordre faux de l'historique (FEATURE-005) ;
  - NUL et rognage du commentaire, arrondi (FEATURE-006).

  Elle a aussi relevé des décisions de l'agent présentées comme acquises (FEATURE-001 I7, FEATURE-003 I4).
- **Défauts trouvés seulement par la revue du code :** surtout des tests trop faibles et des cas limites d'implémentation :
  - attribut `Secure` non testé (FEATURE-001 I1) ;
  - test de concurrence qui ne prouvait pas l'attente (FEATURE-004 m1) ;
  - `reservation_id` non strict et 500 sur une moyenne absente (FEATURE-006 I1 et I2) ;
  - affirmation de trace écrite avant le fait (FEATURE-002 I1).

  Le nombre d'importants à la revue du code a baissé : 1 pour FEATURE-001 et FEATURE-002, 0 pour FEATURE-003 à FEATURE-005. FEATURE-006 remonte à 2.
- **Passés à travers les deux revues :**
  - pool épuisé → 500 : signalé par l'agent lui-même dans un mineur, puis corrigé à notre demande ; la réserve d'ADR-004 n'avait pas été reprise dans le plan ;
  - e-mail et haché dans la trace d'une 500 : trouvés par la revue ciblée de l'agent, que nous avions demandée ;
  - exécutions de tests concurrentes : signalées par nous après la fusion de FEATURE-004 ;
  - inscriptions concurrentes sans test automatique : reporté par nous.
- **Constat :** les deux revues sont complémentaires, et aucune ne suffit seule. Plusieurs problèmes ont été trouvés par une question ciblée, de nous ou de l'agent, sur un risque précis plutôt que par une revue générale.

## 4. Changements hors fiches, après le MVP

- **Identité visuelle** (`PR-identite-visuelle-review.md`) : décisions de design déléguées à l'agent.
  - Défauts vus seulement sur captures d'écran, pas par les tests.
  - Message de commit inexact (« sans changer textes », I2), non réécrit.
  - Règles métier recopiées sur l'accueil (I3).
  - **Validation (réponse de l'équipe).**
    - *Établi par le journal :*
      - frontend `381 passed` ;
      - deux parcours de bout en bout isolés à 50 / 50 ;
      - captures d'écran bureau (1280 px) et mobile (390 px) ;
      - quatre défauts visuels détectés sur ces captures puis corrigés : marges de `main`, débordement des champs de date, alignement de la navigation mobile, ordre des blocs sur mobile.
    - *Déclaré par nous, non consigné au moment des faits :* nous avons examiné le rendu et l'avons jugé « ok pour le moment ».
    - C'est une validation pratique du résultat visuel, pas une revue formelle du code.
- **Messages précis et navigation** (ADR-009) : cela révisait des décisions validées de FEATURE-001 (T4, T10). Revue, I1 : « décision renversée sans trace ». ADR-009 a été validé par nous, la reconnaissance du 422 « passé » seulement **provisoirement**.

## 5. Évolutions post-MVP (facultatives, validées par nous)

- **Plan général :** v1 en conversation, dont il ne reste que le résumé du journal ; v2 dans `agent/plan-evolutions-post-mvp.md`. Arbitrages A1 à A4 validés, avec notre exigence ajoutée sur l'exclusivité de l'outbox. Prompts dans `agent/prompts/2026-12-18-evolutions.md`.
- **EVOL-005, suggestions de disponibilités :**
  - critique du plan, I1 : le pseudo-code pouvait émettre une 6e plage ;
  - revue du code d'abord **non lancée**, parce que nous avions demandé « sans nouvelle critique générale ». L'agent nous a posé la question, et nous l'avons demandée ciblée : rien d'important.
- **EVOL-001, vérification de l'e-mail :**
  - critique du plan, C1 : la tentative comptée était perdue par le rollback ;
  - revue du code, I1 : délai SMTP de 10 s contre 5 s pour le frontend ;
  - **échec intermittent antérieur** : `iat` « not yet valid », reproduit sur `main`, non corrigé. Sa cause n'est pas confirmée (voir « Tolérance d'horloge » ci-dessous).
- **EVOL-002, notifications (outbox) :**
  - erreur de l'agent détectée par un test existant : le `lifespan` lisait toute la configuration ;
  - tests HTTP d'AC-1 et AC-2 écrits après le code, ce qui est signalé ;
  - revue du code : 6 mineurs.
- **EVOL-003, photos des annonces :**
  - **erreur dans la revue du plan** (`formats=["MPO"]` → `KeyError`), détectée par un prototype de l'agent ;
  - mutation non détectée au début (profil ICC), d'où un test ajouté ;
  - revue du code, I1 : une connexion à la base restait prise pendant la réception, conséquence d'un ordre choisi par l'agent ; m4 : un PNG 16 bits devenait blanc ;
  - **estimation mémoire de l'ADR fausse** : 640 Mo annoncés, 1,3 Go mesurés. Nous avons décidé d'abaisser la limite à 16 Mpx pour le PNG et le WebP ;
  - un volume isolé a été recréé par erreur, puis supprimé.
- **EVOL-004, photo de profil :**
  - critique du plan, I1 : une factorisation du client par le seul chemin aurait donné à l'avatar la sémantique « annonce » ;
  - revue du code : 4 mineurs, dont 3 traités ;
  - le journal indique deux tests vérifiant un comportement déjà vrai, verts d'emblée.

**Validation des décisions des évolutions (réponse de l'équipe).** Les décisions ont été discutées et validées au fil des échanges. C'est une validation des **décisions**, pas une approbation formelle distincte de chaque ADR, qui n'est pas consignée.
- **EVOL-001 / ADR-010 :**
  - *Établi :* les règles de l'OTP figurent parmi nos décisions sur le plan v1.
  - *Déclaré par nous, non trouvé dans le journal :* validation des paramètres de l'OTP, du blocage des comptes non vérifiés, du traitement des comptes existants et des choix SMTP, ainsi que notre demande que l'approbation soit documentée.
- **EVOL-002 / ADR-011 :**
  - *Établi par le prompt du 2026-12-19 :* notifications aux deux parties, pas de rappel, outbox persistante, reprises périodiques, livraison « au moins une fois ».
  - *Déclaré par nous, non trouvé dans le journal :* acceptation des trois décisions de détail signalées avant la fusion.
- **EVOL-004 / complément de l'ADR-012 :** choix fonctionnels et compromis techniques acceptés (*déclaré par nous*).
  - *Précision tirée du journal :* l'arbitrage sur la mémoire (16 Mpx pour le PNG et le WebP, 40 Mpx pour le JPEG) a été pris **après EVOL-003**, avant le début d'EVOL-004. EVOL-004 le reprend tel quel.

**Tolérance d'horloge des jetons (réponse de l'équipe) :**
- *Établi :* des exécutions échouaient par intermittence avec l'erreur `ImmatureSignatureError` (`iat` pas encore valide). Le problème a été reproduit sur `main`, et le test relancé seul réussissait.
- *Hypothèse :* un décalage de l'horloge du conteneur sous WSL2.
  - Le journal d'EVOL-001 l'écrit comme une cause. Il s'appuie sur une observation voisine : 59 s mesurées pour un `sleep 61` pendant la vérification de bout en bout.
  - Nous considérons que cette cause **n'est pas confirmée**.
- *Décision :* aucune tolérance n'a été retenue ni implémentée. ADR-005 garde sa décision initiale, sans tolérance d'horloge.

**Analyse : le mode « séquence complète, une seule revue »** (rédigée par l'agent à partir des traces) :
- **Origine.**
  - Dès FEATURE-003, nos demandes excluaient les revues complètes répétées.
  - Pour EVOL-005, notre consigne « sans nouvelle critique générale » a d'abord conduit l'agent à ne pas lancer la revue du code. Il nous a posé la question, et nous avons demandé une revue unique, limitée au diff.
  - À partir d'EVOL-001, chaque prompt prévoit la séquence entière, avec une seule critique du plan, une seule revue du code et un arrêt seulement sur un blocage réel.
- **Avantages constatés.** Chaque évolution a été menée sur sa branche, en une séquence, jusqu'à une branche prête pour la fusion. La revue unique a quand même trouvé des problèmes importants :
  - plan : EVOL-001 C1 (tentative perdue au rollback) ; EVOL-004 I1 (sémantique « annonce » donnée à l'avatar) ;
  - code : EVOL-001 I1 (délais SMTP et frontend incompatibles) ; EVOL-003 I1 (connexion prise pendant la réception).
- **Limites constatées.**
  - La revue unique peut se tromper : la proposition MPO de la revue du plan d'EVOL-003 levait une erreur. Elle a été écartée grâce au prototype de l'agent, pas grâce à une seconde revue.
  - Ce qui sort du champ de la revue n'est pas vu. L'estimation mémoire fausse de l'ADR-012 n'a été trouvée que par notre vérification ciblée, après validation. D'où notre décision sur la limite de pixels.
  - Nos validations, moins détaillées, ne sont plus toutes consignées au moment où elles sont faites (voir ci-dessus).
- **Raison de l'arbitrage.** Pour des évolutions facultatives qui réutilisent un socle déjà éprouvé, une revue ciblée par étape suffisait à trouver les vrais problèmes. Nous avons gardé les vérifications ciblées pour les risques précis, comme la mémoire.

## 6. Architecture et décisions techniques

ADR-000 à ADR-012 dans `doc/adr/`. Celles qui révisent une décision antérieure :
- **ADR-004 :** compléments S3b, pool épuisé et `OperationalError` ;
- **ADR-009 :** révise T4 et T10 de FEATURE-001 ;
- **ADR-010 :** révise FEATURE-001 § 5 ;
- **ADR-012 :** limite de pixels et complément EVOL-004.

**Analyse** (rédigée par l'agent à partir de nos points du 2026-12-19, à relire) :
- **Séparation des services.** Le frontend n'appelle que l'API ; seul le backend accède à la base, ce que l'isolation réseau (ADR-008) rend vérifiable. Les vérifications de bout en bout l'ont contrôlé : le frontend ne résout pas `db`. Les règles métier sont donc à un seul endroit.
- **PostgreSQL et migrations versionnées.** Neuf migrations Alembic (0001 à 0009).
  - L'aller-retour est testé par pytest pour 0002 à 0005 et 0007 à 0009 ; celui de 0006 a été vérifié sur la pile isolée d'EVOL-001.
  - Chaque évolution du schéma est ainsi traçable et réversible. Les retours arrière qui perdent des données (photos) sont signalés.
- **Authentification.** JWT signé avec expiration, mots de passe en argon2 (ADR-005). La protection des routes est vérifiée côté backend : `CompteCourant`, contrôle du propriétaire, routes `/me` sans identifiant client pour la photo de profil.
- **Réutilisation progressive.**
  - Les évolutions se sont appuyées sur l'existant : client HTTP, session, CSRF et gestionnaires d'erreurs du socle, traitement d'image d'EVOL-003 repris par EVOL-004.
  - Les extractions ont été faites sans changement de comportement, sous le contrôle des tests existants.
  - La revue du plan d'EVOL-004 (I1) montre la limite : une factorisation trop mécanique aurait mélangé deux contrats.
- **Outbox (ADR-011).** La notification est écrite dans la même transaction que la réservation, puis envoyée par une tâche à part. Un échec SMTP n'annule jamais une réservation, et le bail empêche deux traitements simultanés d'une même ligne. Contrepartie acceptée : la livraison est « au moins une fois », avec des doublons possibles.

## 7. Sécurité et stratégie de tests

- **Faits tirés des traces :**
  - Mutations utilisées dès S3a pour prouver qu'un test détecte la faute. Plusieurs faux verts n'ont été trouvés que par mutation ou par revue : S3a, S3b I2 et m-b, S5 I1, FEATURE-001 I1, EVOL-003 ICC.
  - Plusieurs tests consignés comme « garde-fous verts d'emblée », c'est-à-dire non vus au rouge.
  - Fuites évitées :
    - mot de passe dans un 422 (plan F1, I1) ;
    - e-mail et haché dans une trace (F1, I2) ;
    - jeton et e-mail absents des journaux, contrôlés lors des vérifications de bout en bout consignées.
  - Exécutions de bout en bout isolées (`gearshare-verif`, puis `gearshare-evol00N`), sans toucher à `gearshare_pgdata`.
- **Limites encore ouvertes, selon les traces :**
  - FEATURE-001 m3 (concurrence des inscriptions, sans test automatique) ;
  - FEATURE-002 m3 (CRLF) ;
  - recherche sensible aux accents ;
  - échec intermittent `iat` sous WSL2, cause non confirmée, sans tolérance ajoutée ;
  - 422 « passé » reconnu provisoirement ;
  - cause du volume vide de S3a ;
  - diffusion du PDF à vérifier avant tout push public (étape 0).

**Analyse** (rédigée par l'agent à partir de nos points du 2026-12-19, à relire) :
- **Contrôles côté serveur.** Toute règle est vérifiée par le backend ; le frontend relaie sans juger (taille et type des images, propriété, compte vérifié). Une protection visuelle seule n'a jamais été comptée.
- **Isolation entre utilisateurs.** Des tests vérifient qu'un compte ne voit ni ne modifie les données d'un autre : historique, propriété des annonces et des photos, photo de profil. Des contrôles de bout en bout avec un second compte les complètent.
- **Contraintes SQL.** Les invariants sont aussi garantis en base : UNIQUE, FK, NOT NULL, CHECK, contrainte d'exclusion des créneaux. Le test de réservations simultanées (201 et 409, une seule ligne) montre que la base reste juste même quand le code est pris en défaut.
- **Frontières et erreurs.** Les cas limites ont révélé de vrais défauts :
  - NUL dans un titre → 500 ;
  - identifiant de 19 chiffres → 502 ;
  - `reservation_id` à `true` accepté ;
  - pool épuisé → 500.

  La classification des erreurs de base a été faite sur des sondes réelles. Plusieurs faux verts n'ont été trouvés que par mutation : un test vert d'emblée ne prouve rien tant qu'on ne l'a pas vu échouer sur une faute.
- **Piles isolées.** Dès l'étape 8 de FEATURE-001, les parcours de bout en bout se sont faits sur `gearshare-verif`, puis sur `gearshare-evol00N`. Ils ont validé le comportement réel sans modifier les données de travail ni supprimer `gearshare_pgdata`. Seul écart consigné : le `reviewer` a lu la base de travail (FEATURE-001).
- **Données personnelles.** Plusieurs protections ont été vérifiées :
  - aucune saisie dans les 422 ;
  - paramètres SQL masqués dans les traces ;
  - adresses et codes absents des journaux ;
  - photo de profil en `no-store`.

  Les images sont ré-encodées à partir des pixels seuls, ce qui retire l'EXIF et le GPS. C'est vérifié sur les octets servis.

## 8. Utilisation de Claude Code et des revues

- **Outillage :**
  - commandes `/bootstrap`, `/fiche`, `/plan`, `/implementer`, `/cloture`, `/demarrage`, `/retex` (`.claude/`) ;
  - sous-agent `reviewer` en lecture seule ;
  - sous-agent `web-fetch` (identité visuelle).
- **Erreurs récurrentes de l'agent, tirées des traces :**
  - **affirmation écrite avant le fait** : F2 m10 et I1 ;
  - **décompte ou trace inexacte** : S2, F1 m6, mutations F1 ;
  - **revue reformatée au lieu d'être recopiée** : F2 ; un chemin altéré dans la revue messages et navigation ;
  - **filtres de shell qui masquent un résultat** : `tail -1` en S5 et F5, `grep` en F2, code de sortie de `tail` en F1 ;
  - **image ou volume périmés** : S1, EVOL-003 ;
  - **test écrit en même temps que le code** : F4 étape 4, EVOL-002 AC-1 et AC-2 ;
  - **hypothèse non vérifiée** : hiérarchie `httpx2`, signature `TemplateResponse`, mémoire de Pillow.
- **Limites du `reviewer` :**
  - il s'est trompé lui-même une fois (MPO) ;
  - il a lu la base de travail malgré la consigne (F1) ;
  - il a laissé une connexion ouverte sur la base de test (F2).
- **Ce n'est pas une revue par un pair :** chaque revue est une critique du sous-agent, présentée comme telle.

**Analyse** (rédigée par l'agent à partir de nos points du 2026-12-19, à relire) :
- **Fiches, plans, commandes et agents spécialisés.** Les commandes `/fiche`, `/plan` et `/implementer` ont imposé la même démarche à chaque feature. Les fiches ont fait remonter les décisions métier avant le code, par exemple les questions de FEATURE-004 et FEATURE-005.
- **Tests écrits d'abord.** Voir chaque test échouer avant le code a fait ressortir les tests qui passaient pour une mauvaise raison (FEATURE-005, S3a). Les écarts à cette règle sont tracés (FEATURE-004 étape 4, EVOL-002).
- **Revues ciblées.** La critique du plan a souvent évité un défaut avant le code : F1 I1, F2 C1, EVOL-001 C1. La revue du code a trouvé ce que les tests ne couvraient pas : S4 I1, F6 I1 et I2, EVOL-003 I1. Le `reviewer` s'est aussi trompé (MPO) ; ses propositions demandent donc la même vérification que celles de l'agent.
- **Vérifier les affirmations sur les résultats réels.** Plusieurs affirmations de l'agent étaient fausses ou prématurées :
  - « testé sur le clone » écrit avant le fait ;
  - décomptes de tests ;
  - estimation mémoire de 640 Mo, alors que la mesure a donné 1,3 Go.

  Seules les sorties réelles ont tranché.
- **Contrôle humain.** Les décisions métier, les arbitrages (limite de pixels, verrou des tests, classification des erreurs) et toutes les fusions sont restés à nous.
  - Les décisions déléguées à l'agent étaient marquées comme telles et soumises à notre validation.
  - Les fois où il a décidé seul, la critique l'a relevé : `httpx2` pour le frontend en S2, règles présentées comme validées en FEATURE-001.

## 9. Enseignements

**Analyse** (rédigée par l'agent à partir de nos points du 2026-12-19, à relire) :
- **Consigner les validations au moment où elles ont lieu.** Plusieurs de nos validations (identité visuelle, détails d'EVOL-001 et d'EVOL-002) ne sont attestées que par nos déclarations après coup : la trace authentique manque.
- **Une revue par un agent ne remplace pas une revue humaine indépendante.** À partir de S4, aucune relecture humaine du code n'est documentée.
- **Lire les sorties de commandes en entier.** Des filtres (`tail -1`, `grep`, code de sortie de `tail`) ont masqué ou faussé des résultats à plusieurs reprises.
- **Protéger une base de test partagée contre les exécutions concurrentes.** Deux sessions pytest simultanées ont produit de faux échecs après FEATURE-004. Le verrou consultatif (`c6f12ac`) l'empêche désormais.
- **Faire les contrôles de bout en bout sur des piles isolées.** Ils ont permis des essais destructifs (migrations aller-retour, arrêt de Mailpit) sans risque pour les données de travail.
- **Éviter les cycles de perfectionnement sans valeur fonctionnelle.** Les secondes revues et les corrections de mineurs du socle ont coûté beaucoup d'itérations. Elles ont trouvé de vrais faux verts (S3a, S3b), mais nous avons ensuite limité les revues à une par plan et une par code, en ne traitant que les vrais problèmes.
