# Revue du code d'EVOL-003 — photos des annonces

- **Relecteur :** sous-agent `reviewer` (lecture seule), lancé par l'agent le 2026-12-19 sur `git diff c7a3355..HEAD` (commits `49ca8a5` à `9d32102`). Ce n'est pas une revue par un pair : la relecture humaine reste à faire.
- **Consigne donnée :** vrais problèmes seulement (sécurité, correction, couches, tests), sans redite de la revue du plan, classés Critique / Important / Mineur.
- La revue est recopiée telle quelle ci-dessous. Les suites données par l'agent sont à la fin.

---

Revue ciblée du code d'EVOL-003 (diff c7a3355..HEAD). Lecture du code seulement : je n'ai lancé aucun test.

Je ne relève aucun point critique. Points vérifiés et corrects :
- L'ordre des statuts 401, puis 415/413, puis 404, 403 et 422 est respecté.
- Le propriétaire est vérifié avant tout décodage.
- Le contenu est contrôlé par les seuls lecteurs JPEG, PNG et WebP, et les dimensions sont refusées avant le décodage.
- L'image stockée est neuve : aucun EXIF, XMP, ICC ni texte n'est recopié. Seuls trois types sont servis, avec `nosniff`.
- Le `ON CONFLICT` est correct et il n'y a aucun `commit()` dispersé.
- `has_photo` est lu par un EXISTS corrélé, sans N+1, et c'est testé.
- La migration 0008 est réversible et son aller-retour est testé.
- La couche service ne contient ni fastapi ni sqlalchemy.
- Le CSRF est vérifié sur les deux POST du frontend.

## Important

**I1. Une connexion PostgreSQL reste prise pendant tout l'envoi du corps et pendant l'attente du sémaphore. N'importe quel compte vérifié peut ainsi bloquer toute l'API.**
- Où : `backend/app/routers/items.py`, `put_item_photo` (`compte` déclaré avant `donnees`) et `corps_de_la_photo` ; `backend/app/dependencies.py:44-56`.
- Mécanisme : `get_current_user` exécute un SELECT avec la session de la requête. La connexion sort du pool et la transaction s'ouvre (« idle in transaction »). Ensuite seulement, `corps_de_la_photo` lit le flux.
- C'est une régression : avant, FastAPI lisait le corps JSON avant de résoudre les dépendances. Ici, c'est l'inverse.
- Scénario : 15 PUT en parallèle (pool par défaut 5 + 10), qui envoient chacun quelques octets par seconde. uvicorn n'a pas de délai de lecture du corps. Après `pool_timeout` (30 s), toutes les routes de l'API répondent 503 (`pool_epuise`).
- Le même effet se produit sans envoi lent : avec `BoundedSemaphore(2)`, les PUT en attente du décodage gardent leur connexion. Ils occupent aussi un fil du threadpool anyio (40 fils), partagé par toutes les routes `def`.
- Correction proposée :
  - Ajouter une dépendance sans base, `JetonValide`, qui décode le JWT (401). L'ordre devient : `jeton: JetonValide`, puis `donnees`, puis `compte: CompteCourant`. On garde 401 avant 415 et 413 pour un jeton absent ou invalide. Seuls les cas « compte supprimé ou non vérifié » passeraient après 415 et 413 ; c'est à documenter dans le plan.
  - Borner l'attente du sémaphore : `acquire(timeout=...)`, sinon 503 « service occupé ».
  - Ajouter un test : le PUT n'ouvre aucune connexion avant la fin de la lecture du corps, ou tout au moins un test d'ordre « 401 sans requête SQL ».

**I2. La mémoire du décodage est sous-estimée d'un facteur 3 environ.**
- Où : `backend/app/images.py`, `_reencoder` et le commentaire « environ 160 Mo » au-dessus du sémaphore.
- Mécanisme : pour un PNG (pas de `draft`), après `load()`, `ImageOps.exif_transpose(image)` renvoie une copie même sans orientation. `convert()` vers le même mode renvoie lui aussi une copie.
- Scénario : un PNG RGBA de 10 000 × 4 000 bien compressé (moins de 2 Mo) fait environ 160 Mo × 3 = 480 Mo par décodage, donc environ 1 Go avec deux décodages simultanés. Le Compose ne fixe aucune limite mémoire, ce qui expose à un OOM-kill du backend.
- Correction proposée :
  - Utiliser `ImageOps.exif_transpose(image, in_place=True)`.
  - N'appeler `convert()` que si `image.mode != cible`.
  - Pour un PNG non palettisé, faire `thumbnail` avant `convert`.
  - Corriger le commentaire, ou ramener `PIXELS_MAX` à une valeur cohérente avec la mémoire visée.

