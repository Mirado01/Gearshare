# Critique de la fiche FEATURE-001 et du plan PLAN-FEATURE-001 par le sous-agent `reviewer`

- **Date :** 2026-12-17.
- **Objet :** `doc/features/FEATURE-001-gerer-son-compte.md` (fiche validée par nous, critères révisés par l'agent) et `doc/implementation-plans/PLAN-FEATURE-001-gerer-son-compte.md` (première version, avant cette critique).
- **Nature :** critique automatisée par le sous-agent `reviewer` (lecture seule, conteneurs jetables), lancée par l'agent. Ce n'est pas une revue par un pair ; notre relecture et nos décisions suivent.
- Le texte ci-dessous est **recopié tel quel**, sans reformulation. Les suites données sont à la fin.

---

# Revue du plan PLAN-FEATURE-001 et de la fiche FEATURE-001 (reviewer, 2026-12-17)

## Résumé

La fiche est claire et ses AC sont presque tous vérifiables. Le plan est bien ordonné, du bas vers le haut, et réutilise le socle S5 sans le réimplémenter. Je n'ai trouvé aucun défaut critique. Sept points importants doivent cependant être corrigés avant la validation. Trois d'entre eux sont des techniques fausses, que j'ai constatées par exécution :
- T6 : `hide_input_in_errors` ne retire pas le mot de passe d'un 422 FastAPI ;
- étape 2 : une fixture `session` construite sur `session_scope` casse le test du doublon ;
- T2 : le service ne peut pas intercepter `IntegrityError` sans importer SQLAlchemy, ce que le plan interdit lui-même.

Deux autres sont des trous par rapport à CLAUDE.md ou à la cohérence de la fiche : une base injoignable donne 500 sur les nouvelles routes, et le 409 de l'inscription révèle quelles adresses ont un compte.

## Ce que j'ai exécuté et ce que j'ai seulement lu

**Exécuté.** Tout a tourné dans des conteneurs jetables (`docker run --rm`). Je n'ai fait aucune commande sur le projet Compose `gearshare` et je n'ai touché ni sa base ni ses volumes. Les scripts sont dans `/tmp/claude-1000/s/603691637465/scratchpad/r1/`.

1. **Image `gearshare-backend:latest`, `--network none`, FastAPI 0.168.1 et Starlette 1.10.0, avertissements en erreur.**
   - `HTTPBearer(auto_error=False)` :
     - en-tête absent, `Basic abc`, `Bearer ` et `Bearer` donnent tous `None`, donc 401 avec `WWW-Authenticate: Bearer` ;
     - `bearer xyz` est accepté (le schéma est insensible à la casse).
   - Une sous-dépendance ordinaire (`get_current_user`) peut utiliser `Depends(get_db, scope="function")` : aucune erreur de portée.
   - Gestionnaire global d'une exception métier avec `TestClient` : 500 avec le corps fixe, et `get_db` passe bien par le rollback.
   - `GET` sur une route déclarée en `POST` seulement : 405.
   - Corps des 422 avec `ConfigDict(hide_input_in_errors=True)` : voir I1.
2. **PostgreSQL 17.12 jetable (`postgres:17`, réseau jetable `gsrev-tmp`, supprimé ensuite) et image backend (SQLAlchemy 2.0.59, psycopg 3.3.10).**
   - Une violation de l'index unique sur `lower(email)` donne `UniqueViolation`, `diag.constraint_name == "uq_users_email_lower"`, sqlstate 23505. T1 et T2 sont donc faisables.
   - `commit()` après un `flush()` en échec lève `PendingRollbackError`. Avec `begin_nested()`, le même cas laisse la session utilisable et le `commit()` réussit.
   - Une violation `NOT NULL` donne `NotNullViolation`, avec `constraint_name = None`.
   - `lower('ÉCOLE')` donne `école` (base en `en_US.utf8`).
   - `EXPLAIN` : la recherche `lower(email) = lower(:x)` utilise bien l'index.
3. **Images backend et frontend :** ni `email_validator` ni `python_multipart` ne sont installés aujourd'hui (attendu).

**Seulement lu.**
- La fiche et le plan.
- Le socle : `backend/app/security/passwords.py` et `tokens.py`, `backend/app/db.py`, `backend/app/main.py`, `backend/app/models/__init__.py`, `backend/alembic/env.py`, `backend/alembic/versions/0001_baseline.py`, `backend/tests/conftest.py`, `backend/tests/test_migrations.py` et `test_architecture.py`, `frontend/app/main.py`, `api_client.py` et `config.py`, `frontend/tests/conftest.py`, `docker-compose.yml`, `.env.example`.
- La revue PR S5, point m7.
- Le PDF du cours, p. 10, 11, 14 et 17 (extraction texte).

Je n'ai pas exécuté le comportement de `Form(...)` ni celui d'`email-validator`, faute de dépendances installées. Ces points sont signalés « lu, non exécuté ».

## Défauts

### Critique

Aucun.

### Important

**I1 — T6 : `hide_input_in_errors` ne protège pas le corps d'un 422.**
- **Où :** `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-001-gerer-son-compte.md`, ligne 29 (T6). Fiche, AC-3 (ligne 59).
- **Problème :** cette option ne change que l'affichage textuel de `ValidationError`. FastAPI construit le 422 à partir de `errors()`, qui garde le champ `input`. Constaté par exécution :
  ```
  {"detail":[{"type":"string_too_short","loc":["body","password"],...,"input":"court12",...}]}
  {"detail":[{"type":"missing","loc":["body","email"],...,"input":{"password":"secret-tres-long"}}]}
  ```
  Le mot de passe est renvoyé tel quel. Si l'e-mail manque, c'est même tout le corps qui revient. Le test prévu attraperait l'erreur, mais la technique du plan ne fonctionne pas.
- **Correction proposée :** ajouter un gestionnaire `RequestValidationError` dans `app/main.py`. Il renvoie 422 avec `loc`, `type` et `msg`, sans `input` ni `ctx`. Il s'applique à toutes les routes : inscription et connexion. Le test AC-3 doit couvrir trois cas :
  - mot de passe trop court ;
  - e-mail absent, mot de passe présent ;
  - JSON tronqué.

  Le même contrôle doit exister à la connexion (AC-5, 422). Retirer `hide_input_in_errors` du plan, ou le garder seulement comme complément explicite.

**I2 — T2 : la traduction `IntegrityError` → `EmailDejaUtilise` contredit la règle « le service ne connaît pas SQL ».**
- **Où :** plan, ligne 25 (T2), ligne 70 (étape 2) et ligne 81 (vérification : « aucun `fastapi` ni `sqlalchemy` importé dans `app/services/` ») ; fiche § 6.2, ligne 151.
- **Problème :** pour lire `erreur.orig.diag.constraint_name`, il faut intercepter `sqlalchemy.exc.IntegrityError`. Si cette lecture est faite dans le service, comme le dit la fiche, le `grep` de l'étape 2 échoue et la règle des couches de CLAUDE.md n'est pas respectée.
- **Correction proposée :** faire la traduction dans le repository. `creer()` intercepte `IntegrityError`, compare `constraint_name` à `uq_users_email_lower`, puis lève une exception neutre (par exemple `EmailDejaPris`, définie hors SQLAlchemy) ; toute autre erreur est relancée. Le service traduit cette exception en `EmailDejaUtilise`, ou la réutilise. Il faut le préciser dans T2 et dans la fiche § 6.2, et ajouter un test d'architecture : aucun import de `sqlalchemy` ni de `fastapi` dans `app/services/` (par `ast`, comme `test_architecture.py`).

**I3 — Étape 2 : la fixture `session` construite sur `session_scope` fait échouer le test du doublon.**
- **Où :** plan, ligne 69 (« fixture `session` : session de test par `session_scope` ») et ligne 73 (`test_inscrire_email_deja_utilise_sans_casse`).
- **Problème :** après un `flush()` en échec, la transaction est annulée et la session est inutilisable. Le `commit()` de `session_scope` au démontage lève alors `PendingRollbackError` (constaté sur PostgreSQL 17). Le test passerait, puis échouerait au démontage. Le premier compte, inséré dans la même session, est lui aussi perdu. Le même risque existe dans l'API si un router renvoie une réponse au lieu de lever une `HTTPException` : le `commit()` de `get_db` donnerait 500.
- **Correction proposée (au choix, à écrire dans le plan) :**
  - a) le repository encadre `add` et `flush` par `with session.begin_nested():`. Seule l'insertion fautive est annulée, la session reste utilisable et le `commit()` réussit (constaté). C'est ma préférence : la règle du `flush()` d'ADR-004 n'est pas touchée ;
  - b) le test crée le premier compte dans une session déjà validée, puis la fixture fait un `rollback` au lieu d'un `commit` pour ce cas.

  Dans les deux cas, il faut une phrase dans T4 : les exceptions métier sont toujours **levées** (`raise HTTPException`), jamais renvoyées sous forme de réponse.

