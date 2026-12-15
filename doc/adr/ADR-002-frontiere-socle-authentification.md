# ADR-002 — Frontière entre socle et authentification

- **Date :** 2026-12-15
- **Statut :** accepté. C'est une *[Décision agent]*, recommandée lors du cadrage (arbitrage A1) et prise sur délégation de l'équipe (prompt 3 : « pour les choix techniques secondaires, prends une décision simple »). L'équipe peut la remettre en cause à la validation de SOCLE-001.

## Contexte

La p. 16 du PDF range l'authentification dans le socle. Le cahier des charges (§2) fait de « Gérer son compte » une fonctionnalité officielle. Il faut décider où s'arrête le socle.

## Options

- **A. Primitives seulement dans le socle.** Le socle contient le hachage des mots de passe et la création et vérification d'un JWT. La table `users`, l'inscription, la connexion, `get_current_user` et le profil appartiennent à FEATURE-001.
- **B. Authentification complète dans le socle.** La table `users`, l'inscription et la connexion sont dans le socle ; FEATURE-001 se réduit au profil.

## Décision

Nous retenons l'option A.

## Raisons

- Le socle reste sans règle métier. L'unicité de l'email, les messages d'erreur et le cycle de vie du compte sont des règles métier.
- FEATURE-001 garde un vrai contenu, qui passe par tout le cycle fiche, plan, tests et review. Les notions de sécurité (401, 403, jeton expiré) y sont testées dans un contexte réel.
- Les primitives sont des fonctions pures, testables unitairement dès S5 (pyramide des tests, p. 6).

## Conséquences

- À la fin du socle, aucune route n'est protégée : c'est voulu.
- FEATURE-001 est la plus grosse fonctionnalité, car elle crée les couches service et repository et le mapping exception → HTTP.