**I3. `test_decodages_limites_a_deux_en_meme_temps` reproduit l'implémentation au lieu de la vérifier.**
- Où : `backend/tests/test_images.py:138-140`.
- Le test vérifie seulement `DECODAGES_SIMULTANES._initial_value == 2` (attribut privé). Il resterait vert si `normaliser` n'entrait plus dans le sémaphore.
- Correction : remplacer `_reencoder` par une fonction bloquante (Event), lancer trois `normaliser` dans des fils, puis vérifier que deux exactement sont entrés et que le troisième attend.

## Mineur

**m1. L'ordre des statuts n'est testé qu'en partie** (`backend/tests/test_api_photos.py`).
- Seuls 401 < 415 et 403 < 422 sont testés.
- Il manque : 415 avant 404 et 403 (type texte sur une annonce inexistante, ou envoyé par un autre étudiant), et 413 avant 404 et 403.
- Ajouter deux ou trois cas, au format Given / When / Then.

**m2. AC-11, « jamais les octets », n'est pas vérifié** (`backend/tests/test_item_photos_table.py:91-112`).
- Le test compte les requêtes, mais pas leur contenu.
- Correction : capturer `statement` dans l'écouteur et vérifier que `item_photos.content` n'y figure pas. Vérifier aussi que la clé `content` n'apparaît pas dans le JSON de `GET /items/{id}`.