**I4 — Formulaires du frontend : `Form(...)` obligatoire donne 422 avant la vérification CSRF, et valide à la place de l'API.**
- **Où :** plan, lignes 32-33 (T9, T10) ; fiche, AC-10 (lignes 94-97).
- **Problème (lu, non exécuté) :** si `email`, `password` ou `csrf` sont déclarés `Form(...)` sans valeur par défaut, FastAPI renvoie 422 dès qu'un champ manque. Un `POST` sans jeton anti-CSRF et sans mot de passe donnerait alors 422 au lieu du 403 attendu par AC-10. Le frontend ferait aussi une validation qui revient à l'API (T10).
- **Correction proposée :** déclarer tous les champs avec `Form("")`. Vérifier le CSRF en premier, dans une dépendance ou au début de la route, puis transmettre les valeurs brutes à l'API. Ajouter au test AC-10 un cas « jeton absent et autres champs absents » qui attend 403.

**I5 — Base injoignable pendant `POST /users`, `POST /auth/login` ou `GET /users/me` : 500, contraire à CLAUDE.md.**
- **Où :** plan, T4 (ligne 27) et étape 3 (lignes 83-101) ; fiche, tableau de l'API (lignes 42-46). CLAUDE.md : « Jamais de 500 […] pour une dépendance indisponible ».
- **Problème :** seul `/health` traite l'indisponibilité de la base (S3b). Sur les nouvelles routes, une `OperationalError` n'est pas interceptée et donne 500. Aucun AC ni aucun test ne couvre ce cas. Côté frontend, T12 transformerait la 500 en 502, alors qu'il s'agit d'une indisponibilité.
- **Correction proposée :** ajouter un gestionnaire global `OperationalError` qui renvoie 503 avec un corps fixe, sans détail, et une ligne de journal sans URL ni mot de passe. Ajouter un test qui remplace `get_db` par une session sur `engine_injoignable` (fixture existante) : `POST /auth/login` doit répondre 503. Côté frontend, un 503 de l'API affiche la page 503 de S4, pas la 502 de T12. Ajouter enfin une ligne au tableau de la fiche, ou un AC, et le faire valider par nous.

