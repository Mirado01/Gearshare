# EVOL-004 — Photo de profil

- **État au 2026-12-19 :** implémentée, testée (AC-1 à AC-13 par pytest, AC-14 par la vérification de bout en bout), revue par le sous-agent `reviewer` (plan et code) et corrigée. **En attente de la validation humaine et de la fusion manuelle.**
- **Statut :** rédigée par l'agent le 2026-12-19, puis implémentée **sans arrêt intermédiaire**, sur autorisation de l'équipe (prompt : [`agent/prompts/2026-12-19-evol-004.md`](../agent/prompts/2026-12-19-evol-004.md)).
  - Règles *(équipe)* : plan des évolutions du 2026-12-18 (« Avatar : ajout, remplacement, suppression, affiché sur le profil seulement ») et prompt du 2026-12-19.
  - Règles *(agent)* : décisions de détail prises par délégation, réversibles, **à relire lors de la validation finale**.
- **Nature :** évolution **facultative** au regard du cahier des charges (§ 2, § 8), retenue par l'équipe. Elle complète FEATURE-001 (gérer son compte).
- **Branche :** `feature/evol-004-photo-profil`, créée depuis `main` `9b5fed4` (EVOL-003 fusionnée).
- **Décisions qui s'appliquent :** ADR-001 (frontend sans règle métier) ; ADR-007 (session, CSRF) ; ADR-009 (messages précis) ; **[ADR-012](../adr/ADR-012-photos-annonces.md)** (contrôle par Pillow, BYTEA, relais par le frontend), réutilisé tel quel et complété par une section « EVOL-004 ».
- **Cours :** séance 5, p. 10-11 (autorisation côté backend, 401/403) ; séance 2, § 2.3 (statuts HTTP) ; séance 6, § 7.4, p. 12 (modèle de fiche).

## 1. Problème et signal

Le profil ne montre qu'un identifiant et une adresse. L'étudiant ne peut pas le personnaliser. L'équipe a retenu cette évolution le 2026-12-18 ; nous ne disposons d'aucune mesure d'usage.

## 2. Hypothèse et métrique

Hypothèse : un profil personnalisable rend le compte plus familier. Métrique indicative, sans instrumentation dans le MVP : part des comptes avec une photo.

## 3. Utilisateurs

Tout étudiant connecté et vérifié, pour **son propre** profil uniquement. Aucune page de profil d'un autre étudiant n'existe dans le MVP (FEATURE-001 : `GET /users/me` seulement).

## 4. User stories et critères d'acceptation

**US :** en tant qu'étudiant connecté, je veux ajouter, remplacer ou supprimer ma photo de profil et la voir sur mon profil, pour personnaliser mon compte.

### API (backend)

- **AC-1 — Ajout.** Given un compte vérifié, When `PUT /users/me/avatar` avec une image JPEG, PNG ou WebP valide de 2 Mo au plus, Then 204, et `GET /users/me` renvoie `has_avatar: true`.
- **AC-2 — Remplacement.** Given une photo existante, When un nouveau `PUT`, Then 204 et seule la nouvelle photo existe.
- **AC-3 — Contenu réellement vérifié.** Les mêmes règles qu'EVOL-003 (AC-3 à AC-7), par le **même** module `app/images.py` :
  - contenu illisible, ou d'un format autre que les trois → 422 `Image illisible ou format non accepté` ;
  - type annoncé autre que les trois → 415 ;
  - plus de 2 097 152 octets → 413 ;
  - dimensions hors limites (10 000 px de côté ; 40 Mpx en JPEG, 16 Mpx en PNG et WebP) → 422 `Dimensions de l'image non acceptées`, sans décodage des pixels ;
  - métadonnées EXIF/GPS retirées, orientation appliquée, réduction à 1 600 px ;
  - 503 `Service occupé…` si le décodage attend plus de 10 s.
