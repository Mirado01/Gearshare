# Critique de la fiche et du plan SOCLE-S5 par le sous-agent `reviewer`

- **Date :** 2026-12-16.
- **Objet :** [SOCLE-S5](../features/SOCLE-S5-primitives-securite.md) et [PLAN-SOCLE-S5](../implementation-plans/PLAN-SOCLE-S5-primitives-securite.md), versions initiales non suivies.
- **Nature :** critique automatisée par le sous-agent `reviewer` (lecture seule), demandée par l'agent à notre demande. Ce n'est pas une revue par un pair.
- Le texte ci-dessous est **recopié tel quel**, sans reformulation. Les suites données sont à la fin.

---

# Revue critique de la fiche et du plan SOCLE-S5 (avant implémentation)

Relecteur : sous-agent `reviewer`, le 2026-12-16. Je n'ai modifié aucun fichier du dépôt et je n'ai touché à aucun conteneur ni volume du projet `gearshare`. Mes sondes ont tourné dans des conteneurs jetables lancés avec `--rm`, et leurs scripts sont dans `/tmp/claude-1000/s/908866666908/scratchpad/s5probe/`.

Fichiers relus :
- `/home/mirado/Projets/GearShare/doc/features/SOCLE-S5-primitives-securite.md`
- `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-SOCLE-S5-primitives-securite.md`

## En bref

La fiche et le plan respectent le périmètre. Les AC sont repris mot pour mot de SOCLE-001 et ADR-002 est respecté. Les points délicats sont identifiés : `alg: none`, l'avertissement de PyJWT sous `filterwarnings = error`, le `.env` local et la vérification non destructive. En revanche, plusieurs affirmations techniques sont imprécises ou fausses, et une sonde les a contredites. Certains tests prévus peuvent passer pour une mauvaise raison. Le choix S5-D4 a), tel qu'il est écrit, comporte un risque réel de `down -v` sur le projet de travail. Je ne relève aucun défaut critique au sens strict, mais neuf points importants doivent être corrigés avant l'étape 1.

## Ce que j'ai vérifié par exécution

**1. Bibliothèques, versions et comportement.** J'ai lancé :

```
docker run --rm -u root --entrypoint sh -v <scratchpad>/s5probe:/probe:ro gearshare-backend:latest \
  -c "pip install -q argon2-cffi PyJWT; pip check; python -I /probe/probe.py; python -I /probe/probe_settings.py"
```

Sorties réelles (extraits) :

- **Versions :** `PyJWT 2.15.1 | argon2-cffi 25.1.0 | pydantic 2.14.4 | pydantic-settings 2.16.4`, et `pip check` répond `No broken requirements found.`
- **argon2, paramètres et durée :**
  - `argon2 params t,m,p: 3 65536 4` ;
  - `hash time 0.131s $argon2id$v=19$m=65536,t=3,p=4` ;
  - `salt differs: True`.
- **argon2, exceptions de `verify` :**
  - `verify 'pas-un-hache' -> InvalidHashError` ;
  - `verify '$argon2id$v=19$m=65536,t=3,p=4$abc$def' -> VerificationError` ;
  - `verify '$argon2id$v=19$m=1,t=3,p=4$…' -> VerificationError` ;
  - `mismatch -> VerifyMismatchError VerificationError`. `VerifyMismatchError` est donc une sous-classe de `VerificationError`.
- **PyJWT, longueur de clé :**
  - `encode key len 31 bytes 31 -> InsecureKeyLengthWarning The HMAC key is 31 bytes long, which is below the minimum recommended length of 32 bytes for SHA256.` Sous le filtre `error`, l'avertissement devient une exception.
  - `decode short key -> InsecureKeyLengthWarning …` : le décodage est concerné aussi.
  - `encode key len 16 bytes 32 -> no warning` : 16 « é » font 32 octets. Le seuil porte donc sur les **octets**.
