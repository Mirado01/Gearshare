# PLAN-EVOL-003 — Photo d'une annonce

- **Statut :** rédigé par l'agent le 2026-12-19, exécuté sans arrêt intermédiaire (autorisation de l'équipe du 2026-12-19). Critique du `reviewer` : [PLAN-EVOL-003-review](../reviews/PLAN-EVOL-003-review.md). Les 10 remarques (I1 à I5, m1 à m5) sont intégrées et marquées [revue, …].
- **Fiche :** [EVOL-003](../features/EVOL-003-photos-annonces.md).
- **Branche :** `feature/evol-003-photos-annonces` (depuis `main` `e5a4497`).
- **Dépendance :** `pillow==13.0.0` (backend ; dernière version publiée, constatée par `pip index versions pillow` le 2026-12-19). Utilisée aussi par les tests pour fabriquer des images. Rien d'autre.
- **Cours :** séance 5, p. 10-11 (autorisation côté backend) ; séance 4, p. 9 (couches) ; séance 6, § 7.6, p. 12 (du bas vers le haut).

## Avancement

Toutes les étapes ont été réalisées le 2026-12-19, sur la branche `feature/evol-003-photos-annonces`. Les tests ont été écrits d'abord et vus au rouge à chaque étape.

| Étape | Commit | Vérification |
|---|---|---|
| 1. Migration 0008, modèle, `has_photo` | `49ca8a5` | tests de la table, de la migration (aller-retour) et requête unique ; 2 tests existants adaptés à la nouvelle clé `has_photo` |
| 2. `app/images.py`, Pillow 13.0.0 | `895d2eb` | `test_images.py` : 35 passed ; mutation « sans image neuve » détectée (profil ICC recopié en PNG) |
| 3. Service et routes | `00b8b33` | 35 tests (service et API) ; suite backend 676 passed |
| 4. Client du frontend | `17c6900` | suite frontend 497 passed (`has_photo` ajouté aux objets simulés existants) |
| 5. Pages, gabarits, image par défaut, aperçu, borne de réception | `9d32102` | suite frontend 542 passed (`/users/me` ajouté aux séquences simulées de la page de l'annonce) |
| 6. Documentation, E2E, revue du code et corrections | (commit de clôture) | voir le journal |

**Écarts par rapport au plan :**
- T3, point 2 : `formats=["JPEG", "MPO", "PNG", "WEBP"]`, proposé par la revue du plan (I2), lève `KeyError` dans Pillow 13, faute de lecteur « MPO » séparé (constaté sur un prototype). Nous utilisons `formats=["JPEG", "PNG", "WEBP"]`, et un MPO est accepté par `im.format` (test `test_mpo_accepte_comme_jpeg`).
- AC-13 : après une publication avec photo réussie, la redirection mène à `/materiel/{id}?photo=ajoutee` (message de confirmation) plutôt qu'à `/materiel/{id}`. Sans photo, elle est inchangée.
- T6, ordre des contrôles (revue du code, I1) : le jeton est vérifié sans base avant le corps, et le compte n'est lu qu'après. Un compte supprimé ou non vérifié dont le jeton est encore valide reçoit donc 415 ou 413 avant 401 ou 403.
- Ajouts issus de la revue du code : 503 « Service occupé » (attente du décodage bornée à 10 s) ; module `app/limites_photo.py` ; exception d'infrastructure renommée `ImageDimensionsRefusees`.

**Traçabilité réelle :**
- AC-11 est couvert par `test_item_photos_table.py::test_has_photo_et_recherche_en_une_requete` et `test_api_photos.py::test_annonce_sans_les_octets`, ainsi que par `has_photo` lu par HTTP dans `test_api_photos.py`. La liste prévue plus bas (`test_api_items.py::test_has_photo_*`) n'a pas été suivie à la lettre.

## Choix techniques secondaires (agent)

- **T1 — Table `item_photos`** (migration 0008) : `item_id` BIGINT clé primaire et FK `items` `ON DELETE CASCADE` ; `content` BYTEA ; `media_type` TEXT CHECK (`image/jpeg`, `image/png`, `image/webp`) ; `width`, `height` INTEGER CHECK 1 à 1 600 ; CHECK `octet_length(content) BETWEEN 1 AND 2097152` ; `updated_at` timestamptz. Toutes NOT NULL.
- **T2 — `has_photo`.** `column_property` sur `Item` : `EXISTS (SELECT 1 FROM item_photos WHERE item_id = items.id)`, ajouté après la déclaration des deux modèles. Chaque lecture d'objets reste une seule requête (index de la clé primaire) ; les octets ne sont jamais chargés avec l'annonce.
- **T3 — `app/images.py`** (module d'infrastructure, Pillow), `normaliser(donnees) -> ImageNormalisee(contenu, media_type, largeur, hauteur)` :
  1. plus de 2 097 152 octets → `ImageTropVolumineuse` ;
  2. `Image.open(..., formats=["JPEG", "MPO", "PNG", "WEBP"])` (en-tête seul ; aucun autre greffon de Pillow ne lit le fichier) dans un bloc où `DecompressionBombWarning` devient une erreur ; MPO (JPEG de téléphone) est traité comme JPEG ; erreur de lecture → `ImageInvalide` [revue, I2] ;
  3. dimensions lues dans l'en-tête : côté < 1, côté > 10 000 ou plus de 40 000 000 pixels → `DimensionsRefusees`, **avant** tout décodage ;
  4. `verify()`, puis réouverture, `draft` pour JPEG, et `load()` (décodage complet), sous un `threading.BoundedSemaphore(2)` : deux décodages au plus en même temps [revue, I5] ;
  5. `ImageOps.exif_transpose`, première image seulement, conversion explicite du mode (JPEG : RGB ou L ; PNG : RGB, RGBA ou L ; WebP : RGB ou RGBA ; transparence gardée), réduction (`thumbnail`) à 1 600 px de côté [revue, I4] ;
  6. **image neuve construite à partir des seuls pixels** (aucun `info` recopié : ni EXIF, ni XMP, ni ICC, ni texte), puis ré-encodage dans le format d'origine (JPEG qualité 85 ; PNG `optimize` ; WebP qualité 85) [revue, I1] ;
  - les étapes 4 à 6 sont dans le même `except` (erreurs de Pillow, `OSError`, `ValueError`, `SyntaxError`) → `ImageInvalide` : aucune image exotique ne donne 500 [revue, I4] ;
  7. résultat de plus de 2 097 152 octets (cas extrême d'un PNG) → `ImageTropVolumineuse`.
- **T4 — Service** (`services/items.py`) : `definir_photo(session, compte_id, item_id, donnees, maintenant)` (objet absent → `ObjetIntrouvable` ; pas le propriétaire → `PasLeProprietaire` ; puis normalisation, exceptions d'image traduites en exceptions métier ; enregistrement par `INSERT … ON CONFLICT (item_id) DO UPDATE`, sans course entre deux envois [revue, m2]) ; `supprimer_photo` (`PhotoIntrouvable` s'il n'y en a pas) ; `lire_photo` (`ObjetIntrouvable`, `PhotoIntrouvable`). Le contrôle du propriétaire passe **avant** le décodage : un autre étudiant ne fait pas travailler Pillow.
- **T5 — Lecture bornée du corps** (router) : dépendance `async` `corps_de_la_photo(request)` : `Content-Type` (sans paramètres, sans casse [revue, m5]) ∉ les trois → 415 ; `Content-Length` > 2 097 152 → 413 sans lire ; sinon lecture par morceaux (`request.stream()`), arrêt et 413 dès 2 097 153 octets. La route reste synchrone (session comme ailleurs).
- **T6 — Ordre des contrôles de `PUT`** : 401 (jeton) → 415 → 413 (dépendances, aucun accès à la base) → 404 → 403 → 422 (décodage). Limite assumée : un non-propriétaire qui envoie un fichier trop gros reçoit 413 avant 403 ; il ne déclenche jamais de décodage. `CompteCourant` est déclaré avant la dépendance du corps ; pendant la lecture du flux, la session ouverte par `get_current_user` garde une connexion du pool (risque faible : backend publié sur 127.0.0.1 seulement) [revue, m1].
- **T7 — Réponses.** `PUT` et `DELETE` : 204. `GET` : `Response(content, media_type)` + `Cache-Control: private, no-cache` + `X-Content-Type-Options: nosniff`. Corps d'erreur fixes (fiche), reconnus par égalité exacte par le frontend (ADR-009).
- **T8a — Frontend, borne réelle de réception** [revue, I3] : middleware ASGI (`app/limite_corps.py`) : toute requête dont le corps dépasse 2 Mo + 64 Kio (enveloppe multipart) reçoit 413 (page fixe), sans appel au backend, que la taille soit annoncée par `Content-Length` ou comptée pendant la réception. Starlette n'analyse donc jamais un envoi énorme.
- **T8 — Frontend, envoi.** Formulaire `enctype="multipart/form-data"`, champ `photo` (`UploadFile`, facultatif). Le frontend lit au plus 2 097 153 octets (`LIMITE_RELAIS`, borne de transport documentée, pas une règle métier) et les envoie en corps brut avec le `Content-Type` annoncé par le navigateur (`application/octet-stream` s'il est absent). Un champ fichier vide = pas de photo.
- **T9 — Frontend, motifs.** Le client traduit les réponses en `Refus` : `PHOTO_TROP_VOLUMINEUSE` (413), `PHOTO_FORMAT_REFUSE` (415), `PHOTO_ILLISIBLE` / `PHOTO_DIMENSIONS` (422, corps exacts), `PAS_PROPRIETAIRE` (403), `INTROUVABLE` (404). La page reçoit le motif par `?photo=<code>` (codes fixes, liste blanche) ; un code inconnu n'affiche rien.
- **T10 — Frontend, image.** `GET /materiel/{id}/photo` relaie le backend (délai normal, réponse lue en entier : 2 Mo au plus). Type servi seulement s'il fait partie des trois, sinon 502. Image par défaut : `static/photo-par-defaut.svg`, fichier du dépôt (jamais un SVG téléversé).
- **T11 — Frontend, propriétaire.** La page de l'annonce appelle aussi `GET /users/me` et compare `id` à `owner_id` (`Materiel` gagne `proprietaire_id` et `a_une_photo`) : affichage seulement, le backend décide (403).
- **T12 — Aperçu.** `static/apercu-photo.js` : sur `change` d'un champ `input[type=file][data-apercu]`, affiche `URL.createObjectURL(fichier)` dans l'`<img>` désigné ; aucune validation ; chargé par `<script src defer>`.
- **T13 — Tests.** Images fabriquées en mémoire par Pillow dans les tests (JPEG avec EXIF GPS et orientation, PNG, WebP, GIF, image tronquée, image géante par en-tête PNG forgé, sans allouer ses pixels). Frontend : backend simulé, comme l'existant.

## Étapes

### Étape 1 — Schéma : migration 0008, modèle, `has_photo`
- Fichiers : `alembic/versions/0008_item_photos.py`, `app/models/item_photo.py`, `app/models/__init__.py`, `app/schemas/items.py`, `tests/test_item_photos_table.py`, `tests/test_migrations.py`, `tests/test_api_items.py`, `tests/test_api_recherche.py`.
- Tests d'abord : contraintes (AC-12), aller-retour 0008, `has_photo` faux puis vrai, recherche en une requête (AC-11).

### Étape 2 — Module `app/images.py` et Pillow
- Fichiers : `requirements.txt`, `app/images.py`, `tests/images_de_test.py`, `tests/test_images.py`.
- Tests d'abord : AC-3, AC-5 (borne), AC-6, AC-7 pour les trois formats (EXIF, XMP, ICC, textes) [revue, I1], MPO [revue, I2], modes CMYK, P avec transparence, 16 bits, orientation invalide [revue, I4].

### Étape 3 — Service et routes
- Fichiers : `app/services/items.py`, `app/services/exceptions.py`, `app/repositories/items.py`, `app/routers/items.py`, `tests/test_photos_service.py`, `tests/test_api_photos.py`.
- Tests d'abord : AC-1 à AC-10 par HTTP (dont ordre T6, 401 avant 415 [revue, m1], `Content-Length` menteur ou absent, corps lu en flux, 2 097 152 octets illisibles → 422 [revue, m4], type sans casse [revue, m5]) ; `has_photo` vérifié par HTTP [revue, m3].

### Étape 4 — Client du frontend
- Fichiers : `frontend/app/api_client.py`, `frontend/tests/test_api_client_photos.py`, simulations existantes (`has_photo`).
- Tests d'abord : traduction des statuts et corps, relais du type, borne de transport.

### Étape 5 — Pages, gabarits, image par défaut, aperçu
- Fichiers : `frontend/app/pages_materiel.py`, `templates/materiel.html`, `templates/publier.html`, `static/photo-par-defaut.svg`, `static/apercu-photo.js`, `static/gearshare.css`, `frontend/tests/test_photos.py`, simulations des pages de l'annonce (`/users/me`).
- Tests d'abord : AC-13 à AC-18, envoi trop gros refusé sans appel au backend [revue, I3].

### Étape 6 — Documentation et vérification de bout en bout
- ADR-012 ; `architecture.md`, `backend-donnees.md`, `user-flows/publier-du-materiel.md`, `runbook.md`, `doc/README.md`, journal.
- AC-19 sur une pile isolée `-p gearshare-evol003` (ports 18000, 18080, 18025) ; suites complètes dans ce projet ; `down -v` de ce seul projet. `gearshare_pgdata` n'est jamais touché.

## Migration et retour arrière

- 0008 est additive. Downgrade : `DROP TABLE item_photos` → **toutes les photos sont perdues** (pas les annonces). Exécuté seulement sur la base de test et la pile isolée.

## Traçabilité AC → tests

- AC-1, AC-2, AC-8, AC-9, AC-10 : `test_api_photos.py` (un test nommé par cas).
- AC-3, AC-6, AC-7 : `test_images.py` et `test_api_photos.py::test_*_422`.
- AC-4, AC-5 : `test_api_photos.py::test_type_annonce_*`, `::test_trop_volumineuse_*`.
- AC-11 : `test_api_items.py::test_has_photo_*`, `test_api_recherche.py::test_recherche_une_seule_requete`.
- AC-12 : `test_item_photos_table.py`, `test_migrations.py::test_migration_0008_aller_retour`.
- AC-13 à AC-18 : `frontend/tests/test_photos.py`, `frontend/tests/test_api_client_photos.py`.
- AC-19 : vérification réelle (journal).

## Risques

- Voir la fiche, § 6.
