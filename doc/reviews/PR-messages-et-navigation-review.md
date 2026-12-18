# Revue de la PR « messages précis et navigation » (feature/messages-et-navigation)

- **Date :** 2026-12-18.
- **Objet :** `git diff main...feature/messages-et-navigation`, commits `f560892` (backend) et `bc65651` (frontend), suppressions comprises.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule, une passe. **Ce n'est pas une review par un pair.** La relecture et la validation restent à faire par l'équipe. Les suites ont été décidées par l'agent ; la décision de fond (ADR-009) a été validée par l'équipe le 2026-12-18.

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau ; le texte est inchangé._

Revue critique de `git diff main...feature/messages-et-navigation` (f560892 backend, bc65651 frontend). J'ai relu tout le diff, suppressions comprises. Je n'ai lancé ni tests ni conteneurs.

Bilan : je n'ai trouvé aucun problème critique. Le code fait ce que l'équipe a demandé : les messages sont tirés des codes de l'API, aucun texte de l'API n'est réaffiché, et la navigation correspond à la demande. Les vrais manques sont ailleurs : la documentation n'a pas suivi, la trace de décision manque, et deux tests sont à resserrer.

### CRITIQUE
Rien.

### IMPORTANT

**I1. Décision déjà validée renversée sans trace, et documentation devenue fausse (aucun fichier `doc/` dans le diff).**
- Précision sur la question posée : la fiche FEATURE-001 AC-3 ne dit pas « jamais input ni ctx ». Elle dit seulement « ni le mot de passe reçu ni le corps envoyé », et cela reste vrai.
- La règle « ni input ni ctx » vient du plan, à `doc/implementation-plans/PLAN-FEATURE-001-gerer-son-compte.md:31` (T4, revue I1). Elle figurait aussi dans l'ancienne docstring de `errors.py`. Le diff renverse donc une décision de plan relue, sans qu'aucune trace de validation par l'équipe existe.
- Deux AC validés changent aussi de sens :
  - `doc/features/FEATURE-001-gerer-son-compte.md:107` (AC-11) parle d'un « message générique » ;
  - `doc/features/FEATURE-004-reserver-du-materiel.md:44` (AC-12) cite mot pour mot les trois anciens messages, dont « Dates invalides : vérifiez-les puis réessayez. ».
- Autres passages désormais inexacts :
  - `doc/architecture/backend-donnees.md:84` : « 422 limité à loc, type et msg » ;
  - `doc/features/FEATURE-002-publier-du-materiel.md:57` : « au format de FEATURE-001 : loc, type et msg » ;
  - `doc/adr/ADR-007-session-frontend-et-csrf.md:67-68` : anciens messages 409 et 422 ;
  - `doc/user-flows/gerer-son-compte.md:59-60` : 409 « déjà utilisée », 422 générique pour 7 ou 129 caractères ;
  - `doc/user-flows/reserver-du-materiel.md:19-22` : trois anciens messages, et un seul message 422 pour quatre cas différents ;
  - `PLAN-FEATURE-001` T10 (« message générique fixe par statut ») : ne pas réécrire ce plan, qui est historique, mais y renvoyer.
- `doc/architecture/architecture.md:68` décrit `base.html` sans parler des liens, donc pas de changement nécessaire.
- Aucune mise à jour non plus pour le journal, ni de fiche ou note de décision.
- **Correction :**
  - une courte note de décision (dans la fiche, ou un ADR léger) qui donne le contexte et les options. Exemples d'options : a) ctx limité aux bornes ; b) code d'erreur maison ; c) le frontend recopie les bornes, à rejeter. Ajouter la validation de l'équipe ;
  - amender AC-11 et AC-12 en marquant « révisé le 2026-12-18, validé par … » ;
  - mettre à jour les fichiers ci-dessus et le journal.

