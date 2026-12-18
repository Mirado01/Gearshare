# Revue de la PR FEATURE-006 — Laisser un avis après un emprunt

- **Date :** 2026-12-18.
- **Objet :** diff complet `main...feature/laisser-un-avis` (jusqu'à `b81d51d`), suppressions comprises.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule, une passe. **Ce n'est pas une review par un pair.** La relecture humaine et la validation finale restent à faire par l'équipe. Les suites ont été décidées par l'agent, par délégation (demande de l'équipe du 2026-12-18).

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau ; le texte est inchangé._

Revue du diff `main...feature/laisser-un-avis` (FEATURE-006), relu en entier, suppressions comprises. Je n'ai lancé aucune suite de tests. Le seul code exécuté est une vérification locale du comportement de Pydantic, hors du dépôt et sans conteneur.

**Verdict :** le diff est sain sur l'essentiel. Je n'ai trouvé aucun problème critique. Deux points importants sont à corriger avant la PR, plus quelques points mineurs.

Ce qui tient, vérifié dans le code :
- **Couches :** les règles métier restent dans le service. Il n'y a aucun SQL dans les routers. Le frontend ne fait que suivre `can_review` et `has_review`.
- **Auteur et objet :** ils sont déduits de la réservation (D5). Le champ `extra="forbid"` est présent et testé.
- **Ordre des contrôles :** 404, puis 403, puis 409.
- **Unicité :** elle est tranchée par la base, sans lecture préalable, avec un point de sauvegarde. Seule la contrainte `uq_reviews_reservation_id` est traduite en 409, et c'est testé.
- **Transactions :** aucun `commit()` dans `app/`.
- **Requêtes :** pas de N+1, avec un test de requête unique pour l'historique et pour les avis.
- **Migration 0005 :** elle concorde avec le modèle, y compris le texte exact des CHECK, et l'aller-retour est testé.
- **Données invalides :** le caractère NUL est refusé et le commentaire est rogné avant la mesure.
- **Avis publics :** ils ne portent aucune identité.
- **XSS :** l'auto-échappement est actif et testé sur le commentaire et sur la saisie réaffichée.
- **Arrondi :** il est vraiment « moitié vers le haut ». Le cas 4, 4, 4, 5 donne bien 4.3 avec `Decimal`, alors que `round()` donnerait 4.2.
- **Non-régression :** les tests de FEATURE-004 et FEATURE-005 ont été adaptés pour l'appel supplémentaire à `/items/5/reviews` et les nouveaux indicateurs.

### Critique

Aucun.

### Important

**I1 — `reservation_id` accepte des valeurs non entières, ce qui contredit AC-5.**
- **Où :** `backend/app/schemas/reviews.py:19`, avec `IdentifiantReservation` qui vient de `schemas/reservations.py:14`, en mode souple.
- **Constat :** AC-5 demande un refus en 422 pour un `reservation_id` « non entier ». En mode souple, Pydantic accepte `"5"` (converti en 5), `5.0` (en 5) et `true` (en 1). Je l'ai vérifié avec Pydantic v2 en local. Le test `test_deposer_avis_donnees_invalides_422` ne couvre que `"un"`. Il n'y a pas de faille, puisque l'autorisation reste vérifiée, mais l'AC n'est pas tenu et l'écart n'est pas testé.
- **Correction :** dans `schemas/reviews.py`, déclarer `IdentifiantReservation = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]` en local, sans toucher `ReservationCreate`. Ajouter ensuite les cas `"5"`, `5.0` et `true` au paramétrage du test 422.

**I2 — Une réponse hors contrat sur les avis peut donner une erreur 500 au frontend.**
- **Où :** `frontend/app/api_client.py:497-513` (`lire_avis`) et `frontend/app/templates/materiel.html:22`.
- **Constat :**
  - `lire_avis` contrôle la cohérence entre `count` et la longueur de la liste, mais pas entre `count` et `average`.
  - Si le corps reçu est `{"count": 1, "average": null, "reviews": [ ... 1 avis ... ]}`, la fonction l'accepte.
  - Le gabarit exécute alors `"%.1f"|format(None)`, ce qui lève une TypeError et donc une 500, au lieu de la page 502 prévue par AC-15.
  - Le test `hors_contrat` de `test_annonce_lecture_avis_erreurs` ne couvre que le cas où le nombre ne correspond pas à la liste.
- **Correction :** dans `lire_avis`, considérer comme hors contrat le cas `(nombre == 0) != (moyenne is None)`, et ajouter ce cas au test paramétré du client.

### Mineur

**m1 — Le départage par `id` décroissant (AC-7) n'est jamais exercé.**
- **Où :** `backend/tests/test_reviews_service.py`, test `test_avis_de_l_objet_seulement_les_siens_et_ordonnes`.
- **Constat :** le commentaire du test parle d'une « date égale dans la transaction », mais `_deposer` fait un commit après chaque avis. Les `created_at` diffèrent donc, et la règle « à date égale, `id` décroissant » n'est jamais testée.
- **Correction :** déposer deux avis dans la même transaction, sans commit entre les deux (`now()` renvoie alors la même valeur), puis vérifier l'ordre des `id`.

**m2 — Le helper de test recopie la formule de l'implémentation.**
- **Où :** `backend/tests/test_api_historique.py:94-98`, helper `_emprunt`.
- **Constat :** il calcule `can_review: statut == "terminee" and not has_review`, soit exactement la formule du service. C'est un test qui reproduit l'implémentation.
- **Correction :** passer `can_review` explicitement, comme valeur attendue écrite en dur. `test_emprunts_indicateurs_d_avis` le fait déjà correctement.

**m3 — Le test `test_prets_inchanges` passerait même si l'avis n'était pas créé.**
- **Où :** `backend/tests/test_api_historique.py:51`.
- **Constat :** le `POST /reviews` du « Given » n'est pas vérifié. Si le dépôt échouait, le test passerait quand même, puisque les prêts n'ont de toute façon aucun indicateur.
- **Correction :** ajouter `assert ... .status_code == 201`.

**m4 — Les envois simultanés annoncés par AC-4 ne sont pas testés.**
- **Constat :** AC-4 annonce « y compris pour deux envois simultanés ». C'est couvert indirectement par le test de la contrainte UNIQUE en base et par l'absence de lecture préalable, mais aucun test ne lance deux sessions concurrentes.
- **Correction :** soit écrire ce test (deux sessions ; la seconde se bloque sur l'index puis reçoit `AvisDejaDepose` après le commit de la première), soit indiquer dans la fiche que la garantie repose sur la contrainte en base et sur le test de la table.

**m5 — Import inutilisé.**
- **Où :** `frontend/app/pages_historique.py:10`.
- **Constat :** `import re` n'est pas utilisé.
- **Correction :** le supprimer.

**m6 — Choix des indicateurs selon un nom de champ.**
- **Où :** `frontend/app/api_client.py:384-386`.
- **Constat :** le code décide de lire les indicateurs d'avis via `champ_contact == "owner_email"`. Ce couplage par une chaîne est fragile.
- **Correction :** ajouter un paramètre explicite (par exemple `avec_avis: bool`) à `_lire_historique` et `_entree`.

**m7 — Typage affaibli et dispatch par `isinstance`.**
- **Où :** `backend/app/repositories/reservations.py:78` (`_lignes(..., type_ligne=...) -> list`) et `backend/app/services/reservations.py:91-99` (`_entree` avec `isinstance`, puis `_historique -> list`).
- **Constat :** le typage de retour est perdu, et le service fait le tri entre emprunt et prêt par `isinstance`. Ce n'est pas un bug.
- **Correction :** construire les `EntreeEmprunt` dans `emprunts()` et garder `_historique` générique, par exemple avec un `TypeVar`.

**m8 — Import croisé d'un nom privé.**
- **Où :** `frontend/app/pages_historique.py:21`.
- **Constat :** le module importe `_IDENTIFIANT` et `_introuvable`, qui sont privés à `pages_materiel`.
- **Correction :** les déplacer dans un module commun, ou les rendre publics.

**m9 — Les avis sont lus sur la page de l'annonce même après un refus de réservation.**
- **Où :** `frontend/app/pages_materiel.py:151`.
- **Constat :** après un 409 ou un 422 de `POST /reservations`, la page rejoue aussi la lecture des avis. C'est cohérent, mais une erreur sur les avis (401, 503) masque alors le message de refus de la réservation. Le comportement est acceptable, mais il n'est pas documenté dans la fiche.
- **Correction :** l'indiquer dans la fiche, en limite assumée.

**m10 — Le journal n'est pas à jour.**
- **Constat :** `doc/agent/journal.md` est absent du diff, alors que CLAUDE.md impose une entrée par demande significative.
- **Correction :** l'ajouter avant la PR, avec les sorties réelles des tests.

### AC sans test

Aucun AC n'est totalement sans test. Trois couvertures sont partielles :
- **AC-5 :** `reservation_id` non entier (voir I1).
- **AC-7 :** départage par `id` (voir m1).
- **AC-4 :** envois simultanés (voir m4).

Fichiers concernés :
- /home/mirado/Projets/GearShare/backend/app/schemas/reviews.py
- /home/mirado/Projets/GearShare/frontend/app/api_client.py
- /home/mirado/Projets/GearShare/frontend/app/templates/materiel.html
- /home/mirado/Projets/GearShare/backend/tests/test_api_reviews.py
- /home/mirado/Projets/GearShare/backend/tests/test_reviews_service.py
- /home/mirado/Projets/GearShare/backend/tests/test_api_historique.py
- /home/mirado/Projets/GearShare/frontend/app/pages_historique.py

## Suites données (décidées par l'agent, par délégation)

| Remarque | Suite | Où |
|---|---|---|
| I1 | **Corrigé.** Tests rouges d'abord (`3 failed, 49 passed` : `"5"`, `5.0`, `true`), puis `IdentifiantReservation` strict, local au schéma des avis ; `52 passed`. | `db81044` |
| I2 | **Corrigé.** Tests rouges d'abord (`2 failed, 36 passed` : moyenne absente avec avis, moyenne sans avis), puis contrôle `(nombre == 0) != (moyenne is None)` → hors contrat ; `38 passed`. | `63a3b82` |
| m1 | **Corrigé.** `test_avis_de_meme_date_par_id_decroissant` : deux avis dans une transaction, `created_at` égal vérifié, ordre par `id`. | commit `test(f6)` |
| m2 | **Corrigé.** `can_review` attendu écrit en dur dans `_emprunt`. | idem |
| m3 | **Corrigé.** `status_code == 201` vérifié dans le « Given ». | idem |
| m4 | **Écarté comme test, documenté.** La garantie repose sur l'UNIQUE en base (`test_second_avis_meme_reservation_refuse`) et sur l'absence de lecture préalable (`test_second_avis_refuse_premier_inchange`) ; écrit dans la fiche (limites). Coût d'un test concurrent jugé élevé pour un mécanisme déjà prouvé en base. | fiche § 7 |
| m5 | **Corrigé.** Import supprimé. | commit `test(f6)` |
| m6, m7, m8 | **Écartés** : refactorisations secondaires, sans bug (consigne de l'équipe : éviter les refactorisations secondaires). Notés comme dette dans la fiche. | fiche § 7 |
| m9 | **Documenté** comme limite assumée. | fiche § 7 |
| m10 | **Fait** à la fin de la feature (entrée du 2026-12-18). | journal |
