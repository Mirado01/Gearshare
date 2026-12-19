# EVOL-003 — Photo d'une annonce

- **État au 2026-12-19 :** implémentée, testée (AC-1 à AC-18 par pytest, AC-19 par la vérification de bout en bout), revue par le sous-agent `reviewer` et corrigée. **En attente de la validation humaine et de la fusion manuelle.**
- **Statut :** rédigée par l'agent le 2026-12-19 et implémentée **sans arrêt intermédiaire**, sur autorisation de l'équipe du 2026-12-19 (prompt : `doc/agent/prompts/2026-12-19-evol-003.md`). Règles *(équipe)* : plan des évolutions du 2026-12-18 (décisions « photos », arbitrage A3, aperçu en JavaScript) et prompt du 2026-12-19. Règles *(agent)* : décisions de détail prises par délégation, réversibles, **à relire lors de la validation finale**.
- **Nature :** évolution **facultative** au regard du cahier des charges (§ 2, § 8), retenue par l'équipe. Elle complète FEATURE-002 (publier) ; `POST /items` reste inchangé.
- **Branche :** `feature/evol-003-photos-annonces`, créée depuis `main` `e5a4497` (EVOL-002 fusionnée).
- **Décisions qui s'appliquent :** ADR-001 (frontend sans règle métier, ni accès à la base) ; ADR-007 (session, CSRF) ; ADR-009 (messages précis). Nouvelle décision : [ADR-012](../adr/ADR-012-photos-annonces.md).
- **Cours :** séance 5, p. 10-11 (autorisation vérifiée côté backend, 401/403) ; séance 2, § 2.3 (statuts HTTP) ; séance 6, § 7.4, p. 12 (modèle de fiche).

## 1. Problème et signal

**Problème :** une annonce n'a qu'un titre et une description ; l'emprunteur ne voit pas l'état de l'objet.

**Signal :** demande de l'équipe (évolutions post-MVP). **Aucun retour d'utilisateur.**

## 2. Hypothèse et métrique

**Non renseignées** (même choix que les évolutions précédentes ; à confirmer).

## 3. Utilisateurs

- **Propriétaire :** ajoute, remplace ou supprime la photo de son annonce.
- **Étudiant connecté :** voit la photo, ou une image par défaut.

## 4. User stories et critères d'acceptation

- **US-1 :** en tant que propriétaire, je veux joindre une photo à mon annonce (à la publication ou plus tard), afin de montrer l'objet.
- **US-2 :** en tant que propriétaire, je veux remplacer ou supprimer cette photo.
- **US-3 :** en tant qu'étudiant, je veux voir la photo de l'annonce, ou une image par défaut s'il n'y en a pas.

### Règles (fixées)

- **Une photo au plus par annonce, facultative** *(équipe)*.
- **Formats** *(équipe)* : JPEG, PNG, WebP, reconnus par le **contenu décodé** (Pillow), jamais par l'extension ni le seul `Content-Type`.
- **Taille** *(équipe)* : 2 Mo au plus (2 097 152 octets) reçus ; lue avec une borne, jamais en entier au-delà.
- **Traitement** *(équipe ; détail agent)* : décodage complet, orientation EXIF appliquée, puis ré-encodage dans le même format, **sans aucune métadonnée EXIF/GPS** ; dimensions vérifiées (1 px au moins, 10 000 px de côté au plus ; 40 mégapixels au plus en JPEG, 16 en PNG et WebP [équipe, 2026-12-19] ; contre les « bombes de décompression ») ; réduction à 1 600 px de côté au plus *(agent)*. Une image animée est réduite à sa première image *(agent)*.
- **Stockage** *(équipe)* : `BYTEA` dans PostgreSQL, table dédiée *(agent)*.
- **Routes** *(équipe, A3)* : `PUT` et `DELETE /items/{id}/photo` ; lecture `GET /items/{id}/photo` *(agent)*.
- **Autorisation** *(équipe)* : seul le propriétaire modifie ou supprime ; tout étudiant connecté et vérifié lit.
- **Publication** *(équipe)* : `POST /items` inchangé (JSON). Le frontend publie, puis envoie la photo ; si elle est refusée, l'annonce reste publiée et le propriétaire réessaie depuis la page de l'annonce.
- **Frontend** *(équipe)* : il relaie la photo vers le backend et sert l'image au navigateur depuis le backend authentifié ; image par défaut (SVG statique) sans photo ; aperçu local en JavaScript, limité à l'aperçu, sans dépendance externe (décision du 2026-12-18).

### Backend