- **PyJWT, jetons refusés :**
  - `expired -1s: ExpiredSignatureError` ;
  - `exp == now (int): ExpiredSignatureError` ;
  - `altered middle: InvalidSignatureError` ;
  - `last char I -> J : DecodeError (PyJWTError=True): Invalid crypto padding` ;
  - `altered payload: InvalidSignatureError` ;
  - `other key: InvalidSignatureError` ;
  - `'pas.un.jeton' : DecodeError` ;
  - `'sansaucunpoint' : DecodeError: Not enough segments` ;
  - `None : DecodeError: Invalid token type`.
- **PyJWT, `alg: none` :**
  - `jwt.encode(payload, None, algorithm="none")` fonctionne et produit `eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJ….` ;
  - au décodage : `InvalidAlgorithmError … The specified alg value is not allowed` ;
  - un jeton `HS512` est refusé de la même façon.
- **PyJWT, claims :**
  - `no exp WITHOUT require: OK {'sub': '1'}` : sans `require`, un jeton sans `exp` est accepté ;
  - avec `require` : `MissingRequiredClaimError` pour `sub` et pour `exp` ;
  - `encode sub int OK -> InvalidSubjectError (PyJWTError=True): Subject must be a string` : l'encodage accepte un entier, le décodage le refuse ;
  - `sub empty: OK {'sub': '', …}` : un sujet vide est accepté ;
  - `iat future +1h: ImmatureSignatureError` ;
  - toutes ces erreurs sont des `PyJWTError`.
- **pydantic-settings, `SecretStr` avec `Field(min_length=32)` :**
  - absente : `('missing', ('JWT_SECRET',), None)` ;
  - courte : `('too_short', ('JWT_SECRET',), {'field_type': 'Value', 'min_length': 32, 'actual_length': 12})` ;
  - `str(e) contains value? True | input in errors(): ['court-temoin']` : la valeur refusée apparaît dans `str(ValidationError)` et dans `errors()[i]["input"]` ;
  - `' '*32 -> OK` : 32 espaces sont acceptés ;
  - `repr` : `SecretStr('**********')`.
- **`JWT_EXPIRE_MINUTES` (`Field(gt=0)`) :** `0` et `-5` donnent `greater_than`, `abc` donne `int_parsing`.

**2. Masquage de la valeur.** Script `probe_hide.py`, même image :

- `hide_input: value in str? False | errors input: ['court-temoin']` : `hide_input_in_errors=True` masque la valeur dans `str(e)`, mais pas dans `errors()` ;
- `lowercase env read: jwt_secret=SecretStr('**********')` : la variable est aussi lue en minuscules.

**3. Interpolation Compose avec `${JWT_SECRET:?…}`.** Fichier jetable dans `<scratchpad>/s5probe/cmp`, projet `-p s5probe` :

- `docker compose config` répond `required variable JWT_SECRET is missing a value: Variable JWT_SECRET manquante` ;
- `ps` et `down --dry-run` ne sont **pas** bloqués. Mon hypothèse contraire est donc fausse et je ne la retiens pas.

**4. `pytest-cov` sous `filterwarnings = error`.** Côté frontend seulement, avec :

```
docker run --rm -u root --entrypoint sh gearshare-frontend:latest \
  -c "pip install pytest-cov; cd /app && pytest -q --cov=app -p no:cacheprovider"
```

Sortie : `pytest-cov 7.1.0`, `coverage 7.18.0`, `TOTAL 88 3 97%`, `35 passed in 0.92s`. Le backend n'a **pas** été essayé, car sa suite a besoin de la base.

**5. État du poste.**
- `docker compose ls` répond `gearshare running(3) /home/mirado/Projets/GearShare/docker-compose.yml`. Le projet de travail s'appelle donc `gearshare`.
- `grep -c JWT .env` répond `0`.
- Il n'y a ni `.github` ni script de CI à la racine.

## Ce que je n'ai fait que lire

