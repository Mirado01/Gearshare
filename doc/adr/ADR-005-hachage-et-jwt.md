# ADR-005 — Hachage des mots de passe et jetons JWT

- **Date :** 2026-12-16
- **Statut :** **accepté le 2026-12-16**. Les décisions S5-D1 à S5-D3 et T3 sont des **décisions de l'équipe**. Les choix T5 et T6 ont été proposés par l'agent, puis validés avec le plan.
- **Portée :** backend, modules `app/security/passwords.py` et `app/security/tokens.py`, et configuration `JWT_SECRET` / `JWT_EXPIRE_MINUTES`. En S5, aucune route n'utilise ces modules (ADR-002) ; FEATURE-001 les utilisera.
- **Fiche et plan :** [SOCLE-S5](../features/SOCLE-S5-primitives-securite.md), [PLAN-SOCLE-S5](../implementation-plans/PLAN-SOCLE-S5-primitives-securite.md) ; critique du plan : [PLAN-SOCLE-S5-review](../reviews/PLAN-SOCLE-S5-review.md).
- **Cours :** séance 5, §6.2-6.3, p. 10 (hachage dédié avec sel ; JWT signé, non chiffré, avec expiration) ; p. 9 (secrets dans l'environnement).

## Contexte

AC-13 exige un haché argon2 avec sel ; AC-14 et AC-15 exigent un jeton signé avec expiration, refusé s'il est expiré, altéré, signé par une autre clé ou malformé ; AC-4 exige que le backend refuse de démarrer sans clé de signature valide. CLAUDE.md interdit le mot de passe en clair, le chiffrement réversible et MD5/SHA seuls, et toute donnée sensible dans un JWT.

## Décisions

### 1. Bibliothèques (S5-D1, décision de l'équipe)

- **Options :** a) `argon2-cffi` + `PyJWT` ; b) `pwdlib[argon2]` + `PyJWT`. Exclus : bcrypt (AC-13 nomme argon2), `passlib` (n'est plus maintenu), `python-jose` (moins maintenu que PyJWT).
- **Retenu : a)**, `argon2-cffi==25.1.0` et `PyJWT==2.15.1`. C'est la confirmation d'un choix de l'agent fait dans SOCLE-001 § 7. Une surcouche (`pwdlib`) n'apporte rien tant qu'un seul algorithme est utilisé.

### 2. Clé de signature (S5-D2, décision de l'équipe)

