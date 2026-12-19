# Revue du plan PLAN-EVOL-003 (et de la fiche EVOL-003)

- **Relecteur :** le sous-agent `reviewer` (lecture seule), lancé par l'agent le 2026-12-19. C'est la seule critique du plan demandée par l'équipe. Ce n'est pas une revue par un pair.
- **Objet :** la première version de la fiche et du plan (les tests de l'étape 1 étaient en cours d'écriture pendant la revue).
- La critique est recopiée telle quelle ci-dessous. Les suites données par l'agent sont à la fin.

---

Revue ciblée du plan PLAN-EVOL-003 et de la fiche EVOL-003 (2026-12-19), confrontés au code de `main` e5a4497

**Critique**
Aucun point bloquant. Les décisions de l'équipe sont respectées et la découpe est cohérente avec les couches et `session_scope`.

**Important**

I1 — Métadonnées supprimées vérifiées seulement pour JPEG (T3 étape 6, AC-7)
- Constat : ne pas passer `exif=` ne suffit pas pour les trois formats. `ImageOps.exif_transpose` laisse dans `im.info["exif"]` tout l'EXIF sauf l'orientation, donc le GPS reste. `convert()` et `copy()` recopient `info`. L'enregistrement PNG reprend `icc_profile` depuis `im.info` par défaut. Les chunks XMP et tEXt/iTXt (PNG) ou XMP (WebP) peuvent aussi contenir du GPS.
- Conséquence : AC-7 peut passer en JPEG alors que le GPS reste dans un PNG (chunk eXIf) ou un WebP. Cela contredirait directement une décision de l'équipe.
- Proposition : reconstruire une image neuve à partir des seuls pixels (`Image.new(mode, size)` puis `paste`, ou `im.info = {}` juste avant `save`). Ajouter dans `test_images.py` un test par format (JPEG, PNG avec eXIf et tEXt, WebP avec EXIF et XMP) qui vérifie, après réouverture de la sortie, `getexif()` vide et aucune clé `exif`, `xmp`, `icc_profile` ni texte dans `info`.

I2 — Une photo JPEG de téléphone est vue comme « MPO » (T3 étape 2)
- Constat : Pillow ouvre un JPEG qui contient une extension Multi-Picture (fréquente sur les smartphones) avec `format == "MPO"`, pas "JPEG". La liste {JPEG, PNG, WEBP} le refuse.
- Conséquence : 422 « format non accepté » sur des photos JPEG légitimes. Cela casse US-1 pour un cas courant.
- Proposition : traiter MPO comme JPEG (première image, ré-encodée en JPEG) et ajouter un test. Au passage, appeler `Image.open(..., formats=["JPEG", "MPO", "PNG", "WEBP"])` pour qu'aucun autre greffon (EPS, etc.) ne lise jamais l'en-tête. Cela réduit la surface d'attaque pour un coût nul.

I3 — Le frontend reçoit un envoi de taille illimitée avant toute borne (T8, AC-17)
- Constat : avec `UploadFile` et `Form`, FastAPI/Starlette analysent tout le multipart avant d'exécuter la route. Le fichier est écrit en entier dans un `SpooledTemporaryFile` (disque au-delà de 1 Mo), sans limite. La « lecture de 2 097 153 octets au plus » ne s'applique qu'après. Le contrôle CSRF passe lui aussi après cette réception.
- Conséquence : la borne de transport promise par AC-17 n'existe pas en réalité. Une requête de plusieurs Go, même sans jeton CSRF, remplit le disque ou la mémoire du conteneur frontend.
- Proposition minimale : un petit middleware ASGI (ou une analyse manuelle de `request.form()`) sur les deux routes multipart. Il refuse avec 413 si `Content-Length` dépasse environ 2 Mo plus une marge pour l'enveloppe multipart, et compte les octets reçus quand l'envoi est chunked. Ajouter un test frontend « envoi trop gros refusé sans appel au backend ».

I4 — Les exceptions levées après `load()` sortent en 500 (T3 étapes 5-6)
- Constat : le plan traduit en `ImageInvalide` les erreurs d'ouverture et de `load()`, mais pas celles de `exif_transpose`, de `convert` ou de `save`. Les modes CMYK ou YCCK (JPEG), I;16, LA ou P avec transparence (PNG) imposent des conversions explicites : JPEG n'accepte que RGB et L, WebP que RGB et RGBA. Un EXIF d'orientation corrompu peut aussi lever une exception.
- Conséquence : une image décodable mais exotique donne 500 au lieu de 422 ou d'un succès.
- Proposition : convertir explicitement (JPEG vers RGB ou L ; PNG et WebP vers RGB ou RGBA, en gardant la transparence) et englober les étapes 4 à 6 dans le même `except (OSError, ValueError, SyntaxError, Image.DecompressionBombError)` qui lève `ImageInvalide`. Ajouter les tests : JPEG CMYK, PNG mode P avec transparence, PNG 16 bits, orientation EXIF invalide.

