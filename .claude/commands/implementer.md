---
description: Implémente un plan validé étape par étape (tests, commits, docs), vérifie, fait relire et prépare la PR
argument-hint: <identifiant du plan, ex. PLAN-001>
---
Plan validé : $ARGUMENTS (dans `doc/implementation-plans/`). Respecte CLAUDE.md.

1. Crée la branche depuis `main` à jour : `feature/nom-court` pour une fonctionnalité, `chore/socle-sN` pour une étape du socle (plan `PLAN-SOCLE-NNN`). Pour le socle, une branche et une PR par étape du plan.
2. Pour chaque étape du plan, dans l'ordre : écris d'abord les tests (Given/When/Then, à partir des AC), puis le code, sans toucher de fichier hors plan ; lance les tests et colle la sortie ; mets à jour la doc concernée et coche l'étape dans le plan avec ce qui a été vérifié ; fais un commit conventionnel. Migration Alembic : montre le fichier généré et vérifie le retour arrière ; STOP si elle est destructive ou risquée. Un choix structurant imprévu ou un blocage de plus d'une vingtaine de minutes : STOP.
3. Vérification globale : toute la suite + couverture ; tableau AC → tests rempli avec les vrais noms de tests ; `docker compose down -v` puis `up --build` et exécution des parcours concernés (nominal, erreurs, permissions) ; `.env.example`, runbook et migrations à jour. Rapport dans `doc/agent/verification-NNN.md`.
4. Lance le sous-agent `reviewer` sur le diff complet. Recopie sa revue telle quelle dans `doc/reviews/` ; pour chaque défaut retenu : un test qui échoue, la correction, un commit `fix:` distinct.
5. Pousse la branche et prépare la description de PR (problème et hypothèse avec lien vers la fiche, changements par étape, AC et tests, migrations, commandes exécutées avec leur résultat, points à relire en priorité, hors périmètre). Ne merge pas.
6. Journalise dans `doc/agent/journal.md` (erreurs comprises). STOP : PR prête pour la review d'un membre de l'équipe. Tant que l'équipe compte une seule personne : review = critique du sous-agent `reviewer` + relecture humaine tracée dans `doc/reviews/`, en précisant explicitement qu'il ne s'agit pas d'une review par un pair.
