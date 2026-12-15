# Cadrage initial — 2026-12-15

> **Nature de ce document :** synthèse, rédigée par l'agent, de ses deux rapports de cadrage présentés en conversation le 2026-12-15. Ce n'est pas le texte intégral, qui n'a pas été exporté. Les prompts d'origine sont dans `prompts/2026-12-15-cadrage.md` et les critiques du reviewer dans `../reviews/CADRAGE-review-1.md` et `CADRAGE-review-2.md`.
>
> Chaque élément est marqué **[Décision équipe]** (validé par nous), **[Décision agent]** (choix technique secondaire tranché par l'agent sur notre délégation, révisable) ou **[Proposition]** (en attente d'une fiche).

## 1. Déroulé

1. **Prompt 1.** Nous avons demandé un cadrage sans création de fichier. L'agent a lu CLAUDE.md, le cahier des charges, le PDF (21 pages) et `.claude/`, puis a fait critiquer son brouillon par le reviewer (revue 1). Il a ensuite présenté le rapport v1 avec 11 questions.
2. **Prompt 2.** Nous avons répondu à Q1 : départ de zéro. L'agent a révisé le cadrage, l'a fait critiquer (revue 2) et a présenté le rapport v2 avec 14 arbitrages ouverts.
3. **Prompt 3.** Nous avons demandé d'avancer concrètement, en laissant l'agent trancher les choix techniques secondaires. L'agent a réalisé l'étape 0, puis préparé SOCLE-001.

## 2. Exigences officielles retenues

- **Cahier §2 :** 6 fonctionnalités (compte, publication, recherche, réservation sur créneau, historique, avis).
- **Cahier §3-4 et PDF p.16 :** 3 services Docker (frontend Python distinct, backend FastAPI, PostgreSQL 17) et une stack imposée.
- **PDF p.18 :** démarrage par `git clone`, `cp .env.example .env`, puis `docker compose up`, testé réellement.
- **Cahier §6 et PDF p.18-19 :** processus fiche → plan → validation → implémentation → tests → PR → review → merge → documentation. Chaque AC est relié à un test Given/When/Then.
- **PDF p.21 :** 4 axes d'évaluation (processus agentique, qualité technique, flux d'équipe, rendu et recul critique).

## 3. Incohérences relevées

- **Socle :** la p.16 dit que « le socle est construit pendant les TP », alors que notre dépôt est vide. **[Décision équipe]** Nous partons de zéro (ADR-000).
- **Commandes `.claude/` :** elles renvoyaient à des sections inexistantes du cahier (12, 16, « annexe ») et parlaient de « 5 parcours ». `/bootstrap` supposait un code existant. La review par « un membre » est impossible en solo. Tout cela est corrigé à l'étape 0.
- **Parcours de la p.17 :** « Gérer une réservation » (acceptation, refus, annulation) n'a pas de fonctionnalité officielle correspondante. Ce point sera tranché dans la fiche de la réservation.
- **Rôles :** CLAUDE.md parlait de « rôle », mais aucun rôle n'est défini. **[Décision agent]** Le MVP n'a pas de rôle global (ADR-001).

## 4. Feuille de route

- **Étape 0 :** initialisation (commit initial, corrections, traces, ADR).
- **Socle SOCLE-001**, une PR par étape :
  - S1 : Docker (séance 0) ;
  - S2 : API et tests (séances 1 et 2) ;
  - S3 : PostgreSQL, SQLAlchemy et Alembic (séances 3 et 4) ;
  - S4 : frontend distinct (séance 4) ;
  - S5 : primitives de sécurité (séance 5).
- **Fonctionnalités**, dans cet ordre : F1 Compte, F2 Publication, F3 Réservation, F4 Recherche (après F3, pour que « disponible » ait un sens), F5 Historique, F6 Avis.
- **Clôture :** `/demarrage`, puis `/retex`.

## 5. Questions métier reportées aux fiches

Chacune sera tranchée par nous au point d'arrêt de la fiche concernée :

- **Granularité des créneaux :** à la journée ou à l'heure (F3).
- **Cycle de vie d'une réservation :** confirmation immédiate ou acceptation par le propriétaire, annulation, et définition d'un emprunt « terminé » (F3 et F6).
- **Sens de « disponible » dans la recherche** (F4).
- **Options facultatives :** modification et désactivation d'un objet, catégories, pagination, changement de mot de passe, suppression du compte (F1, F2 et F4).
- **Objet de l'avis** et sa visibilité (F6).
- **Jeton CSRF** en plus de SameSite et POST (F1).

## 6. Propositions de modèle de données (à confirmer fiche par fiche)

- **`users` :** email unique insensible à la casse, `password_hash` jamais exposé.
- **`items` :** clé étrangère vers le propriétaire (`ON DELETE RESTRICT`).
- **`reservations` :** période avec bornes `[)` et contrainte d'exclusion `btree_gist` contre les chevauchements. La violation est traduite en 409 grâce à un `flush()` dans le repository.
- **`reviews` :** `UNIQUE(reservation_id)`, note `CHECK 1..5`, sans colonne `author_id` (l'auteur se déduit de la réservation).

## 7. Erreurs de l'agent repérées pendant le cadrage

- **Revue 1, point 1 :** l'agent avait classé la question du socle des TP comme une simple « incohérence ». Le reviewer a montré qu'elle conditionnait tout le périmètre. Elle est devenue Q1.
- **Revue 1, point 2 :** l'agent avait intégré au MVP des pistes que le PDF classe facultatives (filtres, pagination, édition et désactivation d'objet). Elles sont repassées en options.
- **Revue 1, point 5 :** l'agent proposait un commit centralisé sans `flush()`, ce qui aurait transformé une violation de la contrainte d'exclusion en erreur 500.
- **Revue 2, points 1 et 2 :** dans le premier découpage du socle, un backend répondait déjà avant que son test soit écrit (S1), et S4 créait des couches vides. Le découpage a été corrigé.