**I6 — La fiche se contredit : AC-5 cache l'existence d'un compte, AC-2 la révèle.**
- **Où :** fiche, AC-2 (lignes 52-55), AC-5 (ligne 67) et F1-R2 (ligne 163) ; plan, T3 (ligne 26).
- **Problème :** AC-5 et T3 (haché factice, test espion) cherchent à ne pas révéler si une adresse a un compte. Pourtant `POST /users` répond 409 pour une adresse déjà utilisée, ce qui donne la même information sans effort. T3 ajoute du code et un test pour une protection que l'inscription contourne. C'est une décision de sécurité ; ce n'est pas à l'agent de la trancher.
- **Correction proposée :** présenter l'alternative à l'équipe :
  - a) accepter que l'inscription révèle les adresses (limite documentée dans la fiche et ADR-007), et garder ou retirer T3 en connaissance de cause ;
  - b) ne rien révéler du tout. Cela demanderait une vérification de l'adresse par courriel, hors périmètre.

  L'option a) est la seule réaliste pour le MVP, mais il faut l'écrire.

**I7 — Fiche : les ajouts de l'agent aux AC peuvent passer pour des décisions validées.**
- **Où :** fiche, ligne 3 (statut), lignes 204-209 (« points de cohérence relevés par l'agent ») et AC-10 à AC-14.
- **Problème :** l'équipe a validé O1, O2, O3 et Q1 à Q5. Plusieurs règles viennent pourtant de l'agent :
  - CSRF aussi sur la connexion ;
  - `GET /deconnexion` → 405 ;
  - le frontend relaie 401, 409 et 422 dans la page ;
  - `WWW-Authenticate` sur l'échec de connexion ;
  - redirection 303 vers `/connexion?inscrit=1`.

  Le statut dit « périmètre et décisions validés », puis « critères revus par l'agent », sans dire que ces révisions attendent notre validation. Un lecteur peut croire tout validé (CLAUDE.md, « Distingue clairement les propositions de l'agent des décisions validées »).