- **AC-4 — Autorisation.** Toutes les routes sont en `/users/me/avatar` : le compte est **toujours** celui du jeton, et aucun identifiant ne vient du client.
  - Sans jeton ou avec un jeton invalide : 401.
  - Compte non vérifié : 403 `Adresse e-mail non vérifiée` (EVOL-001), sans ligne écrite ni décodage [revue, I3].
  - Aucune route ne permet de lire, de modifier ou de supprimer la photo d'un autre compte : la seule tentative possible est une URL `/users/{id}/avatar`, qui donne 404 (route inexistante).
- **AC-5 — Lecture.** `GET /users/me/avatar` : 200, octets ré-encodés, `Content-Type` réel, `Cache-Control: no-store` (donnée personnelle, comme la page `/profil`) [revue, I5], `X-Content-Type-Options: nosniff` ; 404 `Photo introuvable` sans photo ; 401 sans jeton.
- **AC-6 — Suppression.** `DELETE /users/me/avatar` : 204, `has_avatar: false` ; 404 `Photo introuvable` s'il n'y en a pas.
- **AC-7 — Aucune connexion à la base pendant la réception du corps.** Même ordre qu'EVOL-003 : 401 (jeton, sans base), puis 415 et 413, puis lecture du compte, puis décodage (422). Le test est le même qu'EVOL-003 (pool relevé pendant la réception). Conséquence assumée, comme pour EVOL-003 : un compte non vérifié reçoit 415 ou 413 avant son 403, et peut envoyer jusqu'à 2 Mo avant d'être refusé [revue, I3].
- **AC-8 — Base.** Une photo au plus par compte (clé primaire `user_id`), supprimée avec le compte (CASCADE). Mêmes CHECK que `item_photos`. Migration 0009 réversible (le retour arrière perd les photos de profil : signalé). `has_avatar` est calculé sans charger les octets, et seulement quand il est lu (colonne différée) [revue, m1].
- **AC-8 bis — Contrat de `UserRead`** [revue, I4] : `POST /users` (201) et `GET /users/me` gagnent le seul champ `has_avatar` (booléen). Les tests d'égalité stricte de FEATURE-001 sont mis à jour en conséquence, sans être affaiblis.

### Site (frontend)

- **AC-9 — Page du profil.** `/profil` affiche `<img src="/profil/photo">` si `has_avatar`, sinon l'image par défaut `/static/avatar-par-defaut.svg`. Elle propose un formulaire « Ajouter / remplacer la photo » (multipart, CSRF) et, s'il y a une photo, « Supprimer la photo ».
- **AC-10 — Relais.** `GET /profil/photo` relaie `GET /users/me/avatar` avec le jeton de la session.
  - Seuls les trois types d'image sont relayés (sinon page 502), avec `Cache-Control: no-store` et `nosniff` [revue, I5].
  - 404 donne la page 404 ; sans session : redirection vers `/connexion`.
- **AC-11 — Changer ou supprimer.** `POST /profil/photo` et `POST /profil/photo/suppression`, avec jeton anti-CSRF exigé (403 sinon, sans appel).
  - PRG vers `/profil?photo=ajoutee|supprimee`, ou `?photo=<motif>` en cas de refus (`trop_volumineuse`, `format_refuse`, `illisible`, `dimensions`, `photo_introuvable`, `aucune`).
  - Messages communs avec EVOL-003 pour les refus de l'image ; messages propres au profil pour `ajoutee`, `supprimee` et `photo_introuvable` (« Vous n'avez pas de photo de profil. ») ; aucun code `pas_proprietaire` sur le profil ; un code inconnu n'affiche rien [revue, I2].
- **AC-12 — Aucune règle métier dans le frontend.** Le frontend relaie le type annoncé et au plus 2 097 153 octets ; la borne de réception `LimiteCorps` (2 Mo + 64 Kio) s'applique aussi. L'aperçu local (`apercu-photo.js`) est réutilisé.
- **AC-13 — Affichage limité au profil.** La photo n'apparaît ni dans les annonces, ni dans la recherche, ni dans les avis, ni dans l'historique. `ItemRead` et les avis restent inchangés. Vérifié explicitement : les pages d'annonce, de recherche et d'historique ne contiennent pas `/profil/photo` [revue, m4].

