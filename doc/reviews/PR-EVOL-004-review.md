# Revue du code d'EVOL-004 — photo de profil

- **Relecteur :** sous-agent `reviewer` (lecture seule), lancé par l'agent le 2026-12-19 sur `git diff 5e40a9f..HEAD -- backend frontend`. Ce n'est pas une revue par un pair : la relecture humaine reste à faire.
- **Consigne :** une seule revue, brève ; vrais problèmes seulement ; ne pas re-critiquer EVOL-003 ni les arbitrages de la revue du plan.
- Revue recopiée telle quelle ci-dessous, puis suites données par l'agent.

---

Revue ciblée du code final d'EVOL-004 (photo de profil), diff `5e40a9f..HEAD -- backend frontend`

Relu en entier, suppressions comprises : backend (modèle, migration 0009, photos_communs, services photos et avatars, dépôt, routers users et items, schéma) et frontend (api_client, photos.py, pages_comptes, pages_materiel, profil.html, base.html, CSS, SVG). J'ai aussi relu les tests nouveaux et modifiés. Je n'ai lancé aucun test : je me fonde sur les résultats annoncés (backend 745 passed, frontend 628 passed).

## Critique
Aucun.

## Important
Aucun. Je n'ai trouvé ni exposition de la photo d'un autre compte, ni régression d'EVOL-003, ni AC sans test.

## Mineur

1. **`backend/app/schemas/users.py:3`, docstring obsolète.**
   - Le texte dit encore « UserRead ne contient que l'identifiant et l'e-mail ». Or `has_avatar` a été ajouté à la ligne 36.
   - Un lecteur qui s'y fie se trompe sur le contrat de l'API.
   - Correction : « UserRead contient l'identifiant, l'e-mail et (EVOL-004) l'indicateur has_avatar ; jamais le haché ni les octets de la photo. »

2. **`backend/app/models/user_avatar.py:43-46`, `User.has_avatar` défini à l'extérieur de la classe `User`.**
   - L'attribut est attaché par effet de bord à l'import de `user_avatar`. Aujourd'hui c'est sûr : `app/models/__init__.py` importe toujours `user_avatar`, et Python exécute le `__init__` du paquet avant tout sous-module.
   - Mais rien dans `app/models/user.py` ne signale ce champ, et un vérificateur de types ne le voit pas.
   - Correction (une ligne) : un commentaire dans `user.py`, par exemple « has_avatar : column_property différée, définie dans user_avatar.py (EVOL-004) ». Pas de refactorisation.

3. **`backend/tests/test_api_avatar.py`, `test_trop_volumineuse_413`.**
   - Le test passe uniquement par le refus sur `Content-Length`. Le refus pendant la réception par morceaux n'est pas exercé sur `/users/me/avatar`.
   - Ce n'est pas bloquant : `corps_de_la_photo` est la fonction d'EVOL-003, déplacée telle quelle et déjà testée sur `/items/{id}/photo`. À signaler seulement pour la traçabilité de l'AC.

4. **`frontend/app/templates/profil.html:25-29`, suppression sans confirmation.**
   - Un clic supprime la photo tout de suite. C'est acceptable : l'action se répare en renvoyant une photo, et elle est protégée par CSRF et PRG.
   - Simple remarque d'ergonomie, ne rien changer dans cette évolution.

## Points vérifiés et corrects

