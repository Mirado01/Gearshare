# PLAN — FEATURE-006 Laisser un avis après un emprunt

- **Fiche :** `doc/features/FEATURE-006-laisser-un-avis.md` (AC-1 à AC-15 ; D1 à D4 décidées par l'équipe).
- **Branche :** `feature/laisser-un-avis` depuis `main` `983135d`.
- **Rédigé par l'agent** le 2026-12-18 ; critique du `reviewer` dans `doc/reviews/PLAN-FEATURE-006-review.md`, toutes les remarques intégrées (repères [rF6, …]). L'équipe a délégué l'enchaînement (demande du 2026-12-18) ; elle validera le résultat.

## 1. Notions du cours appliquées

- **Invariants en base** (séance 4, p. 8-9 ; CLAUDE.md) : UNIQUE pour « un avis par emprunt », CHECK pour la note et le commentaire, clé étrangère vers la réservation.
- **Couches Router → Service → Repository** (séance 3) : les règles « emprunteur seul » et « emprunt terminé » sont dans le service ; la traduction de la violation d'unicité est dans le repository.
- **Statuts HTTP** (synthèse § 2.3) : 201, 403, 404, 409 (conflit avec l'état métier), 422, 401, 503.
- **Parcours « Effectuer un emprunt et donner un avis »** (p. 17).
- **Given / When / Then et cas limites** (p. 18 : dates, doublons, listes vides).

## 2. Points d'arrêt

Migration 0005 **additive** (nouvelle table, aucune donnée existante touchée) : pas d'arrêt. Sa descente supprime les avis : exécutée seulement sur la base de test et sur un clone de vérification. Arrêt si une décision métier imprévue apparaît ou si les tests échouent après 3 tentatives. Ni push ni merge.

## 3. Étapes

### Étape 0 — `docs(f6): fiche, plan et revue du plan`

### Étape 1 — `feat(db): table reviews et migration 0005`

- **Objectif :** créer la table et ses invariants.
- **Fichiers :** `backend/app/models/review.py` (nouveau), `backend/app/models/__init__.py` (import de `Review` : métadonnées lues par Alembic et par la remise à zéro des tests [rF6, m10]), `backend/alembic/versions/0005_reviews.py` (nouveau, écrit à la main), `backend/tests/test_reviews_table.py` (nouveau), `backend/tests/test_migrations.py`.
- **Changements :** modèle `Review` (`id` BIGINT identité, `reservation_id` BIGINT FK UNIQUE NOT NULL, `rating` SMALLINT NOT NULL, `comment` TEXT NULL, `created_at` timestamptz NOT NULL `now()`), CHECK nommés `note_bornee` et `commentaire_valide` dans le modèle (la convention ajoute `ck_reviews_` ; `op.f("ck_reviews_…")` dans la migration [rF6, m1]) : `rating BETWEEN 1 AND 5` et (`comment IS NULL OR (comment ~ '[^[:space:]]' AND char_length(comment) <= 1000)`), contrainte `uq_reviews_reservation_id`.
- **Tests :** `test_avis_valide_insere`, `test_avis_sans_commentaire_insere`, `test_note_hors_bornes_refusee` (0 et 6), `test_commentaire_sans_caractere_visible_refuse`, `test_commentaire_trop_long_refuse` (1 001 refusé, 1 000 accepté), `test_second_avis_meme_reservation_refuse`, `test_reservation_inexistante_refusee` (FK), `test_noms_des_contraintes` ; `test_migration_0005_aller_retour` (descente : table absente, `reservations` intacte ; remontée) ; `test_modele_et_migration_concordent` couvre la nouvelle table.
- **AC :** AC-4 (base), AC-5 (base), AC-10.
- **Vérification :** `docker compose run --build --rm backend pytest -v tests/test_reviews_table.py tests/test_migrations.py`.

### Étape 2a — `feat(reviews): repository et service des avis` [rF6, m11]

- **Objectif :** déposer un avis et lire ceux d'un objet, règles métier comprises.
- **Fichiers :** `backend/app/repositories/reviews.py` (nouveau), `backend/app/repositories/reservations.py` (`par_id`), `backend/app/repositories/exceptions.py` (`AvisDejaPris`), `backend/app/services/reviews.py` (nouveau), `backend/app/services/exceptions.py` (`ReservationIntrouvable`, `PasVotreEmprunt`, `EmpruntNonTermine`, `AvisDejaDepose`), `backend/tests/test_reviews_service.py` (nouveau).
- **Repository :** `creer(session, reservation_id, note, commentaire)` dans un point de sauvegarde ; seule la violation de `uq_reviews_reservation_id` devient `AvisDejaPris`. `de_l_objet(session, item_id)` : une requête `reviews JOIN reservations WHERE item_id = …`, ordre `created_at DESC, id DESC`.
- **Service :** `deposer(session, auteur_id, reservation_id, note, commentaire, jour)` : 404 → 403 → 409 (statut ≠ `terminee`, fonction `statut` de FEATURE-005) → insertion (409 si doublon). **Aucune lecture préalable « avis existant ? »** : le doublon est toujours tranché par l'UNIQUE, donc la traduction du repository reste testée par AC-4 [rF6, m8]. Renvoie une dataclass `AvisDepose` construite avec l'`item_id` de la réservation déjà lue, sans chargement paresseux [rF6, m3]. `avis_de_l_objet(session, item_id)` : `ObjetIntrouvable` si l'objet n'existe pas ; renvoie nombre, moyenne et liste. `moyenne(notes)` : fonction pure, `Decimal` + `ROUND_HALF_UP` au dixième, `None` sans avis [rF6, I8].
- **Données des tests :** réservations créées par le service au jour J, avis déposés au jour J+n ; aucune écriture SQL directe hors `test_reviews_table.py` [rF6, I3].
- **Tests :** `test_deposer_nominal_rattache_a_la_reservation` (objet et emprunteur déduits) ; `test_deposer_reservation_absente` ; `test_deposer_par_le_proprietaire_refuse` ; `test_deposer_par_un_tiers_refuse` ; `test_deposer_emprunt_non_termine_refuse` (fin = aujourd'hui, en cours, à venir) ; `test_deposer_fin_hier_accepte` ; `test_second_avis_refuse_premier_inchange` ; `test_deux_emprunts_du_meme_objet_deux_avis` ; `test_moyenne_arrondie` (4, 5, 5 → 4.7 ; 4, 4, 4, 5 → 4.3 ; une note ; aucune → None) ; `test_avis_de_l_objet_seulement_les_siens_et_ordonnes` ; `test_avis_objet_absent` ; `test_lecture_des_avis_une_seule_requete` (repository `de_l_objet`, plusieurs avis, `== 1` [rF6, I7]) ; `test_autre_violation_non_traduite` (CHECK violé au repository → `IntegrityError`, pas `AvisDejaPris` [rF6, m8]).
- **AC :** AC-1 à AC-4, AC-6, AC-7 (métier).
- **Vérification :** `docker compose run --build --rm backend pytest -v tests/test_reviews_service.py`.

### Étape 2b — `feat(reservations): indicateurs d'avis des emprunts`

- **Objectif :** `has_review` et `can_review` dans les emprunts, sans toucher aux prêts.
- **Fichiers :** `backend/app/repositories/reservations.py` (`emprunts_de` : jointure externe sur `reviews`, type de ligne dédié aux emprunts), `backend/app/services/reservations.py` (type d'entrée dédié aux emprunts, `can_review` = terminée et sans avis) [rF6, m2], `backend/tests/test_historique_service.py`.
- **Tests :** `test_indicateurs_d_avis_des_emprunts` ; `test_une_seule_requete_par_liste` étendu à un emprunt avec avis.
- **AC :** AC-8 (métier).

### Étape 3 — `feat(api): déposer un avis et lire les avis d'un objet`

- **Objectif :** exposer les deux routes et les indicateurs de l'historique.
- **Fichiers :** `backend/app/schemas/reviews.py` (nouveau : `ReviewCreate` `extra="forbid"`, `rating` strictement entier 1-5, `comment` rogné puis 1 à 1 000 caractères, NUL refusé par `_sans_nul` de `schemas/items.py`, ou `None` [rF6, I1, I2] ; `ReviewRead` ; `AvisPublicRead` ; `AvisObjetRead`), `backend/app/schemas/reservations.py` (`EmpruntRead.has_review`, `can_review`), `backend/app/routers/reviews.py` (nouveau), `backend/app/main.py`, `backend/tests/test_api_reviews.py` (nouveau), `backend/tests/test_api_historique.py`.
- **Ordre des routes :** `GET /items/{item_id}/reviews` n'entre en concurrence avec aucune route littérale.
- **Tests :** `test_deposer_avis_201` (corps complet, `item_id` de la réservation) ; `test_deposer_avis_sans_commentaire_201` (absent et `null`) ; `test_deposer_avis_pas_l_emprunteur_403` (propriétaire, tiers ; rien d'enregistré) ; `test_deposer_avis_non_termine_409` (fin aujourd'hui, à venir) ; `test_deposer_avis_doublon_409` ; `test_deposer_avis_reservation_absente_404` ; `test_deposer_avis_donnees_invalides_422` (paramétré : chaque valeur de AC-5, dont `author_id`, `item_id` en trop) ; `test_commentaire_de_1000_caracteres_accepte` (y compris entouré d'espaces, stocké rogné) ; les valeurs de 422 comprennent NUL et des espaces Unicode seuls (U+00A0, U+3000) [rF6, I1, I2] ; `test_deposer_avis_sans_authentification_401` (sans jeton, invalide, expiré, compte supprimé) ; `test_lire_avis_objet_200_anonymes_et_ordonnes` (aucun champ d'identité, égalité stricte des clés) ; `test_lire_avis_objet_isolation` (avis d'un autre objet absents) ; `test_lire_avis_objet_vide` ; `test_lire_avis_objet_absent_404` et `_identifiant_invalide_422` ; `test_lire_avis_sans_authentification_401` ; `test_avis_base_indisponible_503` (les deux routes) ; dans `test_api_historique.py` : `test_emprunts_indicateurs_d_avis`, mise à jour des corps attendus des emprunts, et `test_prets_inchanges` (égalité stricte des clés de `/users/me/loans`) [rF6, m2].
- **Données :** réservation créée au jour J par `POST /reservations` (dépendance `get_aujourd_hui` remplacée), avis au jour J+n [rF6, I3].
- **AC :** AC-1 à AC-9, AC-11.
- **Vérification :** suite backend complète.

### Étape 4 — `feat(frontend): client des avis`

- **Fichiers :** `frontend/app/api_client.py` (`deposer_avis`, `lire_avis`, `AvisObjet`, `Avis`, nouveaux `Refus` `PAS_VOTRE_EMPRUNT`, `AVIS_IMPOSSIBLE` ; `EntreeHistorique.avis_depose` / `avis_possible`, lus pour les emprunts seulement), `frontend/tests/test_api_client_avis.py` (nouveau), `frontend/tests/test_api_client_historique.py`.
- **Tests :** `test_deposer_avis_envoie_entier_et_omet_commentaire_vide` ; `test_deposer_avis_crlf_normalise` [rF6, m6] ; `test_deposer_avis_note_non_numerique_transmise_telle_quelle` (lettres, 5 000 chiffres, chiffre pleine chasse « ４ » [rF6, I5]) ; `test_deposer_avis_refus` (401, 403, 404, 409, 422 → Refus) ; `test_deposer_avis_statut_inattendu_502` ; `test_deposer_avis_indisponible` ; `test_lire_avis_contenu` ; `test_lire_avis_hors_contrat` (paramétré : champ manquant, moyenne non numérique, liste non liste, `count` différent du nombre d'avis [rF6, m9]) ; `test_lire_avis_refus` (401, 404, 422) ; `test_emprunts_indicateurs_lus` et `test_emprunts_indicateur_absent_hors_contrat`. Les réponses simulées de `/users/me/borrowings` dans `test_api_client_historique.py` et `test_historique.py` gagnent les deux indicateurs [rF6, m10].
- **AC :** AC-12, AC-13, AC-15 (client).
- **Vérification :** `docker compose run --build --rm --no-deps frontend pytest -v`.

### Étape 5 — `feat(frontend): déposer et consulter les avis`

- **Fichiers :** `frontend/app/pages_historique.py` (affichage factorisé ; route `POST /historique/emprunts/{reservation_id}/avis`), `frontend/app/templates/historique.html`, `frontend/app/pages_materiel.py` (`_afficher_annonce` lit aussi les avis), `frontend/app/templates/materiel.html`, `frontend/tests/test_avis.py` (nouveau), `frontend/tests/test_historique.py`, `frontend/tests/test_annonce.py`, `frontend/tests/test_reserver.py` (troisième appel simulé).
- **Tests :** `test_formulaire_affiche_seulement_si_can_review` (statut `terminee` sans indicateur → pas de formulaire ; indicateur sur un statut `en_cours` → formulaire) ; `test_avis_depose_affiche` ; `test_deposer_csrf_absent_403_sans_appel` ; `test_deposer_succes_303_puis_message` ; `test_deposer_refus_409_422_403` (message, statut) ; `test_saisie_conservee_dans_le_seul_bon_formulaire` (deux emprunts `can_review`) ; `test_refus_puis_relecture_401_connexion` et `_503` [rF6, I6] ; `test_pas_de_formulaire_dans_mes_prets` [rF6, m2] ; `test_deposer_introuvable_404` ; `test_deposer_sans_session_ou_401_connexion` ; `test_deposer_503` ; `test_deposer_502` ; `test_identifiant_mal_forme_404_sans_appel` ; `test_annonce_affiche_moyenne_et_avis_echappes` (moyenne entière « 5,0 / 5 ») ; `test_date_de_l_avis_a_paris` (23 h 30 UTC → lendemain) [rF6, m4, m9] ; `test_annonce_sans_avis` ; `test_annonce_lecture_avis_erreurs` (401, 404, 503, 502).
- **AC :** AC-12 à AC-15.
- **Vérification :** suite frontend complète.

### Étape 6 — `docs(f6): parcours, architecture, runbook`

- **Fichiers :** `doc/user-flows/laisser-un-avis.md` (nouveau), `doc/architecture/architecture.md`, `doc/architecture/backend-donnees.md`, `doc/runbook.md`, fiche (statut, comportement réel), ce plan (§ 7).

### Vérification globale, revue de la PR, journal

Suites backend et frontend (une exécution chacune), couverture ; clone `gearshare-verif` (ports distincts, sans toucher la pile de travail ni son volume) : migration 0005 au démarrage, parcours de bout en bout (dépôt, doublon, non terminé, tiers, consultation anonyme). Pour obtenir un emprunt terminé, la réservation est créée par l'API puis ses dates sont reculées par une requête SQL **dans la base du clone seulement**, commande et sortie collées, présentée comme telle [rF6, I3] ; revue du `reviewer` sur le diff recopiée dans `doc/reviews/PR-FEATURE-006-review.md` ; journal.

## 4. Traçabilité AC → tests

_Tableau prévisionnel. Les noms réels des tests, dont certains diffèrent (tests regroupés ou renommés), sont dans la fiche, § 10._

| AC | Tests |
|---|---|
| AC-1 | `test_deposer_nominal_rattache_a_la_reservation`, `test_deposer_fin_hier_accepte`, `test_deposer_avis_201`, `test_deposer_avis_sans_commentaire_201` |
| AC-2 | `test_deposer_par_le_proprietaire_refuse`, `test_deposer_par_un_tiers_refuse`, `test_deposer_avis_pas_l_emprunteur_403`, `test_deposer_avis_donnees_invalides_422` (champs en trop) |
| AC-3 | `test_deposer_emprunt_non_termine_refuse`, `test_deposer_avis_non_termine_409` |
| AC-4 | `test_second_avis_meme_reservation_refuse`, `test_second_avis_refuse_premier_inchange`, `test_deux_emprunts_du_meme_objet_deux_avis`, `test_deposer_avis_doublon_409` |
| AC-5 | `test_deposer_avis_donnees_invalides_422`, `test_commentaire_de_1000_caracteres_accepte`, `test_note_hors_bornes_refusee`, `test_commentaire_sans_caractere_visible_refuse`, `test_commentaire_trop_long_refuse` |
| AC-6 | `test_deposer_reservation_absente`, `test_deposer_avis_reservation_absente_404` |
| AC-7 | `test_moyenne_arrondie`, `test_avis_de_l_objet_seulement_les_siens_et_ordonnes`, `test_avis_objet_absent`, `test_lire_avis_objet_200_anonymes_et_ordonnes`, `test_lire_avis_objet_isolation`, `test_lire_avis_objet_vide`, `test_lire_avis_objet_absent_404`, `test_lire_avis_objet_identifiant_invalide_422`, `test_lecture_des_avis_une_seule_requete` |
| AC-8 | `test_indicateurs_d_avis_des_emprunts`, `test_une_seule_requete_par_liste`, `test_emprunts_indicateurs_d_avis`, `test_prets_inchanges` |
| AC-9 | `test_deposer_avis_sans_authentification_401`, `test_lire_avis_sans_authentification_401` |
| AC-10 | `test_reviews_table.py` (tous), `test_migration_0005_aller_retour`, `test_modele_et_migration_concordent` |
| AC-11 | `test_avis_base_indisponible_503` |
| AC-12 | `test_formulaire_affiche_seulement_si_can_review`, `test_avis_depose_affiche`, `test_emprunts_indicateurs_lus` |
| AC-13 | `test_deposer_avis_envoie_entier_et_omet_commentaire_vide`, `test_deposer_avis_crlf_normalise`, `test_deposer_avis_note_non_numerique_transmise_telle_quelle`, `test_deposer_csrf_absent_403_sans_appel`, `test_deposer_succes_303_puis_message` |
| AC-14 | `test_deposer_refus_409_422_403`, `test_saisie_conservee_dans_le_seul_bon_formulaire`, `test_refus_puis_relecture_401_connexion`, `test_deposer_introuvable_404`, `test_deposer_sans_session_ou_401_connexion`, `test_deposer_503`, `test_deposer_502` |
| AC-15 | `test_annonce_affiche_moyenne_et_avis_echappes`, `test_date_de_l_avis_a_paris`, `test_lire_avis_hors_contrat`, `test_annonce_sans_avis`, `test_annonce_lecture_avis_erreurs`, `test_lire_avis_contenu` |

## 5. Migration et retour arrière

- **0005 upgrade :** crée `reviews` (colonnes, PK, FK vers `reservations`, UNIQUE, deux CHECK). Ne modifie aucune table existante.
- **0005 downgrade :** supprime `reviews`. **Destructif pour les avis seulement** ; testé par `test_migration_0005_aller_retour` sur la base de test.

## 6. Risques

- **R1 :** doublon simultané : UNIQUE en base, traduit en 409.
- **R2 :** fuite d'identité dans les avis publics : schéma sans identité, test d'égalité des clés.
- **R3 :** N+1 dans l'historique ou la liste d'avis : tests de requête unique.
- **R4 :** frontière de date : jour fixé par la dépendance `get_aujourd_hui`.
- **R5 :** la page de l'annonce fait un troisième appel : les tests existants de la page et de la réservation simulent ce chemin.

## 7. Avancement (rempli pendant l'implémentation)

- [x] **Étape 0** — fiche, plan, critique du `reviewer` (0 C, 8 I, 11 m, toutes intégrées).
- [x] **Étape 1** — table `reviews`, migration 0005. Tests écrits d'abord : rouges (`14 failed, 8 passed`, table absente), puis `22 passed` (`test_reviews_table.py`, `test_migrations.py`, dont l'aller-retour 0005 sur la base de test).
- [x] **Étape 2a** — repository et service des avis. Tests écrits d'abord : erreur de collecte (modules absents), puis `24 passed` avec `test_architecture.py` (le service n'importe pas SQLAlchemy).
- [x] **Étape 2b** — indicateurs d'avis des emprunts. Tests d'abord : `2 failed` (attribut absent), puis `44 passed` avec les tests de service des avis et de l'API d'historique (inchangée à ce stade : les nouveaux champs ne sont pas encore exposés).
- [x] **Étape 3** — API. Tests d'abord : `52 failed, 12 passed` (routes et champs absents), puis `64 passed` ; suite backend complète : `408 passed`.
- [x] **Étape 4** — client des avis. Tests d'abord : erreur de collecte (`Avis`, `AvisObjet` absents), puis `65 passed` ; suite frontend : `343 passed` après ajout des indicateurs aux réponses simulées de `test_historique.py`.
- [x] **Étape 5** — pages. Tests d'abord : `30 failed, 41 passed` (route, partie « Avis » et troisième lecture absentes), puis suite frontend `374 passed`. Erreur de l'agent corrigée avant le commit : une assertion de `test_deposer_succes_303_puis_message` comparait les octets JSON « ou » le corps décodé ; remplacée par la seule comparaison du corps décodé.
- [x] **Étape 6** — parcours `laisser-un-avis.md`, architecture, modèle de données, runbook (migration 0005, pages et routes).
- [x] **Revue de la PR** (`doc/reviews/PR-FEATURE-006-review.md`) : 0 C, 2 I, 10 m. I1 et I2 corrigés par deux commits `fix:` distincts, tests rouges d'abord ; m1, m2, m3, m5 corrigés ; m4, m9 documentés ; m6 à m8 écartés (refactorisations secondaires).
- [x] **Vérification globale** : backend `412 passed` (couverture 99 %), frontend `376 passed` (99 %), une exécution chacune ; clone `gearshare-verif` neuf : `0005 (head)`, parcours de bout en bout `50 / 50`. Rapport : `doc/agent/verification-FEATURE-006-et-MVP.md`.
