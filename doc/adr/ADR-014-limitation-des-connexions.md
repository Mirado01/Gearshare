# ADR-014 — Limitation des essais de connexion (SEC-002)

- **Date :** 2026-12-20
- **Statut :** **proposé par l'agent, non validé par l'équipe.** Les seuils (5 essais, 15 minutes) et le compromis sur le déni de service ciblé sont des **décisions métier de sécurité** qui reviennent à l'équipe. Aucune revue du `reviewer` n'a eu lieu.
- **Portée :** backend (table `login_throttle`, migration 0010, repository, service `connexions`, route `POST /auth/login`) et frontend (message du 429). Aucune route ajoutée ; le contrat de `/auth/login` gagne seulement un statut possible, 429.
- **Décisions liées :** ADR-005 (argon2, JWT), FEATURE-001 AC-5 (même réponse pour e-mail inconnu et mot de passe faux), EVOL-001 (même principe de « résultat renvoyé, pas levé » que `verification.verifier`), ADR-001 (le frontend ne compte rien).
- **Cours :** séance 5, § 6.2-6.4, p. 10 (mots de passe, jetons, authentification).

## Contexte et problème

Constat C-2 de [`securite.md`](../securite.md) : `POST /auth/login` accepte un nombre illimité d'essais. Un attaquant qui connaît une adresse peut tester des mots de passe à la vitesse du serveur. Le hachage argon2 ralentit chaque essai (environ 50 à 100 ms), mais ne l'arrête pas, et les mots de passe n'ont qu'un minimum de 8 caractères sans règle de composition (décision Q4 de FEATURE-001). La vérification d'adresse, elle, avait déjà un compteur (5 essais) ; la connexion non.

## Options envisagées

- **(a) Ne rien faire**, en comptant sur argon2. Aucun risque de régression ; la devinette reste possible.
- **(b) Compteur par adresse en base** : après 5 échecs en 15 minutes, verrou de 15 minutes. Fonctionne avec plusieurs instances du backend (l'état est dans PostgreSQL), sans service nouveau.
- **(c) Compteur par adresse IP** (en mémoire ou en base). Derrière un proxy, l'adresse vue est celle du proxy sans configuration de `X-Forwarded-For` ; un attaquant change d'IP facilement ; un réseau d'école partage une IP. Mauvaise base de décision ici.
- **(d) Limiteur en mémoire du processus** (bibliothèque type `slowapi`). Perdu à chaque redémarrage, non partagé entre instances, et une dépendance de plus.
- **(e) Délai progressif** (1 s, 2 s, 4 s…) plutôt qu'un verrou. Plus doux pour l'utilisateur légitime, mais maintient une connexion ouverte ou complique le client.

## Décision (proposée)

Option **(b)**. Règles :

| Règle | Valeur | Raison |
|---|---|---|
| Clé du compteur | adresse en minuscules, **qu'un compte existe ou non** | une adresse inconnue se comporte comme une adresse connue : le verrou ne permet pas de deviner quels comptes existent |
| Seuil | 5 échecs | même seuil que le code de vérification (EVOL-001) |
| Fenêtre | 15 minutes depuis le premier échec de la série | au-delà, le compteur repart de zéro |
| Verrou | 15 minutes | décourage la devinette (au plus 5 essais par quart d'heure et par adresse, soit environ 480 par jour) |
| Pendant le verrou | **429**, `Retry-After`, corps fixe ; le mot de passe **n'est pas examiné** | un bon mot de passe ne déverrouille pas, sinon la devinette continuerait ; aucun hachage coûteux pour l'attaquant |
| Succès | le compteur est supprimé | |
| Compte non vérifié, bon mot de passe | 403 comme avant ; **ne compte pas** | le mot de passe était juste |
| Entretien | à chaque échec, suppression des lignes de plus d'un jour sans verrou actif | une table sous adresses inventées ne grossit pas sans fin |

Implémentation :
- Table `login_throttle` (clé primaire = adresse), avec CHECK en base (0 à 5 échecs ; un verrou seulement à 5), conformément à « les invariants sont garantis en base ».
- Lecture sans verrou pour décider du blocage ; au moment de compter un échec, ligne créée par `INSERT ... ON CONFLICT DO NOTHING` puis verrouillée `FOR UPDATE` : deux échecs simultanés ne se perdent pas, et le compteur ne peut pas dépasser 5.
- Le service **renvoie** un résultat (`Etat`) et la route renvoie des `JSONResponse` : une exception ferait annuler la transaction par `session_scope` et effacerait l'échec compté (même piège que la vérification d'adresse, revue du plan EVOL-001, C1). Un test lit la base pour le prouver.
- Les corps 401 et 403 restent identiques à ceux d'avant, `WWW-Authenticate` compris.

## Compromis et conséquences

- **Déni de service ciblé (limite principale) :** quiconque connaît une adresse peut la verrouiller 15 minutes en envoyant 5 mauvais mots de passe. C'est le prix de toute limitation par compte. Atténuation : durée courte, pas de verrou permanent. Une fonction « mot de passe oublié » (hors périmètre, non construite) et un limiteur par IP derrière un proxy de confiance seraient les prochaines étapes.
- **Cas des étudiants :** un utilisateur qui se trompe 5 fois doit attendre 15 minutes ; le message le dit.
- **Coût :** une lecture par connexion, une écriture par échec. Négligeable à cette échelle.
- **Pas de limite sur l'inscription ni sur `/verification-codes`** au-delà de l'existant : non traité ici, noté dans `securite.md`.
- **Migration 0010 :** additive. Retour arrière : supprime la table (compteurs et verrous perdus, jamais de compte) ; testé par `test_migration_0010_aller_retour`.
