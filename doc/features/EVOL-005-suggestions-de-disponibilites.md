# EVOL-005 — Suggestions de disponibilités

- **Statut :** fiche proposée par l'agent le 2026-12-18, **validée par l'équipe le 2026-12-18** avec les décisions du § 10. **Implémentée** sur `feature/suggestions-disponibilites` (commits `b3c7306` à `725ba01`), AC-1 à AC-15 reliés à des tests (voir le plan, traçabilité) ; validation finale de l'équipe à venir. Les règles marquées *(équipe)* ont été décidées par l'équipe ; celles marquées *(agent)* étaient des propositions de l'agent, validées le même jour.
- **Nature :** évolution **facultative** au regard du cahier des charges (§ 2 et § 8). L'équipe l'a retenue le 2026-12-18 pour la version enrichie du MVP ; voir [le plan des évolutions](../agent/plan-evolutions-post-mvp.md).
- **Nommage :** `EVOL-005` et non `FEATURE-007`. Le plan validé numérote les cinq évolutions EVOL-001 à EVOL-005 pour les distinguer des six fonctionnalités officielles.
- **Branche :** `feature/suggestions-disponibilites`, créée depuis `main` `47287c4`.
- **Décisions qui s'appliquent :** FEATURE-004 D1 (jours entiers, début et fin inclus), D4 (« aujourd'hui » à Paris), D5 (pas de durée maximale), D7 (périodes visibles par tout étudiant connecté, sans l'emprunteur) ; ADR-001 (aucune règle métier dans le frontend) ; ADR-009 (messages précis de la réservation, inchangés).
- **Cours :** séance 6, § 7.4-7.5, p. 12 (modèle de fiche, évaluation technique) ; cahier de cadrage, § 4, p. 17 (parcours « Trouver et réserver » : « … choix d'un créneau → vérification de disponibilité → confirmation »).

## 1. Problème et signal

**Problème :** pour réserver, l'étudiant voit la liste des périodes déjà réservées (FEATURE-004, AC-10). Il doit en déduire lui-même les jours libres, puis saisir deux dates à la main. S'il se trompe, il reçoit un 409 et recommence.

**Signal :** demande de l'équipe du 2026-12-18 (évolution facultative). **Aucun retour d'utilisateur n'a été recueilli** et aucune mesure du nombre de 409 n'existe. Nous ne disposons donc d'aucun signal observé.

## 2. Hypothèse et métrique

**Non renseignées** : à fournir par l'équipe (question Q1).

Exemple de forme, **non validé** : « Si nous proposons les plages libres sur l'annonce, alors les emprunteurs réserveront avec moins de refus 409. » La mesure supposerait de compter les 409, ce qui n'est pas instrumenté aujourd'hui.

## 3. Utilisateurs

- **Emprunteur** (étudiant connecté) : il cherche rapidement des jours où l'objet est libre et veut réserver sans ressaisir les dates.
- **Propriétaire** : il voit la même annonce. Il ne peut pas réserver son objet (FEATURE-004 D6, 403) ; les suggestions ne lui servent qu'à information.

## 4. User stories et critères d'acceptation

- **US-1 :** en tant qu'étudiant connecté, sur la page d'une annonce, je veux voir les prochaines plages libres afin de choisir mes dates sans les déduire moi-même.
- **US-2 :** en tant qu'étudiant connecté, je veux cliquer sur une plage pour préremplir le formulaire de réservation afin de ne pas ressaisir les dates.
- **US-3 :** en tant qu'étudiant, si la plage a été prise entre-temps, je veux être prévenu au moment de réserver, comme aujourd'hui.

### Règles de calcul

- **Fenêtre** *(équipe : 60 jours ; agent : bornes)* : du jour J (aujourd'hui à Paris) au jour J+59 inclus, soit 60 jours (Q2).
- **Suggestion** *(équipe, option 7.1 c)* : une plage libre **maximale** de la fenêtre, c'est-à-dire une suite de jours consécutifs dont aucun n'est réservé, bornée par une réservation ou par la fenêtre. Début et fin sont inclus *(équipe)*.
- **Ordre et nombre** *(équipe : 5 au plus ; agent : ordre)* : les plages sont triées par date de début, et seules les 5 premières sont renvoyées.
- **Indicatives** *(équipe)* : la suggestion ne réserve rien. `POST /reservations`, la contrainte d'exclusion et le 409 restent l'arbitre (FEATURE-004, AC-2, inchangé).

### API (backend) — `GET /items/{item_id}/suggestions`

- **AC-1 — Objet sans réservation.** Given un objet sans réservation à venir et aujourd'hui = J, When un étudiant authentifié appelle `GET /items/{id}/suggestions`, Then 200 et `[{"start_date": J, "end_date": J+59}]`.
- **AC-2 — Plages entre des réservations.** Given des réservations de l'objet du J+10 au J+12 et du J+20 au J+20, When l'appel est fait, Then 200 et dans l'ordre : J → J+9, J+13 → J+19, J+21 → J+59.
- **AC-3 — Cas limites des bornes.**
  - Une réservation en cours (commencée avant J, finie à J+3 ou plus tard) est rognée : la première plage commence à J+4.
  - Une réservation qui commence à J exclut J.
  - Une réservation finie avant J est ignorée.
  - Une réservation qui couvre J+59 termine la dernière plage la veille de son début.
  - Une réservation entièrement après J+59 est ignorée.
- **AC-4 — Réservations adjacentes.** Given des réservations du J+10 au J+12 puis du J+13 au J+15, Then aucune plage vide n'est produite entre elles. Given un seul jour libre entre deux réservations (J+16), Then la plage J+16 → J+16 est proposée.
- **AC-5 — Au plus 5.** Given une fenêtre découpée en plus de 5 plages libres, Then seules les 5 premières par date de début sont renvoyées.
- **AC-6 — Aucune disponibilité.** Given un objet réservé de J à J+59 (ou au-delà), Then 200 et `[]`.
- **AC-7 — Aucune donnée personnelle.** Then chaque élément ne contient que `start_date` et `end_date` (même schéma que `GET /items/{id}/reservations`, D7) : ni emprunteur, ni identifiant de réservation.
- **AC-8 — Refus.**
  - Objet inexistant → 404 `{"detail":"Objet introuvable"}`.
  - Identifiant non entier, ≤ 0 ou au-delà de BIGINT → 422 (comme AC-7 de FEATURE-004).
  - Sans jeton, jeton altéré ou expiré → 401 + `WWW-Authenticate: Bearer`.
  - Base indisponible → 503 `{"detail":"Service indisponible"}`.
  - Aucun cas 403 : la lecture est ouverte à tout étudiant connecté, comme les périodes (D7). Le propriétaire reçoit donc aussi les suggestions.
- **AC-9 — Changement de jour.** Given la date du jour fournie par la dépendance `Aujourdhui` (fixée dans les tests), Then la fenêtre suit cette date : aucun test ne dépend de l'horloge réelle.
- **AC-10 — Suggestion prise entre-temps.** Given une suggestion J+13 → J+19 lue, puis une réservation J+15 → J+16 créée par un autre, When l'étudiant envoie `POST /reservations` J+13 → J+19, Then 409 « Créneau déjà réservé », rien n'est enregistré (FEATURE-004, AC-2, revérifié).

### Frontend — page de l'annonce `/materiel/{id}`

- **AC-11 — Affichage.** La page affiche une section « Disponibilités suggérées » qui liste les plages (« du 18/12/2026 au 27/12/2026 »), chacune sous forme de lien. Sans plage, elle affiche « Aucune disponibilité dans les 60 prochains jours. ». Les périodes réservées (AC-10 de FEATURE-004) restent affichées.
- **AC-12 — Préremplissage sans JavaScript.** Le lien d'une plage mène à `/materiel/{id}?debut=AAAA-MM-JJ&fin=AAAA-MM-JJ#reserver`, avec le **premier jour de la plage** pour `debut` et pour `fin` (décision de l'équipe, option 7.1 c). L'utilisateur choisit ensuite la durée. La page affiche le formulaire de réservation avec ces valeurs dans les champs de date. Les valeurs sont recopiées telles quelles, échappées par Jinja2, sans aucun contrôle : ni `min`, ni `max`, ni vérification de format (FEATURE-004 AC-13, ADR-001). Une valeur absurde passée à la main dans l'URL est donc jugée par l'API à l'envoi (422 et messages ADR-009).
- **AC-13 — Réservation.** Le formulaire prérempli suit exactement le chemin existant : CSRF, 303 de confirmation, 409/422/403 avec les messages ADR-009. Aucun nouveau message.
- **AC-14 — Refus à la lecture.** Si la lecture des suggestions échoue :
  - 401 → cookie effacé et redirection vers `/connexion` ;
  - 404 → page 404 ;
  - 503 → page 503 ;
  - réponse hors contrat (pas une liste, dates illisibles) → page 502.
  - Même chemin commun que les autres lectures de la page.
- **AC-15 — Non-régression.** Les suites existantes des deux services passent sans modification de leurs assertions, à l'exception des doubles de l'API dans les tests de la page d'annonce, qui doivent désormais simuler aussi l'appel aux suggestions, et de la liste exacte des requêtes attendues dans `test_annonce.py`. *(Précision ajoutée le 2026-12-18 après la revue du plan, m3 : elle ne porte que sur les tests, sans effet fonctionnel ; intégrée avec l'accord conditionnel de l'équipe du 2026-12-18.)*

## 5. Hors périmètre

- Choix de la durée voulue, ou du nombre de jours de la fenêtre par l'utilisateur (paramètres de requête).
- Filtre de la recherche (`GET /items`) par disponibilité (FEATURE-004 D8, inchangé).
- Calendrier visuel, sélection de dates en JavaScript.
- Réservation temporaire (« blocage ») d'une suggestion.
- Toute modification de la règle de réservation, du 409 ou de la contrainte d'exclusion.
- Comptes non vérifiés : traités par EVOL-001. Quand elle sera livrée, cette route sera protégée comme les autres, par `get_current_user`, sans rien à ajouter ici.

## 6. Évaluation technique

- **Base :** **aucune migration.** La lecture réutilise `periodes_non_terminees` (index GiST de la contrainte d'exclusion, `item_id` en tête), soit une seule requête et pas de N+1.
- **Métier (service `reservations`) :** fonction pure `plages_libres(periodes, jour, nb_jours=60, maximum=5)`, testable sans base (tests unitaires des AC-1 à AC-6), puis `suggestions(session, item_id, jour)` : objet existant (sinon `ObjetIntrouvable`), lecture des périodes, calcul.
- **API (router `reservations`) :** `GET /items/{item_id}/suggestions`, `response_model=list[PeriodeRead]` (schéma existant, AC-7). La route est littérale et ne crée aucun conflit d'ordre avec `/items/{item_id}`.
- **Autorisation :** `CompteCourant` seulement, comme D7.
- **Frontend :**
  - `api_client.lire_suggestions` (réutilise le décodage des périodes) ;
  - `pages_materiel` lit `debut`/`fin` de la requête et les passe au gabarit ;
  - `materiel.html` reçoit la section et l'ancre `id="reserver"`, sans JS ni nouveau style, avec les classes CSS existantes (identité visuelle conservée).
- **Prérequis :** aucun ; ni dépendance, ni variable d'environnement.
- **Risques :**
  - **R1 :** erreur d'un jour aux bornes (inclusion). Couverte par les cas limites AC-3 et AC-4.
  - **R2 :** suggestion périmée (course entre deux étudiants). Acceptée par construction, couverte par AC-10.
  - **R3 :** saisie de l'URL réinjectée dans la page (XSS). Couverte par l'échappement automatique de Jinja2 et par un test avec `"><script>`.
  - **R4 :** un appel API de plus par affichage d'annonce. Coût faible, une requête indexée.
- **Taille : S.** Pas de migration ni de nouvelle table, un seul calcul pur, une route en lecture et une section de page. Le volume de tests reste modéré, surtout des cas limites de dates.

## 7. Options et compromis (à trancher par l'équipe)

- **7.1 — Forme d'une suggestion.**
  - a) *(proposée)* Plages libres maximales. C'est simple et exact, et l'étudiant raccourcit la fin s'il veut moins de jours. Limite : une plage peut couvrir 60 jours, et le formulaire prérempli propose alors de réserver toute la plage.
  - b) Créneaux de durée fixe, par exemple 1 jour, à chaque début de plage. Le préremplissage est immédiatement utilisable, mais l'information sur la longueur de la plage est perdue.
  - c) Plages maximales, avec un préremplissage du seul premier jour (début = fin). Cela évite de réserver 60 jours par mégarde, mais l'étudiant doit ressaisir la fin.