- **Correction proposée :** compléter le statut, par exemple « critères révisés par l'agent le 2026-12-17, à valider avec le plan ». Marquer en ligne, par « (proposition de l'agent) », chaque règle qui ne découle pas directement de O1-O3 ou de Q1-Q5.

### Mineur

**m1 — Une page HTML renvoyée en 401 sans `WWW-Authenticate`.**
- **Où :** fiche, AC-12 (ligne 105).
- **Problème :** RFC 9110, § 15.5.2 : une réponse 401 doit porter `WWW-Authenticate`. Le frontend n'utilise pas l'authentification HTTP.
- **Correction proposée :** soit réafficher la page avec 200 (ou 400), soit ajouter un en-tête `WWW-Authenticate` qui ne déclenche pas de boîte de dialogue dans le navigateur. Décider et l'écrire dans le plan.

**m2 — Analyse de `sub` trop permissive.**
- **Où :** plan, T5 (ligne 28).
- **Problème :** `int()` accepte `"+1"`, `" 1"`, `"1_0"` et des chiffres non ASCII (`"１"`). Une valeur au-delà de BIGINT ferait échouer la requête SQL (`DataError`, donc 500). Le risque est faible, car il faut un jeton signé, mais la règle écrite (« entier positif → sinon 401 ») ne serait pas tenue.
- **Correction proposée :** accepter seulement `^[1-9][0-9]{0,18}$` (ASCII) et borner à la valeur maximale de BIGINT. Ajouter un cas `"１"` ou `"+1"` au test AC-9.

**m3 — AC-4 : le contenu du jeton n'est pas vérifié en entier.**
- **Où :** plan, ligne 93.
- **Problème :** le test ne vérifie que `sub`, alors qu'AC-4 dit « ne contient que `sub`, `iat`, `exp` ».
- **Correction proposée :** vérifier que `set(charge) == {"sub", "iat", "exp"}`.

**m4 — Cas d'AC sans assertion ou sans test.**
- **Où :** plan, § 5 (lignes 166-182).
- **Problème :**
  - AC-3 « aucun compte créé » : aucun comptage en base ;
  - AC-11 « la page de connexion affiche une confirmation » : aucun test de `GET /connexion?inscrit=1`, ni d'une autre valeur ;
  - AC-14 « la page de profil redirige ensuite vers la connexion » : seulement vérifié par `curl` ;
  - backend injoignable sur les `POST` d'inscription et de connexion : aucun test, seul le profil est couvert.
- **Correction proposée :** ajouter ces quatre assertions ou tests. Pour AC-14, `TestClient` conserve ses cookies d'une requête à l'autre.

**m5 — AC-15 : la migration est mal couverte.**
- **Où :** plan, étape 1 (lignes 57-62).
- **Problème :**
  - seul `password_hash NOT NULL` est testé, alors que la fiche dit « `NOT NULL` partout » ;
  - le test existant défait toutes les migrations (`downgrade base`), et non une seule révision comme le dit l'AC ;
  - rien ne vérifie que le modèle et la migration écrite à la main décrivent le même schéma.
- **Correction proposée :** ajouter un test par inspection (`nullable is False` pour chaque colonne) et aligner le texte de l'AC sur le test, ou l'inverse. Une comparaison modèle/migration (`alembic.autogenerate.compare_metadata`) serait utile, mais Alembic peut émettre un avertissement sur les index d'expression, ce qui ferait échouer la suite sous `filterwarnings = error`. À essayer, et ne garder que si c'est propre.

**m6 — T7 : remise à zéro de la base.**
- **Où :** plan, ligne 30.
- **Problème :**
  - en `autouse`, la fixture impose une base joignable à tous les tests, y compris les tests purement unitaires (`test_passwords`, `test_config`, `test_db_guard`) ;
  - si une session de test reste ouverte, `TRUNCATE` (verrou exclusif) attend indéfiniment ;
  - si `test_migrations_aller_retour` échoue sans revenir à la tête, `TRUNCATE` échoue sur une table absente et masque la vraie cause.
