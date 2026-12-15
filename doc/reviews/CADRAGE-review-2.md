# Critique du reviewer — cadrage v2 « départ de zéro » (2026-12-15)

Sous-agent `reviewer`, lancé par l'agent principal sur le **brouillon** du cadrage révisé (après la décision de l'équipe de partir de zéro). Texte recopié tel quel.

---

J'ai relu la proposition en la confrontant à CLAUDE.md, au cahier des charges, aux fichiers `.claude/commands/*.md` et à `.claude/agents/reviewer.md`. Je n'ai ouvert ni le PDF de synthèse ni `doc/sources`. Aucun fichier n'a été modifié.

**Critique**
1. **S1 puis S2 : le test n'est pas écrit avant le code.** Si S1 livre un backend « hello » qui répond déjà à une route, le test GWT de `/health` en S2 arrive après le code. Correction : en S1, se contenter d'un conteneur qui démarre, vérifié par `compose ps` et les logs. La route `/health` naît en S2, après son test qui échoue.
2. **S4 crée des couches vides, donc du code mort non testable.** Des packages services et repositories sans usage, et des handlers d'exceptions métier sans aucune exception métier, ne se testent qu'avec une route artificielle. Correction : S4 se limite au frontend (Jinja2, httpx, page d'erreur). Les couches et le mapping exception → HTTP apparaissent dans F1, à leur premier usage réel.
3. **`fiche.md` pousse à inventer.** Il exige un « signal » et une « métrique ». Pour des features imposées par le cahier, l'agent risque de les fabriquer, ce que CLAUDE.md interdit. Correction : le signal devient « exigence §2 du cahier » ; hypothèse et métrique deviennent facultatives et sont fournies par vous.

**Important**
4. **Le processus du socle est trop lourd.** Cinq cycles fiche, plan, reviewer, validation et PR pour de l'infrastructure, c'est disproportionné par rapport au cours. Proposition : une seule fiche technique et un seul plan pour S1 à S5, avec une branche et une PR par étape.
5. **Conventions de nommage absentes.** `implementer.md` impose `feature/nom-court` et `PLAN-NNN`. Il faut prévoir `chore/socle-*` et une numérotation pour le socle, par exemple SOCLE-001.
6. **S3 incomplet.**
   - Il manque `alembic upgrade head` automatique au démarrage du conteneur, que bootstrap Phase B exige.
   - La stratégie de base de test n'est pas décidée : base dédiée sur le même serveur, création, et remise à zéro par transaction ou par TRUNCATE.
7. **F1 : cookie HttpOnly sans CSRF.** La séance 5 traite le CSRF. Il faut le décider au minimum avec SameSite, et documenter le choix.
8. **Hypothèses présentées comme des exigences.**
   - « Disponible » au sens d'un créneau libre (F4) n'est pas dans le cahier.
   - La FK composite de F6 est sur-dimensionnée : `UNIQUE(reservation_id)` suffit.
   - « Après emprunt » dépend de `now()`, donc ne peut pas être un CHECK en base. C'est une règle de service, à dire explicitement.
   - Les statuts de réservation (annulation, retour) de F5 sont à arbitrer.
9. **F3 : il manque `CHECK (start < end)`, l'usage de `timestamptz` et le choix de bornes `[)` pour les créneaux adjacents.** La traduction de l'erreur 23P01 en exception métier doit se faire dans le repository ou le service, jamais dans le router.
10. **Reviewer.** Que l'agent principal écrive le fichier de revue est acceptable, mais il faut deux choses :
    - recopier la revue verbatim, sans reformulation ;
    - corriger la phrase « sauf le fichier de revue » dans `reviewer.md`, qui devient fausse.
11. **Commit initial sur main.** Il faut votre autorisation explicite, tracée dans le journal. Le contenu doit être limité à `.gitignore`, `.gitattributes`, `CLAUDE.md`, `.claude/` et `doc/`. Il faut vérifier que `doc/sources` (le PDF) peut être versionné.

**Mineur**
12. **Fichiers oubliés :**
    - `doc/runbook.md`, `doc/retour-experience.md`, un `README.md` à la racine ;
    - `.dockerignore`, les dépendances de chaque service (requirements ou pyproject), la configuration pytest ;
    - `doc/architecture/matrice-autorisation.md`.
13. **`.gitignore` incomplet.** Ajouter `__pycache__`, `.venv`, `.pytest_cache` et `.coverage`. `.gitattributes` doit forcer LF sur les `*.sh`, sous WSL.
14. **ADR-002 est prématuré.** Mieux vaut le compléter au fil des étapes (par exemple argon2-cffi, pwdlib ou passlib, à décider en S5).
15. **`cloture.md` n'est pas adapté au travail solo.** Il dit encore « mergée par un humain » et prévoit une PR de doc ; c'est cohérent mais à confirmer.
16. **S5 option B.** `JWT_SECRET` obligatoire impose de mettre à jour `.env.example` et le compose dès S5. C'est à inscrire dans le plan.

**Ce qui tient :** l'ordre F1 à F6 est cohérent (F4 « disponible » dépend de F3), et la correction de `demarrage.md` est juste.

---

## Suites données (par l'agent)

- Intégrées dans le rapport v2 puis appliquées à l'étape 0 : 1, 2, 3, 4, 5, 6, 10, 11, 12, 13, 14, 15, 16. Les points 7, 8 et 9 sont reportés aux fiches F1, F3, F4 et F6.
- Nuancées : 8 (FK composite) — remplacée par la suppression de la colonne `author_id` des avis (l'auteur se déduit de la réservation), plus simple et qui garantit le même invariant ; 9 (`timestamptz`) — la granularité des créneaux reste une décision métier, prise dans la fiche de la réservation.
