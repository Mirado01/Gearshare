# PLAN-EVOL-005 — Suggestions de disponibilités

- **Statut :** proposé par l'agent le 2026-12-18, **validé par l'équipe le 2026-12-18**. Critique du `reviewer` : [PLAN-EVOL-005-review](../reviews/PLAN-EVOL-005-review.md). Les 9 remarques (I1 à I3, m1 à m6) sont intégrées et marquées [revue, …].
- **Fiche :** [EVOL-005](../features/EVOL-005-suggestions-de-disponibilites.md), validée le 2026-12-18 (options 7.1 c, 7.2 a, 7.3 a ; fenêtre J → J+59 ; les 5 plages les plus proches).
- **Branche :** `feature/suggestions-disponibilites` (depuis `main` `47287c4`).
- **Périmètre :** MVP seulement (AC-1 à AC-15). Aucune migration, aucune dépendance, aucune variable d'environnement.
- **Cours :**
  - séance 6, § 7.6, p. 12 : découpage du bas vers le haut, une étape = un commit testable ;
  - séance 2, p. 6 : test écrit avant le code ; Given/When/Then.

## Choix techniques secondaires (pris par l'agent, réversibles)

- **T1 — Fonction pure.** `plages_libres(periodes, jour, nb_jours=60, maximum=5)` dans `app/services/reservations.py`. Elle reçoit des couples `(debut, fin)` et renvoie une liste de `Plage(start_date, end_date)`, un dataclass gelé compatible avec `PeriodeRead.model_validate` (`from_attributes`) [revue, m1]. Elle ne dépend ni de la base ni de l'horloge, ce qui permet de tester tous les cas limites sans PostgreSQL.
- **T2 — Algorithme.** On parcourt les périodes triées par début avec un curseur `c = J`. Pour chaque période (déjà filtrée `end_date ≥ J` par le repository) :
  - si `debut > c`, la plage `[c, min(debut − 1, J+59)]` est émise, si elle n'est pas vide ;
  - puis `c = max(c, fin + 1)`.
  - On s'arrête dès que `c > J+59`. À la fin, `[c, J+59]` est émise si `c ≤ J+59`.
  - **Toutes** les plages de la fenêtre sont calculées (60 jours au plus), puis seules les `maximum` premières sont renvoyées (`[:maximum]`). On ne peut donc jamais émettre de 6e plage [revue, I1].
  - Les périodes ne se chevauchent jamais (contrainte d'exclusion), mais le `max` rend la fonction juste même sans cette garantie.
- **T3 — Schéma.** On réutilise `PeriodeRead` (`start_date`, `end_date`), donc aucune donnée personnelle (AC-7). La nouvelle route est déclarée dans le router `reservations`, à côté de `GET /items/{item_id}/reservations`.
- **T4 — Frontend.**
  - `api_client.lire_suggestions` a le même contrat que `lire_periodes` : liste de `Periode`, ou `SESSION_REFUSEE` / `INTROUVABLE`, ou 502 hors contrat. Le décodage commun est extrait dans une fonction privée `_periodes(reponse)`, utilisée par les deux.
  - `page_annonce` reçoit `debut` et `fin` en paramètres de requête (chaînes, sans contrôle) et les passe comme `saisie`.
  - Le gabarit construit le lien avec le premier jour de la plage pour `debut` et `fin` (7.1 c) : c'est un choix d'affichage, pas une règle métier.
  - Le texte d'AC-11 « … dans les 60 prochains jours » recopie la fenêtre du backend. C'est une duplication d'affichage acceptée et documentée ici : si `FENETRE_SUGGESTIONS` change, ce texte est à mettre à jour [revue, m5].
- **T5 — Ordre des lectures sur la page.** Annonce → périodes → **suggestions** → avis, avec les mêmes chemins d'erreur.

## Étapes

### Étape 1 — Calcul des plages libres (service)

- **Objectif :** le service sait calculer les 5 premières plages libres d'un objet sur J → J+59.
- **Fichiers :** `backend/app/services/reservations.py` ; `backend/tests/test_suggestions_service.py` (nouveau).
- **Changements :**
  - constantes `FENETRE_SUGGESTIONS = 60` et `MAX_SUGGESTIONS = 5` ;
  - `plages_libres(...)` (T1, T2) ;
  - `suggestions(session, item_id, jour)` appelle `periodes(...)` (existante : `ObjetIntrouvable`, puis `periodes_non_terminees`), puis `plages_libres` [revue, m2].
- **Tests à écrire d'abord** (Given/When/Then, fonction pure sauf le dernier). Les dates aux bornes sont imposées [revue, I2] :
  - `test_sans_reservation_une_plage_de_60_jours` : [J, J+59] (AC-1)
  - `test_plages_entre_reservations` : J+10→J+12 et J+20→J+20 donnent [J, J+9], [J+13, J+19], [J+21, J+59] (AC-2)
  - `test_reservation_en_cours_rognee` : une réservation J−3→J donne une première plage qui commence à J+1 (AC-3)
  - `test_reservation_commencant_aujourd_hui` : J→J+2 donne une première plage qui commence à J+3 (AC-3)
  - `test_reservation_couvrant_la_fin_de_fenetre` : J+59→J+70 donne une dernière plage qui finit à J+58 (AC-3)
  - `test_reservation_apres_la_fenetre_ignoree` : J+60→J+61 donne [J, J+59] (AC-3)
  - `test_plage_d_un_jour_en_debut_de_fenetre` : J+1→J+5 donne [J, J] en premier (AC-3, AC-4)
  - `test_plage_d_un_jour_en_fin_de_fenetre` : J→J+58 donne [J+59, J+59] (AC-3, AC-4)
  - `test_reservations_adjacentes_sans_plage_vide` : J+10→J+12 puis J+13→J+15 (AC-4)
  - `test_un_seul_jour_libre_entre_deux_reservations` : [J+16, J+16] (AC-4)
  - `test_au_plus_cinq_plages_les_plus_proches` : contenu exact des 5 plages, dans un cas où la 6e serait la plage finale [c, J+59] (AC-5)
  - `test_fenetre_entierement_reservee_liste_vide` (AC-6)
  - `test_suggestions_objet_absent_leve_objet_introuvable`, avec base (AC-8)
- **AC :** 1 à 6, 8 (service).
- **Vérification :** `docker compose run --build --rm backend pytest -v tests/test_suggestions_service.py`, puis la suite complète du backend.

### Étape 2 — Route `GET /items/{item_id}/suggestions` (API)

- **Objectif :** l'API expose les suggestions à tout étudiant connecté.
- **Fichiers :** `backend/app/routers/reservations.py` ; `backend/tests/test_api_suggestions.py` (nouveau) ; `backend/tests/test_api_reservations.py` (un cas ajouté au paramétrage du 503) [revue, I3].
- **Changements :** la route a `response_model=list[PeriodeRead]` et les dépendances `CompteCourant`, `SessionDep` et `Aujourdhui`. `ObjetIntrouvable` y devient 404 `OBJET_INTROUVABLE`. La documentation des réponses déclare 401 et 404.
- **Tests à écrire d'abord** (base de test, `Aujourdhui` fixé) :
  - `test_suggestions_nominal_entre_reservations` (AC-2, AC-9 : date fixée)
  - `test_suggestions_ignore_reservation_terminee` : une réservation finie à J−1 est ignorée, ce qui vérifie le filtre `end_date >= jour` du repository (AC-3)
  - `test_suggestions_sans_donnee_personnelle` (AC-7 : clés exactes `{"start_date","end_date"}`)
  - `test_suggestions_objet_entierement_reserve_liste_vide` (AC-6)
  - `test_suggestions_proprietaire_les_recoit_aussi` (AC-8 : aucun 403)
  - `test_suggestions_objet_absent_404` · `test_suggestions_identifiant_invalide_422`, paramétré sur `0`, `abc` et 2^63 (AC-8)
  - `test_suggestions_sans_authentification_401`, paramétré : sans jeton, jeton altéré, jeton expiré (AC-8)
  - `test_api_reservations.py::test_base_injoignable_503[GET-/items/1/suggestions]` : un cas ajouté au paramétrage existant (AC-8)
  - `test_suggestion_prise_entre_temps_409` (AC-10 : lecture, puis réservation concurrente, puis `POST /reservations` sur la suggestion → 409, rien d'enregistré)
- **AC :** 2, 3, 6 à 10.
- **Vérification :** `docker compose run --build --rm backend pytest -v` (la suite complète passe).

### Étape 3 — Client des suggestions (frontend)

- **Objectif :** le frontend sait lire les suggestions et classer les refus.
- **Fichiers :** `frontend/app/api_client.py` ; `frontend/tests/test_api_client_reservations.py`.
- **Changements :** extraction de `_periodes(reponse)` (T4), sans changer le comportement de `lire_periodes`, puis ajout de `lire_suggestions`.
- **Tests à écrire d'abord :**
  - `test_lire_suggestions_nominal` (requête `GET /items/5/suggestions` avec Bearer)
  - `test_lire_suggestions_401_session_refusee` · `test_lire_suggestions_404_et_422_introuvable`
  - `test_lire_suggestions_hors_contrat_502`, paramétré : pas une liste, date illisible, clé absente, statut 500
  - `test_lire_suggestions_503`
  - les tests existants de `lire_periodes` restent inchangés et passent (non-régression de l'extraction).
- **AC :** 14 (client).
- **Vérification :** `docker compose run --build --rm --no-deps frontend pytest -v tests/test_api_client_reservations.py`.

### Étape 4 — Section « Disponibilités suggérées » et préremplissage (frontend)

- **Objectif :** la page de l'annonce affiche les plages, et un clic préremplit le formulaire avec le premier jour.
- **Fichiers :**
  - `frontend/app/pages_materiel.py` ; `frontend/app/templates/materiel.html` ;
  - `frontend/tests/test_suggestions.py` (nouveau) ;
  - adaptation des doubles de l'API (`selon_chemin`) dans `test_annonce.py`, `test_reserver.py`, `test_avis.py` et `test_messages_precis.py` : ajout de `/items/5/suggestions`, et ajout de cette requête à la liste exacte des requêtes de `test_annonce.py` l. 25 (AC-15).
- **Changements :**
  - `_afficher_annonce` lit les suggestions (T5) ;
  - `page_annonce` accepte `debut` et `fin` ;
  - le gabarit ajoute la section (classes CSS existantes, `periodes`, `discret`) et l'ancre `id="reserver"` sur le panneau. Il n'ajoute ni JavaScript, ni `min`/`max`/`required`.
- **Tests à écrire d'abord :**
  - `test_annonce_affiche_les_suggestions_en_liens` (AC-11 : texte « du 18/12/2026 au 27/12/2026 », lien `?debut=2026-12-18&fin=2026-12-18#reserver`, premier jour de la plage pour les deux)
  - `test_annonce_sans_suggestion_message` (AC-11 : « Aucune disponibilité dans les 60 prochains jours. »)
  - `test_lien_preremplit_le_formulaire` (AC-12 : `value="2026-12-18"` dans les deux champs)
  - `test_preremplissage_echappe_la_saisie` (AC-12, R3 : `debut="><script>` rendu échappé)
  - `test_preremplissage_sans_controle_du_frontend` (AC-12, AC-13 : valeur absurde recopiée telle quelle ; ni `min`, ni `max`, ni `required` dans le formulaire)
  - `test_reservation_preremplie_suit_le_chemin_existant` (AC-13) : enchaînement complet. GET `?debut&fin`, extraction des `value` du formulaire, POST de ces valeurs, puis 303 vers la confirmation [revue, m6].
  - `test_suggestions_refusees_chemins_d_erreur`, paramétré : 401 → `/connexion` et cookie effacé ; 404 → page 404 ; 503 → page 503 ; hors contrat → 502 (AC-14)
- **AC :** 11 à 15.
- **Vérification :** `docker compose run --build --rm --no-deps frontend pytest -v` (la suite complète passe), puis une vérification manuelle réelle sur la pile `docker compose up --build -d` : annonce, clic sur une suggestion, réservation, sortie collée dans le journal.

### Étape 5 — Documentation

- **Objectif :** la documentation décrit la fonctionnalité réellement livrée.
- **Fichiers :**
  - `doc/architecture/architecture.md` (nouvelle route) ;
  - `doc/user-flows/` (parcours « Trouver et réserver » enrichi) ;
  - la fiche (statut, AC → tests) ;
  - ce plan (avancement) ;
  - `doc/agent/journal.md`.
- **Vérification :** relecture ; les deux suites complètes, sortie collée dans le journal.

## Migrations

Aucune. La lecture réutilise la requête `periodes_non_terminees`, servie par l'index GiST de la contrainte d'exclusion. Il n'y a rien à revenir en arrière dans la base : le retour arrière consiste à revenir sur les commits.

## Traçabilité AC → tests

- **AC-1** : `test_sans_reservation_une_plage_de_60_jours`
- **AC-2** : `test_plages_entre_reservations`, `test_suggestions_nominal_entre_reservations`
- **AC-3** :
  - `test_plage_d_un_jour_en_debut_de_fenetre`
  - `test_plage_d_un_jour_en_fin_de_fenetre`
  - `test_reservation_en_cours_rognee`
  - `test_reservation_commencant_aujourd_hui`
  - `test_reservation_couvrant_la_fin_de_fenetre`
  - `test_reservation_apres_la_fenetre_ignoree`
  - `test_suggestions_ignore_reservation_terminee`
- **AC-4** : `test_reservations_adjacentes_sans_plage_vide`, `test_un_seul_jour_libre_entre_deux_reservations`, `test_plage_d_un_jour_en_debut_de_fenetre`, `test_plage_d_un_jour_en_fin_de_fenetre`
- **AC-5** : `test_au_plus_cinq_plages_les_plus_proches`
- **AC-6** : `test_fenetre_entierement_reservee_liste_vide`, `test_suggestions_objet_entierement_reserve_liste_vide`
- **AC-7** : `test_suggestions_sans_donnee_personnelle`
- **AC-8** :
  - `test_suggestions_objet_absent_leve_objet_introuvable`
  - `test_suggestions_objet_absent_404`
  - `test_suggestions_identifiant_invalide_422`
  - `test_suggestions_sans_authentification_401`
  - `test_base_injoignable_503[GET-/items/1/suggestions]`
  - `test_suggestions_proprietaire_les_recoit_aussi`
- **AC-9** : `test_suggestions_nominal_entre_reservations` (date fixée par la dépendance)
- **AC-10** : `test_suggestion_prise_entre_temps_409`
- **AC-11** : `test_annonce_affiche_les_suggestions_en_liens`, `test_annonce_sans_suggestion_message`
- **AC-12** : `test_lien_preremplit_le_formulaire`, `test_preremplissage_echappe_la_saisie`, `test_preremplissage_sans_controle_du_frontend`
- **AC-13** : `test_reservation_preremplie_suit_le_chemin_existant`, `test_preremplissage_sans_controle_du_frontend`
- **AC-14** :
  - `test_lire_suggestions_401_session_refusee`
  - `test_lire_suggestions_404_et_422_introuvable`
  - `test_lire_suggestions_hors_contrat_502`
  - `test_lire_suggestions_503`
  - `test_suggestions_refusees_chemins_d_erreur`
- **AC-15** : les suites complètes existantes des deux services. Seuls changent les doubles de l'API et la liste exacte des requêtes de `test_annonce.py`. La sortie réelle sera collée à la fin [revue, m4].

## Risques

- **R1 — Erreur d'un jour aux bornes.** Couverte par les tests de l'étape 1 (bornes J, J+59, adjacence, jour unique).
- **R2 — Adaptation des doubles existants (étape 4).** Le risque est de modifier une assertion par mégarde. Seules les tables `selon_chemin` et la liste exacte des requêtes de `test_annonce.py` changent ; le diff est relu avant le commit.
- **R3 — XSS par les paramètres `debut`/`fin`.** Couvert par l'échappement automatique de Jinja2 et par un test dédié.
- **R4 — Un appel API de plus par affichage.** Une requête indexée : coût accepté.
- **R5 — Changement de jour à minuit (Paris) entre la lecture et la réservation.** La suggestion peut alors commencer « hier ». Le 422 existant tranche, avec le message ADR-009 « La date de début doit être aujourd'hui ou ultérieure. ». Le risque est accepté, sans test dédié : c'est le comportement validé de FEATURE-004.

## Avancement (2026-12-18)

- Étape 1 : `b3c7306`. Étape 2 : `dc4f5ae`. Étape 3 : `3318641`. Étape 4 : `725ba01`. Étape 5 : ce commit de documentation.
- Tests : tous les tests prévus ont été écrits avant le code et vus au rouge, puis au vert. Un seul ajout par rapport au plan : `test_suggestions_session_refusee_redirige_et_efface`, qui sépare le cas 401 d'AC-14 du paramétrage des autres erreurs (il faut vérifier la redirection et l'effacement du cookie). Un écart de nom : le paramétrage d'AC-14 a les identifiants `404`, `api_503`, `reseau`, `hors_contrat` et `api_500`.
- Suites complètes : backend `443 passed` (429 après l'étape 1), frontend `428 passed`.
- Vérification réelle : pile isolée `gearshare-verif`, démontée ensuite. Détail dans le journal.
