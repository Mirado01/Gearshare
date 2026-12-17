# FEATURE-005 — Consulter son historique de prêts

- **Statut :** implémentée sur `feature/historique-prets`, **validée par l'équipe le 2026-12-17** (voir § 10). Comportement implémenté conforme aux AC-1 à AC-12, sans écart. Rédigée par l'agent le 2026-12-17, critique du `reviewer` intégrée (`doc/reviews/PLAN-FEATURE-005-review.md`), après les réponses de l'équipe aux trois questions métier (§ 7, D1 à D3). L'équipe a délégué la suite (plan, implémentation) dans sa demande du 2026-12-17 ; validation finale à venir.
- **Branche :** `feature/historique-prets`, créée depuis `main` `7527338` (FEATURE-004 et le correctif `fix/tests-execution-unique` inclus).
- **Réutilise :** les comptes et le jeton (FEATURE-001), les annonces (FEATURE-002), les réservations et la date de Paris (FEATURE-004, D4).

## 1. Problème et signal

Un étudiant qui a réservé du matériel, ou dont les objets sont réservés, n'a aujourd'hui aucun endroit où retrouver ses emprunts et ses prêts : il ne voit que les périodes anonymes d'une annonce (FEATURE-004, D7).

**Signal :** exigence officielle, cahier des charges § 2, fonctionnalité 5 « Consulter leur historique de prêts », et § 1 « suivre leurs prêts et emprunts ». Le cadrage du cours la cite parmi les fonctionnalités de base (synthèse, p. 16) et place l'historique dans le parcours « Gérer son compte » : « Inscription/connexion → authentification JWT → profil → historique et actions autorisées » (p. 17). Aucun retour d'utilisateur n'a été recueilli.

## 2. Hypothèse et métrique

Non renseignées par l'équipe (fonctionnalité officielle).

## 3. Utilisateurs