**I2. Le frontend dépend d'un détail du backend que rien ne fige : « loc ['body'] + value_error = fin avant début ».**
- Fichier : `frontend/app/pages_materiel.py:141`.
- L'inférence est juste aujourd'hui. Le seul `model_validator` de `ReservationCreate` est à `backend/app/schemas/reservations.py:24-28`. Les autres erreurs au niveau `["body"]` ont d'autres types (`missing`, `model_attributes_type`, `json_invalid` avec une position entière). `extra_forbidden` porte sur le champ lui-même.
- Mais rien ne garantit ce contrat. `backend/tests/test_api_reservations.py:140-166`, cas `fin_avant_debut`, ne vérifie ni `loc` ni `type`. Un second validateur au niveau du modèle afficherait à tort « La date de fin doit être… ».
- **Correction :**
  - dans le test backend, pour le cas `fin_avant_debut`, vérifier `[(e["loc"], e["type"]) for e in detail] == [(["body"], "value_error")]` ;
  - au-dessus de `_fin_apres_debut`, un commentaire qui renvoie au frontend.
- Variante plus solide mais plus large : un corps fixe comme pour le « passé ». Cela change le contrat, donc décision de l'équipe.

**I3. Assertion trop faible sur un corps mal formé.**
- Fichier : `frontend/tests/test_messages_precis.py:65`.
- Avec `all(e == ErreurChamp("password","string_too_short") for e in resultat.erreurs)`, trois cas sur quatre (non_json, detail_texte, elements_mal_formes) passent même si rien n'est lu, puisque `all([])` vaut toujours vrai. Un parseur qui garderait par erreur un élément mal formé ne serait détecté que par hasard.
- **Correction :** paramétrer le résultat attendu exact :
  - `DonneesInvalides(())` pour les trois premiers cas ;
  - `DonneesInvalides((ErreurChamp("password","string_too_short"),))` pour borne_non_entiere.
- Ajouter le cas `{"detail": [{"loc": ["body", 3], "type": "json_invalid"}]}` (loc final entier) et un cas JSON `null` ou liste à la racine, déjà gérés par `AttributeError`.

### MINEUR

**m1. Fuite par ctx : je n'en vois pas.**
- `backend/app/errors.py:30-36` ne garde que `min_length` et `max_length`, et seulement si ce sont des entiers.
- Ces valeurs viennent des schémas et sont déjà publiques dans `/openapi.json` (minLength et maxLength). Pydantic ne met pas la saisie dans ces clés. `actual_length`, `pattern`, `error`, `gt` et `le` restent filtrés.
- Une seule réserve : les champs à borne fixe dans `Annotated` sont aussi concernés (titre, description, commentaire, `q` de la recherche). Leur ctx est désormais exposé, sans risque mais sans usage côté frontend. Si ce n'est pas voulu, le dire dans la note I1.

**m2. Un test backend non harmonisé.**
- Fichier : `backend/tests/test_api_reservations.py:165`.
- Il vérifie encore `set(erreur) == {"loc","type","msg"}`. Il passe parce que `ReservationCreate` n'a aucune borne de longueur, mais il diffère des trois autres fichiers modifiés.
- **Correction :** l'aligner, ou le laisser tel quel exprès avec un commentaire (« aucune borne ici, donc jamais de ctx »).

**m3. 422 « passé » reconnu par égalité exacte avec le corps.**
- Fichier : `frontend/app/api_client.py:208-227`.
- Choix acceptable. Le corps est figé par FEATURE-004 AC-5 et testé à `backend/tests/test_api_reservations.py:138`. Si ce texte change un jour, le frontend affichera « Veuillez vérifier les dates saisies. » sans planter.
- Limite : la phrase française est dupliquée entre `backend/app/routers/reservations.py:21` et `CORPS_DATE_PASSEE`, et aucun test commun ne relie les deux.
- **Correction :** un commentaire de renvoi réciproque suffit.

**m4. Énumération de comptes par le 409.**
- Fichiers : `frontend/app/pages_comptes.py:23`, nouveau texte « possède déjà un compte ».
- Aucune information nouvelle par rapport à « déjà utilisée » : c'est la limite I6 déjà acceptée (FEATURE-001:56). Il faut toutefois la rappeler dans la note I1, puisque le texte la rend plus explicite.

**m5. Erreurs non reconnues écartées sans le dire.**
- Fichier : `frontend/app/pages_comptes.py:53-60`.
- Si une erreur reconnue est accompagnée d'une erreur non reconnue, seule la première est affichée. En pratique c'est impossible, car le formulaire n'envoie que `email` et `password`. Acceptable, mais à préciser dans la docstring.

