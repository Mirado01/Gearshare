# Plan des évolutions post-MVP (EVOL-001 à EVOL-005)

Plan proposé par l'agent le 2026-12-18. Seule la v2 est conservée, recopiée telle que présentée : la v1 a été écrasée dans le brouillon de l'agent, et le journal la résume. Les décisions de l'équipe sont dans la section finale et dans le journal. Prompts : `prompts/2026-12-18-evolutions.md`.


Ce plan intègre vos décisions du 2026-12-18. Il n'implémente rien. Aucun code, aucun document de `doc/`.

## Décisions validées par vous (reprises telles quelles)
- Cinq fiches, EVOL-001 à EVOL-005, facultatives au regard du cahier, intégrées à la version enrichie du MVP.
- La décision de FEATURE-001 § 5 est révisée : ADR-010 (vérification e-mail) + révision marquée « validée » dans FEATURE-001.
- OTP : 6 chiffres, haché, 10 min, 5 essais, renvoi toutes les 60 s, chaque renvoi invalide l'ancien code. Comptes existants vérifiés par la migration. Un compte non vérifié n'accède à aucune route protégée.
- Notifications : à la création d'une réservation, un e-mail à l'emprunteur et un au propriétaire. Pas de rappels. L'avis déposé est reporté.
- Photos d'annonce : facultatives, JPEG/PNG/WebP, 2 Mo, contenu réellement validé, image par défaut. Avatar : ajout, remplacement, suppression, affiché sur le profil seulement.
- Suggestions : 60 jours, 5 au plus, dates incluses, indicatives (le 409 reste l'arbitre).
- Aperçu en JavaScript : un script local limité à l'aperçu, sans dépendance externe.

## Point 1 : reprise des e-mails (proposition)
- Pattern « outbox transactionnelle » : la ligne `email_outbox` est écrite dans la MÊME transaction que la réservation. Pas de réservation sans e-mail prévu, ni l'inverse.
- Contenu stocké : seulement une référence (type, reservation_id, destinataire user_id). Le corps est rendu à l'envoi, et aucune donnée personnelle n'est recopiée.
- Anti-doublon : UNIQUE (type, reservation_id, destinataire).
- Statut CHECK (`en_attente`, `envoye`, `abandonne`), `tentatives`, `prochain_essai`.
- Envoi immédiat après le commit par `BackgroundTasks` (rapide dans le cas nominal).
- Reprise : une tâche périodique lancée dans le `lifespan` du backend, toutes les 60 s et au démarrage. Elle prend les lignes dues avec `FOR UPDATE SKIP LOCKED`, ce qui évite qu'un e-mail parte deux fois si deux processus tournent. Délais croissants (1, 5, 15, 60 min), abandon après 5 échecs, qui est journalisé.
- Garantie annoncée honnêtement : « au moins une fois ». Un arrêt pile entre l'envoi SMTP et la mise à jour du statut peut produire un doublon, limite documentée.
- Aucune infrastructure nouvelle : pas de broker, pas de Celery.

## Point 2 : images (proposition)
- Une table `images` commune (id, content `bytea`, media_type CHECK sur 3 valeurs, octets CHECK ≤ 2 Mo, largeur, hauteur, created_at).
- `items.photo_id` et `users.avatar_id` : FK nullables, UNIQUE (une image n'appartient qu'à un seul propriétaire).
- Un seul module `app/images.py` (Pillow) pour les deux usages :
  - taille lue avec une borne (2 Mo + 1 octet) avant tout décodage ;
  - `verify()` puis réouverture, format réel dans {JPEG, PNG, WEBP} ;
  - borne de pixels contre les « bombes de décompression » ;
  - `exif_transpose` puis ré-encodage, ce qui retire les EXIF et la position GPS ;
  - réduction à 1600 px au plus.
- Remplacement : l'ancienne image est supprimée dans la même transaction, donc aucune image orpheline.
- Lecture : `GET /items/{id}/photo` et `GET /users/me/avatar` (étudiant connecté et vérifié). En-tête `Cache-Control: private`. `ItemRead` expose `has_photo` (booléen), jamais les octets : pas de N+1 ni de liste alourdie.
- Le frontend relaie les octets sans les interpréter (ADR-001). Image et avatar par défaut en SVG statique.
- Dépendances justifiées : Pillow (validation réelle) et python-multipart côté backend (`UploadFile`).

## Derniers arbitrages demandés
- **A1. Envoi de l'OTP :** il ne passe PAS par l'outbox, qui stockerait le code en clair alors que vous exigez un code haché. Envoi direct ; en cas d'échec, l'utilisateur utilise « Renvoyer le code ». Recommandé : oui.
- **A2. Mailpit,** un 4e service Compose, dev seulement, qui capture les e-mails sans rien envoyer. Autre option : afficher l'e-mail dans les journaux du backend en dev. Recommandé : Mailpit.
- **A3. Photo d'annonce et API :**
  - a) sous-ressource `PUT`/`DELETE /items/{id}/photo` réservée au propriétaire. Le frontend publie, puis envoie la photo ; si elle est refusée, l'annonce existe et le propriétaire réessaie depuis sa page. Cela ajoute la modification de la photo après publication ;
  - b) `POST /items` en multipart, atomique, mais le contrat JSON validé change et environ 40 tests sont à reprendre.
  - Recommandé : a.