Tout étudiant connecté, dans ses deux rôles : **emprunteur** (il a réservé l'objet d'un autre) et **prêteur** (un autre a réservé l'un de ses objets).

## 4. User stories et critères d'acceptation

- **US-1 :** en tant qu'étudiant connecté, je vois mes emprunts (à venir, en cours, terminés) avec l'objet, les dates et l'e-mail du propriétaire, pour organiser la remise.
- **US-2 :** en tant que prêteur, je vois les réservations faites sur mes objets, avec l'e-mail de l'emprunteur.
- **US-3 :** personne ne peut voir l'historique d'un autre étudiant.

**Statut d'une réservation** (D2), calculé par l'API avec « aujourd'hui » = date de Paris (comme FEATURE-004, D4) ; les jours de début et de fin sont inclus :

| Statut (API) | Libellé | Condition |
|---|---|---|
| `a_venir` | À venir | `start_date` > aujourd'hui |
| `en_cours` | En cours | `start_date` ≤ aujourd'hui ≤ `end_date` |
| `terminee` | Terminée | `end_date` < aujourd'hui |

« Terminée » signifie que la période est passée : il n'existe ni annulation, ni confirmation de retour (FEATURE-004, D3 ; ici D2). C'est ce statut que FEATURE-006 (avis) pourra utiliser.

### API (backend)

- **AC-1 — Mes emprunts.** Given un étudiant authentifié qui a réservé des objets d'autres étudiants, When il envoie `GET /users/me/borrowings`, Then 200 et la liste de **ses** réservations : `id`, `item_id`, `item_title`, `start_date`, `end_date`, `status`, `owner_email` (propriétaire de l'objet). Ordre (D5) : les réservations en cours, puis à venir (de la plus proche à la plus lointaine), puis terminées (de la plus récente à la plus ancienne) ; à date de début égale, `id` décroissant [rF5, I1].
- **AC-2 — Mes prêts.** Given un étudiant authentifié dont des objets ont été réservés, When il envoie `GET /users/me/loans`, Then 200 et la liste des réservations faites sur **ses** objets : `id`, `item_id`, `item_title`, `start_date`, `end_date`, `status`, `borrower_email` (emprunteur), même tri.
- **AC-3 — Statut.** Le `status` suit le tableau ci-dessus. Cas limites : début = aujourd'hui → `en_cours` ; fin = aujourd'hui → `en_cours` ; fin = hier → `terminee` ; début = demain → `a_venir` ; réservation d'un seul jour aujourd'hui → `en_cours`.
- **AC-4 — Isolation.** Seul le titulaire du jeton est concerné : les routes n'ont aucun paramètre d'utilisateur, et un paramètre ajouté (`?user_id=…`) est sans effet. Les réservations entre deux autres étudiants n'apparaissent jamais ; une réservation n'apparaît dans les emprunts que pour son emprunteur, dans les prêts que pour le propriétaire de l'objet. Aucun champ interne (`password_hash`, `borrower_id`, `owner_id`) n'est exposé ; l'e-mail de l'autre partie n'est visible que des deux parties (D3).
- **AC-5 — Historique vide.** Sans emprunt ou sans prêt, 200 et `[]`.
- **AC-6 — Non authentifié.** Sans jeton, jeton invalide, expiré, ou jeton valide dont le compte n'existe pas [rF5, m5] → 401 `{"detail":"Authentification requise"}` avec `WWW-Authenticate: Bearer` (mécanisme de FEATURE-001).
- **AC-7 — Base indisponible.** 503, jamais 500 (mécanisme commun, `errors.py`).
- **AC-8 — Pas de N+1.** Chaque liste est lue en **une seule requête SQL** (jointures avec l'objet et le compte), quel que soit le nombre de réservations, d'objets ou d'autres parties [rF5, I2] (CLAUDE.md, « Éviter le N+1 »).

### Frontend — page « Mon historique » `/historique`

- **AC-9 — Affichage.** La navigation propose « Mon historique ». La page affiche deux parties, « Mes emprunts » et « Mes prêts » ; chaque ligne montre le titre de l'objet (lien vers `/materiel/{id}`), « du JJ/MM/AAAA au JJ/MM/AAAA », le libellé du statut (« À venir », « En cours », « Terminée ») et l'e-mail de l'autre partie (« Propriétaire : … » ou « Emprunteur : … »). Tout est échappé par Jinja2 ; la page n'est pas mise en cache (`no-store`).
- **AC-10 — Listes vides.** « Vous n'avez encore rien emprunté. » et « Aucune réservation sur vos objets. ».
- **AC-11 — Erreurs.** Pas de session → 303 `/connexion` ; API 401 → cookie effacé, 303 `/connexion` ; API injoignable ou 503 → page 503 ; réponse hors contrat (statut inattendu, corps invalide, statut inconnu) → page 502.
- **AC-12 — Pas de règle métier dans le frontend.** Le frontend affiche le statut reçu de l'API ; il ne compare aucune date.

## 5. Hors périmètre

Annulation, modification ou acceptation d'une réservation (FEATURE-004, D3) ; clôture explicite d'un prêt (D2) ; avis (FEATURE-006) ; filtres, tri au choix, pagination, export ; historique d'un autre étudiant ; notifications.

## 6. Évaluation technique

- **Base :** aucune migration. Les index existants suffisent : `ix_reservations_borrower_id` (emprunts), `ix_items_owner_id` (prêts), l'index GiST de `excl_reservations_creneau` qui commence par `item_id` (jointure).
- **Métier :** le calcul du statut est une règle du service (fonction pure, testée seule) ; « aujourd'hui » vient de la dépendance `Aujourdhui` de FEATURE-004.
- **API :** deux routes de lecture sur le compte courant, schémas `EmpruntRead` et `PretRead` (`response_model`), `status` typé `Literal`.
- **Autorisation :** par construction, le filtre est l'identifiant du titulaire du jeton ; aucune ressource d'un autre n'est adressable, donc ni 403 ni 404.
- **Frontend :** une page protégée en lecture (comme `/profil`), deux appels à l'API, aucun formulaire donc pas de CSRF.
- **Risques :** fuite d'un historique d'autrui (couvert par AC-4, tests à trois comptes) ; requêtes N+1 (AC-8) ; frontière de date (AC-3, jour fixé par la dépendance dans les tests).
- **Taille :** S à M (aucune migration ; deux requêtes, deux routes, une page).

## 7. Décisions

### Prises par l'équipe (2026-12-17, réponses aux questions de l'agent)

- **D1 — Les deux côtés :** l'historique montre les emprunts **et** les prêts (« suivre leurs prêts et emprunts », § 1).
- **D2 — Statuts calculés par dates :** à venir, en cours, terminée, sans nouvelle colonne ni migration ; pas de clôture explicite.
- **D3 — E-mail entre les deux parties :** le prêteur voit l'e-mail de l'emprunteur et l'emprunteur celui du propriétaire ; les périodes publiques de l'annonce restent anonymes (FEATURE-004, D7).

### Prises par l'agent (par délégation, réversibles)

- **D4 — Routes :** `GET /users/me/borrowings` et `GET /users/me/loans` (sous-ressources du compte courant, en anglais comme le reste de l'API), dans le router des réservations.
- **D5 — Ordre :** groupé par statut, en cours, puis à venir, puis terminées. Les réservations à venir vont de la plus proche à la plus lointaine ; les autres, de la plus récente à la plus ancienne ; à date de début égale, `id` décroissant. Comme l'ordre dépend du jour, il est fait par le service [rF5, I1].
- **D6 — Pas de pagination :** le volume d'un étudiant reste faible au MVP ; limite documentée.
- **D7 — Codes de statut stables** (`a_venir`, `en_cours`, `terminee`), libellés en français choisis par le frontend.
- **D8 — Une seule page** `/historique` avec deux parties, plutôt que deux pages.

## 8. MVP et itérations

- **MVP :** AC-1 à AC-12.
- **Plus tard (hors MVP, à valider) :** pagination, filtres par statut, clôture explicite si FEATURE-006 en a besoin.

## 9. Questions ouvertes (pour la validation finale)

- **Q1 :** les décisions D4 à D8 de l'agent conviennent-elles ?

## 10. Validation de l'équipe (2026-12-17)

- **Q1 :** toutes les décisions D4 à D8 sont validées, sans réserve.
- **Limites acceptées pour cette version :** absence de pagination, de filtre, de tri personnalisé et de clôture explicite.
- Aucune nouvelle revue complète ni modification fonctionnelle supplémentaire.
