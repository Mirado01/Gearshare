# Revue du plan PLAN-EVOL-001 (et de la fiche EVOL-001)

- **Relecteur :** le sous-agent `reviewer` (lecture seule), lancé par l'agent le 2026-12-18. C'est la seule critique du plan prévue par l'équipe. Ce n'est pas une revue par un pair.
- **Objet :** la première version de la fiche et du plan.
- La critique est recopiée telle quelle ci-dessous. Les suites données par l'agent sont à la fin.

---

## Revue du plan EVOL-001 (fiche et plan), par le sous-agent `reviewer`

J'ai relu `doc/features/EVOL-001-verification-email.md` et `doc/implementation-plans/PLAN-EVOL-001-verification-email.md`, puis je les ai confrontés au code existant : `backend/app/db.py`, `dependencies.py`, `services/accounts.py`, `routers/auth.py`, `routers/users.py`, `repositories/users.py`, `errors.py`, `tests/conftest.py`, `tests/test_db.py`, `tests/test_accounts_service.py`, `frontend/app/api_client.py`, `main.py`, `session.py`, `pages_comptes.py` et `docker-compose.yml`. Je ne remets pas en cause les décisions de l'équipe.

Remarque préalable : l'étape 1 a déjà commencé dans l'arbre de travail avant cette revue. On y trouve `0006_verification_email.py`, les modèles, `test_email_verifications_table.py`, et une modification de `backend/tests/test_users_table.py`, fichier que l'étape 1 du plan ne liste pas.

### Critique

**C1. Les tentatives fausses seront annulées si le router lève une `HTTPException`. Via l'API, la limite de 5 essais n'existerait plus.**
- **Constat :** T6 évite à juste titre une exception dans le service pour que l'incrément soit validé. Mais il précise seulement que « le router traduit en statut ». Or `session_scope` (`backend/app/db.py`, `except Exception: session.rollback()`) annule aussi la transaction sur une `HTTPException`. `backend/tests/test_db.py::test_route_fastapi_valide_ou_annule_selon_la_reponse` le prouve : un 409 levé annule l'insertion. Si `POST /email-verifications` fait `raise HTTPException(400, "Code incorrect")`, `attempts += 1` est annulé à chaque essai. Le compteur reste à 0 et le nombre d'essais devient illimité, ce qui contredit AC-3, AC-4 et R4.
- **Pourquoi les tests ne le verraient pas :** les tests du service (étape 3) utilisent la fixture `session` sans `session_scope`, donc ils passent quand même. Le plan ne prévoit aucune vérification du compteur en base après une réponse HTTP.
- **Proposition minimale :**
  - écrire dans T6 et l'étape 4 que le router **renvoie** une `JSONResponse(status_code=400, content={"detail": …})` pour les résultats `INCORRECT`, `TROP_DE_TENTATIVES` et `EXPIREE`, et **ne lève jamais** dans ce cas. Pour `DEJA_VERIFIEE` (409), lever reste possible puisque rien n'est écrit ;
  - ajouter un test de l'API : après un POST faux, `attempts == 1` est lu par une session neuve. Après 5 POST faux par HTTP, le bon code reçoit 400 « Trop de tentatives ». Rattacher ce test à AC-3 et AC-4 dans la traçabilité.

### Important

**I1. Deux sources de temps différentes : `POST /users` n'injecte pas `Maintenant`.**
- **Constat :** `accounts.inscrire(…, maintenant=None)` retombe sur l'horloge réelle. `backend/app/routers/users.py` ne figure pas dans les fichiers de l'étape 4. Dans les tests de l'API, `expires_at` et `sent_at` viendront donc de l'heure réelle, alors que `POST /email-verifications` et `POST /verification-codes` utiliseront le `Maintenant` fixé par override. Les tests AC-5 (borne des 10 minutes) et AC-9 (borne des 60 s) seraient alors faux ou fragiles, et le parcours `test_parcours_inscription_verification_connexion` dépendrait de la date réelle.
- **Proposition :** ajouter `routers/users.py` à l'étape 4, avec `maintenant: Maintenant` transmis à `inscrire`. Garder `None` seulement pour les appels directs des tests du service.

**I2. Un échec SMTP à l'inscription bloque le renvoi pendant 60 s, contrairement à AC-10.**
- **Constat :** à l'inscription, la ligne est créée avec `sent_at = maintenant` avant l'envoi. Si l'envoi échoue, l'exception est interceptée et la ligne est validée. Le renvoi demandé aussitôt depuis `/verification` reçoit alors 429 « Patientez… » pendant 60 s.
- **Conséquences :**
  - c'est incohérent avec la règle du renvoi (« le délai de 60 s n'est pas consommé ») et avec la décision « en cas d'échec d'envoi, l'utilisateur peut demander un nouveau code » ;
  - la page affiche en plus « Un code de vérification a été envoyé » (AC-17), ce qui est faux ;
  - le test prévu (« un renvoi ultérieur fonctionne ») passera si on avance l'horloge de 60 s, et masquera le problème.
