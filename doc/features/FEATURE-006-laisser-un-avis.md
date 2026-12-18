# FEATURE-006 — Laisser un avis après un emprunt

- **Statut :** **implémentée** sur `feature/laisser-un-avis` le 2026-12-18, conforme aux AC-1 à AC-15 (voir § 10) ; **validée par l'équipe le 2026-12-18** (voir § 11). Rédigée par l'agent le 2026-12-18. Les décisions métier D1 à D4 sont **prises par l'équipe** le 2026-12-18, en réponse aux questions de l'agent ; les décisions D5 et suivantes sont **prises par l'agent** par délégation (demande de l'équipe du 2026-12-18 : feature de bout en bout) et ont été validées par l'équipe le 2026-12-18 (§ 11). Critique du `reviewer` intégrée avant le code (`doc/reviews/PLAN-FEATURE-006-review.md`, repères [rF6, …]).
- **Branche :** `feature/laisser-un-avis`, créée depuis `main` `983135d` (FEATURE-001 à FEATURE-005 et leurs commits de validation inclus).
- **Fonctionnalité officielle :** n° 6 du cahier des charges (§ 2), « Laisser un avis après un emprunt ».
- **Réutilise :** les comptes et le jeton (FEATURE-001), les annonces et leur page (FEATURE-002), les réservations et la date de Paris (FEATURE-004, D4), le statut « terminée » et la page « Mon historique » (FEATURE-005, D2).

## 1. Problème et signal

Après un emprunt, l'étudiant n'a aucun moyen de dire comment il s'est passé, et un futur emprunteur n'a aucun élément pour juger un objet avant de le réserver.

**Signal :** exigence officielle, cahier des charges § 2, fonctionnalité 6. Le cadrage du cours décrit le parcours « Effectuer un emprunt et donner un avis » : « Suivi du prêt → clôture selon le processus retenu → dépôt d'un avis → consultation de l'évaluation » (synthèse, p. 17). Dans GearShare, la « clôture selon le processus retenu » est le statut `terminee` calculé par dates (FEATURE-005, D2). Aucun retour d'utilisateur n'a été recueilli.

## 2. Hypothèse et métrique

Non renseignées par l'équipe (fonctionnalité officielle).

## 3. Utilisateurs

- **Emprunteur** dont l'emprunt est terminé : il dépose un avis (D1).
- **Tout étudiant connecté** qui consulte une annonce : il lit les avis de l'objet (D3).

## 4. User stories et critères d'acceptation

- **US-1 :** en tant qu'emprunteur, une fois mon emprunt terminé, je note le prêt de 1 à 5 et j'ajoute, si je veux, un commentaire, depuis « Mon historique ».
- **US-2 :** en tant qu'étudiant, sur la page d'une annonce, je vois la note moyenne, le nombre d'avis et les avis de l'objet avant de réserver.
- **US-3 :** personne ne peut déposer un avis à la place d'un autre, ni deux avis pour le même emprunt, ni un avis sur un emprunt qui n'est pas terminé.

**Emprunt terminé :** une réservation dont le statut FEATURE-005 est `terminee`, c'est-à-dire `end_date` < aujourd'hui (date de Paris). Une réservation qui finit aujourd'hui est encore `en_cours`.

### API (backend)