- CLAUDE.md, le cahier des charges, SOCLE-001 (AC, § 5 et § 7), PLAN-SOCLE-001 (section S5), ADR-002, ADR-004 (note de numérotation) et le plan S4 (report d'AC-1).
- La revue du plan S4, point m7.
- `config.py`, `check_config.py`, `test_config.py`, `conftest.py`, `pytest.ini`, les fichiers `requirements*.txt`, `docker-compose.yml`, `.env.example`, `entrypoint.sh`, `alembic/env.py` (qui appelle `get_settings()`), `db.py` et le runbook.
- Le texte du cours, aux pages 6, 9, 10 et dans le cadrage. Les références de pages de la fiche sont cohérentes avec les pieds de page du texte extrait.

Je n'ai exécuté ni la suite du backend, ni `pytest-cov` côté backend, ni aucune commande sur le projet `gearshare`.

## Défauts

### Critique

Aucun.

### Important

**I1 — S5-D4 a) : risque de `down -v` sur le projet de travail par collision de nom.**
- **Emplacement :** fiche § 7 S5-D4 ; plan, étape 6.
- **Problème :**
  - Le projet de travail s'appelle `gearshare`, comme constaté par `docker compose ls`. Sans `-p`, Compose prend pour nom de projet celui du dossier.
  - Le runbook enseigne `git clone <url> gearshare`. Si le clone temporaire s'appelle `…/gearshare` et qu'une seule commande oublie `-p gearshare-verif`, cette commande vise le volume `gearshare_pgdata` du projet de travail. Pour `down -v`, c'est une perte de données.
  - La fiche annonce des « commandes exactes » mais n'en donne aucune. En particulier, les `run --rm backend pytest` du clone doivent eux aussi porter `-p`.
- **Correction :**
  - Écrire les commandes en entier.
  - Nommer le dossier autrement, par exemple `gearshare-verif`.
  - Placer `COMPOSE_PROJECT_NAME=gearshare-verif` dans l'environnement de la commande, ou ajouter la ligne au `.env` du clone, en plus de `-p`.
  - Lancer `docker compose -p gearshare-verif ls` ou `ps` avant `down -v`.
  - Ajouter `--rmi local` pour ne pas laisser les images `gearshare-verif-*`.

**I2 — S5-D4 a) : modifier le `.env` du clone s'écarte du Given d'AC-1.**
- **Emplacement :** plan, étape 6 (« ports changés dans ce `.env` »).
- **Problème :** AC-1 dit « `.env` copié depuis `.env.example` ». Modifier ce `.env` affaiblit la preuve.
- **Correction, deux options sans perte de données :**
  - surcharger les ports par l'environnement du shell, par exemple `BACKEND_PORT=18000 FRONTEND_PORT=18080 docker compose -p … up`. Compose donne priorité au shell sur `.env`, donc le `.env` reste identique à `.env.example` ;
  - ou arrêter, sans destruction, le projet de travail par `docker compose stop`, puis lancer le clone sur les ports par défaut.

  Je ne tranche pas : c'est une précision de S5-D4.

