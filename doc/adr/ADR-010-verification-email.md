# ADR-010 — Vérification de l'adresse e-mail par code (EVOL-001)

- **Statut :** proposé par l'agent le 2026-12-18. Il est à valider par l'équipe lors de la relecture de la PR d'EVOL-001.
- **Décisions de l'équipe** (2026-12-18, plan des évolutions et message de lancement d'EVOL-001) :
  - code de 6 chiffres, haché ; expiration après 10 min ; 5 tentatives ;
  - renvoi au plus toutes les 60 s, qui invalide l'ancien code ;
  - comptes existants marqués vérifiés ; aucune route protégée pour un compte non vérifié ;
  - envoi SMTP direct, sans outbox (A1) ; Mailpit en développement (A2) ; renvoi possible après un échec.
- **Décisions de l'agent :** tout le reste, par délégation (fiche, § 7 ; plan, T1 à T9). Elles sont réversibles.

## Contexte et problème

Jusqu'ici, n'importe qui pouvait créer un compte avec une adresse qui n'est pas la sienne : FEATURE-001 (§ 5) excluait « la vérification de l'adresse e-mail (pas d'envoi de courriel dans le projet) ». L'équipe a retenu, à titre facultatif, la vérification par code (EVOL-001). Elle impose trois choses :
- un envoi de courriel, donc une dépendance extérieure : le serveur SMTP ;
- un état « non vérifié » des comptes, qui doit fermer l'accès à l'application ;
- un secret à usage unique (le code), qu'il faut protéger contre la force brute et ne jamais divulguer.

## Options envisagées

### 1. Envoi du courriel

- **a. SMTP direct dans la requête d'inscription ou de renvoi** *(retenue, A1 de l'équipe)*. C'est simple, et l'utilisateur reçoit son code tout de suite. Si l'envoi échoue, l'inscription réussit quand même, mais sans code : l'utilisateur le redemande.
- b. Outbox (table et tâche de reprise). C'est plus robuste, mais aussi plus complexe ; elle est réservée aux notifications d'EVOL-002 (A4).
- c. Service externe par API HTTP. Il faudrait une dépendance et un compte chez un tiers : écarté.

### 2. Représentation de l'état et du code