**m3. Un 422 hors contrat est converti en « introuvable »** (`frontend/app/api_client.py`, `envoyer_photo` : `return Refus.INTROUVABLE` sur un 422 dont le corps n'est pas reconnu).
- Tout 422 au corps inattendu (évolution de l'API, ou validation FastAPI d'autre chose que l'identifiant) devient une page 404 silencieuse.
- Correction : reconnaître précisément le 422 de validation du chemin, et lever `_inattendue` pour tout le reste. Même remarque pour `supprimer_photo` et `lire_photo`.

**m4. Un 16 bits ou un mode « I » peut aboutir à un 422 sur une image légitime** (`backend/app/images.py`, `_mode_cible`).
- Un PNG 16 bits (`I;16`) ou en mode `I` reçoit la cible « RGB ». Selon la version de Pillow, la conversion lève une erreur (donc 422 pour une photo légitime) ou écrête les valeurs. À vérifier avec un PNG 16 bits ; sinon, passer d'abord par « L » (`point`) avant « RGB ».

**m5. Réponse tronquée possible dans le middleware** (`frontend/app/limite_corps.py:302-316`).
- Si le dépassement arrive après que l'application a déjà envoyé `http.response.start` (`envoye` à True), les messages suivants sont supprimés. Le client reçoit alors une réponse incomplète, sans `more_body=False`. Le cas est peu probable, car le formulaire est analysé avant la route.
- Correction : dans ce cas, relancer l'exception pour que le serveur ferme la connexion, plutôt que d'avaler les messages en silence.

**m6. Un appel HTTP de plus à chaque affichage d'annonce** (`frontend/app/pages_materiel.py`, `_afficher_annonce`).
- L'appel `lire_profil` est ajouté à chaque affichage, y compris après chaque refus de réservation. Ce n'est pas faux.
- Correction possible : garder l'identifiant du compte dans la session du frontend, uniquement pour l'affichage.

**m7. Couplage et nommage** (`backend/app/models/item_photo.py:19`).
- Le modèle importe `app.images`, donc Pillow. Le chargement des modèles (et Alembic) dépend ainsi du module d'infrastructure. On pourrait placer les constantes dans un module neutre, par exemple `app/limites_photo.py`.
- Deux exceptions s'appellent `DimensionsRefusees`, l'une dans `app.images` et l'autre dans `app.services.exceptions` : c'est source de confusion. Renommer celle d'infrastructure, par exemple `ImageDimensionsRefusees`.

**m8. Deux requêtes là où une suffit** (`backend/app/services/items.py`, `lire_photo`).
- `par_id` puis `photo` font deux requêtes. Une jointure externe suffirait ; c'est négligeable.

---

## Suites données par l'agent

Pour chaque point, nous avons d'abord écrit le test, puis vérifié qu'il échouait avant la correction (sauf mention contraire).

| Point | Suite | Vérification |
|---|---|---|
| I1 | **Corrigé.** Nouvelle dépendance `JetonValide` (jeton décodé sans base) dans `app/dependencies.py` ; `get_current_user` la réutilise. Dans `put_item_photo`, l'ordre devient jeton, puis corps, puis compte. L'attente du sémaphore est bornée à 10 s, au-delà : `ServiceOccupe`, soit 503 « Service occupé, réessayez dans un instant ». | `test_aucune_connexion_prise_pendant_la_reception` (appel ASGI direct, `pool.checkedout()` relevé à chaque morceau) : au rouge `[1, 1, 1]`, au vert `[0, 0, 0]`. `test_type_refuse_sans_aucune_requete_sql` : au rouge (SELECT du compte). `test_attente_du_decodage_bornee` et `test_service_occupe_503` : au rouge (attribut absent). Conséquence documentée dans l'ADR et le plan : un compte disparu ou non vérifié reçoit 415 ou 413 avant 401 ou 403. |
| I2 | **Corrigé.** `exif_transpose(..., in_place=True)` ; réduction avant la conversion (sauf palettes) ; `convert` seulement si le mode change. Commentaire et ADR corrigés : 320 Mo au plus par décodage, environ 640 Mo pour deux ; pas de limite mémoire dans le Compose (limite documentée). | Pas de test de mémoire ajouté. Les tests de formats et de modes existants restent verts. |
| I3 | **Corrigé.** Le test vérifie désormais le comportement : trois normalisations en parallèle, `_reencoder` bloquant, deux entrées exactement. | Vert sur le code (qui était correct). Mutation « sans sémaphore » : `test_decodages_limites_a_deux_en_meme_temps` et `test_attente_du_decodage_bornee` échouent. |
| m1 | **Tests ajoutés :** `test_type_et_taille_avant_404_et_403`. | Verts sans changement : l'ordre était déjà correct. |
| m2 | **Test ajouté :** `test_annonce_sans_les_octets` (ni la clé `content` dans le JSON, ni `item_photos.content` dans le SQL). | Vert sans changement. |
| m3 | **Corrigé.** Seul le 422 de validation de l'identifiant (`item_id`) vaut « introuvable » ; tout autre 422 lève `ReponseInattendue` (page 502), pour l'envoi, la suppression et la lecture. | `test_422_hors_contrat` (6 cas) : au rouge, puis au vert. Le test existant `test_lire_photo_refus[422]` utilise maintenant un corps de validation réel. |
| m4 | **Confirmé, puis corrigé.** Un PNG 16 bits gris moyen (32768) ressortait blanc (255, 255, 255) : la conversion écrêtait. Les niveaux 16 bits sont maintenant divisés par 256, puis convertis en « L ». | `test_niveaux_16_bits_ramenes_a_8_bits_sans_ecretage` : au rouge, puis au vert (pixel 128). |
| m5 | **Corrigé.** Si la réponse est déjà commencée, le dépassement lève une exception (le serveur ferme la connexion) au lieu d'avaler les messages suivants. | `test_depassement_apres_le_debut_de_la_reponse_interrompt` : au rouge, puis au vert. |
| m6 | **Non corrigé, documenté** (ADR-012, conséquences). Garder l'identifiant dans la session du frontend modifierait la session d'ADR-007 pour un gain faible. | — |
| m7 | **Corrigé.** Les constantes sont dans `app/limites_photo.py`, sans dépendance ; l'exception d'infrastructure est renommée `ImageDimensionsRefusees`. | Tests de la table et de l'architecture verts. |
| m8 | **Non corrigé** (deux requêtes indexées par clé primaire, négligeable). | — |