- **7.2 — Où calculer.**
  - a) *(proposée)* Une route dédiée dans le backend : la règle de calcul est métier (ADR-001), et elle est testable par l'API.
  - b) Le frontend déduit les plages de `GET /items/{id}/reservations`. Pas de nouvelle route, mais une règle métier se retrouverait dans le frontend, ce qui est contraire à CLAUDE.md : option présentée pour mémoire, déconseillée.
- **7.3 — Affichage pour le propriétaire.**
  - a) *(proposée)* Identique pour tous, comme le formulaire actuel.
  - b) Section masquée pour le propriétaire. Cela demande au frontend de comparer `owner_id` au profil, simple comparaison d'affichage qui n'est pas une règle de sécurité.

## 8. MVP et itérations

- **MVP :** AC-1 à AC-15, options 7.1 c, 7.2 a, 7.3 a.
- **V2 possible (backlog, non engagé) :** durée souhaitée en paramètre (`?jours=3`), filtre de recherche par disponibilité.

## 9. Questions ouvertes

- **Q1 :** hypothèse et métrique (§ 2) : souhaitez-vous en fournir une, ou les laisser « non renseignées » ?
- **Q2 :** « 60 prochains jours » = J à J+59 inclus (proposé), ou J+1 à J+60 ?
- **Q3 :** options 7.1, 7.2 et 7.3 : validez-vous les propositions (a, a, a) ?
- **Q4 :** l'ordre « par date de début » (les 5 plus proches) vous convient-il, plutôt que les 5 plus longues ?

## 10. Validation de l'équipe (2026-12-18)

La fiche est validée, avec les décisions suivantes :

- **Q1 :** hypothèse et métrique laissées « non renseignées ».
- **Q2 :** la fenêtre va d'aujourd'hui (J) à J+59 inclus.
- **Q3 :**
  - 7.1 **c** : les plages libres complètes sont affichées, mais le formulaire n'est prérempli qu'avec le premier jour de la plage (début = fin). L'utilisateur choisit la durée ;
  - 7.2 **a** : le calcul se fait exclusivement dans le backend ;
  - 7.3 **a** : l'affichage est identique pour tous, propriétaire compris.
- **Q4 :** les cinq plages les plus proches (tri par date de début).