**I3 — Les tests d'AC-15 peuvent passer pour une mauvaise raison.**
- **Emplacement :** plan, étape 3, `test_jeton_refuse` (« chaque cas vérifie que l'exception est `InvalidAccessToken` »).
- **Problème :**
  - Les cinq cas lèvent tous la même exception du projet. Un jeton de test mal fabriqué (mauvaise clé dans le cas « expiré », mauvais découpage dans le cas « signature altérée ») passerait au vert sans prouver le cas annoncé.
  - La sonde le montre : changer le dernier caractère de la signature donne `DecodeError: Invalid crypto padding`, pas `InvalidSignatureError`.
  - L'assertion est donc faible au sens de la checklist du cours (« un bon test échoue si la règle testée est cassée », p. 6).
- **Correction :**
  - pour chaque cas, vérifier aussi la cause, par exemple `exc.value.__cause__` de type `ExpiredSignatureError`, `InvalidSignatureError`, `InvalidAlgorithmError` ou `DecodeError`, ce qui impose `raise … from e` ;
  - ou partir d'un jeton témoin dont le test montre d'abord qu'il est accepté, puis n'altérer qu'un élément ;
  - ajouter un cas « charge utile modifiée, signature d'origine », qui est l'attaque réaliste.

**I4 — `sub` non chaîne : piège certain pour FEATURE-001, non traité.**
- **Emplacement :** plan, T4 et T5, étape 3 ; fiche § 8, ambiguïté 2.
- **Problème :** la sonde montre que `jwt.encode` accepte `sub=42`, mais que le décodage le refuse (`InvalidSubjectError: Subject must be a string`). Si FEATURE-001 passe `user.id` (un entier), tous ses jetons seront refusés, d'où des 401 systématiques. Un sujet vide est aussi accepté.
- **Correction :**
  - `create_access_token` exige une chaîne non vide et lève sinon `TypeError` ou `ValueError` ;
  - ajouter un test pour chaque cas ;
  - le dire dans l'ADR-005.

  Ce sont des cas de test, pas un AC.

**I5 — `verify_password` (T3) : exceptions mal spécifiées, test faible, incohérence avec S5-R2.**
- **Emplacement :** plan, T3, et étape 2, `test_verify_hache_illisible_leve_une_exception`.
- **Problème :**
  - argon2-cffi lève trois types d'erreur : `VerifyMismatchError` (mauvais mot de passe), `InvalidHashError` (chaîne non argon2) et `VerificationError` (haché d'aspect argon2 mais corrompu, voir la sonde).
  - `VerifyMismatchError` hérite de `VerificationError`. Une implémentation qui capture `VerificationError` renverrait donc `False` pour un haché corrompu, ce que T3 veut justement éviter. Un test qui n'utilise que `"pas-un-hache"` ne le détecterait pas.
  - Le test ne précise pas l'exception attendue, ce qui laisse craindre un `pytest.raises(Exception)`.
  - Le plan convertit les erreurs de PyJWT en exception du projet (S5-R2), mais laisse fuir les exceptions d'argon2. C'est une décision prise implicitement, et elle a une conséquence pour FEATURE-001 : un 500 à la connexion si un haché est corrompu.
- **Correction :**
  - ne capturer que `VerifyMismatchError` ;
  - paramétrer le test sur deux cas utiles, `InvalidHashError` et `VerificationError` corrompu, avec le type attendu ;
  - soit convertir en une exception du projet, soit écrire dans l'ADR-005 pourquoi on ne le fait pas.

**I6 — Tests dépendants de la valeur de `JWT_SECRET` fournie par `.env`.**
- **Emplacement :** plan, étape 1 (« la variable `JWT_SECRET` vient de Compose ») et étape 3.
- **Problème :**
  - Les tests existants de `test_config.py` et `test_check_config_accepte_une_configuration_valide` ne passeront que si le `.env` du poste contient une clé valide.
  - Le plan ne dit pas comment `tokens.py` obtient la clé. S'il appelle `get_settings()`, mis en cache par `lru_cache`, les tests de jetons utilisent la clé réelle du poste, et un `monkeypatch` sans `cache_clear()` serait ignoré.
  - Or le cours demande que chaque test démarre dans un état connu (p. 6, § 3.5).
- **Correction :** une fixture qui fixe `JWT_SECRET` (et la durée) par `monkeypatch.setenv` et vide le cache de `get_settings` avant et après. La source de la clé dans `tokens.py` doit être écrite dans le plan.

**I7 — S5-D3 a) : conséquences oubliées.**
- **Emplacement :** fiche S5-D3 ; plan, étape 1, et T2.
- **Problème :**
  - Avec l'option a), `JWT_EXPIRE_MINUTES` ne sera jamais lue : le backend ne lit que l'environnement du processus, et `docker-compose.yml` ne la transmet pas. L'étape 1 ne cite que `JWT_SECRET` dans Compose et `.env.example`.
  - T2 ne prévoit pas de motif pour cette variable. La sonde donne les types `greater_than` et `int_parsing`, qui tomberaient dans la branche générique de `check_config` et s'afficheraient comme « valeur mal formée (URL PostgreSQL attendue) ».