I5 — Mémoire au décodage : 40 Mpx par requête, sans borne de concurrence (R4)
- Constat : `load()` d'une image de 40 Mpx en RGBA prend environ 160 Mo. La route est synchrone et tourne dans le pool de threads (jusqu'à 40 threads), donc quelques envois simultanés suffisent à dépasser la mémoire du conteneur. R4 présente « 40 mégapixels au plus » comme une protection, mais ce n'est vrai que pour une requête isolée.
- Proposition minimale : un `threading.BoundedSemaphore(2)` autour de `normaliser`. Pour JPEG, `im.draft("RGB", (1600, 1600))` avant `load()` réduit aussi fortement la mémoire. Sinon, au moins documenter la limite dans R4 et dans l'ADR-012.

**Mineur**

m1 — Ordre 401 → 415 → 413 (T6)
- Constat : FastAPI résout les dépendances dans l'ordre de la signature. `CompteCourant` doit donc être déclaré avant `corps_de_la_photo`. Pendant la lecture du flux, la session ouverte par `get_current_user` garde une connexion « idle in transaction » : un client lent occupe une connexion du pool. Le backend n'écoute que sur 127.0.0.1, donc le risque est faible.
- Proposition : le documenter, et ajouter un test « sans jeton avec un Content-Type invalide donne 401 » pour figer l'ordre.

m2 — Remplacement concurrent (T4, « fusion sur la clé primaire »)
- Constat : `session.merge` fait SELECT puis INSERT. Deux PUT simultanés du propriétaire (double clic) provoquent une violation de clé primaire, donc un 500.
- Proposition : `INSERT ... ON CONFLICT (item_id) DO UPDATE` dans le repository, avec `flush()`, le commit restant dans `get_db`.

m3 — `has_photo` en `column_property` (T2)
- Constat : la valeur est chargée à la lecture, puis figée dans l'identity map. Dans une même session (tests de service), elle reste à l'ancienne valeur après un PUT ou un DELETE.
- Proposition : `session.refresh` ou `expire` dans les tests concernés, ou, plus simple, faire les assertions AC-1 et AC-10 par HTTP comme le prévoit le plan.

m4 — AC-5 « exactement 2 097 152 octets non refusé pour la taille »
- Constat : le test doit préciser qu'il attend 422 (contenu illisible) et non 413, puisqu'un corps de cette taille ne sera pas une image valide.
- Proposition : l'écrire explicitement dans le test. Même précision pour le relais frontend de 2 097 153 octets (AC-17), qui doit aboutir à 413 côté backend.

m5 — Content-Type
- Proposition : comparer le type sans casse (`image/JPEG`) et ignorer ses paramètres. Un test suffit.

Rien à signaler sur le reste :
- XSS : SVG statique, liste blanche de types à l'aller et au relais, `nosniff`, codes `?photo=` en liste blanche.
- Autorisation : propriétaire vérifié avant décodage, 403 côté backend, affichage seulement côté frontend.
- N+1 : sous-requête EXISTS, une seule requête SQL.
- Couches : `app/images.py` est appelé par le service ; le test d'architecture ne bloque que sqlalchemy et fastapi, donc Pillow y est permis.
- Migration : downgrade signalé comme destructeur.

Fichiers relus : doc/features/EVOL-003-photos-annonces.md, doc/implementation-plans/PLAN-EVOL-003-photos-annonces.md, backend/app/routers/items.py, backend/app/db.py, backend/app/dependencies.py, frontend/app/session.py, frontend/app/pages_materiel.py.

Limite de cette revue : les remarques sur Pillow (I1, I2, I4) s'appuient sur ma connaissance de la bibliothèque. Je ne les ai pas exécutées contre pillow 13.0.0. Les tests proposés serviront à les confirmer ou à les infirmer.

---

## Suites données par l'agent (2026-12-19)

Toutes les remarques sont retenues ; le plan et la fiche sont modifiés, les passages concernés sont marqués [revue, …]. Les remarques sur Pillow sont confirmées ou infirmées par les tests de l'étape 2 (voir le journal).

- **I1 :** l'image est reconstruite à partir de ses seuls pixels avant l'enregistrement (aucun `info` recopié) ; un test par format vérifie l'absence d'EXIF, XMP, profil ICC et textes après réouverture.
- **I2 :** `Image.open(..., formats=["JPEG", "MPO", "PNG", "WEBP"])` ; MPO traité comme JPEG (première image) ; test.
- **I3 :** middleware ASGI dans le frontend : toute requête dont le corps dépasse 2 Mo + 64 Kio (annoncé par `Content-Length` ou compté pendant la réception) reçoit 413, sans appel au backend ; test.
- **I4 :** conversions explicites de mode (JPEG : RGB ou L ; PNG et WebP : RGB ou RGBA, L gardé pour PNG) ; toutes les étapes après l'ouverture sont dans le même `except` → `ImageInvalide` ; tests CMYK, P avec transparence, 16 bits, orientation invalide.
- **I5 :** `threading.BoundedSemaphore(2)` autour du décodage ; `draft` pour JPEG ; limite documentée (R4, ADR-012).
- **m1 :** `CompteCourant` déclaré avant la dépendance du corps ; test 401 avec un type invalide ; limite de la connexion ouverte pendant la lecture documentée.
- **m2 :** `INSERT … ON CONFLICT (item_id) DO UPDATE`.
- **m3 :** assertions de `has_photo` par HTTP.
- **m4, m5 :** tests explicites (2 097 152 octets illisibles → 422 ; type comparé sans casse ni paramètres).