- **Correction proposée :**
  - soit garder `autouse`, mais déclarer la fixture en premier pour qu'elle soit démontée en dernier ;
  - soit la faire dépendre des fixtures qui touchent la base (`client`, `session`) ;
  - mettre les noms de tables entre guillemets avec `engine.dialect.identifier_preparer.quote` ;
  - ignorer les tables absentes.

**m7 — `COOKIE_SECURE` dans les tests et sur le poste de travail.**
- **Où :** plan, T8 (ligne 31), étape 4 (ligne 110) et § 7 (ligne 197).
- **Problème :**
  - `docker compose run frontend pytest` transmet `COOKIE_SECURE` lu dans `.env`. `test_cookie_secure_vrai_par_defaut` dépendrait alors du `.env` du poste ;
  - le `.env` du projet de travail n'a pas cette variable : la pile de travail passera en `Secure=true` ;
  - l'affirmation « connexion impossible en HTTP local » n'est pas vérifiée. Plusieurs navigateurs et curl traitent `localhost` comme un contexte sûr.
- **Correction proposée :**
  - fixer `COOKIE_SECURE` dans `pytest_configure` du frontend, comme `JWT_SECRET` côté backend, et utiliser `monkeypatch.delenv` dans le test du défaut ;
  - avant l'étape 8, prévoir l'ajout de `COOKIE_SECURE=false` au `.env` de travail (action humaine, `.env` non versionné) ;
  - reformuler le risque en « à vérifier ».

**m8 — T3 : test espion couplé à l'implémentation.**
- **Où :** plan, ligne 77.
- **Problème :** compter les appels à `verify_password` décrit l'implémentation plus que le comportement.
- **Correction proposée :** si T3 est gardé (voir I6), l'espion doit déléguer à la vraie fonction (`wraps`), et le plan doit dire que ce test est structurel. Ne pas en faire la preuve d'AC-5.

**m9 — Étape 3 trop grosse.**
- **Où :** plan, lignes 83-101.
- **Problème :** l'étape regroupe une nouvelle dépendance, quatre schémas, `get_current_user`, deux routers, un gestionnaire global, des fixtures et onze tests.
- **Correction proposée :** la découper :
  - 3a : `POST /users` et `POST /auth/login`, gestionnaires `HacheIllisible`, 422 et 503 ;
  - 3b : `get_current_user` et `GET /users/me`.

  Chaque étape laisse l'application fonctionnelle.

**m10 — Collision de noms entre « décision T3 » de S5 et T3 du plan.**
- **Où :** fiche, § 6.1, ligne 140 (« `HacheIllisible` → 500 (Q5, décision T3) ») ; plan, ligne 26 (T3, haché factice).
- **Correction proposée :** écrire « décision T3 de S5 », ou « S5-T3 ».

**m11 — Message affiché après un 422 de l'API.**
- **Où :** fiche, AC-11 (ligne 101) ; plan, T10.
- **Problème :** le plan ne dit pas d'où vient le « message compréhensible ». Écrire « 8 à 128 caractères » en dur dans le frontend recopierait une règle métier.
- **Correction proposée :** décider entre un message générique fixe et le relais du `msg` de l'API (après I1, `msg` ne contient plus la saisie). L'écrire dans T10.

**m12 — CSRF : le jeton anti-CSRF n'est pas renouvelé à la connexion ni à la déconnexion.**
- **Où :** plan, T9 (ligne 32).
- **Problème :** c'est la pratique recommandée pour la double soumission non signée, et elle ne coûte presque rien.
- **Correction proposée :** renouveler le cookie `gearshare_csrf` lors de la redirection 303 qui suit la connexion et la déconnexion. Proposition facultative.

**m13 — Matrice d'autorisation absente (cours, séance 5, § 6.5, p. 11 : « chaque ligne doit devenir un test »).**
- **Où :** plan, étape 7 (`doc/user-flows/gerer-son-compte.md`).
- **Correction proposée :** ajouter un tableau visiteur / connecté × route × statut attendu, chaque ligne renvoyant à son test. Le contenu existe déjà, mais il est dispersé.