- **Correction :** si a) est choisie, ajouter `JWT_EXPIRE_MINUTES: "${JWT_EXPIRE_MINUTES:-30}"` dans Compose et une ligne commentée dans `.env.example`, prévoir un motif « entier strictement positif attendu », et ajouter un test `check_config` pour ce cas. Plus généralement, la branche générique ne devrait plus parler d'URL pour une variable qui n'en est pas une.

**I8 — S5-D2 : la justification technique est inexacte et omet le seuil de PyJWT.**
- **Emplacement :** fiche S5-D2 a).
- **Problème :**
  - « 32 caractères correspond à 256 bits si la clé est aléatoire » est faux pour une clé imprimable. `secrets.token_urlsafe` donne 6 bits par caractère, soit 192 bits pour 32 caractères. Avec 95 caractères imprimables, on obtient environ 210 bits au mieux.
  - Le fait décisif est absent de la fiche : PyJWT 2.15.1 émet `InsecureKeyLengthWarning` sous 32 **octets** pour HS256 (RFC 7518 § 3.2), et ce, à l'encodage comme au décodage. Sous `filterwarnings = error`, 32 est donc un plancher technique, pas seulement un choix.
  - `min_length` compte des caractères alors que PyJWT compte des octets. C'est sans danger dans ce sens, puisqu'un caractère fait au moins un octet, mais il faut l'écrire.
  - 32 espaces sont acceptés. La limite déjà signalée (« seule la longueur est vérifiée ») le couvre, mais elle doit le dire.
- **Correction :** reformuler les options en conséquence, sans trancher.

