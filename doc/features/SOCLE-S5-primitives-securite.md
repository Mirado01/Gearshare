# SOCLE-S5 — Primitives de sécurité et vérification finale du socle

- **Statut :** proposée par l'agent le 2026-12-16, corrigée le même jour après la critique du `reviewer` ([revue](../reviews/PLAN-SOCLE-S5-review.md), renvois `[rS5, …]`), **validée par nous le 2026-12-16**. Décisions S5-D1 à S5-D5 **tranchées par nous le 2026-12-16** (§ 7 et [plan](../implementation-plans/PLAN-SOCLE-S5-primitives-securite.md), § 3).
- **Fiche parente :** [SOCLE-001](SOCLE-001-socle-technique.md), US-5 et AC-4. Cette fiche précise l'étape S5. Elle **ne crée aucun AC officiel nouveau** : elle détaille AC-13, AC-14, AC-15, la partie `JWT_SECRET` d'AC-4, et la partie « clone propre » d'AC-1 laissée ouverte en S4.
- **Plan :** [PLAN-SOCLE-S5](../implementation-plans/PLAN-SOCLE-S5-primitives-securite.md), qui remplace pour S5 la section S5 de [PLAN-SOCLE-001](../implementation-plans/PLAN-SOCLE-001.md) (rédigée le 2026-12-15, avant S3a).
- **Décisions liées :** [ADR-002](../adr/ADR-002-frontiere-socle-authentification.md) (frontière socle / authentification, option A : primitives seulement) ; [ADR-004](../adr/ADR-004-acces-aux-donnees-et-migrations.md) (configuration et `check_config`) ; ADR-005, réservé à « hachage et JWT », sera rédigé dans S5.
- **Branche :** `chore/socle-s5` (depuis `main` `76fdda6`).

## 1. Objectif et ce que S5 prépare

**Objectif (PLAN-SOCLE-001, S5) :** disposer de fonctions de hachage de mot de passe et de jeton JWT fiables et testées, et d'une configuration qui refuse au démarrage une clé de signature absente ou trop courte. Puis vérifier le socle complet depuis un clone propre.

**Ce que S5 prépare :** FEATURE-001 (« Gérer son compte ») s'appuiera sur ces deux modules pour l'inscription, la connexion et `get_current_user`. À la fin de S5, **aucune route n'est protégée** et aucune table `users` n'existe : c'est voulu (ADR-002).

## 2. Périmètre

**Dans S5 :**
- `backend/app/security/passwords.py` : `hash_password(mot_de_passe) -> str` et `verify_password(mot_de_passe, hache) -> bool` (argon2) ;
- `backend/app/security/tokens.py` : `create_access_token(sujet) -> str` et `decode_access_token(jeton) -> sujet`, avec l'exception propre au projet `InvalidAccessToken` ;
- configuration : `JWT_SECRET` obligatoire, avec une longueur minimale ; durée de validité du jeton (S5-D3) ;
- `.env.example`, `docker-compose.yml` (transmission de `JWT_SECRET` au backend) ;
- `check_config` du backend : un message d'une ligne pour `JWT_SECRET` (AC-4) ;
- tests unitaires (pyramide des tests, cours p. 6) ;
- ADR-005, runbook, vérification finale du socle (S5-D4).

**Hors S5** (§ 9) : table `users`, inscription, connexion, routes protégées, `get_current_user`, 401/403 réels, frontend.

## 3. Critères d'acceptation (repris de SOCLE-001 sans modification)

- **AC-4 Configuration explicite** (partie `JWT_SECRET`). Given : une variable obligatoire (`DATABASE_URL`, `JWT_SECRET`) est absente, mal formée ou trop courte. When : le backend démarre. Then : il s'arrête avec le code 1 et un message d'une ligne qui nomme la variable, sans trace de pile.
- **AC-13 Hachage.** Given : un mot de passe. When : nous le hachons. Then : le résultat est un haché argon2, différent du mot de passe en clair. Et : deux hachages du même mot de passe diffèrent (sel aléatoire). Et : la vérification accepte le bon mot de passe et refuse un mauvais.
- **AC-14 JWT valide.** Given : un jeton créé pour un identifiant. When : nous le décodons avant expiration. Then : nous retrouvons l'identifiant, et le jeton contient `exp`.
- **AC-15 JWT refusé.** Given : un jeton expiré, dont la signature a été altérée, signé avec une autre clé, malformé, ou déclarant `alg: none`. When : nous le décodons. Then : une exception propre au projet (`InvalidAccessToken`) est levée.
- **AC-1 Démarrage** (partie « clone propre », reportée de S4). Given un clone propre où `.env` a été copié depuis `.env.example` ; When `docker compose up --build -d` ; Then `db`, `backend` et `frontend` atteignent l'état `healthy`.

