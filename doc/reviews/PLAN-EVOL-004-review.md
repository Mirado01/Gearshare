# Revue du plan d'EVOL-004 — photo de profil

- **Relecteur :** sous-agent `reviewer` (lecture seule), lancé par l'agent le 2026-12-19 sur la fiche et le plan d'EVOL-004. Ce n'est pas une revue par un pair.
- **Consigne :** une seule revue, brève ; ne pas re-critiquer les décisions validées d'EVOL-003 ; classer les remarques en Critique / Important / Mineur.
- Revue recopiée telle quelle ci-dessous, puis suites données par l'agent.

---

Revue ciblée du plan EVOL-004 (photo de profil). J'ai relu la fiche `/home/mirado/Projets/GearShare/doc/features/EVOL-004-photo-de-profil.md`, le plan `/home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-EVOL-004-photo-de-profil.md` et le code d'EVOL-003 concerné. Je n'ai rien modifié. Les décisions validées d'EVOL-003 (ADR-012, limites, JetonValide, sémaphore) ne sont pas re-critiquées.

## Critique

Aucun point critique. Le choix de `/users/me/avatar` sans identifiant envoyé par le client écarte l'IDOR (accès à la photo d'un autre compte en changeant un identifiant) par construction.

## Important

**I1. Factoriser le client du frontend par le seul chemin reprend la sémantique « annonce » (plan T7 ; `frontend/app/api_client.py`, `_REFUS_PHOTO` l. 691-697, `supprimer_photo` / `lire_photo` l. 736-770, `_identifiant_refuse` l. 700)**
- Les fonctions d'EVOL-003 traduisent les statuts ainsi :
  - 403 donne `Refus.PAS_PROPRIETAIRE` ;
  - un 404 sans corps « Photo introuvable » donne `Refus.INTROUVABLE` (annonce absente) ;
  - un 422 n'est accepté que s'il porte sur `item_id`.
- Scénario : on factorise avec le chemin pour seul paramètre. Un 404 « Not Found » générique sur `/users/me/avatar` (route mal montée, régression) devient alors « annonce introuvable » au lieu d'une erreur hors contrat. Le 422 `item_id` reste toléré sur une route qui n'a pas d'identifiant. Pour l'avatar, un 403 ne peut venir que d'un compte non vérifié, déjà traité par `_envoyer` (`CompteNonVerifie`). Il ne doit donc jamais devenir `PAS_PROPRIETAIRE`.
- Correction : paramétrer les fonctions internes par le chemin **et** par la table des refus, avec un drapeau « identifiant dans le chemin » (oui pour l'annonce, non pour l'avatar). Pour l'avatar, la table ne contient que 401, 413 et 415. Le 404 n'est accepté qu'avec le corps exact, et tout autre statut est hors contrat. Ajouter dans `test_api_client_avatar.py` les cas « 403 → CompteNonVerifie », « 404 générique → hors contrat » et « 422 non reconnu → hors contrat ».

**I2. Messages partagés rédigés pour une annonce (fiche AC-11, plan T8 ; `frontend/app/pages_materiel.py` l. 156-168)**
- `MESSAGES_PHOTO` contient « Cette annonce n'a pas de photo. » (`photo_introuvable`) et « Seul le propriétaire de l'annonce… ». AC-11 annonce « mêmes messages qu'EVOL-003 » et liste `photo_introuvable`.
- Scénario : une double suppression sur `/profil` affiche « Cette annonce n'a pas de photo ».
- Correction :
  - mettre dans `app/photos.py` les messages communs (trop volumineuse, format, illisible, dimensions, aucune) ;
  - garder un dictionnaire propre à chaque page pour `ajoutee`, `supprimee`, `photo_introuvable` et `pas_proprietaire` (annonce seulement) ;
  - n'accepter sur `/profil` aucun code `pas_proprietaire` ;
  - ajouter un test qui vérifie le texte exact affiché sur le profil.

