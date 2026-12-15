# ADR-000 — Construire le socle technique depuis zéro

- **Date :** 2026-12-15
- **Statut :** accepté
- **Décideurs :** l'équipe (une personne à ce jour). C'est une **décision humaine** : elle répond à la question Q1 du cadrage.

## Contexte

Le cahier de cadrage du professeur (synthèse du cours, p. 16) indique : « le socle GearShare (API, tests, PostgreSQL, architecture en couches, frontend, authentification) est construit progressivement pendant les TP. À la fin de la séance 6, ce socle existe. L'évaluation porte sur les fonctionnalités que nous ajoutons à ce socle. »

Nous ne disposons d'aucun code de TP. Notre dépôt Git est vide. Notre cahier des charges (§2) fait des six fonctionnalités officielles le périmètre du projet.

## Options envisagées

1. **Récupérer un socle de TP existant.** Impossible : nous n'en avons pas.
2. **Développer les fonctionnalités sans socle formalisé**, en construisant l'infrastructure au fil de l'eau. Écartée : chaque fonctionnalité mélangerait infrastructure et métier, les PR seraient trop grosses et le démarrage reproductible ne serait vérifié que tard.
3. **Construire d'abord un socle technique, sans règle métier, puis les six fonctionnalités.** Le socle suit la progression des séances 0 à 5 du cours.

## Décision

Nous retenons l'option 3. Le socle fait l'objet d'une fiche et d'un plan uniques (SOCLE-001), réalisés en 5 étapes S1 à S5, avec une branche et une PR par étape.

## Conséquences

- Nous assumons un écart avec la p. 16. Nous évaluons nous-mêmes la qualité d'un socle que le professeur supposait fourni par les TP.
- Le socle consomme du temps avant la première fonctionnalité. En contrepartie, chaque notion des séances 0 à 5 est appliquée et vérifiée une fois, isolément.
- Le socle ne contient aucune règle métier. Les tables métier (y compris `users`) apparaissent avec les fonctionnalités (voir ADR-002).