### Vérification de bout en bout

- **AC-14** (pile isolée) :
  - photo avec EXIF GPS ajoutée par le site : elle est affichée sur le profil et ne contient plus aucune métadonnée ;
  - fichier texte renommé `.jpg` : refusé avec un message ;
  - suppression : l'image par défaut s'affiche ;
  - un autre étudiant connecté voit sa propre image par défaut, jamais la photo du premier ;
  - annonce et avis sans photo de profil.

## 5. Hors périmètre

- Affichage de la photo d'un autre étudiant (annonces, avis, historique) : à décider plus tard.
- Recadrage, plusieurs photos, modération.

## 6. Évaluation technique

- **Réutilisation sans duplication** *(agent)* : `app/images.py`, `app/limites_photo.py`, la dépendance de lecture bornée du corps, `JetonValide`, `LimiteCorps`, l'aperçu JS et les messages de la photo. Les éléments propres à EVOL-003 qui doivent servir aux deux sont déplacés dans des modules partagés, sans changement de comportement :
  - backend : `corps_de_la_photo` et les corps d'erreur passent dans `app/routers/photos.py` ; la traduction des exceptions d'image passe dans `app/services/photos.py` ;
  - frontend : les messages, la borne de relais et le test « fichier choisi » passent dans `app/photos.py` ;
  - le client `api_client` factorise l'envoi, la suppression et la lecture d'une image par chemin.
- **Risques :**
  - R1 : mémoire, identique à EVOL-003. Le sémaphore est **partagé** par les deux usages, donc deux décodages au plus pour tout le backend : pas de pire cas supplémentaire.
  - R2 : régression d'EVOL-003 par le déplacement de code. Les tests d'EVOL-003 restent inchangés et doivent passer.
  - R3 : `lire_profil` du frontend lit désormais `has_avatar` (contrat strict) ; les profils simulés des tests existants doivent l'inclure. Côté backend, `test_api_profil.py` (égalité stricte de `UserRead`) est mis à jour [revue, I4].

## 7. Options et compromis (tranchés par l'agent, par délégation)

- **7.1 Stockage.** Table dédiée `user_avatars`, sur le modèle de `item_photos` *(retenue)*, plutôt qu'une table `images` commune (proposition non arbitrée du 2026-12-18). C'est la cohérence avec EVOL-003 : pas de migration des photos existantes, pas d'orphelins. Coût : deux tables de même forme.
- **7.2 URL.** `/users/me/avatar` *(retenue)* plutôt que `/users/{id}/avatar` : aucun identifiant fourni par le client, donc pas d'IDOR possible, et c'est cohérent avec `GET /users/me` (FEATURE-001). Lecture réservée au titulaire, puisque seul le profil l'affiche.
- **7.3 Présence de la photo.** `has_avatar` dans `UserRead` (EXISTS corrélé, comme `has_photo`), plutôt qu'un appel de plus. La photo de profil est un élément du compte. La colonne est **différée** [revue, m1] : l'EXISTS n'est exécuté que lorsque `UserRead` la lit (`POST /users`, `GET /users/me`), et non à chaque route protégée.
- **7.4 Profil transmis au gabarit.** FEATURE-001 (étape 6) limitait le gabarit du profil à l'identifiant et à l'e-mail. Nous y ajoutons le seul booléen `a_une_photo`, nécessaire à l'affichage validé ; aucune autre donnée.

## 8. MVP

AC-1 à AC-14.

## 9. Questions ouvertes

Aucune bloquante. À trancher plus tard : afficher la photo de l'auteur dans les avis et les annonces (hors périmètre, décision de l'équipe).