**I9 — La valeur du secret apparaît dans `str(ValidationError)`.**
- **Emplacement :** plan, T1 et T2 ; fiche S5-D2 (« la valeur n'est jamais affichée »).
- **Problème :**
  - La sonde montre que `str(e)` contient `court-temoin` et que `errors()[i]["input"]` contient la valeur brute.
  - `check_config` ne l'affiche pas aujourd'hui. Mais `get_settings()` est aussi appelée par `db.py` et `alembic/env.py`, et toute trace non interceptée (exécution hors entrypoint, échec de test) afficherait la clé. `SecretStr` ne protège qu'après la validation.
  - Le même défaut existe déjà pour `DATABASE_URL`, qui contient un mot de passe.
- **Correction :** `model_config = SettingsConfigDict(hide_input_in_errors=True)`, efficace d'après la sonde. `check_config` ne doit jamais lire `input`. Ajouter un test sur `str(ValidationError)`.

### Mineur

**m1 — Comptage des cas.** Le plan annonce « cinq cas distincts », mais « malformé » en contient deux (`"pas.un.jeton"` et une chaîne sans points). Il faut écrire six valeurs paramétrées ou ajuster le texte, et préciser que l'AC-15 est couvert par cinq catégories.

**m2 — Explication de l'altération de signature.** La justification « modifier le dernier caractère peut ne changer aucun octet » n'est pas exacte pour PyJWT 2.15.1. La sonde montre que cette modification donne `DecodeError: Invalid crypto padding`. La conclusion reste bonne (altérer le milieu pour tester la signature), mais l'explication doit être corrigée. Voir aussi I3.

**m3 — Paramètre `duree` réservé aux tests (T4).** Le paramètre `duree` existe dans l'API de production uniquement pour les tests et accepte une durée négative. L'alternative existe déjà (R6) : fabriquer dans le test un jeton expiré avec `jwt.encode` et la même clé. Les deux options sont défendables, mais T4 est présenté comme acquis. Il faut le signaler comme choix.

**m4 — `require` incomplet et tolérance d'horloge non choisie.** `require` ne porte que sur `exp` et `sub`, alors que le contenu prévu inclut `iat`. PyJWT vérifie `iat` s'il est présent (`ImmatureSignatureError` s'il est dans le futur, d'après la sonde). Aucune tolérance d'horloge n'est fixée, donc elle vaut 0 par défaut. C'est une décision prise implicitement, à écrire dans l'ADR-005. Il faut aussi fixer la frontière `exp == maintenant`, refusée par la sonde.

**m5 — « Absente » au niveau du conteneur.** Avec `${JWT_SECRET:?…}`, une variable absente n'atteint jamais `check_config` : Compose s'arrête avant, avec son propre message. Le cas « absente » d'AC-4 n'est donc prouvé, côté conteneur, que par le test unitaire et le message de Compose. C'est la même situation que pour `DATABASE_URL`, mais il faut l'écrire dans la traçabilité. Pour l'observer réellement, on peut lancer `docker run --rm -e DATABASE_URL=… gearshare-backend true` sans `JWT_SECRET`.

**m6 — Dépendances transitives.** argon2-cffi tire `argon2-cffi-bindings`, `cffi` et `pycparser`. Les fichiers `requirements` n'épinglent que les dépendances directes, comme aujourd'hui. C'est cohérent avec l'existant, mais la limite de reproductibilité devrait être citée dans le message de commit.

**m7 — `pytest-cov` côté backend non vérifié.** Il n'a pas été essayé côté backend sous `filterwarnings = error`. Côté frontend, il passe d'après ma sonde. La fiche peut conserver le risque R5 et l'étendre à `pytest-cov`.

**m8 — Étape 6 et révisions issues de la revue.** L'étape 6 précède la revue de l'étape 7. Si la revue entraîne des corrections, la vérification depuis le clone porte sur un état antérieur. Il faut prévoir de la refaire, ou indiquer le hash vérifié. Par ailleurs, « poussée localement » est une formulation trompeuse, puisqu'il n'y a pas de remote : c'est un clone du dépôt local par son chemin. Enfin, le cache de construction Docker est partagé, donc il s'agit d'un clone propre mais pas d'une construction sans cache. C'est une limite à écrire, ou `--no-cache` si nous le voulons.

**m9 — Traçabilité incomplète.** Le tableau du plan (§ 7) omet `test_settings_jwt_secret_de_longueur_minimale_est_accepte` et le test `check_config` du cas « trop courte ». Il ne dit pas non plus comment AC-14 vérifie que le jeton « contient `exp` ». Puisque `decode_access_token` ne renvoie que le sujet, le test doit lire la charge utile, et la méthode doit être écrite.

**m10 — S5-D1 rouvre un choix déjà fait.** S5-D1 rouvre un choix tranché dans SOCLE-001 § 7. C'est légitime, mais cela doit être dit explicitement (« décision agent de SOCLE-001 soumise à confirmation »). Le motif d'exclusion de `python-jose`, « choix SOCLE-001 », est circulaire : la raison réelle est sa maintenance, d'après SOCLE-001.

**m11 — Lecture insensible à la casse.** `jwt_secret` en minuscules est lu aussi (sonde). C'est le même comportement que pour les autres variables, à mentionner dans le runbook comme pour `BACKEND_URL`.

## Points positifs

- Les AC sont repris sans modification. Le hors périmètre respecte ADR-002, et aucun critère n'est ajouté : les cas supplémentaires sont bien présentés comme des cas de test.
- L'impact de `JWT_SECRET` obligatoire sur le `.env` local est identifié et soumis à l'équipe. Le risque d'avertissement sous `filterwarnings = error` est anticipé, et ma sonde confirme qu'il est réel, à l'encodage comme au décodage.
- `algorithms=["HS256"]` refuse bien `alg: none` et `HS512`. `require` est nécessaire, puisque sans lui un jeton sans `exp` est accepté. Les deux points sont prévus.
- Ne convertir que `PyJWTError` est juste : toutes les erreurs observées dans mes sondes en héritent, y compris pour un jeton `None` ou numérique.
- Le motif de `check_config` par variable (T2) répond à un défaut réel de l'existant.
- S5-D4 a) prend au sérieux le caractère destructif de `down -v` et le soumet à l'équipe.
- Les décisions sont présentées avec leurs options, sans être tranchées.

## Verdict

Je recommande de **ne pas valider le plan en l'état**. Il faut d'abord intégrer I1 à I9 : commandes exactes et garde-fous de S5-D4, assertions de cause pour AC-15, sujet en chaîne, exceptions d'argon2, isolation de la configuration dans les tests, conséquences de S5-D3 a), justification de S5-D2 et masquage de la valeur. Aucune de ces corrections ne change un AC ni ne tranche S5-D1 à S5-D5. La décision de valider reste celle de l'équipe.

