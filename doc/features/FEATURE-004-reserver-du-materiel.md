# FEATURE-004 — Réserver du matériel sur un créneau

- **Statut :** implémentée sur `feature/reserver-materiel`, **validée par l'équipe le 2026-12-17** (D4 à D9 : voir § 10). Rédigée par l'agent le 2026-12-17, dans le cadre de l'autorisation de bout en bout de l'équipe. Les décisions D1 à D3 ont été **prises par l'équipe** le 2026-12-17, en réponse aux questions de l'agent ; les décisions marquées *(agent)* sont prises par délégation et sont à relire à la validation finale.
- **Fonctionnalité officielle :** n° 4 du cahier des charges (§ 2), « Réserver du matériel sur un créneau ».
- **Dépend de :** FEATURE-001 (comptes, jeton, session, CSRF), FEATURE-002 (annonces, page de l'annonce), FEATURE-003 (recherche ; Q1 validée : « la vérification réelle de disponibilité sera traitée dans FEATURE-004, au moment du choix du créneau »).

## 1. Problème et signal

Un étudiant qui trouve une annonce ne peut pas réserver l'objet : rien n'empêche deux étudiants de prévoir le même objet sur les mêmes jours.

**Signal :** exigence n° 4 du cahier des charges (§ 2). Aucun retour d'utilisateur n'a été recueilli.

## 2. Hypothèse et métrique

Non renseignées par l'équipe.

## 3. Utilisateurs

Étudiants connectés qui empruntent ; propriétaires d'annonces (qui ne peuvent pas réserver leur propre objet).

## 4. User stories et critères d'acceptation

- **US-1 :** en tant qu'étudiant connecté, depuis une annonce trouvée par la recherche, je vois les périodes déjà réservées et je réserve l'objet du jour J au jour K inclus.
- **US-2 :** en tant qu'étudiant, si les jours choisis sont déjà pris, je le sais immédiatement et je peux choisir d'autres jours.

Parcours du cours (synthèse, p. 17) : « Recherche → filtres → consultation d'une annonce → choix d'un créneau → vérification de disponibilité → confirmation ».

### API (backend)

- **AC-1 — Réservation nominale.** Given un étudiant authentifié et un objet d'un autre étudiant, libre du jour J au jour K, When il envoie `POST /reservations` `{"item_id", "start_date", "end_date"}` (dates ISO `AAAA-MM-JJ` ; pydantic tolère aussi un horodatage Unix ou `AAAA-MM-JJT00:00:00`, sans danger [rF4, m2]), Then 201 et `ReservationRead` (`id`, `item_id`, `borrower_id`, `start_date`, `end_date`, `created_at`) ; l'emprunteur est le titulaire du jeton ; les deux jours sont inclus ; une réservation d'un seul jour (`start_date == end_date`) est acceptée.
- **AC-2 — Conflit de créneau.** Given une réservation existante de l'objet du 10 au 12, When une autre demande couvre au moins un de ces jours (chevauchement partiel, inclusion, englobement, ou seulement le jour 12 ou le jour 10 ; dans l'exemple, les jours sont relatifs à aujourd'hui), Then 409 `{"detail":"Créneau déjà réservé"}` et rien n'est enregistré. Une demande **adjacente** (du 13 au 15, ou du 7 au 9) est acceptée ; les mêmes jours sur un **autre** objet aussi. La règle est garantie **par la base** (contrainte d'exclusion), y compris pour deux demandes simultanées.
- **AC-3 — Son propre objet.** Given le propriétaire de l'objet, When il tente de le réserver, Then 403 `{"detail":"Vous ne pouvez pas réserver votre propre objet"}`.
- **AC-4 — Objet inexistant.** → 404 `{"detail":"Objet introuvable"}`.
- **AC-5 — Données invalides → 422, sans recopier la saisie.** `end_date` avant `start_date` ; `start_date` avant aujourd'hui (date de Paris), avec le corps fixe `{"detail":"La réservation ne peut pas commencer dans le passé"}` [rF4, m3] ; date absente, mal formée ou impossible (`2027-02-30`) ; `item_id` absent, non entier, ≤ 0 ou au-delà de BIGINT ; champ non prévu (ex. `borrower_id`). Une réservation qui commence aujourd'hui est acceptée.
- **AC-6 — Authentification.** Sans jeton, jeton altéré ou expiré → 401 + `WWW-Authenticate: Bearer`, rien n'est enregistré.
- **AC-7 — Périodes réservées d'un objet.** `GET /items/{item_id}/reservations` → 200 et la liste `[{"start_date","end_date"}]` des réservations de cet objet **qui ne sont pas terminées** (`end_date` ≥ aujourd'hui), triées par date de début ; liste vide possible. Aucune identité d'emprunteur n'est exposée. Objet absent → 404 ; identifiant invalide → 422 ; non authentifié → 401.
- **AC-8 — Base.** Table `reservations` : toutes colonnes `NOT NULL` ; clés étrangères vers `items` et `users` ; CHECK `end_date >= start_date` ; contrainte d'exclusion GiST `(item_id WITH =, daterange(start_date, end_date, '[]') WITH &&)` (extension `btree_gist`). Migration 0004 réversible.
- **AC-9 — Base indisponible.** → 503 `{"detail":"Service indisponible"}`.

### Frontend — page de l'annonce `/materiel/{id}`

- **AC-10 — Affichage.** La page de l'annonce (FEATURE-002) affiche aussi les périodes déjà réservées à venir (« du 10/01/2027 au 12/01/2027 ») ou « Aucune réservation à venir », et un formulaire « Réserver » (date de début, date de fin, jeton anti-CSRF).
- **AC-11 — Réservation réussie.** `POST /materiel/{id}/reservations` : CSRF vérifié en premier (403 sans appel à l'API) ; succès → 303 vers `/materiel/{id}?reservation=confirmee`, qui affiche le message fixe « Votre réservation est confirmée. » et la nouvelle période dans la liste.
- **AC-12 — Refus.** API 409 → page de l'annonce réaffichée en 409 avec « Ce créneau est déjà réservé : choisissez d'autres dates. » et les dates saisies ; 422 → réaffichée en 422 avec « Dates invalides : vérifiez-les puis réessayez. » ; 403 → réaffichée en 403 avec « Vous ne pouvez pas réserver votre propre objet. » ; 404 → page 404 ; pas de session ou 401 → cookie effacé, 303 `/connexion` ; 503 → page 503 ; réponse hors contrat → page 502. Pour réafficher la page, l'annonce et ses périodes sont relues : si cette relecture renvoie « introuvable » (par exemple un identifiant au-delà de BIGINT que l'API refuse en 422), la page 404 s'affiche ; « session refusée » → connexion ; 503 et 502 suivent le chemin commun [rF4, m4].
  - **Révision du 2026-12-18, demandée puis validée par l'équipe le 2026-12-18 ([ADR-009](../adr/ADR-009-messages-d-erreur-precis.md)) :** 409 → « Ce créneau chevauche une réservation existante. » ; 403 → « Vous ne pouvez pas réserver votre propre matériel. » ; 422 au corps d'AC-5 → « La date de début doit être aujourd'hui ou ultérieure. » (reconnaissance par égalité exacte, acceptée provisoirement ; si le corps change, message de secours ci-dessous) ; 422 « fin avant début » → « La date de fin doit être identique ou postérieure à la date de début. » ; tout autre 422 → « Veuillez vérifier les dates saisies. ». Tests : `frontend/tests/test_messages_precis.py`, `test_reserver.py`.
- **AC-13 — Pas de règle métier dans le frontend.** Les dates saisies sont transmises telles quelles ; aucun attribut `min`, `max`, `required` ; l'API seule juge les dates et la disponibilité.

## 5. Hors périmètre

- **Annulation** et modification d'une réservation (décision D3 de l'équipe).
- **Acceptation ou refus par le propriétaire** (D2 : confirmation immédiate).
- Liste « mes réservations » et historique : FEATURE-005.
- Filtre de la recherche par créneau (voir D8).
- Notifications.