## 4. Notions du cours appliquées

| Notion | Cours | À quoi elle sert en S5 |
|---|---|---|
| Hachage dédié, sel unique et aléatoire, coût adapté ; ni clair, ni chiffrement réversible, ni MD5, SHA-1 ou SHA-256 seuls ; vérifier sans récupérer l'original | séance 5, §6.2, p. 10 | `passwords.py`, AC-13 |
| JWT : header.payload.signature ; claims (sujet, expiration) ; **signé n'est pas chiffré** ; la signature ne donne pas de droits | séance 5, §6.3, p. 10 | `tokens.py`, AC-14, AC-15 ; aucun contenu sensible dans le jeton |
| Configuration par l'environnement, aucun secret dans le code | p. 9 | `JWT_SECRET`, AC-4 |
| Tests unitaires de fonctions isolées ; `parametrize` pour des cas utiles ; couverture comme indicateur, pas comme preuve | séance 2, §3.6, p. 6 | tests de S5 ; `pytest-cov` (S5-D5) |
| Démarrage reproductible depuis un clone | p. 18 ; cahier des charges § 5 | vérification finale (S5-D4), AC-1 |

## 5. Cas à couvrir (CLAUDE.md, « Tests »)

- **Nominal :** hachage et vérification ; jeton créé puis décodé.
- **Données invalides :** mauvais mot de passe ; jeton malformé.
- **Jeton invalide ou expiré :** expiré, signature altérée, autre clé, `alg: none` (AC-15).
- **Configuration invalide :** `JWT_SECRET` absente, trop courte (AC-4).
- **Sans objet en S5 :** 401, 403, ressource inexistante, conflit, créneaux, liste vide (aucune route, aucune table : FEATURE-001).

## 6. Dépendances et état de départ

| Élément | État après S4 | Conséquence pour S5 |
|---|---|---|
| `backend/app/config.py` | `DATABASE_URL` seule, `pydantic-settings` 2.16.4 | Ajouter `JWT_SECRET` (et la durée, selon S5-D3) |
| `backend/app/check_config.py` | Motif générique « URL PostgreSQL attendue » pour toute erreur hors `missing` et `value_error` | Le motif doit dépendre de la variable, sinon une clé trop courte serait décrite comme une URL mal formée |
| `.env.example` | Pas de `JWT_SECRET` | Ajout d'une valeur de démonstration signalée comme telle. **Un `.env` existant devra être recopié** ou complété |
| Bibliothèques | Ni argon2 ni JWT installés | `argon2-cffi` et `PyJWT` (choix de SOCLE-001 § 7), versions résolues dans l'image à l'implémentation |
| `pytest.ini` | `filterwarnings = error` | Un avertissement de PyJWT (par exemple sur une clé courte) ferait échouer les tests : les clés de test doivent respecter la longueur minimale |

## 7. Décisions (tranchées par nous le 2026-12-16)

| Id | Sujet | Statut |
|---|---|---|
| S5-D1 | Bibliothèques de hachage et de JWT | **Validée par nous le 2026-12-16** : a, `argon2-cffi` + `PyJWT` |
| S5-D2 | Longueur minimale de `JWT_SECRET` | **Validée par nous le 2026-12-16** : b, 64 caractères, et au moins 32 octets UTF-8 vérifiés aussi |
| S5-D3 | Durée de validité du jeton et contenu du jeton | **Validée par nous le 2026-12-16** : a, 30 min par défaut, `JWT_EXPIRE_MINUTES` ; claims `sub`, `iat`, `exp` |
| S5-D4 | Vérification finale du socle (clone propre, remise à zéro) | **Validée par nous le 2026-12-16** : a1, clone séparé, ports différents ; jamais de suppression du volume du projet de travail |
| S5-D5 | Ajout de `pytest-cov` | **Validée par nous le 2026-12-16** : a, ajout |

### S5-D1 — Bibliothèques

**Contexte.** SOCLE-001 § 7 a retenu `argon2-cffi` et `PyJWT` le 2026-12-15. C'était une **décision de l'agent sur notre délégation**, prise avant la validation détaillée des étapes : elle est ici soumise à notre confirmation [rS5, m10]. AC-13 exige un haché **argon2**. CLAUDE.md autorise bcrypt ou argon2.

