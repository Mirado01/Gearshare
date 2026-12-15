---
description: Rédige la fiche feature (PRD) d'une fonctionnalité, sans coder
argument-hint: <nom de la feature et signal observé>
---
Fonctionnalité étudiée : $ARGUMENTS

Ne code rien. Relis @doc/cahier-des-charges.md (sections 6 et 12) puis rédige `doc/features/FEATURE-NNN-nom.md` (NNN = numéro suivant) avec : 1 Problème et signal qui le prouve (pas une solution déguisée) ; 2 Hypothèse « Si nous [changement], alors [utilisateurs] [comportement] » et métrique ; 3 Utilisateurs ; 4 User stories et critères AC-1, AC-2… en Given/When/Then, refus compris (non connecté, pas le droit, ressource absente, doublon, donnée invalide) ; 5 Hors périmètre ; 6 Évaluation technique (base, métier, API, autorisation, frontend, risques, taille S/M/L justifiée) ; 7 Options et compromis (2 ou 3 sur les choix structurants, sans trancher) ; 8 MVP et itérations ; 9 Questions ouvertes.
Si le signal n'est pas fourni, pose la question au lieu de l'inventer. Journalise dans `doc/agent/journal.md`. STOP : attends notre validation et nos réponses.