---

## Suites données (rédigées par l'agent, 2026-12-16)

Toutes les remarques ont été examinées et intégrées dans la fiche et le plan (marques `[rS5, X]`). Aucune n'est écartée. Rien n'est validé par nous à ce stade.

| Point | Suite | Où |
|---|---|---|
| I1 | Commandes complètes de S5-D4 a) ; dossier `gearshare-verif` ; `-p` et `COMPOSE_PROJECT_NAME` ; contrôle par `ls`/`ps` avant `down -v` ; `--rmi local` | fiche S5-D4 ; plan étape 6 |
| I2 | Deux variantes sans modifier le `.env` du clone (ports par le shell, ou `stop` du projet de travail), présentées comme précision de S5-D4, non tranchées | fiche S5-D4 ; plan § 3 |
| I3 | Assertion de la cause (`__cause__`, `raise … from`) ; jeton témoin accepté d'abord ; cas « charge utile modifiée » ajouté | plan étape 3, T5 |
| I4 | `create_access_token` exige une chaîne non vide (`TypeError` / `ValueError`) ; tests ; à écrire dans l'ADR-005 | plan T4, étape 3 ; fiche § 8 |
| I5 | Seule `VerifyMismatchError` donne `False` ; test paramétré `InvalidHashError` / `VerificationError` avec type exact ; choix « pas d'exception du projet pour argon2 » présenté comme choix secondaire, à justifier dans l'ADR-005 | plan T3, étape 2 |
| I6 | Fixture `config_securite` (`monkeypatch.setenv` + `cache_clear`) ; `tokens.py` lit la clé par `get_settings()` | plan T7, étapes 1 à 3 |
| I7 | Conséquences de S5-D3 a) : Compose, `.env.example`, motif « entier strictement positif », test ; branche générique de `check_config` sans référence aux URL | fiche S5-D3 ; plan étape 1, T2 |
| I8 | S5-D2 reformulée : plancher technique de PyJWT (32 octets, encodage et décodage), caractères et octets, entropie réelle, 32 espaces acceptés | fiche S5-D2 |
| I9 | `hide_input_in_errors=True` (backend, pour `DATABASE_URL` aussi) ; `check_config` ne lit jamais `input` ; test sur `str(ValidationError)` | plan T1, étape 1 |
| m1 | Six valeurs paramétrées pour cinq catégories d'AC-15 (plus la charge utile modifiée) | plan étape 3 |
| m2 | Explication corrigée (`DecodeError: Invalid crypto padding`) | plan étape 3 |
| m3 | T4 présenté comme choix : paramètre `duree` ou jeton fabriqué dans le test | plan T4 |
| m4 | `require` = `exp`, `iat`, `sub` ; tolérance d'horloge 0 ; `exp == maintenant` refusé ; à écrire dans l'ADR-005 | plan T5 |
| m5 | Traçabilité : cas « absente » prouvé par le test unitaire et le message de Compose ; observation possible par `docker run` sans `JWT_SECRET` | plan étape 1, § 7 |
| m6 | Limite des dépendances transitives citée dans les messages de commit | plan étapes 2 et 3 |
| m7 | Risque S5-R5 étendu à `pytest-cov` côté backend | fiche § 8 |
| m8 | Hash vérifié consigné ; vérification refaite après corrections de la revue de PR ; clone du dépôt local par son chemin ; cache Docker partagé (limite) | plan étapes 6 et 7, § 9 |
| m9 | Tableau de traçabilité complété ; AC-14 lit la charge utile par `jwt.decode` avec la même clé | plan § 7, étape 3 |
| m10 | S5-D1 présentée comme confirmation d'une décision de l'agent ; motif réel d'exclusion de `python-jose` | fiche S5-D1 |
| m11 | Runbook : lecture insensible à la casse | plan étape 5 |
