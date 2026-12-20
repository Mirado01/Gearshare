# EVOL-006 — Changer son mot de passe, avec révocation des jetons

- **Statut :** fiche et plan proposés par l'agent le 2026-12-20, **non validés par l'équipe** ; implémentés sur `feature/evol-006-mot-de-passe` (empilée sur `security/anti-force-brute`) ; ni push ni merge. Mêmes écarts de démarche que SEC-001 (pas d'arrêt « fiche », pas de `reviewer`).
- **Nature :** évolution **facultative** au regard du cahier des charges (§ 2 et § 8), demandée par l'équipe (« ajouter une ou deux évolutions pertinentes ») ; elle relève de « gérer son compte » (fonctionnalité 1) et de l'exigence « gestion sécurisée de l'authentification » (§ 5). Elle ne modifie aucune fonctionnalité existante.
- **Décisions liées :** [ADR-015](../adr/ADR-015-revocation-des-jetons.md), [ADR-014](../adr/ADR-014-limitation-des-connexions.md). Constat : [`securite.md`](../securite.md), C-3.

## 1. Problème et signal

Aucun moyen de changer de mot de passe, et un jeton volé reste utilisable jusqu'à son expiration. **Signal :** constat de l'agent à la lecture du code ; **aucun retour d'utilisateur recueilli**, aucune mesure. Hypothèse et métrique : non renseignées (à fournir par l'équipe).

## 2. Utilisateur et parcours

Étudiant connecté, depuis son profil : « Changer mon mot de passe » → saisit l'actuel et le nouveau → confirmation sur le profil ; ses autres appareils sont déconnectés.

## 3. Critères d'acceptation et tests

### API — `PUT /users/me/password`

| AC | Énoncé abrégé | Test |
|---|---|---|
| AC-1 | Succès : 200, nouveau jeton ; les anciens jetons (autres appareils compris) → 401 ; ancien mot de passe refusé, nouveau accepté ; deux changements de suite ; un autre compte n'est pas touché | `backend/tests/test_api_mot_de_passe.py::test_changement_reussi_revoque_les_anciens_jetons`, `::test_deux_changements_de_suite`, `::test_changement_d_un_compte_ne_touche_pas_les_autres` |
| AC-2 | Mot de passe actuel faux : 403 au corps fixe, rien ne change, le jeton reste valable | `::test_mot_de_passe_actuel_incorrect_403_et_rien_ne_change` |
| AC-3 | Les erreurs comptent dans le compteur de la connexion : 5 erreurs → 429 même avec le bon mot de passe, et la connexion est bloquée aussi ; succès : compteur remis à zéro | `::test_les_essais_sur_le_mot_de_passe_actuel_sont_limites`, `::test_un_changement_reussi_remet_le_compteur_a_zero` |
| AC-4 | Sans jeton, jeton altéré, autre schéma, jeton expiré → 401 + `WWW-Authenticate` | `::test_sans_jeton_valide_401`, `::test_jeton_expire_401` |
| AC-5 | 422 : nouveau trop court, trop long, actuel vide, champs absents, nouveau identique à l'actuel ; aucun mot de passe recopié | `::test_donnees_invalides_422_sans_recopier_les_mots_de_passe`, `::test_nouveau_identique_a_l_actuel_422` |
| AC-6 | Compte non vérifié → 403 « non vérifiée » | `::test_compte_non_verifie_403` |
| AC-7 | Jeton sans claim `tv` (émis avant EVOL-006) valable pour un compte en version 0 | `::test_jeton_ancien_sans_claim_reste_valable_en_version_zero` |
| AC-8 | Jeton de version différente → 401 ; `tv` invalide (négatif, booléen, texte, liste…) refusé au décodage ; version invalide refusée à l'émission ; claim absent à la version 0, présent au-delà | `::test_jeton_de_version_future_ou_inconnue_401`, `test_tokens.py::test_version_zero_sans_claim_et_version_positive_avec_claim`, `::test_version_invalide_refusee_a_l_emission`, `::test_claim_tv_invalide_refuse_au_decodage` |
| AC-9 | Colonne `token_version` : défaut 0, CHECK ≥ 0, concordance modèle/migration, aller-retour de 0011 | `test_migrations.py::test_migration_0011_aller_retour`, `::test_modele_et_migration_concordent`, `test_users_table.py::test_colonnes_users_non_nulles` |

### Frontend — `/profil/mot-de-passe`

| AC | Énoncé abrégé | Test |
|---|---|---|
| AC-10 | Sans session → 303 vers la connexion ; avec session → formulaire POST avec CSRF, `no-store`, `autocomplete="new-password"` | `frontend/tests/test_mot_de_passe.py::test_page_sans_session_redirige_vers_la_connexion`, `::test_page_formulaire_avec_csrf_et_sans_cache` |
| AC-11 | Succès : cookie de session remplacé par le nouveau jeton (HttpOnly), CSRF renouvelé, PRG 303 vers `/profil?mdp=change` ; confirmation affichée seulement pour la valeur exacte `change` ; les mots de passe ne passent que dans le corps JSON | `::test_succes_remplace_le_cookie_et_redirige`, `::test_profil_confirmation_seulement_pour_la_valeur_exacte` |
| AC-12 | Refus de l'API (actuel incorrect, verrou, 422 précis, 422 sans détail) : message fixe, bon statut, aucun mot de passe réaffiché, cookie intact | `::test_refus_de_l_api_messages_fixes_sans_mot_de_passe` |
| AC-13 | 401 de l'API : cookie effacé, retour à la connexion | `::test_session_refusee_efface_le_cookie` |
| AC-14 | CSRF invalide → 403 sans appel à l'API ; API indisponible → 503 | `::test_csrf_invalide_403_sans_appel_a_l_api`, `::test_api_indisponible_503` |

Non-régression : un test existant a dû être adapté parce que le schéma change : `test_users_table.py::test_colonnes_users_non_nulles` énumérait exactement les colonnes de `users` ; `token_version` y est ajoutée. Aucun test n'a été supprimé ni désactivé.

## 4. Plan d'implémentation (réalisé)

1. Modèle et migration 0011 ; jetons (`tv`, `decode_access_claims`) ; dépendances (`get_jeton`, comparaison de version).
2. Repository (`remplacer_mot_de_passe`), service (`connexions.changer_mot_de_passe`, compteur partagé), schéma `PasswordChange`, route.
3. Frontend : client d'API, page et gabarit, lien depuis le profil.
4. Tests, puis documentation (ADR-015, parcours, sécurité, journal).

## 5. Vérifications réelles (2026-12-20)

- Premier lancement ciblé (7 fichiers) : `125 passed, 1 failed` : le test `test_mot_de_passe_actuel_incorrect_403_et_rien_ne_change` lisait le compteur d'échecs APRÈS une connexion réussie, qui le remet à zéro. **Défaut du test, pas du produit** ; assertions réordonnées. Un relancement sans `--build` a d'abord reproduit l'échec (ancienne image) : à ne pas refaire.
- Après correction : `test_api_mot_de_passe.py` `19 passed`.
- Frontend dans Docker : `653 passed` (639 + 14) ; un premier échec venait d'une apostrophe échappée en `&#39;` par Jinja2 (assertion corrigée, le comportement est voulu).
- **Backend complet dans Docker : `803 passed in 320.64s` (771 + 32).**
Non vérifié : parcours dans un navigateur réel ; concurrence de deux changements simultanés.

## 6. Hors périmètre (non fait)

Mot de passe oublié (réinitialisation par e-mail) ; e-mail de notification du changement ; « me déconnecter partout » à la déconnexion ; consultation des sessions actives.