- **a) `argon2-cffi` + `PyJWT`** (choix de SOCLE-001). `argon2-cffi` implémente argon2id avec sel aléatoire ; paramètres par défaut observés par le reviewer : `t=3, m=65536, p=4`, environ 0,13 s par hachage dans notre image. `PyJWT` vérifie `exp` et impose la liste d'algorithmes au décodage. Versions observées par le reviewer dans un conteneur jetable : `argon2-cffi 25.1.0`, `PyJWT 2.15.1`, `pip check` propre. *Proposition de l'agent.*
- **b) `pwdlib[argon2]` + `PyJWT`.** Surcouche qui permet de changer d'algorithme plus tard ; une dépendance de plus, sans besoin actuel.
- **Exclus :** bcrypt (AC-13 nomme argon2), `passlib` (n'est plus maintenu), `python-jose` (moins maintenu que PyJWT, raison donnée par SOCLE-001 § 7).

### S5-D2 — Longueur minimale de `JWT_SECRET`

**Fait technique** [rS5, I8], observé par le reviewer : PyJWT 2.15.1 émet `InsecureKeyLengthWarning` pour une clé HS256 de moins de **32 octets** (RFC 7518, § 3.2), à l'encodage **et** au décodage. Sous `filterwarnings = error`, une clé plus courte ferait échouer les tests. **32 octets est donc un plancher technique**, pas seulement un choix.

- **a) 32 caractères.** C'est le plancher : la contrainte de configuration (`min_length`) compte des caractères, PyJWT compte des octets ; un caractère fait au moins un octet, donc 32 caractères donnent au moins 32 octets. L'entropie dépend de la façon de générer la clé : `secrets.token_urlsafe` donne environ 6 bits par caractère, soit environ 192 bits pour 32 caractères (et non 256).
- **b) 64 caractères.** Plus de marge (environ 384 bits avec `token_urlsafe`), au prix d'une clé de démonstration plus longue.

Dans les deux cas : obligatoire, sans valeur par défaut ; la valeur n'est jamais affichée (voir le plan, T1). **Seule la longueur est vérifiée** : ~~32 espaces seraient acceptés~~ (après la revue PR S5, m4 : une clé faite uniquement d'espaces est refusée) ; la qualité aléatoire de la clé ne peut pas être contrôlée. Le runbook indiquera comment générer une clé (~~`secrets.token_urlsafe(48)`~~ remplacé à l'implémentation par `python3 -c "import secrets; print(secrets.token_hex(32))"`, revue PR S5, m5).

### S5-D3 — Durée et contenu du jeton

- **Durée :**
  - a) 30 minutes, réglable par `JWT_EXPIRE_MINUTES` (plan initial). *Proposition de l'agent.* **Conséquences** [rS5, I7] : la variable doit être transmise par Compose (`JWT_EXPIRE_MINUTES: "${JWT_EXPIRE_MINUTES:-30}"`), documentée dans `.env.example` (ligne commentée), validée comme entier strictement positif, avec son propre message dans `check_config` et un test ;
  - b) 30 minutes, constante dans le code (une variable de moins, aucune de ces conséquences).
- **Contenu :** `sub` (identifiant, **chaîne non vide** : PyJWT accepte un entier à l'encodage mais le refuse au décodage [rS5, I4]), `exp`, `iat`. Rien d'autre : un JWT signé n'est pas chiffré (cours p. 10). Algorithme `HS256`, seul accepté au décodage. *Proposition de l'agent.*

### S5-D4 — Vérification finale du socle

**Contexte.** PLAN-SOCLE-001 prévoit `docker compose down -v` puis `up`, et un test depuis un clone propre. `down -v` **efface la base locale** : CLAUDE.md exige notre accord. Le projet de travail s'appelle `gearshare` (nom du dossier) : toute commande lancée depuis un dossier `gearshare` sans `-p` viserait ses conteneurs et son volume [rS5, I1].

- **a) Clone propre dans un dossier temporaire, projet Compose distinct.** Le clone se fait **depuis le dépôt local, par son chemin** (aucun dépôt distant) ; le dossier s'appelle `gearshare-verif` ; chaque commande porte `-p gearshare-verif`, et `COMPOSE_PROJECT_NAME=gearshare-verif` est exporté en plus ; `ls`/`ps` sont lus avant toute suppression ; seul ce projet est supprimé, avec ses images (`--rmi local`). Les commandes complètes sont dans le plan, étape 6. *Proposition de l'agent.* Deux variantes pour ne **pas modifier le `.env` du clone** (Given d'AC-1) [rS5, I2], à choisir par nous :
  - a1) ports surchargés par l'environnement du shell (`BACKEND_PORT=18000 FRONTEND_PORT=18080`), qui a priorité sur `.env` ; le projet de travail continue de tourner ;
  - a2) `docker compose stop` du projet de travail (sans suppression), puis le clone sur les ports par défaut, puis `docker compose start`.