## 6. Évaluation technique

- **Base :** migration 0004 : `CREATE EXTENSION IF NOT EXISTS btree_gist` (extension fournie avec PostgreSQL, « trusted » : nécessaire pour mêler `=` sur `item_id` et `&&` sur la période dans une même contrainte d'exclusion), table `reservations`, contrainte d'exclusion, index sur `borrower_id` (historique à venir). La contrainte d'exclusion crée elle-même un index GiST, qui sert aussi la lecture des périodes d'un objet.
- **Métier (service) :** objet existant → pas son propre objet → pas dans le passé → insertion ; la violation de la contrainte d'exclusion (SQLSTATE 23P01) est traduite en exception neutre dans le repository (point de sauvegarde, comme pour l'e-mail en doublon de FEATURE-001), puis en `CreneauIndisponible` → 409.
- **API :** `POST /reservations` (collection au pluriel, synthèse du cours § 2.4, p. 5) ; `GET /items/{item_id}/reservations` (sous-ressource de l'objet).
- **Frontend :** page de l'annonce enrichie ; nouvelle route `POST /materiel/{id}/reservations`.
- **Risques :**
  - **R1 :** violation d'exclusion non traduite → 500 : traduction testée.
  - **R2 :** deux demandes simultanées : la contrainte de base tranche, la seconde reçoit 409.
  - **R3 :** dates extrêmes (`9999-12-31`) : PostgreSQL les accepte (`daterange` jusqu'à l'an 5874897).
  - **R4 :** fuseau horaire : « aujourd'hui » calculé en `Europe/Paris`.
- **Taille :** M. Une table avec contrainte d'exclusion, deux routes, une page enrichie.

## 7. Décisions

### Prises par l'équipe (2026-12-17)

- **D1 — Créneaux à la journée :** date de début et date de fin **incluses**.
- **D2 — Confirmation immédiate :** si le créneau est libre, la réservation est créée et confirmée ; sinon 409. Pas de statut.
- **D3 — Pas d'annulation** dans cette fonctionnalité.

### Prises par l'agent (par délégation, réversibles)

- **D4 — « Aujourd'hui »** est la date courante à Paris (`Europe/Paris`) ; une réservation ne peut pas commencer avant. Elle est fournie à la couche HTTP par une dépendance FastAPI, que les tests fixent [rF4, I1].
- **D5 — Pas de durée maximale ni d'horizon maximal** de réservation : aucune règle de ce type n'est demandée. Limite documentée.
- **D6 — Le propriétaire ne peut pas réserver son propre objet (403)** : c'est le seul cas « sans permission » ; il découle du sens de « prêt entre étudiants ».
- **D7 — Les périodes réservées d'un objet sont visibles par tout étudiant connecté, sans l'identité de l'emprunteur** (donnée personnelle inutile pour choisir des dates).
- **D8 — La recherche (FEATURE-003) n'est pas modifiée :** `GET /items` sans paramètre continue de renvoyer toutes les annonces (engagement de la fiche FEATURE-003). La disponibilité se voit sur l'annonce et se vérifie à la réservation, comme le parcours du cours et Q1 de FEATURE-003 le prévoient.
- **D9 — Confirmation par redirection** vers `/materiel/{id}?reservation=confirmee` (message fixe) plutôt que par une page de réservation dédiée : pas de route de lecture d'une réservation, qui relève de l'historique (FEATURE-005). **Limite acceptée :** le message s'affiche aussi pour quiconque ouvre ce lien sans avoir réservé (aucune donnée exposée) [rF4, m5].

## 8. MVP et itérations

- **MVP :** réserver, refuser les conflits, voir les périodes prises.
- **Plus tard :** historique (FEATURE-005), avis (FEATURE-006) ; annulation, acceptation par le propriétaire, filtre par créneau dans la recherche : facultatifs, à décider par l'équipe.

## 9. Questions ouvertes (pour la validation finale)

- **Q1 :** D4 à D9 conviennent-elles, en particulier D6 (403 pour son propre objet) et D8 (recherche inchangée) ?

## 10. Validation de l'équipe (2026-12-17)

Décisions de l'équipe, dans ses termes :

- **D4 :** une réservation ne peut pas commencer avant aujourd'hui, selon la date de Paris.
- **D5 :** aucune durée maximale ni date limite future.
- **D6 :** le propriétaire ne peut pas réserver son propre objet (403).
- **« D7 » de l'équipe :** la recherche reste inchangée, sans filtre par disponibilité. Cela correspond à **D8** de cette fiche.
- **« D8 » de l'équipe :** les périodes réservées sont consultables sur l'annonce, et la disponibilité est vérifiée lors de la réservation. Cela correspond à **D7** de cette fiche (périodes visibles, sans l'identité des emprunteurs) et à D8.
- **D9 :** confirmation par redirection vers l'annonce avec le paramètre `reservation=confirmee`.
- **Limites mineures acceptées,** notamment l'affichage possible du message de confirmation sans réservation réelle.
- Bilan technique et tests acceptés ; pas de nouvelle revue complète ni de correction secondaire.

_Note de l'agent :_ la numérotation de D7 et D8 dans la validation de l'équipe est inversée par rapport à la fiche. Les deux décisions sont validées ; la correspondance est notée ci-dessus, sans modifier le texte de l'équipe.