- **AC-1 — Dépôt nominal.** Given l'emprunteur authentifié d'une réservation terminée, sans avis, When il envoie `POST /reviews` `{"reservation_id", "rating", "comment"}`, Then 201 et `ReviewRead` (`id`, `reservation_id`, `item_id`, `rating`, `comment`, `created_at`). L'avis est rattaché à cette réservation, donc à son objet (`item_id` de la réservation) et à son emprunteur : ni l'auteur ni l'objet ne sont fournis par le client (D5). `comment` absent ou `null` est accepté (avis sans commentaire, `comment: null`).
- **AC-2 — Seul l'emprunteur.** Given une réservation existante, When le propriétaire de l'objet, ou un étudiant tiers, envoie un avis pour elle, Then 403 `{"detail":"Seul l'emprunteur peut laisser un avis sur cet emprunt"}` et rien n'est enregistré. Un champ d'auteur ou d'objet ajouté au corps (`author_id`, `borrower_id`, `item_id`) est refusé en 422 (AC-5).
- **AC-3 — Emprunt non terminé.** Given une réservation de l'emprunteur `en_cours` (y compris celle qui finit aujourd'hui) ou `a_venir`, When il envoie un avis, Then 409 `{"detail":"L'emprunt n'est pas terminé"}`. La réservation finie hier est acceptée (AC-1).
- **AC-4 — Un seul avis par emprunt.** Given un avis déjà déposé pour la réservation, When l'emprunteur en envoie un second, Then 409 `{"detail":"Un avis a déjà été déposé pour cet emprunt"}` et le premier avis est inchangé. La règle est garantie **par la base** (contrainte UNIQUE sur `reservation_id`), y compris pour deux envois simultanés. Deux emprunts distincts du même objet par le même étudiant donnent droit à deux avis (un par emprunt).
- **AC-5 — Données invalides → 422.** `rating` absent, `null`, non entier (`4.5`, `"4"`, `true`) ou hors de 1 à 5 (`0`, `6`) ; `comment` vide ou sans caractère visible (espaces, tabulations, sauts de ligne, espaces Unicode), de plus de 1 000 caractères, ou contenant le caractère NUL [rF6, I1]. Les espaces de début et de fin du commentaire sont retirés **avant** la mesure, comme pour la description d'une annonce, et la valeur stockée est la valeur rognée : 1 000 caractères entourés d'espaces sont acceptés [rF6, I2] ; `reservation_id` absent, non entier, ≤ 0 ou au-delà de BIGINT ; champ non prévu. Les bornes sont aussi garanties en base (CHECK).
- **AC-6 — Réservation inexistante.** → 404 `{"detail":"Réservation introuvable"}`.
- **AC-7 — Avis d'un objet.** Given un étudiant authentifié, When il envoie `GET /items/{item_id}/reviews`, Then 200 et `{"count", "average", "reviews"}` : `reviews` contient les avis des réservations de **cet** objet seulement (`id`, `rating`, `comment`, `created_at`), du plus récent au plus ancien (à date égale, `id` décroissant) ; `average` est la moyenne des notes arrondie au dixième, la moitié vers le haut (ex. 4, 5, 5 → 4.7 ; 4, 4, 4, 5 → 4.3) [rF6, I8] ; **aucune identité** n'est exposée (ni e-mail, ni identifiant de l'auteur, ni réservation) (D3). Sans avis : `{"count": 0, "average": null, "reviews": []}`. Objet absent → 404 ; identifiant invalide → 422.
- **AC-8 — Historique.** `GET /users/me/borrowings` ajoute à chaque emprunt `has_review` (un avis existe pour cette réservation) et `can_review` (emprunt terminé et sans avis), calculés par l'API. La liste reste lue en **une seule requête SQL** (FEATURE-005, AC-8). `GET /users/me/loans` est inchangé.
- **AC-9 — Authentification.** Sans jeton, jeton altéré, expiré, ou dont le compte n'existe pas → 401 `{"detail":"Authentification requise"}` + `WWW-Authenticate: Bearer`, sur les deux routes ; rien n'est enregistré.
- **AC-10 — Base.** Table `reviews` : `reservation_id` `NOT NULL`, clé étrangère vers `reservations`, **UNIQUE** ; `rating` `SMALLINT NOT NULL`, CHECK 1 ≤ `rating` ≤ 5 ; `comment` nullable, CHECK « `NULL` ou (au moins un caractère visible et 1 000 caractères au plus) » ; `created_at` `NOT NULL`. Ni auteur ni objet stockés (D5). Migration 0005 réversible.
- **AC-11 — Base indisponible.** 503, jamais 500 (mécanisme commun, `errors.py`).

### Frontend

- **AC-12 — Déposer depuis l'historique.** Dans « Mes emprunts » de `/historique`, un emprunt avec `can_review` montre un formulaire « Laisser un avis » : note (liste 1 à 5), commentaire facultatif, jeton anti-CSRF ; un emprunt avec `has_review` montre « Avis déposé » ; les autres, rien. L'affichage suit les deux indicateurs reçus, jamais les dates ou le statut (pas de règle métier dans le frontend).
- **AC-13 — Envoi.** `POST /historique/emprunts/{reservation_id}/avis` : CSRF vérifié en premier (403 sans appel à l'API) ; la note est transmise comme entier JSON si elle a la forme `-?[0-9]{1,3}` (chiffres ASCII, longueur bornée), sinon telle quelle, et l'API la refuse [rF6, I5] ; les sauts de ligne CRLF du commentaire sont remplacés par LF, et un commentaire vide n'est pas transmis [rF6, m6] ; succès → 303 vers `/historique?avis=depose`, qui affiche le message fixe « Merci : votre avis est enregistré. ».
- **AC-14 — Refus.** API 409 → historique réaffiché en 409 avec « Impossible de déposer cet avis : l'emprunt n'est pas terminé ou un avis a déjà été déposé. » ; 422 → en 422 avec « Avis invalide : choisissez une note de 1 à 5 et vérifiez le commentaire. » et la saisie conservée dans le formulaire de **cette** réservation seulement [rF6, I6] ; 403 → en 403 avec « Vous ne pouvez évaluer que vos propres emprunts. » ; 404 → page 404 ; pas de session ou 401 → cookie effacé, 303 `/connexion` ; 503 → page 503 ; réponse hors contrat → page 502. La relecture de l'historique pour réafficher la page suit les mêmes chemins (401 → connexion, 503, 502).
- **AC-15 — Consulter sur l'annonce.** La page `/materiel/{id}` affiche une partie « Avis » : « Note moyenne : 4,7 / 5 (3 avis) », toujours avec une décimale (« 5,0 / 5 ») [rF6, m9], puis chaque avis (« 4 / 5 », date du dépôt à Paris au format JJ/MM/AAAA [rF6, m4], commentaire échappé, sauts de ligne conservés) ; sans avis, « Aucun avis pour le moment. ». Les erreurs de cette lecture suivent le chemin de la page de l'annonce (404, connexion, 503, 502).

## 5. Hors périmètre

- Modification et suppression d'un avis (D4).
- Avis du prêteur sur l'emprunteur (D1).
- Modération, signalement, réponse du propriétaire (« Confiance et modération » est une extension facultative du cours, p. 16).
- Note moyenne dans les résultats de recherche ; tri par note ; pagination des avis.
- Délai maximal pour déposer un avis (D7).

## 6. Évaluation technique

- **Base :** migration 0005, table `reviews` (AC-10). L'avis référence la réservation : l'objet et l'auteur s'en déduisent, sans donnée dupliquée qui pourrait diverger (D5). L'unicité de `reservation_id` crée un index, qui sert aussi la jointure de l'historique ; la lecture par objet passe par l'index GiST des réservations (`item_id` en tête).
- **Métier (service) :** réservation existante (404) → titulaire du jeton = emprunteur (403) → statut `terminee` au jour de Paris (409) → insertion ; la violation de l'unicité est traduite dans le repository (point de sauvegarde, comme FEATURE-001 et FEATURE-004), puis en `AvisDejaDepose` → 409. Moyenne et indicateurs `can_review` calculés par le service.
- **API :** `POST /reviews` (collection au pluriel, synthèse § 2.4, p. 5), `GET /items/{item_id}/reviews` (sous-ressource de l'objet), champs ajoutés à `EmpruntRead`.
- **Autorisation :** l'auteur est toujours le titulaire du jeton ; aucun auteur n'est accepté du client ; 403 si ce n'est pas l'emprunteur.
- **Frontend :** formulaire dans « Mon historique », partie « Avis » sur la page de l'annonce.
- **Risques :** R1 doublon simultané (UNIQUE en base) ; R2 violation d'unicité non traduite → 500 (traduction testée) ; R3 fuite d'identité dans les avis publics (AC-7, test) ; R4 N+1 dans l'historique (AC-8, test de requête unique) ; R5 frontière « fin = aujourd'hui » (AC-3, jour fixé par la dépendance).
- **Taille :** M. Une table et une migration, deux routes et un champ d'historique, un formulaire, une partie de page.

## 7. Décisions

### Prises par l'équipe (2026-12-18, réponses aux questions de l'agent)

- **D1 — L'emprunteur seul** laisse un avis, un par réservation terminée ; il évalue le prêt (objet et prêteur).
- **D2 — Contenu :** note entière de 1 à 5 obligatoire ; commentaire facultatif de 1 000 caractères au plus (s'il est fourni, il contient au moins un caractère visible).
- **D3 — Consultation sur l'annonce, auteur anonyme :** note moyenne, nombre d'avis et liste (note, commentaire, date), sans l'e-mail de l'auteur, comme les périodes anonymes (FEATURE-004, D7). L'historique indique « Avis déposé » ou propose le formulaire.
- **D4 — Avis définitif :** ni modification ni suppression ; un second envoi donne 409.

### Prises par l'agent (par délégation, réversibles)

- **D5 — L'avis référence la réservation seulement** (ni `author_id` ni `item_id` stockés) : l'auteur et l'objet ne peuvent pas diverger de l'emprunt, et un avis « au nom d'un autre » est impossible par construction.
- **D6 — Codes :** 403 si l'appelant n'est pas l'emprunteur (sans permission, comme FEATURE-004, D6) ; 409 pour « non terminé » et « déjà déposé » (conflit avec l'état métier, synthèse § 2.3) ; 404 si la réservation n'existe pas.
- **D7 — Aucun délai maximal** pour déposer un avis : rien de tel n'est demandé.
- **D8 — Routes :** `POST /reviews` et `GET /items/{item_id}/reviews` ; indicateurs `has_review` et `can_review` ajoutés aux emprunts plutôt qu'une route de plus.
- **D9 — Moyenne calculée par l'API**, arrondie au dixième, la moitié vers le haut [rF6, I8] ; le frontend ne fait que l'afficher (virgule décimale).
- **D10 — Formulaire intégré à l'historique** plutôt qu'une page par emprunt : pas de route de lecture d'une réservation à créer.
- **D11 — `rating` strictement entier** côté API (`4.0`, `"4"`, `true` refusés) ; le frontend convertit la valeur du formulaire en entier (traduction de format, pas règle métier).

### Limites assumées

- **Anonymat relatif [rF6, I4] :** l'auteur d'un avis est anonyme pour les autres étudiants, mais le propriétaire peut le déduire : il voit dans « Mes prêts » l'e-mail et les dates de chaque emprunteur (FEATURE-005, D3). Seule la date du dépôt (sans heure) est affichée.
- **404 avant 403 [rF6, m7] :** un étudiant peut savoir si une réservation d'identifiant N existe (404 ou 403), sans rien apprendre d'autre ; même ordre que FEATURE-004.
- **Identifiant au-delà de BIGINT dans l'URL du frontend [rF6, m5] :** l'API répond 422, le frontend affiche « Avis invalide » au lieu de la page 404 ; aucune donnée n'est exposée.
- **Envois simultanés [rPR6, m4] :** garantis par la contrainte UNIQUE (testée en base) et par l'absence de lecture préalable dans le service ; aucun test ne lance deux sessions concurrentes.
- **Refus de réservation et avis [rPR6, m9] :** après un refus de réservation, la page de l'annonce relit aussi les avis ; une erreur sur cette lecture (401, 503) remplace alors le message de refus.
- **Dette notée, non traitée [rPR6, m6-m8] :** choix des indicateurs par nom de champ dans le client, typage des listes d'historique, import de noms privés entre pages ; sans effet sur le comportement.
- **Date du jour :** la règle « emprunt terminé » est vérifiée par le service avec la date de Paris, pas par la base : une contrainte CHECK ne peut pas dépendre du jour courant, et un déclencheur dupliquerait la règle de date de FEATURE-005. Les autres invariants (unicité, bornes, clé étrangère, auteur déduit) sont garantis en base.

## 8. MVP et itérations

- **MVP :** AC-1 à AC-15.
- **Plus tard (facultatif, à valider) :** modification de son avis, réponse du propriétaire, signalement, moyenne dans la recherche.

## 9. Questions ouvertes (pour la validation finale)

- **Q1 :** les décisions D5 à D11 de l'agent conviennent-elles ?

## 10. Comportement implémenté et traçabilité (2026-12-18)

Le comportement implémenté suit les AC-1 à AC-15, sans écart fonctionnel. Précisions apportées pendant l'implémentation :

- `reservation_id` est un entier JSON **strict** (`"5"`, `5.0`, `true` → 422), comme `rating` (revue de la PR, I1).
- Le frontend considère comme hors contrat (502) une réponse d'avis dont la moyenne est absente alors qu'il y a des avis, ou présente sans avis (revue de la PR, I2).
- Le formulaire d'avis n'a ni `required` ni `maxlength` : l'API juge seule (comme FEATURE-004, AC-13).

| AC | Tests réels |
|---|---|
| AC-1 | `test_deposer_nominal_rattache_a_la_reservation`, `test_deposer_sans_commentaire`, `test_deposer_avis_201`, `test_deposer_avis_sans_commentaire_201` |
| AC-2 | `test_deposer_par_un_autre_que_l_emprunteur_refuse`, `test_deposer_pas_l_emprunteur_avant_non_termine`, `test_deposer_avis_pas_l_emprunteur_403`, `test_deposer_avis_donnees_invalides_422` (champs `author_id`, `borrower_id`, `item_id`) |
| AC-3 | `test_deposer_emprunt_non_termine_refuse` (fin aujourd'hui, en cours, à venir), `test_deposer_avis_non_termine_409` ; fin hier acceptée : `test_deposer_nominal_rattache_a_la_reservation` |
| AC-4 | `test_second_avis_meme_reservation_refuse` (base), `test_second_avis_refuse_premier_inchange`, `test_deux_emprunts_du_meme_objet_deux_avis`, `test_deposer_avis_doublon_409`, `test_autre_violation_non_traduite` |
| AC-5 | `test_deposer_avis_donnees_invalides_422` (23 cas), `test_deposer_avis_champ_obligatoire_absent_422`, `test_commentaire_de_1000_caracteres_accepte`, `test_note_hors_bornes_refusee`, `test_notes_limites_acceptees`, `test_commentaire_sans_caractere_visible_refuse`, `test_commentaire_trop_long_refuse` |
| AC-6 | `test_deposer_reservation_absente`, `test_deposer_avis_reservation_absente_404` |
| AC-7 | `test_moyenne_arrondie`, `test_avis_de_l_objet_seulement_les_siens_et_ordonnes`, `test_avis_de_meme_date_par_id_decroissant`, `test_avis_objet_sans_avis`, `test_avis_objet_absent`, `test_lecture_des_avis_une_seule_requete`, `test_lire_avis_objet_200_anonymes_et_ordonnes`, `test_lire_avis_objet_isolation`, `test_lire_avis_objet_vide`, `test_lire_avis_objet_absent_404`, `test_lire_avis_objet_identifiant_invalide_422` |
| AC-8 | `test_indicateurs_d_avis_des_emprunts`, `test_une_seule_requete_par_liste`, `test_emprunts_indicateurs_d_avis`, `test_prets_inchanges`, `test_aucun_champ_interne` |
| AC-9 | `test_deposer_avis_sans_authentification_401`, `test_lire_avis_sans_authentification_401` (sans jeton, signature altérée, expiré, compte inexistant) |
| AC-10 | `test_reviews_table.py` (11 tests), `test_migration_0005_aller_retour`, `test_modele_et_migration_concordent` |
| AC-11 | `test_avis_base_indisponible_503` (dépôt et lecture) |
| AC-12 | `test_formulaire_affiche_seulement_si_can_review`, `test_avis_depose_affiche`, `test_pas_de_formulaire_dans_mes_prets`, `test_emprunts_indicateurs_lus`, `test_emprunts_indicateur_absent_hors_contrat`, `test_prets_sans_indicateurs` |
| AC-13 | `test_deposer_csrf_absent_403_sans_appel`, `test_deposer_succes_303_puis_message`, `test_message_seulement_pour_la_valeur_prevue`, `test_deposer_avis_envoie_entier_et_omet_commentaire_vide`, `test_deposer_avis_crlf_normalise`, `test_deposer_avis_note_non_numerique_transmise_telle_quelle` |
| AC-14 | `test_deposer_refus_409_422_403`, `test_saisie_conservee_dans_le_seul_bon_formulaire`, `test_deposer_introuvable_404`, `test_identifiant_mal_forme_404_sans_appel`, `test_deposer_sans_session_redirige_sans_appel`, `test_deposer_session_refusee_401_connexion`, `test_refus_puis_relecture_401_connexion`, `test_refus_puis_relecture_503`, `test_deposer_503`, `test_deposer_502`, `test_deposer_avis_refus`, `test_deposer_avis_statut_inattendu_502`, `test_deposer_avis_indisponible` |
| AC-15 | `test_annonce_affiche_moyenne_et_avis_echappes`, `test_moyenne_entiere_avec_une_decimale`, `test_date_de_l_avis_a_paris`, `test_annonce_sans_avis`, `test_annonce_lecture_avis_erreurs`, `test_lire_avis_contenu`, `test_lire_avis_vide`, `test_lire_avis_hors_contrat`, `test_lire_avis_refus`, `test_lire_avis_indisponible` |

Vérifié aussi de bout en bout sur un clone (rapport : `doc/agent/verification-FEATURE-006-et-MVP.md`).

## 11. Validation de l'équipe (2026-12-18)

Décisions de l'équipe, dans ses termes :

- **Q1 :** toutes les décisions D5 à D11 sont validées, sans réserve.
- **Validation stricte de `reservation_id`** (§ 10, revue de la PR I1) : validée ; seules les valeurs entières réellement fournies comme entiers sont acceptées.
- **Bilan technique du MVP validé :** 412 tests backend et 376 tests frontend réussis, couverture de 99 % pour les deux suites, 50 contrôles sur 50 réussis sur le clone de vérification.
- **Limites documentées acceptées.**
- Aucune nouvelle revue complète ni modification fonctionnelle supplémentaire.