- **AC-1 — Ajout.** Given l'annonce du propriétaire, When `PUT /items/{id}/photo` avec une image JPEG, PNG ou WebP valide (≤ 2 Mo), Then 204 ; `GET /items/{id}` renvoie `has_photo: true`.
- **AC-2 — Remplacement.** Given une photo existante, When un nouveau `PUT`, Then 204 et seule la nouvelle photo existe.
- **AC-3 — Contenu réellement vérifié.** Un fichier dont le contenu n'est pas une image décodable de l'un des trois formats (texte renommé, GIF, image tronquée ou corrompue) donne 422 `{"detail": "Image illisible ou format non accepté"}`, même avec un `Content-Type` image valide.
- **AC-4 — Type annoncé.** Un `Content-Type` autre que `image/jpeg`, `image/png` ou `image/webp` donne 415. Un type annoncé différent du contenu réel (PNG annoncé, JPEG reçu) est accepté : le type stocké est celui du contenu *(agent)*.
- **AC-5 — Taille.** Plus de 2 097 152 octets donne 413 `{"detail": "Photo trop volumineuse (2 Mo au plus)"}`, que la taille soit annoncée par `Content-Length` ou constatée en lisant ; exactement 2 097 152 octets n'est pas refusé pour la taille.
- **AC-6 — Dimensions** *(révisé le 2026-12-19, décision de l'équipe)*. Une image de plus de 10 000 px de côté, ou de plus de 40 mégapixels en JPEG, ou de plus de 16 mégapixels en PNG ou en WebP, donne 422 `{"detail": "Dimensions de l'image non acceptées"}` sans être décodée en entier ; une image de plus de 1 600 px est réduite à 1 600 px de côté au plus, proportions conservées.
- **AC-7 — Métadonnées.** Une image JPEG avec EXIF (dont GPS) est stockée sans EXIF ; une orientation EXIF est appliquée aux pixels avant la suppression.
- **AC-8 — Autorisation.** Sans jeton : 401 ; un autre étudiant que le propriétaire : 403 pour `PUT` et `DELETE` ; annonce inexistante : 404. L'ordre des contrôles est fixé dans le plan.
- **AC-9 — Lecture.** `GET /items/{id}/photo` par tout étudiant connecté : 200, octets ré-encodés, `Content-Type` du format réel, `Cache-Control: private, no-cache`, `X-Content-Type-Options: nosniff` ; 404 si l'annonce n'existe pas ou n'a pas de photo ; 401 sans jeton.
- **AC-10 — Suppression.** `DELETE /items/{id}/photo` par le propriétaire : 204, `has_photo: false` ; 404 s'il n'y a pas de photo.
- **AC-11 — `has_photo` sans N+1.** `ItemRead` (consultation et recherche) expose `has_photo` (booléen), jamais les octets ; la recherche reste une seule requête SQL.
- **AC-12 — Base.** Une photo au plus par annonce (clé primaire = `item_id`) ; CHECK sur le type, la taille (1 à 2 097 152 octets) et les dimensions (1 à 1 600 px) ; migration 0008 réversible (le retour arrière perd les photos : signalé).

### Frontend

- **AC-13 — Publication avec photo.** Le formulaire de publication accepte une photo facultative (`multipart/form-data`). Sans photo : comportement inchangé. Avec photo : `POST /items` puis `PUT /items/{id}/photo` ; succès → 303 `/materiel/{id}` ; refus de la photo → 303 `/materiel/{id}?photo=<motif>` avec un message précis (trop volumineuse, format, illisible ou dimensions) : l'annonce est publiée.
- **AC-14 — Page de l'annonce.** Avec photo : `<img src="/materiel/{id}/photo">` ; sans photo : l'image par défaut `/static/photo-par-defaut.svg`. Le propriétaire (identifié par `GET /users/me`, affichage seulement) voit un formulaire « Changer la photo » et, s'il y en a une, « Supprimer la photo ».
- **AC-15 — Relais de l'image.** `GET /materiel/{id}/photo` relaie les octets du backend avec le jeton de session ; type renvoyé seulement s'il fait partie des trois (sinon 502) ; `Cache-Control: private, no-cache`, `nosniff` ; 404 relayé en 404 ; sans session → `/connexion`.
- **AC-16 — Changer ou supprimer.** `POST /materiel/{id}/photo` et `POST /materiel/{id}/photo/suppression`, jeton anti-CSRF exigé (403 sinon) ; PRG vers `/materiel/{id}?photo=ajoutee|supprimee` ; refus de l'API → même page en 303 avec le motif ; 403 de l'API → message « réservé au propriétaire ».
- **AC-17 — Aucune règle métier dans le frontend.** Il ne juge ni le format ni la taille de l'image : il relaie le type annoncé par le navigateur et au plus 2 097 153 octets (le backend répond 413). Borne de transport [revue, I3] : toute requête de plus de 2 Mo + 64 Kio reçoit 413 du frontend, sans appel au backend et sans être analysée.
- **AC-18 — Aperçu.** Un script local (`/static/apercu-photo.js`, sans dépendance) affiche l'image choisie avant l'envoi ; sans JavaScript, le formulaire fonctionne.

### Vérification réelle

- **AC-19 — De bout en bout** (pile isolée) : publication avec photo par le site, image servie par le frontend ; photo avec EXIF GPS → plus de GPS dans l'image servie ; fichier texte renommé `.jpg` refusé, annonce publiée ; suppression → image par défaut.

## 5. Hors périmètre

- Plusieurs photos, recadrage, galerie, vignettes dans la liste de recherche *(agent : la recherche ne charge pas d'image)*.
- Avatar (EVOL-004).
- Stockage objet (S3) ou fichiers sur disque.
- Antivirus : sans objet, l'image est entièrement ré-encodée.

## 6. Évaluation technique

- **Base :** migration 0008, table `item_photos`.
- **Métier :** `app/images.py` (Pillow) ; `services/items.py` : `definir_photo`, `supprimer_photo`, `lire_photo` ; exceptions `PasLeProprietaire`, `PhotoIntrouvable`, `PhotoInvalide`, `DimensionsRefusees`, `PhotoTropVolumineuse`.
- **API :** trois routes dans `routers/items.py` ; corps brut lu par une dépendance bornée.
- **Frontend :** client (`envoyer_photo`, `supprimer_photo`, `lire_photo`), routes dans `pages_materiel.py`, gabarits, SVG par défaut, script d'aperçu.
- **Dépendance :** Pillow (backend), justifiée dans le commit. Aucune dépendance côté frontend (`python-multipart` est déjà présent).
- **Risques :**
  - **R1 :** image malveillante (bombe de décompression, fichier polyglotte) : borne de taille avant décodage, borne de pixels avant chargement, ré-encodage complet ; seuls les pixels sont gardés.
  - **R2 :** XSS par une image servie : seuls trois types d'image sont servis, `nosniff`, jamais de SVG téléversé.
  - **R3 :** régression des tests du frontend (nouveau champ `has_photo`, appel `GET /users/me` sur la page de l'annonce) : simulations mises à jour.
  - **R4 :** mémoire : 2 Mo par requête et 40 mégapixels (JPEG, décodé réduit) ou 16 mégapixels (PNG, WebP) au plus en décodage, deux décodages au plus en même temps (sémaphore) ; le frontend refuse tout corps de plus de 2 Mo + 64 Kio avant de l'analyser [revue, I3, I5].
- **Taille : L.**

## 7. Options et compromis (tranchés par l'agent, par délégation de l'équipe)

- **7.1 — Table.**
  - a) *(retenue)* table `item_photos` dont la clé primaire est `item_id` (`ON DELETE CASCADE`) : une photo par annonce garantie par la base, remplacement = mise à jour, aucune image orpheline possible.
  - b) Table `images` commune (proposition du plan des évolutions, non arbitrée) + `items.photo_id` : partageable avec l'avatar, mais orphelines à gérer. EVOL-004 pourra suivre le même modèle (`user_avatars`) en réutilisant `app/images.py`.
- **7.2 — Format de l'envoi au backend.**
  - a) *(retenue)* corps brut de `PUT` avec le `Content-Type` de l'image : sémantique de `PUT` (la ressource est la photo), aucune dépendance au backend.
  - b) `multipart/form-data` : il faudrait `python-multipart` au backend.
- **7.3 — Suppression sans photo.** a) *(retenue)* 404, cohérent avec `GET`. b) 204 idempotent.
- **7.4 — Propriétaire côté frontend.** a) *(retenue)* comparaison de `owner_id` avec `GET /users/me`, pour l'affichage seulement. b) Formulaire montré à tous, 403 au propriétaire non reconnu : déroutant.

## 8. MVP et itérations

- **MVP :** AC-1 à AC-19.
- **Backlog :** vignettes dans la recherche, ETag pour le cache.

## 9. Questions ouvertes (pour la validation finale de l'équipe)

- Les décisions *(agent)* du § 4 et du § 7.