- **Proposition minimale :** en cas d'`EnvoiImpossible` à l'inscription, ne pas consommer le délai. Deux façons : supprimer la ligne, le renvoi traitant alors « compte non vérifié sans ligne » comme autorisé tout de suite (T6 ne définit pas ce cas pour le renvoi) ; ou poser un `sent_at` qui autorise le renvoi immédiat, en respectant le CHECK `expires_at > sent_at`. Ajouter le test : échec SMTP à l'inscription, puis renvoi **au même instant**, doit donner 202 et un e-mail capturé.

**I3. Deux cas du frontend sont mal routés : le 503 SMTP et le 403 de connexion.**
- **503 SMTP :** `_envoyer` (`frontend/app/api_client.py`) transforme **tout** 503 en `BackendIndisponible` avant que la fonction appelante voie la réponse. `renvoyer_code` ne verra donc jamais le 503 « Envoi du code impossible ». L'utilisateur aurait la page d'indisponibilité générale au lieu du message d'AC-18, et `test_renvoyer_code_202_429_503` ne peut pas passer tel qu'il est conçu.
  - **Proposition :** dans `renvoyer_code`, reconnaître le 503 par l'égalité exacte du corps `{"detail":"Envoi du code impossible, réessayez plus tard"}` (via un paramètre de `_envoyer` ou un appel direct au transport). Le corps « Service indisponible » (base injoignable, AC-16) doit, lui, rester `BackendIndisponible`. Tester les deux corps.
- **403 de connexion :** T8 fait lever `CompteNonVerifie` par `_envoyer` sur ce corps exact. Or `/auth/login` renvoie le même corps (AC-11). Si `_envoyer` lève aussi pour le login, le gestionnaire central de `main.py` répond sans poser le cookie de préremplissage, car il ne connaît pas l'adresse. AC-19 serait cassé.
  - **Proposition :** ne lever `CompteNonVerifie` dans `_envoyer` que pour une requête qui porte `Authorization`, et traiter le 403 dans `se_connecter` comme un `Refus`. Ajouter `se_connecter` aux cas de `test_403_non_verifie_…`.

**I4. R3 et R4 surestiment ce que la conception garantit.**
- **R3 :** la fiche dit que la vérification et le renvoi « répondent de la même façon ». C'est faux sur deux points :
  - `POST /email-verifications` donne 409 « déjà vérifiée » pour un compte vérifié, contre 400 pour une adresse inconnue (T6, étape 2, **avant** tout contrôle du code). N'importe qui apprend donc qu'une adresse a un compte vérifié ;
  - `POST /verification-codes` répond 429 ou 503 seulement si un compte non vérifié existe, et 202 sinon. Le statut « non vérifié » est donc observable, alors que le renvoi masque justement le statut « vérifié ».
  - L'inscription révèle déjà l'existence d'un compte (I6), donc l'impact reste faible. Mais l'affirmation est inexacte.
- **R4 :** « 5 chances sur 10⁶ par code » omet le cumul. Avec un renvoi toutes les 60 s et 5 essais par code, un attaquant qui a inscrit l'adresse d'un tiers obtient environ 7 200 essais par jour. Cela fait environ 0,7 % de réussite par jour, environ 19 % en 30 jours, et une médiane d'environ 96 jours. Pendant ce temps, le tiers reçoit un e-mail par minute, sans limite (bombardement de courriels).
- **Proposition (sans changer les décisions) :** corriger R3 et R4 dans la fiche et dans ADR-010 avec ces chiffres et ces fuites. Les classer en limites connues, et renvoyer la limitation globale au backlog, qui existe déjà. Si l'équipe le souhaite, AC-6 peut répondre 400 « Code incorrect » à un compte vérifié ; c'est un choix à lui soumettre, pas à imposer.

### Mineur

**m1. Une liste de tests à adapter est incomplète.**
- `backend/tests/test_accounts_service.py` manque à l'étape 3. Le test `test_authentifier_renvoie_le_compte_casse_indifferente` (l. 93-99) fait `inscrire` puis `authentifier`, et lèvera désormais `CompteNonVerifie`.
- Ce fichier contient aussi des cas propres à l'inscription, qui doivent garder `inscrire`. Il faut le dire explicitement.
- `test_users_table.py` est déjà modifié, mais absent du plan.

**m2. Le faux expéditeur risque de ne pas être utilisé.**
- La fixture autouse remplace `app.courriel.envoyer_code`. Si le service fait `from app.courriel import envoyer_code`, il garde la vraie fonction. Un vrai envoi serait alors tenté, échouerait, puis serait avalé à l'inscription, et les tests AC-1 échoueraient sans explication claire.
- **Proposition :** dans le plan, imposer `from app import courriel` et l'appel `courriel.envoyer_code(...)`. En complément, faire échouer bruyamment toute connexion réelle en test, par exemple avec un `SMTP_HOST` de test invalide et une assertion dans la fixture.