**I3. Compte non vérifié absent de la fiche et des tests (fiche AC-4 et AC-7, plan T6 « Statuts : 204, 401, 415, 413, 422, 503 ; 404 »)**
- `get_current_user` renvoie 403 « Adresse e-mail non vérifiée ». Ce statut n'est ni listé ni testé pour les trois routes.
- Avec l'ordre retenu (JetonValide, puis corps, puis CompteCourant), un compte non vérifié reçoit 415 ou 413 avant le 403. Il peut aussi envoyer 2 Mo avant d'être refusé. C'est acceptable et identique à EVOL-003, à condition de le dire.
- Correction :
  - ajouter 403 dans AC-4 et T6 ;
  - écrire les tests `PUT`/`GET`/`DELETE /users/me/avatar` avec un compte non vérifié : 403, aucune ligne écrite et aucun décodage (sémaphore ou `normaliser` non appelé, observé sans mock du code vérifié) ;
  - documenter l'ordre « 415/413 avant 403 » dans AC-7.

**I4. Un test existant de FEATURE-001 va casser, alors que le plan ne parle que des tests d'EVOL-003 (`backend/tests/test_api_profil.py` l. 63-64)**
- `assert profil_a.json() == {"id": ..., "email": ...}` échouera dès que `UserRead` contient `has_avatar`. `POST /users` (201) renvoie aussi `UserRead` : son contrat change, et la fiche ne le dit pas.
- Ce test garantit qu'aucun champ interne n'est exposé (AC-7 de FEATURE-001). Il faut le mettre à jour sciemment, sans l'affaiblir en `in`.
- Correction :
  - ajouter au plan, à l'étape 2 ou à l'étape où `UserRead` change, la mise à jour de ce test en égalité stricte avec `has_avatar` ;
  - ajouter un test `POST /users → has_avatar: false` ;
  - signaler dans R2/R3 et dans la fiche que `POST /users` et `GET /users/me` gagnent ce champ ;
  - placer le changement de `UserRead` dans la même étape que ce test pour que chaque commit reste vert (étape 1 ou 2, à préciser).

**I5. Cache de la photo de profil moins strict que celui de la page de profil (fiche AC-5 et AC-10 ; `frontend/app/pages_comptes.py` l. 183-185)**
- Pour `/profil`, l'équipe a retenu `no-store` (« données personnelles : ni cache du navigateur… bouton Précédent après déconnexion »). La photo d'une personne est une donnée personnelle. Or le plan reprend `private, no-cache` d'EVOL-003.
- Scénario : sur un poste partagé, après la déconnexion, les octets de la photo restent dans le cache disque du navigateur. Ils ne sont pas resservis sans revalidation, mais ils restent présents.
- Correction : utiliser `Cache-Control: no-store` pour `GET /users/me/avatar` et `GET /profil/photo`. Pour cela, paramétrer `reponse_image(contenu, media_type, cache=...)` au lieu de partager l'en-tête. Le test doit vérifier l'en-tête exact.

## Mineur

**m1. `column_property` non différée chargée partout (plan T2).** L'EXISTS s'ajoute à chaque `get_current_user` (toutes les routes protégées), à la connexion et à `par_email_pour_maj` (`SELECT … FOR UPDATE`). PostgreSQL accepte un EXISTS dans la liste du SELECT avec `FOR UPDATE`, et le coût reste un accès par clé primaire : ce n'est pas bloquant. Deux options :
- `column_property(..., deferred=True)`, qui ne charge la valeur que lorsque `UserRead` la lit (une requête de plus sur `/users/me` seulement) ;
- garder le choix actuel et l'écrire dans la fiche (§ 7.3 parle de « lecture du compte courant », pas de toutes les routes).

Dans les deux cas, les tests de vérification (`FOR UPDATE`) doivent rester verts.

