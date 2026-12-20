# SEC-002 — Limitation des essais de connexion

- **Statut :** fiche et plan proposés par l'agent le 2026-12-20, **non validés par l'équipe** ; implémentés sur `security/anti-force-brute` (empilée sur `security/en-tetes-http`) ; ni push ni merge. Mêmes écarts de démarche que SEC-001 (pas d'arrêt « fiche », pas de `reviewer`).
- **Nature :** durcissement **sans fonctionnalité visible** quand tout va bien : la connexion se comporte comme avant jusqu'au 5e échec. Il ne change aucun contrat existant ; il ajoute un statut 429 possible.
- **Décision liée :** [ADR-014](../adr/ADR-014-limitation-des-connexions.md). Constat : [`securite.md`](../securite.md), C-2.

## 1. Problème et règles

Voir l'ADR-014 (tableau des règles). Résumé : 5 échecs en 15 minutes pour une adresse → connexion verrouillée 15 minutes (429 + `Retry-After`), même avec le bon mot de passe ; adresse inconnue traitée pareil.

## 2. Critères d'acceptation et tests

| AC | Énoncé abrégé | Test |
|---|---|---|
| AC-1 | 5 échecs, puis 6e essai avec le **bon** mot de passe → 429, corps fixe, `Retry-After: 900`, aucun jeton ; le mot de passe n'est pas examiné pendant le verrou | `backend/tests/test_api_connexion_limitee.py::test_cinq_echecs_verrouillent_meme_avec_le_bon_mot_de_passe`, `::test_pendant_le_verrou_le_mot_de_passe_n_est_pas_examine` |
| AC-2 | 4 échecs puis succès → 200 et compteur remis à zéro | `::test_quatre_echecs_puis_succes_remettent_le_compteur_a_zero` |
| AC-3 | Adresse sans compte : même 429 après 5 essais | `::test_adresse_inconnue_traitee_pareil` |
| AC-4 | `Retry-After` décroît ; le verrou expire à 15 min pile | `::test_retry_after_diminue_puis_le_verrou_expire` |
| AC-5 | Fenêtre de 15 min : un échec tardif repart de 1 | `::test_la_fenetre_de_15_minutes_est_glissante` |
| AC-6 | La casse de l'adresse ne contourne pas la limite | `::test_la_casse_de_l_adresse_ne_contourne_pas_la_limite` |
| AC-7 | Le verrou d'une adresse ne touche pas les autres | `::test_le_verrou_d_une_adresse_ne_touche_pas_les_autres` |
| AC-8 | Compte non vérifié + bon mot de passe → 403, ne compte pas ; mauvais mot de passe compté | `::test_compte_non_verifie_bon_mot_de_passe_ne_compte_pas` |
| AC-9 | Table `login_throttle` : bornes et unicité garanties par la base ; migration 0010 aller-retour ; modèle et migration concordent | `test_login_throttle_table.py` (tout), `test_migrations.py::test_migration_0010_aller_retour`, `::test_modele_et_migration_concordent` |
| AC-10 | L'échec est **validé en base** malgré le 401 ; le service renvoie un résultat sans lever | `::test_l_echec_est_enregistre_en_base_malgre_le_401`, `::test_service_renvoie_une_issue_sans_lever` |
| AC-11 | Compteurs anciens purgés, récents conservés | `::test_purge_des_compteurs_anciens` |
| AC-12 | Frontend : 429 → page 429, message fixe, adresse conservée, mot de passe jamais réaffiché, pas de session | `frontend/tests/test_connexion_limitee.py::test_page_429_sans_session_et_adresse_conservee` |
| AC-13 | Client d'API : 429 → refus prévu (pas de page 502) | `::test_client_api_traduit_le_429` |

Non-régression : les tests existants de connexion (`test_api_connexion.py`, `test_api_erreurs.py`, `test_accounts_service.py`, frontend `test_connexion.py`) passent sans modification.

## 3. Plan d'implémentation (réalisé)

1. Modèle `LoginThrottle` et migration 0010.
2. Repository (`lire`, `verrouiller`, `enregistrer`, `supprimer`, `purger`).
3. Service `connexions.tenter` (résultat renvoyé) ; route `login` réécrite pour renvoyer des `JSONResponse`.
4. Frontend : `Refus.CONNEXION_BLOQUEE`, message et statut 429.
5. Tests puis documentation.

## 4. Vérifications réelles (2026-12-20)

- Fichiers ciblés du backend (86 tests : table, API limitée, migrations, connexion, erreurs, comptes) : `86 passed`.
- Frontend complet dans Docker : `639 passed` (637 + 2).
- **Suite backend complète dans Docker :** `771 passed in 376.37s` (750 avant, 21 ajoutés).
- **Non vérifié :** comportement sur plusieurs instances du backend simultanées (le verrou `FOR UPDATE` est conçu pour, mais aucun test de concurrence n'existe pour cette table) ; rendu du message dans un navigateur.