**m3. Le test de concurrence peut bloquer la suite.**
- `test_tentatives_simultanees_comptees_sans_depasser_cinq` (AC-14) prévoit « deux sessions ». Dans un seul fil d'exécution, le second `FOR UPDATE` attend le premier indéfiniment.
- **Proposition :** préciser deux threads avec une barrière, ou `SET LOCAL lock_timeout` sur la seconde session pour montrer qu'elle attend. Vérifier ensuite `attempts == 2`.

**m4. Le message du 422 ne distingue pas le champ fautif.**
- AC-18 traduit tout 422 de la vérification par « Le code doit contenir 6 chiffres. ». Une adresse mal formée donne aussi 422.
- **Proposition :** s'appuyer sur `ErreurChamp.champ`, déjà fourni par `_donnees_invalides`, pour choisir entre le message du code et celui de l'adresse.

**m5. Le réglage STARTTLS par défaut ne fonctionne pas avec Mailpit.**
- `smtp_starttls` est vrai par défaut, alors que Mailpit n'accepte pas STARTTLS sans configuration.
- `docker-compose.yml` et `.env.example` doivent donc mettre explicitement `SMTP_STARTTLS=false`. L'étape 5 doit le vérifier : la vérification réelle de bout en bout le révélera sinon.

**m6. Le cookie de préremplissage n'est pas effacé après une vérification réussie.**
- Le cookie `gearshare_verif_email` contient l'adresse pendant 30 min (AC-17, AC-18).
- **Proposition :** l'effacer lors de la redirection 303 vers `/connexion?verifie=1`, et l'asserter dans `test_verification_reussie_redirige_vers_la_connexion`.

### Bilan

Le plan est solide sur l'ordre des contrôles (T6), le verrou (T2), les contraintes en base et la confidentialité du code dans les 422 et les journaux. Trois points doivent être corrigés avant l'implémentation des étapes 3 à 7 :
- **C1** (rollback des tentatives) : il annule une décision de sécurité de l'équipe ;
- **I1** (deux sources de temps) et **I3** (routage du frontend) : ils rendent des AC impossibles à tenir ou à tester tels qu'ils sont écrits.

I2 contredit AC-10 et la décision « renvoi possible après échec d'envoi ». I4 corrige des affirmations inexactes de la documentation.

---

## Suites données (agent, 2026-12-18)

Toutes les remarques sont intégrées au plan et à la fiche ; aucune n'est écartée.

- **C1, intégrée** (plan, T6 et étape 4) :
  - le router **renvoie** une `JSONResponse` 400 pour les refus qui écrivent (tentative comptée), sans lever d'exception ;
  - nouveau test de l'API `test_tentatives_comptees_en_base_par_http` (AC-3, AC-4) : compteur lu par une session neuve, et blocage après 5 POST.
- **I1, intégrée** (plan, étape 4) : `routers/users.py` transmet `Maintenant` à `inscrire`.
- **I2, intégrée** (fiche AC-10 et AC-17, plan T3) :
  - si l'envoi échoue à l'inscription, la ligne de vérification est **supprimée**. Un compte non vérifié sans ligne peut redemander un code **immédiatement** ;
  - nouveau test `test_echec_smtp_a_l_inscription_puis_renvoi_immediat` ;
  - le texte d'AC-17 ne promet plus qu'un code a été envoyé.
- **I3, intégrée** (plan, T8 et étape 6) :
  - `_envoyer` ne lève `CompteNonVerifie` que pour une requête authentifiée ;
  - `se_connecter` renvoie `Refus.NON_VERIFIE` ;
  - `renvoyer_code` reconnaît le 503 par égalité exacte de son corps, et le 503 « Service indisponible » reste `BackendIndisponible`. Les deux cas sont testés.
- **I4, intégrée** (fiche R3 et R4 ; ADR-010, « Limites ») : les fuites et le calcul cumulé sont décrits comme des limites connues. La réponse 409 d'AC-6 est **conservée**, mais elle est signalée à l'équipe comme un choix possible lors de la validation finale.
- **m1, intégrée** (plan, étape 3) : `test_accounts_service.py` (seuls les tests d'authentification utilisent `inscrire_verifie`) et `test_users_table.py` (assertion de colonnes adaptée à la nouvelle colonne, à l'étape 1) sont ajoutés.
- **m2, intégrée** (plan, T4) :
  - le service importe `from app import courriel` ;
  - en test, `SMTP_HOST=smtp-interdit.invalid`, et la fixture remplace aussi `smtplib.SMTP` par un objet qui fait échouer le test s'il est appelé hors de `test_courriel.py`.
- **m3, intégrée** (plan, étape 3) : le test de concurrence utilise deux threads, sur le modèle de `test_reservations_simultanees_une_seule_reussit`.
- **m4, intégrée** (fiche, AC-18) : le message du 422 dépend du champ (code ou adresse).
- **m5, intégrée** (plan, étape 5) : `SMTP_STARTTLS=false` est écrit explicitement dans `.env.example`, et la valeur par défaut de Compose est `false` pour la pile de développement qui vise Mailpit.
- **m6, intégrée** (fiche AC-18, plan étape 7) : le cookie de préremplissage est effacé après une vérification réussie, et c'est testé.
