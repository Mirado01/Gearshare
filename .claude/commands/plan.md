---
description: Rédige le plan d'implémentation du MVP d'une feature validée, puis le fait critiquer
argument-hint: <identifiant de la fiche, ex. FEATURE-001>
---
Fiche validée : $ARGUMENTS (dans `doc/features/`). Ne code rien.

Rédige `doc/implementation-plans/PLAN-NNN.md` pour le MVP uniquement, découpé du bas vers le haut (prérequis/base → métier → API → frontend). Chaque étape est un commit cohérent, testable seul, qui laisse l'application fonctionnelle, avec : Objectif (une phrase), Fichiers touchés (chemins précis), Changements, Tests à écrire (noms), AC couverts, Vérification (commande qui prouve la fin de l'étape). Ajoute le tableau de traçabilité AC → tests (une ligne sans test = critère non livré), les migrations et leur retour arrière, les risques.
Puis lance le sous-agent `reviewer` sur la fiche et le plan. Recopie sa critique telle quelle (sans reformulation) dans `doc/reviews/PLAN-NNN-review.md`, puis ajoute sous elle une section « Suites données » : remarques intégrées (où) et remarques écartées (avec la raison). Intègre les remarques retenues dans le plan. STOP : attends notre validation du plan.
