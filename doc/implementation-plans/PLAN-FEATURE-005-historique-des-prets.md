# PLAN — FEATURE-005 Consulter son historique de prêts

- **Fiche :** `doc/features/FEATURE-005-historique-des-prets.md` (AC-1 à AC-12 ; D1 à D3 décidées par l'équipe).
- **Branche :** `feature/historique-prets` depuis `main` `7527338`.
- **Rédigé par l'agent** le 2026-12-17 ; critique du `reviewer` dans `doc/reviews/PLAN-FEATURE-005-review.md`. L'équipe a délégué l'enchaînement (demande du 2026-12-17) ; elle validera le résultat.

## 1. Notions du cours appliquées

- **Couches Router → Service → Repository** (séance 3) : le statut est une règle du service ; la requête avec jointures est dans le repository.
- **Statuts HTTP** (synthèse § 2.3) : 200 pour une liste, y compris vide ; 401 ; 503.
- **Given / When / Then et cas limites** (p. 18 : « dates, … listes vides, … transitions de statut »).
- **Parcours « Gérer son compte » → historique** (p. 17).

## 2. Points d'arrêt

Aucune migration. Arrêt seulement si une décision métier imprévue apparaît, ou si les tests échouent après 3 tentatives. Ni push ni merge.

## 3. Étapes

### Étape 0 — `docs(f5): fiche, plan et revue du plan`

### Étape 1 — Repository et service

- **Fichiers :** `backend/app/repositories/reservations.py`, `backend/app/services/reservations.py`, `backend/tests/test_historique_service.py`.
- **Repository :**
  - `LigneHistorique`, une dataclass figée : `id`, `item_id`, `item_title`, `start_date`, `end_date`, `autre_email` ;
  - `emprunts_de(session, compte_id)` : une seule requête `SELECT` (réservation, objet, compte du propriétaire) `WHERE borrower_id = compte_id` ;
  - `prets_de(session, compte_id)` : une seule requête (réservation, objet, compte de l'emprunteur) `WHERE items.owner_id = compte_id` ;
  - ordre SQL stable pour les deux : `start_date DESC, id DESC` (l'ordre final dépend du jour, il est fait par le service). À début égal, l'ordre `id` décroissant vient du SQL ; le tri du service est stable et le conserve [rPR5, m3].
- **Service :**
  - `statut(debut, fin, jour)`, une fonction pure qui renvoie `"a_venir" | "en_cours" | "terminee"` ;
  - `EntreeHistorique`, une dataclass : ligne + `statut` ;
  - `emprunts(session, compte_id, jour)` et `prets(session, compte_id, jour)` : statut, puis ordre D5 (en cours, à venir du plus proche, terminées du plus récent ; à début égal, `id` décroissant) [rF5, I1].
- **Tests :**
  - `test_statut_selon_les_dates` : chaque frontière de AC-3, chaque valeur étant un cas utile ;
  - `test_emprunts_seulement_ceux_du_compte_avec_le_proprietaire` ;
  - `test_prets_seulement_sur_ses_objets_avec_l_emprunteur` ;
  - `test_ordre_par_statut_puis_date` : contre-exemple du reviewer (en cours sur l'objet 1 et terminée sur l'objet 2), deux réservations à venir, et deux réservations de même début sur deux objets [rF5, I1] ;
  - `test_une_seule_requete_par_liste` : écouteur `before_cursor_execute` autour de `emprunts_de` et `prets_de`, `== 1` exactement, avec deux objets de deux propriétaires et deux emprunteurs [rF5, I2] ;
  - `test_historiques_vides`.

  Les réservations du passé sont créées par le service avec un « jour » antérieur, aucune écriture SQL directe [rF5, m6].

### Étape 2 — API

- **Fichiers :**
  - `backend/app/schemas/reservations.py` : `StatutReservation = Literal[...]`, `EmpruntRead` (`owner_email`) et `PretRead` (`borrower_email`) ;
  - `backend/app/routers/reservations.py` : `GET /users/me/borrowings` et `GET /users/me/loans`, avec `CompteCourant` et `Aujourdhui` ;
  - `backend/tests/test_api_historique.py`.
- **Tests :**
  - `test_mes_emprunts_200_contenu_et_tri` et `test_mes_prets_200_contenu_et_tri` : liste complète en égalité stricte, e-mail de l'autre partie différent de celui du titulaire [rF5, m2] ;
  - `test_statuts_avec_jour_fixe` ;
  - `test_isolation_entre_trois_etudiants` : A emprunte à B, C emprunte à A, puis on lit chaque vue ;
  - `test_parametre_utilisateur_ignore` : A et B ont chacun un historique non vide ; la réponse de A avec `?user_id=<B>` est strictement égale à celle sans paramètre [rF5, m1] ;
  - `test_aucun_champ_interne` ;
  - `test_historiques_vides_200` ;
  - `test_historique_sans_authentification_401` (paramétré : sans jeton, invalide, expiré, jeton valide dont le compte n'existe pas [rF5, m5]) ;
  - `test_historique_base_indisponible_503` : le 503 vient de la lecture du compte courant, avant la requête de l'historique ; c'est le mécanisme commun de `errors.py`, déjà couvert [rF5, m4].
- **Réservations passées :** créées par `POST` avec la dépendance `get_aujourd_hui` remplacée par un jour antérieur, puis lues au jour de référence [rF5, m6].

### Étape 3 — Client du frontend

- **Fichiers :** `frontend/app/api_client.py` et `frontend/tests/test_api_client_historique.py`.
- **Client :**
  - `EntreeHistorique`, une dataclass : `id`, `item_id`, `titre`, `debut`, `fin`, `statut`, `contact` ;
  - `lire_emprunts(client, jeton)` et `lire_prets(client, jeton)` : un jeton qui n'a pas la forme d'un JWT donne `SESSION_REFUSEE` sans appel, comme les autres fonctions protégées [rF5, m3] ; elles renvoient `list[EntreeHistorique] | Refus` : 401 → `SESSION_REFUSEE` ; un autre statut, un corps invalide, une date invalide ou un statut inconnu → `ReponseInattendue`.
- **Tests :** le nominal et chaque branche.

### Étape 4 — Page « Mon historique »

- **Fichiers :**
  - `frontend/app/pages_historique.py` : router inclus dans `main.py` ;
  - `templates/historique.html` ;
  - `templates/base.html` : lien « Mon historique » ;
  - `frontend/tests/test_historique.py`.
- **Comportement :**
  - `GET /historique` : sans session → connexion ;
  - les deux lectures ; `SESSION_REFUSEE` → cookie effacé et connexion ;
  - les libellés des statuts sont donnés par un dictionnaire de présentation ;
  - en-tête `no-store`.
- **Tests :**
  - `test_historique_affiche_les_deux_parties` (titre, lien, dates, libellé, e-mail) ;
  - `test_historique_vide` ;
  - `test_historique_libelle_suit_le_statut_recu` (AC-12) [rPR5, m1] ;
  - `test_historique_echappe_les_donnees` ;
  - `test_historique_sans_session` ;
  - `test_historique_session_refusee` (dont le cookie mal formé [rF5, m3]) ;
  - `test_historique_backend_indisponible_503` ;
  - `test_historique_reponse_inattendue_502` ;
  - `test_navigation_propose_l_historique`.

### Étape 5 — Documentation

- Parcours `doc/user-flows/historique-des-prets.md`.
- Mise à jour de l'architecture (routes), de `backend-donnees.md` (requêtes et index), du runbook (page et routes) et du README.

### Étape 6 — Vérification proportionnée

- Parcours réel sur un clone jetable `gearshare-verif` :
  - deux comptes, une annonce, une réservation, puis chaque historique ;
  - un troisième compte ne voit rien.
- Démontage du clone seul.

### Étape 7 — Revue de la PR par le `reviewer`

Une seule passe ; corrections des vrais problèmes seulement.

## 4. Traçabilité AC → tests

| AC | Tests |
|---|---|
| AC-1 | `test_mes_emprunts_200_contenu_et_tri`, `test_emprunts_seulement_ceux_du_compte_avec_le_proprietaire`, `test_ordre_par_statut_puis_date` |
| AC-2 | `test_mes_prets_200_contenu_et_tri`, `test_prets_seulement_sur_ses_objets_avec_l_emprunteur` |
| AC-3 | `test_statut_selon_les_dates`, `test_statuts_avec_jour_fixe` |
| AC-4 | `test_isolation_entre_trois_etudiants`, `test_parametre_utilisateur_ignore`, `test_aucun_champ_interne` |
| AC-5 | `test_historiques_vides`, `test_historiques_vides_200` |
| AC-6 | `test_historique_sans_authentification_401` |
| AC-7 | `test_historique_base_indisponible_503` |
| AC-8 | `test_une_seule_requete_par_liste` (repository) |
| AC-9 | `test_historique_affiche_les_deux_parties`, `test_historique_echappe_les_donnees`, `test_navigation_propose_l_historique` |
| AC-10 | `test_historique_vide` |
| AC-11 | `test_historique_sans_session`, `test_historique_session_refusee`, `test_historique_backend_indisponible_503`, `test_historique_reponse_inattendue_502`, tests du client |
| AC-12 | `test_historique_libelle_suit_le_statut_recu` (statut « à venir » sur des dates de l'an 2000), `test_historique_hors_contrat[statut_inconnu]` (client) [rPR5, m1] |

## 5. Migration et retour arrière

Aucune migration. Retour arrière : revenir sur les commits de la branche.

## 6. Risques

- **Fuite d'historique entre comptes :** couverte par un test à trois comptes, dans les deux sens.
- **Frontière de date :** le jour est fixé par la dépendance ; chaque frontière est testée.
- **N+1 :** une seule requête par liste, vérifiée par le comptage des requêtes.

## 7. Avancement (rempli pendant l'implémentation)

| Étape | Commit | Résultat réel |
|---|---|---|
| 0 | `ad7c0be` | fiche (après les réponses D1-D3 de l'équipe), plan, critique du plan (0 C, 2 I, 6 m), toutes intégrées |
| 1 | `0b32eca` | 10 failed, puis 14 passed (avec `test_architecture`). Mutations détectées : jointure du propriétaire inversée (1 échec), fin = aujourd'hui considérée terminée (2 échecs) |
| 2 | `613dec0` | 12 failed et 1 passed (le test du paramètre comparait deux 404 : assertion « historique non vide » ajoutée), puis 13 passed ; backend `322 passed` |
| 3 | `b05af61` | erreur de collecte, puis 24 passed |
| 4 | `7384eac` | 13 failed ; 1 échec dû au test (apostrophe d'un texte fixe du gabarit attendue échappée), corrigé ; frontend `302 passed`. Mutation « 401 des prêts ignoré » détectée |
| 5 | `50acdc6` | parcours, architecture, backend-donnees, runbook, README |
| 6 | — | clone `gearshare-verif` : parcours réel à trois comptes (voir le journal) |
| 7 | voir le journal | revue de la PR : 0 C, 0 I, 3 m (documentation), traitées |
