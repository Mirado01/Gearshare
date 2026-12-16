# Prompt de préparation de S3a — 2026-12-16

Prompt réellement envoyé à l'agent (Claude Code), recopié tel quel.

> Nous avons terminé et fusionné S2 dans main (commit 64d106e). Le répertoire de travail est propre.
>
> Nous pouvons maintenant préparer S3a : configuration, base de données de test et migrations Alembic.
>
> Commence par analyser les exigences correspondantes du PDF du cours, le cahier des charges, CLAUDE.md et le plan existant.
>
> Respecte le processus habituel :
> 1. Vérifier l'état Git et créer la fiche de S3a.
> 2. Analyser les critères d'acceptation et les relier aux tests.
> 3. Préparer le plan d'implémentation.
> 4. Faire critiquer ce plan par le reviewer et intégrer ses remarques.
> 5. Documenter les décisions techniques importantes et les risques.
>
> **Ne commence pas l'implémentation.** Arrête-toi après avoir présenté la fiche, le plan et la critique du reviewer pour validation humaine.
>
> Reste pragmatique : utilise des choix techniques raisonnables pour les détails secondaires et ne bloque que sur les décisions réellement importantes.
>
> N'invente aucune vérification ni trace.

## Prompt 2 — relecture humaine, décisions et corrections

Recopié dans `../../reviews/PLAN-SOCLE-S3a-review.md`, section « Relecture humaine — 2026-12-16 ». La consigne finale du prompt était :

> Mets à jour les documents concernés, puis présente-moi :
> - les corrections effectuées ;
> - les fichiers modifiés ;
> - les décisions D1 et D7 enregistrées ;
> - les éventuels risques restants.
>
> Respecte les règles de traçabilité : aucune commande, sortie ou vérification ne doit être inventée.

## Prompt 3 — feu vert pour l'implémentation

> Feu vert pour committer les documents préparatoires sur chore/socle-s3a-config-db et commencer l'implémentation de S3a.
>
> Décisions humaines :
> - D1 : sqlalchemy==2.0.59.
> - D7 : option b.
> - D2 à D6 : acceptés sous réserve des vérifications prévues.
> - Les quatre critères complémentaires proposés par l'agent sont acceptés, clairement identifiés comme complémentaires.
>
> Dernière précision EA-2 :
> Ajouter une vérification de création de TestClient(app), sans requête HTTP, dans un environnement sans DATABASE_URL et TEST_DATABASE_URL. Elle doit confirmer que la création du client ne déclenche ni lecture prématurée de configuration ni connexion à la base. Ne pas appeler /health.
>
> Ordre de travail :
> 1. Committer les documents préparatoires.
> 2. Vérifier réellement la compatibilité des dépendances dans un environnement isolé Python 3.12.14.
> 3. Exécuter pip check et le test d'import.
> 4. Si tout est compatible, commencer les commits d'implémentation selon le plan et la démarche TDD.
> 5. Si une incompatibilité est constatée, STOP et me présenter les sorties réelles avant toute modification de version.
>
> Respecter strictement les règles de traçabilité et les validations humaines prévues dans CLAUDE.md.
>
> Important : cette autorisation ne couvre PAS l'exécution de docker compose down -v. Demander un nouvel accord explicite juste avant cette commande.
>
> Ne commence pas S3b avant la fin de S3a et notre relecture.