**m14 — email-validator : comportements à vérifier après installation (lu, non exécuté).**
- **Où :** plan, T1 et T6.
- **Problème :** à ma connaissance, et à confirmer :
  - les domaines à usage spécial (`.test`, `.local`, `localhost`) sont refusés ;
  - `EmailStr` accepte la forme « Nom <adresse> » et n'en garde que l'adresse ;
  - la longueur maximale (254) est inférieure à `VARCHAR(320)`.
- **Correction proposée :** utiliser des domaines ordinaires dans les tests (`exemple.org`). Ajouter un cas « Nom <a@exemple.org> » si nous voulons le refuser. Noter la cohérence des longueurs.

## Points positifs

- **Unicité sans casse.** Elle est garantie par PostgreSQL seul (T1), au même endroit pour l'unicité et la recherche. Le refus de comparer `str.lower()` et `lower()` est bien argumenté. J'ai vérifié que l'index est utilisé et que `constraint_name` est exploitable.
- **Pas de lecture préalable (T2).** Le chemin du doublon séquentiel est le même que celui de la course entre deux inscriptions (piège n° 51, p. 14). Le test séquentiel couvre donc bien la voie de concurrence.
- **Primitives S5 réutilisées.** `HacheIllisible`, `InvalidAccessToken`, `create_access_token(str(id))` sont utilisés sans réimplémentation. `password_hash NOT NULL` règle le m7 de la revue S5.
- **`get_current_user` correct sur les cas limites.** Avec `HTTPBearer(auto_error=False)`, le comportement est vérifié : 401 et `WWW-Authenticate` pour un en-tête absent, `Basic`, ou `Bearer` vide.
- **Cas du « piège majeur » (p. 11) bien couverts.** Jeton absent, expiré, altéré, signé par une autre clé, malformé, compte absent, deux comptes A et B.
- **Le profil passe seulement par `/users/me`.** L'absence de 403 dans l'API est donc justifiée honnêtement, sans 403 artificiel.
- **Migration prudente.** Migration écrite à la main ; `downgrade` reconnu destructif ; point d'arrêt prévu avant la base de travail.
- **Choix techniques bien présentés.** Ils sont regroupés en § 2, signalés comme propositions de l'agent, avec les options écartées.
- **Étape 8 sûre.** Elle reprend la variante a1 (projet `gearshare-verif`, jamais `gearshare`).

## Verdict

**Plan non prêt à valider en l'état : à corriger, sans refonte.**

- **Avant validation :**
  - corriger I1 à I4, qui sont des techniques fausses ou contradictoires, constatées ou lues ;
  - ajouter I5 (décision et tests) ;
  - nous soumettre I6 et I7 (décision de sécurité et traçabilité).
- **Après :** les points mineurs peuvent être traités pendant l'implémentation. Il faut tracer leur traitement dans le plan (§ 8) et dans la revue.

Fichiers relus :
- `/home/mirado/Projets/GearShare/doc/features/FEATURE-001-gerer-son-compte.md`
- `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-FEATURE-001-gerer-son-compte.md`

Scripts de vérification jetables : `/tmp/claude-1000/s/603691637465/scratchpad/r1/t1.py`, `/tmp/claude-1000/s/603691637465/scratchpad/r1/t2.py`, `/tmp/claude-1000/s/603691637465/scratchpad/r1/t3.py`.

---

## Suites données (par l'agent, le 2026-12-17)

Toutes les remarques ont été retenues ; aucune n'est écartée. Trois d'entre elles demandent **notre décision** avant validation du plan : I5, I6 et I7.