- **b) `docker compose down -v` sur le projet de travail**, puis `up` : fidèle au plan initial, mais efface la base locale (aujourd'hui sans donnée métier). Ne prouve pas le « clone propre ».
- **c) a et b.**

Le clone ne contient que ce qui est commité. Le cache de construction de Docker est partagé avec le poste : c'est un clone propre, pas une construction sans cache (`--no-cache` possible si nous le voulons) [rS5, m8].

### S5-D5 — `pytest-cov`

- **a) L'ajouter** à `requirements-dev.txt` du backend et du frontend, et lancer la vérification finale avec `--cov=app`. Le cours (p. 6) la cite comme indicateur pour repérer le code non testé, sans en faire une preuve. Le plan initial le prévoyait.
- **b) Ne pas l'ajouter.** Une dépendance de moins ; aucune mesure de couverture.

*Proposition de l'agent : a,* sans seuil minimal imposé (la couverture est un indicateur, pas un critère).

## 8. Ambiguïtés et risques

**Ambiguïtés :**
1. AC-4 dit « le backend démarre » : le contrôle de `JWT_SECRET` passe par `check_config`, comme `DATABASE_URL`.
2. AC-14 parle d'« identifiant » : en S5, c'est une chaîne non vide ; FEATURE-001 devra convertir l'identifiant de l'utilisateur en chaîne (PyJWT refuse un `sub` entier au décodage) [rS5, I4].
3. AC-15 « malformé » : une chaîne qui n'a pas la forme `header.payload.signature`. Le plan pourra ajouter « sans `sub` » ou « sans `exp` » s'ils sont utiles ; ce seraient des cas de test, pas des critères.
4. La partie « clone propre » d'AC-1 ne peut être vérifiée que sur du code commité (S5-D4).

**Risques :**

| Id | Risque | Parade |
|---|---|---|
| S5-R1 | Accepter `alg: none` ou un autre algorithme | Liste d'algorithmes imposée au décodage ; cas `alg: none` dans AC-15 |
| S5-R2 | Exceptions de PyJWT qui fuient vers les couches supérieures | Conversion en `InvalidAccessToken` ; tests sur le type d'exception |
| S5-R3 | Clé de démonstration réutilisée hors du poste | Valeur nommée « démo » dans `.env.example`, avertissement dans le runbook |
| S5-R4 | `.env` créé avant S5 sans `JWT_SECRET` : le backend ne démarre plus | Message explicite (Compose ou `check_config`), consigne dans le runbook |
| S5-R5 | Avertissement sous `filterwarnings = error` : PyJWT (clé de moins de 32 octets, observé par le reviewer) ; `pytest-cov` côté backend (non essayé) [rS5, m7] | Clés de test d'au moins 32 octets ; STOP si une exception ciblée devenait nécessaire |
| S5-R6 | Tests d'expiration lents ou instables | Durée injectable dans `create_access_token`, ou jeton fabriqué avec un `exp` passé, au lieu d'attendre |
| S5-R7 | Vérification finale qui efface des données, y compris par collision du nom de projet Compose | S5-D4 ; `-p` et `COMPOSE_PROJECT_NAME`, dossier `gearshare-verif`, `ls`/`ps` avant `down -v` ; jamais `down -v` sur le projet de travail sans notre accord |
| S5-R9 | Valeur d'une variable refusée affichée dans une trace (`str(ValidationError)` contient la valeur, observé par le reviewer) [rS5, I9] | `hide_input_in_errors=True` ; `check_config` ne lit jamais la valeur ; test |
| S5-R8 | Hachage lent qui ralentit la suite | Paramètres par défaut d'argon2 ; peu d'appels dans les tests ; mesuré à l'exécution |

## 9. Hors périmètre

Table `users`, migration, inscription, connexion, `get_current_user`, routes protégées, réponses 401 et 403, rôles, frontend (connexion, cookie), rafraîchissement de jeton, révocation : tout cela appartient à FEATURE-001 ou plus tard (ADR-002). Aucune modification du frontend en S5, sauf l'éventuel `pytest-cov` (S5-D5).