**m6. Les messages de réservation recopient la règle en clair.**
- Fichiers : `frontend/app/pages_materiel.py:132-134`.
- « aujourd'hui ou ultérieure » et « identique ou postérieure » énoncent la règle, ce que l'inscription évite en lisant la borne envoyée par l'API.
- Ce n'est pas une règle métier exécutée : aucune décision n'est prise côté frontend, et l'équipe a demandé ces textes. Si la règle change, il faudra quand même aussi modifier le texte du frontend. À signaler dans la note I1.

**m7. Style.**
- `frontend/app/pages_materiel.py:144` : `CONFIRMATION` vient juste après la fonction, sans les deux lignes vides attendues (PEP 8).
- `frontend/app/pages_comptes.py:38` : le paramètre `erreur` n'est pas annoté (ajouter `ErreurChamp`).
- `frontend/tests/test_messages_precis.py:24` : le `msg` par défaut « String should have at least 8 characters » sert aussi aux erreurs d'e-mail, ce qui est trompeur dans les données de test.

**m8. Navigation : conforme.**
- `base.html` retire les deux liens. `connexion.html:17` contenait déjà « Pas encore de compte ? Créer un compte ». La déconnexion reste sur le profil (`profil.html:13`, déjà testée dans `test_profil.py`).
- `test_identite_visuelle.py` couvre l'en-tête, la redirection `/profil` → `/connexion` sans appel à l'API, et le lien placé après le formulaire.
- Rien de fonctionnel n'est supprimé : `/connexion` et `/inscription` restent accessibles, et `inscription.html:16` garde son lien « Se connecter ».
- Conséquence à signaler à l'équipe : l'accueil (`accueil.html`) n'a plus aucun lien d'inscription. Un nouveau venu doit passer par « Mon profil », puis la connexion, puis l'inscription. C'est voulu, mais à confirmer.

**m9. Robustesse du parsing côté client : correcte.**
- Fichier : `frontend/app/api_client.py:163-179`.
- Il gère : JSON invalide, y compris un `UnicodeDecodeError` (sous-classe de `ValueError`) ; racine non objet (`AttributeError`) ; `detail` qui n'est pas une liste ; éléments qui ne sont pas des dict ; `loc` vide ou non-chaîne ; `type` qui n'est pas une chaîne ; ctx qui n'est pas un dict ; bornes qui ne sont pas des entiers.
- `bool` est bien exclu par `type(x) is int`. Le `msg` de l'API n'est jamais conservé. Rien à corriger, hormis les tests (I3).

## Suites données (décisions de l'agent, à relire par l'équipe)

| Point | Suite |
|---|---|
| I1 | Traité : [ADR-009](../adr/ADR-009-messages-d-erreur-precis.md), **proposé, à valider** (options a, b, c) ; révisions **marquées « à valider »** de FEATURE-001 AC-11 et FEATURE-004 AC-12 (aucune validation n'est inventée) ; mise à jour de backend-donnees, FEATURE-002, ADR-007, des deux parcours, de l'index de `doc/` et du journal. Plan de FEATURE-001 non réécrit (renvoi depuis ADR-009). |
| I2 | Corrigé (`ad6073a`) : `test_reserver_fin_avant_debut_seule_erreur_du_modele_entier` fige `[(["body"], "value_error")]` ; commentaire de renvoi au-dessus de `_fin_apres_debut`. La variante « corps fixe » est mentionnée dans ADR-009 (option b), non retenue. |
| I3 | Corrigé (`ad6073a`) : résultats exacts paramétrés ; cas ajoutés `json_null`, `racine_liste`, `loc` final entier, borne booléenne. |
| m1 | Écrit dans ADR-009 (toutes les routes exposent leurs bornes). |
| m2 | Laissé tel quel, avec un commentaire (« aucune borne ici, donc jamais de ctx »). |
| m3 | Corrigé : renvois croisés dans `routers/reservations.py` et `api_client.py`. |
| m4 | Rappelé dans ADR-009 (limite I6 de FEATURE-001). |
| m5 | Corrigé : docstring de `message_inscription`. |
| m6 | Écrit dans ADR-009, conséquences. |
| m7 | Corrigé : lignes vides, annotation `ErreurChamp`, `msg` neutre dans les données de test. |
| m8 | Conforme ; la conséquence (plus de lien d'inscription sur l'accueil) est soumise à l'équipe. |
| m9 | Rien à corriger. |