| Point | Suite | Où |
|---|---|---|
| I1 | Retenu : gestionnaire `RequestValidationError` (422 sans `input` ni `ctx`) ; `hide_input_in_errors` retiré ; trois cas testés à l'inscription et à la connexion | Plan T6, étape 3a |
| I2 | Retenu : le repository traduit l'`IntegrityError` de `uq_users_email_lower` en `EmailDejaPris` (exception neutre) ; le service la traduit en `EmailDejaUtilise` ; test d'architecture par `ast` | Plan T2, étape 2 ; fiche § 6.2 |
| I3 | Retenu, option a : `session.begin_nested()` autour de `add` + `flush` ; phrase « exceptions toujours levées » dans T4 | Plan T2, T4, étape 2 |
| I4 | Retenu : tous les champs en `Form("")`, CSRF vérifié en premier ; cas « jeton et champs absents » → 403 | Plan T9, T10, étape 5 |
| I5 | Retenu, **à valider par nous** : gestionnaire `OperationalError` → 503 corps fixe ; **AC-16 proposé** ; côté frontend, 503 de l'API → page 503 de S4 | Fiche AC-16 ; plan T4, T12, étapes 3a, 5, 6 |
| I6 | **Décision demandée** : l'inscription révèle les adresses (409). Proposition de l'agent : accepter la limite (option a) et **retirer T3** (haché factice), devenu sans objet. En attendant, T3 est marqué « en attente » | Fiche AC-2, AC-5, F1-R2 ; plan T3 |
| I7 | Retenu : statut de la fiche complété ; règles ajoutées par l'agent marquées « (proposition de l'agent) » | Fiche, statut et AC-5, AC-10 à AC-14 |
| m1 | Retenu : la page de connexion refusée est réaffichée avec **400**, pas 401 (proposition de l'agent) | Fiche AC-12 ; plan T12, étape 5 |
| m2 | Retenu : `sub` accepté seulement s'il correspond à `^[1-9][0-9]{0,18}$` et ne dépasse pas la valeur maximale de BIGINT ; cas `"+1"` et `"１"` | Plan T5, étape 3b |
| m3 | Retenu : `set(charge) == {"sub", "iat", "exp"}` | Plan étape 3a |
| m4 | Retenu : comptage en base (AC-3), test de `GET /connexion?inscrit=1`, test de la chaîne déconnexion → profil (AC-14), tests 503 sur les `POST` du frontend | Plan étapes 3a, 5, 6 |
| m5 | Retenu : test d'inspection `nullable is False` ; AC-15 aligné (retour à `0001`) ; comparaison modèle/migration essayée, gardée seulement sans avertissement | Fiche AC-15 ; plan étape 1 |
| m6 | Retenu : fixture `base_vide` non `autouse`, dont dépendent `client` et `session` ; noms quotés ; tables absentes ignorées | Plan T7, étape 1 |
| m7 | Retenu : `COOKIE_SECURE` fixée dans `pytest_configure` du frontend ; ajout de `COOKIE_SECURE=false` au `.env` de travail par nous avant les vérifications manuelles ; risque reformulé « à vérifier » | Plan T8, étape 4, § 3, § 8 |
| m8 | Retenu si T3 est gardé (I6) : espion qui délègue, test déclaré structurel | Plan T3, § 3 |
| m9 | Retenu : étape 3 découpée en 3a et 3b | Plan § 5 (étapes 3a et 3b) |
| m10 | Retenu : « décision S5-T3 » | Fiche § 6.1 |
| m11 | Retenu : message générique fixe par statut (aucune règle recopiée) | Plan T10 |
| m12 | Retenu (facultatif, proposition de l'agent) : jeton anti-CSRF renouvelé à la connexion et à la déconnexion | Plan T9 |
| m13 | Retenu : matrice visiteur / connecté × route × statut, chaque ligne reliée à un test | Plan § 5 bis ; étape 7 |
| m14 | Retenu : domaines ordinaires dans les tests ; cas « Nom <a@exemple.org> » → 422 ; colonne `VARCHAR(254)`, alignée sur la limite d'`email-validator` (à confirmer à l'installation) | Plan T1, T6, étapes 1 et 3a |

**Décisions de l'équipe du 2026-12-17 sur les points en attente :**
- **I5 :** AC-16 ajouté (base indisponible → 503 sur `/users`, `/auth/login` et `/users/me`).
- **I6 :** option a. La limite du 409 est acceptée et documentée ; la protection du temps de réponse (T3) est retirée ; pas de vérification par e-mail dans cette fonctionnalité. m8 devient sans objet.
- **I7 :** les cinq règles proposées par l'agent sont validées (CSRF à la connexion ; `GET /deconnexion` → 405 ; page en 400 et API en 401 après un échec de connexion ; `/connexion?inscrit=1` ; renouvellement du jeton anti-CSRF).
- **Plan validé** par nous le 2026-12-17. `COOKIE_SECURE=false` autorisé dans le `.env` local, jamais commité.
