# ADR-012 — Photos des annonces et photo de profil : contrôle par Pillow, stockage BYTEA et relais par le frontend (EVOL-003, EVOL-004)

- **Statut :** proposé par l'agent le 2026-12-19. Il est à valider par l'équipe lors de la relecture de la branche d'EVOL-003.
- **Décisions de l'équipe** (plan des évolutions du 2026-12-18 ; prompt du 2026-12-19, [`agent/prompts/2026-12-19-evol-003.md`](../agent/prompts/2026-12-19-evol-003.md)) :
  - une photo facultative par annonce, en JPEG, PNG ou WebP, de 2 Mo au plus ;
  - contrôle réel du contenu, pas seulement de l'extension ou du `Content-Type` ;
  - stockage en `BYTEA` dans PostgreSQL ;
  - Pillow pour décoder et ré-encoder l'image, supprimer EXIF/GPS et contrôler les dimensions ;
  - routes séparées `PUT` et `DELETE /items/{id}/photo`, propriétaire seul ;
  - publication JSON inchangée : si la photo échoue, l'annonce reste publiée et le propriétaire peut réessayer ;
  - images servies par le frontend, qui les lit auprès du backend avec le jeton ;
  - image par défaut quand une annonce n'a pas de photo ;
  - aperçu en JavaScript : un script local limité à l'aperçu, sans dépendance externe.
- **Décisions de l'agent** (par délégation : fiche, § 7 ; plan, T1 à T13). Elles sont réversibles.

## Contexte et problème

Une image envoyée par un étudiant est une entrée hostile possible :
- un fichier qui n'est pas une image (script, HTML, SVG) servi ensuite comme tel ;
- une image valide qui révèle la position de l'étudiant (GPS dans l'EXIF) ou d'autres métadonnées (XMP, commentaires, profil ICC) ;
- une « bombe de décompression » (quelques Ko qui demandent des Go une fois décodés) ;
- un envoi très volumineux qui remplit la mémoire ou le disque d'un conteneur.

Le frontend n'a pas accès à la base et ne porte aucune règle métier ; le navigateur ne joint que le frontend.

## Options envisagées et choix

### 1. Stockage

- **a. Table dédiée `item_photos`** *(retenue, fiche 7.1)* : `item_id` clé primaire et clé étrangère `ON DELETE CASCADE`, `content BYTEA`, `media_type`, `width`, `height`, `updated_at`. Une photo au plus par annonce garantie par la clé primaire. CHECK : type parmi les trois, `octet_length` de 1 à 2 097 152, dimensions de 1 à 1 600 px. La liste des annonces ne charge jamais les octets : `Item.has_photo` est une sous-requête `EXISTS` (une seule requête, sans N+1).
- b. Colonne `BYTEA` dans `items` : chaque lecture d'annonce risquerait de charger les octets.
- c. Table `images` générique : utile pour plusieurs images par annonce, hors périmètre.

### 2. Format de l'envoi au backend

- **a. Corps brut** *(retenu, fiche 7.2)* : `PUT /items/{id}/photo` avec `Content-Type: image/jpeg|png|webp` et les octets du fichier. Aucune dépendance `python-multipart` dans le backend ; lecture du corps bornée par morceaux.
- b. `multipart/form-data` : une dépendance de plus et une analyse plus coûteuse, pour un seul champ.

### 3. Contrôle et nettoyage (`app/images.py`)

Ordre des étapes, chacune avant la suivante :
1. taille : plus de 2 097 152 octets → refus, avant toute lecture par Pillow ;
2. en-tête lu par les **seuls** lecteurs JPEG, PNG et WebP de Pillow (`formats=[…]`) ; un JPEG multi-images de téléphone est lu comme `MPO` et accepté comme JPEG ;
3. dimensions de l'en-tête (côté de 1 à 10 000 px ; 40 mégapixels au plus en JPEG, 16 en PNG et WebP, décision de l'équipe du 2026-12-19 ; avertissement « bombe de décompression » traité comme une erreur) → refus **avant** décodage ;
4. `verify()`, puis décodage complet sous un sémaphore (deux décodages au plus en même temps ; attente bornée à 10 s, sinon 503 « service occupé »), `draft` pour le JPEG ;
5. orientation EXIF appliquée aux pixels **sur place**, première image seulement, niveaux 16 bits ramenés à 8 bits par division (sans écrêtage), réduction à 1 600 px **avant** la conversion explicite du mode (sauf palettes) ;
6. **image neuve construite à partir des seuls pixels**, puis ré-encodée dans le format d'origine (JPEG et WebP qualité 85, PNG optimisé). Rien de l'`info` d'origine n'est recopié : ni EXIF, ni XMP, ni commentaire, ni profil ICC.

Toute erreur de Pillow après l'ouverture devient « image illisible » (422), jamais une 500. Le résultat ré-encodé est le seul stocké : le fichier reçu ne l'est jamais.