- **Fait technique :** PyJWT émet `InsecureKeyLengthWarning` pour une clé HS256 de moins de 32 octets (RFC 7518, § 3.2), à l'encodage et au décodage ; avec `filterwarnings = error`, ce serait un échec.
- **Options :** a) 32 caractères (plancher) ; b) 64 caractères.
- **Retenu : b)**, `JWT_SECRET` obligatoire, sans valeur par défaut, d'au moins **64 caractères**, et contrôle **en plus** d'au moins 32 octets UTF-8. Avec 64 caractères au moins, le contrôle des octets ne peut pas échouer par la configuration : il est testé directement sur sa fonction (`exiger_32_octets`). Il reste un **garde-fou si le minimum en caractères baisse un jour** (revue PR S5, m3).
- **Clé faite uniquement d'espaces refusée** (décision de l'équipe du 2026-12-17, revue PR S5, m4) : motif `composée uniquement d'espaces`.
- **Clé de démonstration acceptée** (même décision) : la refuser empêcherait le scénario `cp .env.example .env` puis `docker compose up` (AC-1, PDF p. 18). C'est une limite assumée : rien n'empêche techniquement de démarrer avec la clé publique.
- **Valeurs jamais affichées :** `SecretStr` (masquée dans `repr`) ; `hide_input_in_errors=True` (aucune valeur refusée dans le texte d'une erreur, ce qui protège aussi le mot de passe de `DATABASE_URL`) ; `check_config` ne lit jamais la valeur reçue.
- **Clé de démonstration :** `.env.example` contient une clé de démonstration **publique, à ne jamais utiliser en production** ; une vraie clé se génère par `secrets.token_hex(32)` (64 caractères hexadécimaux, 256 bits).

### 3. Contenu et durée du jeton (S5-D3, décision de l'équipe)

- **Durée :** 30 minutes par défaut, réglable par `JWT_EXPIRE_MINUTES` (entier de 1 à 1440, soit 24 h au plus) ; l'option b, une constante, a été écartée. La borne haute a été ajoutée par l'équipe le 2026-12-17 (revue PR S5, m1) : sans elle, une durée énorme passait `check_config` puis faisait échouer `create_access_token` (`OverflowError`).
- **Contenu :** `sub`, `iat`, `exp`, rien d'autre : un JWT signé est lisible par tous.
- **`sub` est une chaîne non vide** (T6) : PyJWT accepte un entier à l'encodage mais le refuse au décodage (`InvalidSubjectError`). `create_access_token` lève donc `TypeError` (pas une chaîne) ou `ValueError` (chaîne vide). **Consigne pour FEATURE-001 : passer `str(user.id)`.**

### 4. Vérification du jeton (T5, proposé par l'agent, validé avec le plan)

- `algorithms=["HS256"]` : refuse `alg: none` et tout autre algorithme.
- `options={"require": ["exp", "iat", "sub"]}` : sans `require`, PyJWT accepte un jeton sans `exp`.
- **Aucune tolérance d'horloge** (`leeway` à 0) : un jeton dont `exp` vaut l'instant présent est déjà refusé. Un seul serveur signe et vérifie : pas de décalage d'horloge à absorber.
- Toute `jwt.PyJWTError` devient `InvalidAccessToken` (message fixe), avec `raise … from` : la cause reste disponible pour le diagnostic et les tests. Aucune autre exception n'est convertie : une erreur de programmation ne doit pas passer pour un jeton invalide. FEATURE-001 traduira `InvalidAccessToken` en 401.

### 5. Haché illisible (T3, décision de l'équipe qui remplace la proposition de l'agent)

- **Proposition initiale de l'agent :** laisser remonter les exceptions d'argon2 (`InvalidHashError`, `VerificationError`).
- **Retenu par l'équipe :** une exception explicite du projet, `HacheIllisible`, distincte du mot de passe incorrect.
  - Seule `VerifyMismatchError` (mauvais mot de passe) donne `False`. Elle hérite de `VerificationError` : elle est interceptée en premier.
  - `InvalidHashError` et les autres `VerificationError` deviennent `HacheIllisible`, avec `raise … from`.
  - Le message est fixe et ne contient **jamais le haché**, ni dans le message ni dans la trace complète (vérifié à la main à l'étape 2, puis par un test depuis la revue PR S5, m6).
  - Pour FEATURE-001 : un haché illisible est une donnée corrompue, donc une erreur interne, jamais un « mot de passe incorrect ».

### 6. Paramètres d'argon2

Paramètres par défaut d'`argon2-cffi` 25.1.0 (`t=3`, `m=65536` Kio, `p=4`, environ 0,13 s par hachage dans notre image, mesure du reviewer). Non réglés : c'est la recommandation de la bibliothèque, et rien dans le projet ne justifie de s'en écarter. Un test compare les paramètres du haché au profil `RFC_9106_LOW_MEMORY` d'argon2-cffi (revue PR S5, m2) : un coût affaibli par erreur est détecté.

## Conséquences

- Le `.env` de chaque poste doit contenir `JWT_SECRET` (sinon Compose refuse de démarrer, avec un message explicite) ; un `.env` antérieur à S5 doit être complété.
- Les tests fixent leur propre clé : ils ne dépendent pas du `.env` du poste.
- Pas de révocation ni de rafraîchissement de jeton : un jeton reste valide jusqu'à son expiration (limite connue, à revoir si FEATURE-001 en a besoin). **Mise à jour du 2026-12-20 :** un changement de mot de passe révoque désormais les jetons du compte, voir [ADR-015](ADR-015-revocation-des-jetons.md) (proposé, non validé) ; la déconnexion, elle, ne révoque toujours rien.
  *Suite (2026-12-17) :* FEATURE-001 garde cette limite, acceptée par l'équipe (fiche, § 5 et AC-14). La déconnexion efface le cookie du navigateur sans révoquer le jeton ; un jeton copié avant reste accepté jusqu'à son expiration (constaté sur un clone de vérification). Voir [ADR-007](ADR-007-session-frontend-et-csrf.md), « Limites ».
- La qualité aléatoire de la clé n'est pas vérifiable : seules sa longueur et l'absence d'une clé faite d'espaces le sont. La clé de démonstration publique reste acceptée (voir § 2).
- Toute nouvelle version de PyJWT ou d'argon2-cffi doit repasser les tests de S5 (refus de `none`, causes des refus, hachés illisibles).