- **A4. Tâche de reprise dans le backend** (recommandé) ou petit conteneur « worker » qui utilise la même image (plus propre, mais un service de plus).

## Migrations (additives, avec downgrade relu)
- 0006 `users.email_verified_at` + UPDATE des comptes existants ; table `email_verifications` (user_id UNIQUE, code_hash, expires_at, attempts CHECK 0–5, last_sent_at).
- 0007 `email_outbox`.
- 0008 table `images` + `items.photo_id` + `users.avatar_id`.
- Le downgrade de 0008 efface les photos : nous le signalons comme une perte de données.

## Ordre et complexité
1. EVOL-005 Suggestions : S, sans migration.
2. EVOL-001 OTP : L (ADR-010, SMTP, Mailpit, fixture « compte vérifié » dans les deux suites).
3. EVOL-002 Notifications : M (outbox, reprise, faux SMTP en test).
4. EVOL-003 Photo d'annonce : L (module images, table, relais, JS d'aperçu).
5. EVOL-004 Avatar : S/M (réutilise EVOL-003).

## Risques de régression (inchangés, avec des précisions)
- OTP : tous les tests qui se connectent passent par une fixture de compte vérifié, et le parcours MVP de bout en bout est mis à jour.
- Tâche de reprise : désactivable en test (paramètre), pour ne pas perturber l'isolation des tests.
- Multipart, CSRF, PRG et messages ADR-009 sont revérifiés. Rendu revérifié à 1280 px et à 390 px.

## Démarche
- Pour chaque EVOL : fiche → STOP → plan → critique du `reviewer` → STOP → implémentation, tests d'abord → PR → STOP. Journal tenu à chaque étape ; vos décisions d'aujourd'hui seront consignées au premier commit de documentation.

## Arbitrages validés par l'équipe (2026-12-18)

- **A1 :** envoi direct de l'OTP, sans outbox. Le code reste haché en base. Si l'envoi échoue, l'utilisateur demande un renvoi.
- **A2 :** Mailpit, 4e service Compose, réservé au développement.
- **A3 :** routes séparées `PUT`/`DELETE /items/{id}/photo`. La publication reste en JSON ; un échec de l'ajout de la photo ne bloque pas la création de l'annonce.
- **A4 :** tâche périodique de reprise intégrée au backend.
- **Exigence de l'équipe pour l'outbox (EVOL-002) :** deux processus ne doivent jamais traiter la même ligne en même temps, y compris avec plusieurs instances du backend. La limite des doublons possibles (envoi SMTP puis arrêt avant la mise à jour du statut) doit être clairement documentée.
- **Ordre retenu :** EVOL-005 d'abord.