- **a. Colonne `users.email_verified_at` (nulle tant que le compte n'est pas vérifié) et table `email_verifications`, avec une ligne par compte au plus** *(retenue)*. L'état du compte reste lisible d'un coup d'œil. Les invariants sont garantis en base : clé primaire `user_id`, CHECK `attempts BETWEEN 0 AND 5`, CHECK `expires_at > sent_at`, `ON DELETE CASCADE`.
- b. Code et compteur dans `users`. Cela ferait moins de tables, mais mélangerait l'identité et un secret temporaire : écarté.
- c. Code signé sans état (un JWT par exemple). Impossible alors de compter les tentatives ou d'invalider l'ancien code : écarté.

### 3. Protection du code

- **Code tiré par `secrets.randbelow(10**6)` et haché par argon2id** *(retenue)*. On réutilise `hash_password` et `verify_password` de S5 (ADR-005), donc aucune dépendance nouvelle.
  - Un HMAC avec une clé serveur aurait été plus rapide. Mais l'espace d'un code de 6 chiffres est petit : le coût d'argon2 rend la recherche exhaustive hors ligne, en cas de fuite de la base, nettement plus chère.
- Le code n'est **jamais** journalisé, ni renvoyé par l'API, ni réaffiché par le frontend (vérifié par des tests et, en fin de parcours réel, par un `grep` sur les journaux du backend).

### 4. Fermeture de l'accès au compte non vérifié

- **a. `get_current_user` lève `CompteNonVerifie` → 403 `{"detail":"Adresse e-mail non vérifiée"}`, pour toutes les routes protégées ; `POST /auth/login` répond aussi 403, seulement après un mot de passe juste** *(retenue)*. Une seule porte, comme pour le 401 (FEATURE-001). Le 401 reste réservé à « non authentifié ».
- b. Jeton refusé à la connexion seulement. Une session ouverte avant le passage à « non vérifié » ne serait pas couverte : écarté.

### 5. Statuts des nouvelles routes

- `POST /email-verifications` → **204** si la vérification réussit, **400** pour un code incorrect, expiré ou après trop de tentatives, **409** si le compte est déjà vérifié, **422** pour une donnée mal formée.
  - Une adresse inconnue reçoit le même 400 qu'un code faux.
- `POST /verification-codes` → **202** avec un corps identique pour toute adresse. Les 429 et 503, et le temps de réponse (argon2 puis SMTP), révèlent toutefois qu'un compte non vérifié existe (fiche, R3 ; correction après la revue de la PR, m5) ; **429** + `Retry-After` pour un renvoi trop rapide, **503** si l'envoi SMTP échoue.

## Décision

Options 1a, 2a, 3 et 4a ; statuts du § 5. Points d'implémentation qui comptent :

- **La tentative comptée survit au refus.** `session_scope` annule la transaction sur toute exception, `HTTPException` comprise. Les refus 400 de la vérification sont donc **renvoyés** comme réponse (`JSONResponse`), et non levés : l'incrément du compteur est validé avec la transaction (`test_tentatives_comptees_en_base_par_http`).
- **Concurrence.** `SELECT … FOR UPDATE` sur la ligne du compte : deux vérifications simultanées comptent deux tentatives, et le CHECK empêche le compteur de dépasser 5 (test avec deux threads).
- **Échec d'envoi.**
  - À l'inscription, le compte est créé (201), un avertissement est journalisé avec le seul identifiant du compte, et la ligne de vérification est supprimée. Le renvoi est donc possible tout de suite.
  - Au renvoi, l'échec remonte en 503 `{"detail":"Envoi du code impossible, réessayez plus tard"}`. Le frontend distingue ce 503 de celui de la base par l'égalité exacte du corps (ADR-009).
- **Horloge injectée** (dépendance `Maintenant`) pour tester les bornes exactes : 10 min (incluse) et 60 s.
- **Frontend.**
  - L'adresse à vérifier passe d'une page à l'autre par un cookie `HttpOnly`, `SameSite=Lax`, de 30 min (`gearshare_verif_email`), jamais par l'URL (journaux d'accès) ; il est effacé après la vérification.
  - Le 403 « non vérifié » d'une requête authentifiée est traité **centralement** : la session est effacée, puis redirection 303 vers `/verification?non_verifie=1`.
- **Configuration** : `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_STARTTLS`, et éventuellement `SMTP_USERNAME`/`SMTP_PASSWORD` (ensemble ou pas du tout), validés au démarrage par `check_config`. Mailpit (`axllent/mailpit:v1.35.1`) est le 4e service de la pile, pour le développement.
- **Migration 0006** : les comptes existants sont marqués vérifiés (`UPDATE users SET email_verified_at = now()`). Le retour arrière supprime la table, puis la colonne.

## Compromis, limites et conséquences

- **R3 — Force brute répartie dans le temps.** Un attaquant peut faire 5 essais par code et redemander un code toutes les 60 s, soit environ 7 200 essais par jour sur 10⁶ combinaisons (≈ 0,7 % de chances par jour, en cumulé). Une limitation par adresse IP ou un plafond quotidien de renvois réduirait ce risque : il n'est pas prévu dans cette version (fiche, R3).
- **R4 — Énumération par le 409.** `POST /email-verifications` répond 409 pour un compte vérifié, et 400 pour une adresse inconnue : on peut donc savoir qu'une adresse a un compte vérifié. `POST /users` le révèle déjà (409, FEATURE-001). Répondre 400 partout est un choix possible pour l'équipe (fiche, § 9).
- **Délais.** Le backend abandonne une opération SMTP après 2 s ; le frontend attend 15 s pour l'inscription et le renvoi, et 5 s pour le reste (revue de la PR, I1). La connexion à la base (et, au renvoi, le verrou sur le compte) reste tenue pendant l'échange SMTP, une douzaine de secondes au pire : un serveur SMTP muet sous forte charge peut épuiser le pool (503). C'est une contrepartie de A1.
- **Code envoyé avant la validation de la transaction** (revue de la PR, m1). Si la validation échoue après l'envoi, ou si le serveur répond mal au `QUIT` après avoir accepté le message, l'étudiant reçoit un code qui n'est pas enregistré. C'est rare, et un renvoi suffit pour s'en sortir.
- **Identifiants SMTP sans STARTTLS refusés** au démarrage (revue de la PR, m2) : le mot de passe SMTP ne part jamais en clair. Mailpit, sans identifiants, fonctionne sans STARTTLS.
- **Courriel perdu.** Sans outbox, un échec SMTP n'est pas rejoué : l'utilisateur doit redemander un code. C'est la contrepartie assumée de A1.
- **Retour arrière de 0006.** Il perd l'état de vérification. Après une nouvelle migration montante, **tous** les comptes sont marqués vérifiés, y compris ceux qui ne l'étaient pas (constaté le 2026-12-18 sur la pile isolée : « 6 comptes, 6 vérifiés »).
- **Horloge du conteneur sous WSL2.** Pendant la vérification réelle, l'horloge a reculé d'environ 2 s : un renvoi lancé après `sleep 61` a encore reçu 429 avec `Retry-After: 1`. Le comportement est correct (horloge du serveur). La même dérive explique l'échec intermittent `ImmatureSignatureError (iat)` de PyJWT, antérieur à EVOL-001 et reproduit sur `main` (voir le journal). Une tolérance (`leeway`) sur `iat` le corrigerait : c'est à décider par l'équipe, hors périmètre ici.
- Un service de plus dans Compose (Mailpit), utile seulement en développement. En production, `SMTP_*` doit viser un vrai serveur, avec `SMTP_STARTTLS=true`.