Alternatives écartées : se fier au `Content-Type` ou à l'extension (contournable) ; contrôler les « octets magiques » seulement (ne retire pas les métadonnées, ne protège pas des bombes) ; supprimer l'EXIF sans ré-encoder (laisse XMP, ICC et données ajoutées après l'image).

### 4. Statuts de l'API

| Cas | Statut | Corps |
|---|---|---|
| Ajout ou remplacement réussi | 204 | — |
| Suppression réussie | 204 | — |
| Pas de jeton ou jeton invalide (décodé sans base) | 401 | `Authentification requise` |
| Type annoncé autre que les trois (comparé sans casse, sans paramètres) | 415 | `Type de fichier non accepté : JPEG, PNG ou WebP` |
| Plus de 2 Mo (annoncé ou constaté en lisant) | 413 | `Photo trop volumineuse (2 Mo au plus)` |
| Compte disparu / non vérifié (lu en base **après** la réception du corps) | 401 / 403 | comme toute route protégée |
| Annonce inexistante | 404 | `Objet introuvable` |
| Pas le propriétaire (vérifié **avant** tout décodage) | 403 | `Seul le propriétaire peut modifier la photo` |
| Contenu illisible ou d'un autre format | 422 | `Image illisible ou format non accepté` |
| Dimensions refusées | 422 | `Dimensions de l'image non acceptées` |
| Aucune place de décodage libérée en 10 s | 503 | `Service occupé, réessayez dans un instant` |
| Suppression ou lecture sans photo | 404 | `Photo introuvable` (fiche 7.3) |

**Aucune connexion à la base pendant la réception du corps** (revue du code, I1) : le jeton est vérifié par une dépendance sans base (`JetonValide`), déclarée avant le corps ; le compte n'est lu qu'ensuite. Sans cela, quinze envois lents (taille du pool) bloquaient toutes les routes de l'API. Conséquence assumée : un compte supprimé ou non vérifié dont le jeton est encore valide reçoit 415 ou 413 avant son 401 ou 403.

`GET /items/{id}/photo` est ouvert à tout étudiant connecté. Il renvoie les octets avec le type réel, `Cache-Control: private, no-cache` et `X-Content-Type-Options: nosniff`.

### 5. Frontend

- **Relais** `GET /materiel/{id}/photo` : lit l'image avec le jeton de la session. Il ne relaie que les trois types d'image ; tout autre type reçu donne la page 502, jamais un contenu que le navigateur pourrait interpréter.
- **Envoi.** La publication est un formulaire multipart avec un champ `photo` facultatif : `POST /items`, puis `PUT` de la photo. Un refus de la photo redirige (303) vers l'annonce publiée avec un code (`?photo=illisible`…), qui choisit un message fixe. Le frontend relaie au plus 2 097 153 octets et le type annoncé par le navigateur, sans les juger.
- **Borne de réception** `app/limite_corps.py` (middleware ASGI) : toute requête de plus de 2 Mo + 64 Kio reçoit une page 413 avant l'analyse du formulaire, que la taille soit annoncée par `Content-Length` ou constatée en recevant. Sans cette borne, Starlette écrirait un envoi de plusieurs Go sur le disque du conteneur avant même le contrôle CSRF (revue du plan, I3).
- **Formulaires du propriétaire.** Les formulaires « changer » et « supprimer » ne sont **affichés** qu'au propriétaire : `GET /users/me` est comparé à `owner_id` (fiche 7.4). Le backend vérifie seul le droit.
- **Image par défaut et aperçu.** L'image par défaut est `static/photo-par-defaut.svg`, servie par le frontend lui-même. L'aperçu est `static/apercu-photo.js`, qui utilise `URL.createObjectURL`, sans aucun appel réseau ; le site fonctionne sans JavaScript.

## Conséquences et limites

- **Nouvelle dépendance :** `pillow==13.0.0` dans le backend. Le frontend n'en a pas : il ne décode jamais une image.
- **Mémoire :**
  - le backend garde jusqu'à 2 Mo par envoi en mémoire pendant la réception (environ 4 Mo un court instant, le temps de la copie en `bytes`). Le nombre d'envois en cours de réception n'est pas borné par l'application ;
  - le décodage est borné à 40 Mpx en JPEG et à 16 Mpx en PNG et WebP (décision de l'équipe du 2026-12-19, d'après la première mesure ci-dessous). Deux décodages au plus à la fois dans le processus uvicorn (un seul processus). Pics mesurés (un décodage dans un processus neuf, Pillow 13.0.0, image de moins de 2 Mo, `ru_maxrss`) :
    - **Aux limites en vigueur** (PNG et WebP de 4000 × 4000, JPEG de 8000 × 5000) :
      - JPEG avec orientation : +79 Mo (`draft`) ;
      - PNG RGB : +97 Mo ;
      - PNG 16 bits : +154 Mo ;
      - PNG RGBA avec orientation : +158 Mo ;
      - PNG en palette avec transparence : +173 Mo ;
      - WebP RGBA : +284 Mo.
    - **Première mesure, avec 40 Mpx pour tous les formats** (6324 × 6324) : JPEG +79 Mo, PNG de +202 à +393 Mo, WebP RGBA +664 Mo (le tampon de libwebp, puis l'image de Pillow, puis la copie prémultipliée de la réduction). Le pire cas atteignait environ 1,3 Go pour deux décodages, d'où la limite abaissée pour le PNG et le WebP.

    Pire cas réaliste aujourd'hui : deux WebP de 16 Mpx forgés en même temps, soit environ **570 Mo**, plus la base du processus et les corps en cours de réception. L'estimation initiale (« 320 Mo par décodage », revue du code, I2) était sous-évaluée. Le Compose ne fixe pas de limite mémoire ;
  - les 10 s bornent seulement l'**attente** d'une place de décodage. Au-delà, la réponse est 503 et aucun décodage n'a commencé. Une fois commencé, le décodage (code C de Pillow, dans un fil du pool) n'est pas interruptible : il va jusqu'au bout, même si le client se déconnecte, et rend ensuite sa place. Il n'existe donc pas de décodage qui continue sans place après un délai ;
  - pendant le décodage (et son attente, 10 s au plus), la requête garde une connexion à la base, prise pour vérifier le propriétaire avant tout décodage ;
  - le frontend garde au plus 2 Mo + 64 Kio par requête ;
  - pas de limite du nombre d'envois par étudiant (hors périmètre, comme pour les autres routes).
- **Connexion occupée :** un envoi lent occupe un fil du frontend et du backend pendant la réception. Aucun délai de réception propre n'a été ajouté au-delà de ceux d'Uvicorn et du client HTTP (`DELAI_ENVOI_SECONDES`).
- **Taille de la base :** une photo pèse de quelques Ko à 2 Mo. Les sauvegardes de la base les contiennent.
- **Retour arrière :** le `downgrade` de la migration 0008 supprime `item_photos`, donc toutes les photos, mais pas les annonces.
- **Ré-encodage :**
  - perte de qualité possible (JPEG et WebP qualité 85) ;
  - animations réduites à la première image ;
  - profil de couleur ICC retiré (couleurs légèrement différentes pour une image en Adobe RGB) ;
  - l'orientation est appliquée aux pixels.
- **Un appel de plus par affichage d'annonce :** `GET /users/me`, pour savoir s'il faut afficher les formulaires du propriétaire (revue du code, m6, non corrigé : garder l'identifiant dans la session du frontend changerait la session d'ADR-007 pour un gain faible).
- **Cache :** `no-cache` oblige le navigateur à revalider à chaque affichage ; sans `ETag`, l'image est retransférée. C'est acceptable pour des images de 1 600 px au plus.

## Complément EVOL-004 — photo de profil (2026-12-19)

Proposé par l'agent ; même décision, appliquée au profil. Décisions de l'équipe : prompt du 2026-12-19 ([`agent/prompts/2026-12-19-evol-004.md`](../agent/prompts/2026-12-19-evol-004.md)). Fiche : [EVOL-004](../features/EVOL-004-photo-de-profil.md).

- **Même traitement.** `app/images.py` et ses limites sont réutilisés tels quels.
  - Le **sémaphore est partagé** : deux décodages au plus pour tout le backend, annonces et profils confondus. Le pire cas mémoire mesuré ci-dessus (environ 570 Mo) reste donc valable.
  - Les éléments communs ont été déplacés sans changement de comportement :
    - backend : `app/routers/photos_communs.py` (lecture bornée du corps, corps d'erreur, traduction des refus, réponse d'image) et `app/services/photos.py` (traduction des exceptions d'image) ;
    - frontend : `app/photos.py` (messages des refus, borne de relais) et des fonctions de client paramétrées par cible.
- **Stockage.** Table `user_avatars` (migration 0009) : même forme que `item_photos`, clé primaire `user_id`, `ON DELETE CASCADE`. `User.has_avatar` est un EXISTS **différé**, calculé seulement quand `UserRead` le lit.
- **URL sans identifiant.** `PUT`, `DELETE` et `GET /users/me/avatar` : le compte est celui du jeton. Aucun IDOR possible, aucun contrôle de propriété ; `/users/{id}/avatar` n'existe pas (404).
- **Statuts.**
  - Mêmes statuts qu'EVOL-003, sans 403 « propriétaire » ni 404 « objet ».
  - 403 `Adresse e-mail non vérifiée` pour un compte non vérifié, rendu **après** 415 et 413, comme pour EVOL-003.
- **Cache.** Pour la photo de profil, c'est `Cache-Control: no-store` (backend et relais), comme la page `/profil` : c'est une donnée personnelle, jamais conservée par le navigateur (revue du plan EVOL-004, I5). Les annonces gardent `private, no-cache`.
- **Affichage.** Uniquement sur `/profil` (`/profil/photo`, image par défaut `avatar-par-defaut.svg`), jamais dans les annonces, la recherche, les avis ni l'historique.
- **Contrat.** `UserRead` (`POST /users`, `GET /users/me`) gagne le seul champ `has_avatar`.
- **Retour arrière** de la migration 0009 : il supprime toutes les photos de profil, jamais les comptes.