**m2. Lecture paresseuse après l'inscription.** Après `creer()` (insertion puis flush), `has_avatar` n'est pas chargé. `UserRead.model_validate` déclenche alors un SELECT de rafraîchissement, ce qui fonctionne tant que la session est ouverte. Le test de I4 le couvre ; inutile d'aller plus loin.

**m3. AC-3 adossé à `test_images.py` (traçabilité).** Prévoir au moins un test par refus **via `/users/me/avatar`** : 415, 413, 422 illisible, 422 dimensions, 503, et EXIF/GPS absents des octets relus par `GET`. Le module est partagé, mais c'est le branchement de la route qu'il faut vérifier.

**m4. AC-13 « tests existants verts » ne prouve rien.** Aucun test existant ne vérifie l'absence de photo de profil. Ajouter une assertion explicite côté frontend : les pages d'annonce, de recherche et d'historique ne contiennent pas `/profil/photo`. Une ligne par page suffit.

**m5. `app/routers/photos.py` ne contient aucun router.** Le module contient des dépendances et des constantes. Un nom comme `app/routers/_photos_communs.py`, ou une docstring explicite, éviterait qu'on y ajoute un `APIRouter` par erreur. Cosmétique.

**m6. Test « `/users/{id}/avatar` → 404 » (AC-4).** Il vérifie l'absence d'une route : c'est utile mais fragile. Vérifier aussi `PUT` et `DELETE` sur ce chemin (404, pas 405), et préciser le corps attendu (`{"detail": "Not Found"}`).

## Correct (une ligne)

URL sans identifiant (pas d'IDOR) ; ordre JetonValide puis corps puis CompteCourant (aucune connexion à la base pendant la réception) ; sémaphore partagé (pas de pire cas mémoire supplémentaire) ; table dédiée avec clé primaire `user_id`, CASCADE et CHECK repris des constantes ; `ON CONFLICT` dans le repository ; service sans HTTP ni SQL ; migration 0009 additive avec perte des photos au downgrade signalée ; CSRF d'abord puis PRG ; affichage limité au profil ; `ItemRead` et avis non modifiés ; pile E2E isolée sans toucher `gearshare_pgdata`.

---

## Suites données par l'agent

Toutes les remarques sont retenues et intégrées à la fiche et au plan (marquées [revue, …]) :
- **I1 :** fonctions internes du client paramétrées par le chemin et la table des refus. Pour l'avatar, seuls 401, 413 et 415 sont acceptés, plus 422 au corps exact et 404 au corps exact « Photo introuvable » ; tout le reste est hors contrat.
- **I2 :** messages communs dans `app/photos.py` ; messages propres au profil (`ajoutee`, `supprimee`, `photo_introuvable` : « Vous n'avez pas de photo de profil. ») ; aucun code `pas_proprietaire` sur `/profil`.
- **I3 :** 403 « non vérifié » ajouté à AC-4 et testé sur les trois routes, sans ligne écrite ni décodage ; ordre « 415/413 avant 403 » écrit dans AC-7.
- **I4 :** `UserRead` change dès l'étape 1, avec la mise à jour en égalité stricte de `test_api_profil.py` et un test `POST /users → has_avatar: false`. Le changement de contrat est signalé dans la fiche.
- **I5 :** `Cache-Control: no-store` pour l'avatar (backend et relais), en-tête exact testé.
- **m1 :** `column_property(..., deferred=True)`. L'EXISTS n'est exécuté que lorsque `has_avatar` est lu (`UserRead`), pas par chaque `get_current_user`.
- **m2 :** couvert par le test de I4.
- **m3 :** un test par refus via `/users/me/avatar`, et métadonnées absentes des octets relus.
- **m4 :** assertion explicite sur les pages d'annonce, de recherche et d'historique.
- **m5 :** module nommé `app/routers/photos_communs.py`, avec une docstring « aucun APIRouter ici ».
- **m6 :** `GET`, `PUT` et `DELETE /users/{id}/avatar` → 404 `{"detail":"Not Found"}`.