- **Exposition et IDOR.** Les trois routes ne prennent que le compte du jeton. `/users/{id}/avatar` n'existe pas : le test vérifie un 404 « Not Found », pas un 405. `test_chaque_compte_ne_voit_que_sa_photo` contrôle à la fois `has_avatar` et le GET.
- **Compte non vérifié.** `CompteCourant` renvoie 403 sur PUT, GET et DELETE. Le test prouve en plus que l'image n'est pas décodée et qu'aucune ligne n'est écrite. Côté client, `CompteNonVerifie` est testé sur les trois appels.
- **Ordre du PUT.** L'ordre est 401 (sans base), puis 415, puis 413, puis le compte. Il est prouvé par `test_aucune_connexion_prise_pendant_la_reception` (aucune connexion empruntée au pool pendant les trois morceaux) et par `test_type_et_taille_refuses_sans_requete_sql`.
- **Cache.** Le backend et le relais frontend envoient `no-store` et `nosniff` sur la photo, et la page `/profil` reste en `no-store`. L'annonce garde `private, no-cache`, comme avant.
- **CSRF.** Les deux POST vérifient le CSRF avant la session et avant tout appel. C'est testé, avec « aucun appel » au backend. Le GET `/profil/photo` n'a pas d'effet de bord.
- **Colonne différée `has_avatar`.**
  - Elle est absente de la requête du compte : `test_has_avatar_differe_et_sans_les_octets` montre une seule requête, sans `user_avatars`, et les octets ne sont jamais chargés.
  - `with_for_update` (`repositories/users.py:55`) ne l'inclut pas.
  - Elle n'est lue que par `UserRead.model_validate` dans `create_user` et `read_current_user`, donc dans la session de la requête. Avec `expire_on_commit=False` et un commit fait dans `get_db` après l'endpoint, aucun chargement paresseux ne se produit hors session.
- **Non-régression d'EVOL-003.**
  - Backend : `photos_communs.py` et `services/photos.py` sont des déplacements à l'identique : mêmes corps fixes, même ordre des `except` (TropVolumineuse, puis Dimensions, puis Invalide, puis Occupé). Aucun test backend des annonces n'a changé.
  - Frontend, `_Cible` : j'ai comparé chaque branche avant et après pour l'annonce.
    - Envoi : identique.
    - Suppression : la garde `in (401, 403, 404) and in cible.refus` donne le même résultat, puisque l'annonce contient les trois statuts.
    - Lecture : un 404 donne toujours INTROUVABLE quand un identifiant est dans le chemin.
  - Les tests frontend d'EVOL-003 n'ont changé que par l'ajout de `has_avatar` dans les profils simulés.
- **Contrat strict du client avatar.** Un 403 autre que « non vérifié », un 404 générique, un 422 et un 500 lèvent `ReponseInattendue`. Un type hors contrat en 200 aussi, et la page renvoie alors 502, testé. `has_avatar` non booléen est refusé.
- **Couches.** Le router ne fait que traduire. Le service n'importe ni SQLAlchemy ni FastAPI, ce que vérifie le test d'architecture existant. Le dépôt fait un UPSERT puis un `flush`, sans `commit`.
- **Base.** Les invariants de la clé primaire, de la FK CASCADE et des trois CHECK sont testés en SQL brut. Le modèle et la migration concordent. L'aller-retour de 0009 est testé, et la perte des photos au retour arrière est signalée dans la migration.
- **Frontend sans règle métier.** Il relaie au plus 2 097 153 octets et le type annoncé, sans le juger. `LimiteCorps` s'applique à toutes les routes, et la borne du relais est testée. Les messages sont propres au profil : aucun texte d'annonce, un code inconnu ou `<script>` n'affiche rien.
- **AC-13.** La photo n'apparaît sur aucune autre page : `test_photo_de_profil_absente_des_autres_pages` le vérifie.
- **AC-8 bis.** Les égalités strictes de FEATURE-001 ont été mises à jour sans être affaiblies : elles restent des comparaisons exactes du corps.

Conclusion : le code est prêt pour la relecture humaine et la fusion manuelle. Les quatre points mineurs sont facultatifs ; je recommande surtout le n° 1, une correction d'une ligne dans la documentation.

---

## Suites données par l'agent

| Point | Suite |
|---|---|
| 1 | **Corrigé :** docstring de `app/schemas/users.py` mise à jour. |
| 2 | **Corrigé :** commentaire dans `app/models/user.py` qui signale `has_avatar`, défini dans `user_avatar.py`. |
| 3 | **Test ajouté :** `test_trop_volumineuse_en_flux_sans_longueur_413`, vert sans changement du code (comportement déjà correct). |
| 4 | **Non retenu** (remarque d'ergonomie, hors périmètre ; action réparable). |
