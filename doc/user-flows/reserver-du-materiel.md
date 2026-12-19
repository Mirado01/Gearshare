# Parcours : réserver du matériel sur un créneau (FEATURE-004)

Fiche : [FEATURE-004](../features/FEATURE-004-reserver-du-materiel.md). Plan : [PLAN-FEATURE-004](../implementation-plans/PLAN-FEATURE-004-reserver-du-materiel.md).

Décisions de l'équipe : créneaux **à la journée**, jours de début et de fin **inclus** ; **confirmation immédiate** ; **pas d'annulation**. Ce document décrit ce que nous avons implémenté et testé sur la branche `feature/reserver-materiel`.

## Parcours nominal (« Trouver et réserver », synthèse du cours, p. 17)

1. **Recherche** : l'étudiant connecté cherche un objet sur `/materiel` (FEATURE-003) et ouvre une annonce.
2. **Consultation** : `/materiel/{id}` affiche l'annonce, les **périodes déjà réservées** à venir (`GET /items/{id}/reservations`) et un formulaire « Réserver » (date de début, date de fin incluse). Depuis EVOL-005, elle affiche aussi les **disponibilités suggérées** (`GET /items/{id}/suggestions`) : les 5 plages libres les plus proches entre aujourd'hui et J+59. Chaque plage est un lien `/materiel/{id}?debut=…&fin=…#reserver` qui préremplit le formulaire avec son premier jour ; l'étudiant ajuste la fin. Les suggestions sont indicatives : la réservation reste vérifiée par l'API (409 si la plage a été prise entre-temps).
3. **Choix du créneau** : il envoie le formulaire, `POST /materiel/{id}/reservations` ; le frontend vérifie le jeton anti-CSRF puis appelle `POST /reservations` avec les dates saisies, telles quelles.
4. **Vérification de disponibilité** : l'API vérifie que l'objet existe, qu'il n'est pas le sien, que le début n'est pas passé (date de Paris), puis enregistre ; la base refuse tout jour commun avec une autre réservation de cet objet.
5. **Confirmation** : 303 vers `/materiel/{id}?reservation=confirmee`, qui affiche « Votre réservation est confirmée. » et la nouvelle période dans la liste.

6. **Notifications (EVOL-002)** : la réservation prévoit, dans la même transaction, un e-mail à l'emprunteur (objet, dates incluses, adresse du propriétaire) et un au propriétaire (objet, dates, adresse de l'emprunteur). Le backend les envoie dans les 10 s environ ; un échec d'envoi ne change rien à la réservation (nouvel essai après 1, 5, 15, 60 min). Aucune notification pour une demande refusée. Décision : [ADR-011](../adr/ADR-011-outbox-notifications.md).

## Erreurs et refus

| Situation | API | Page de l'annonce |
|---|---|---|
| Au moins un jour déjà réservé (même un seul jour commun) | 409 `Créneau déjà réservé` | réaffichée en 409, « Ce créneau chevauche une réservation existante. », dates conservées |
| Jours adjacents (fin d'une réservation la veille du début de l'autre) | 201 | confirmée |
| Son propre objet | 403 | réaffichée en 403, « Vous ne pouvez pas réserver votre propre matériel. » |
| Début passé | 422, corps fixe d'AC-5 | réaffichée en 422, « La date de début doit être aujourd'hui ou ultérieure. » |
| Fin avant début | 422, erreur `loc ["body"]`, `value_error` | réaffichée en 422, « La date de fin doit être identique ou postérieure à la date de début. » |
| Date absente, mal formée ou impossible | 422 | réaffichée en 422, « Veuillez vérifier les dates saisies. » (messages : ADR-009) |
| Objet inexistant | 404 | page 404 |
| Formulaire sans jeton anti-CSRF valide | — (aucun appel) | 403 « Requête refusée » |
| Pas de session, jeton refusé ou expiré | 401 | cookie effacé, 303 `/connexion` |
| Base injoignable | 503 | page 503 |
| Réponse de l'API hors contrat | — | page 502 |

## Matrice d'autorisation

| Action | Anonyme | Étudiant connecté | Propriétaire de l'objet |
|---|---|---|---|
| Voir les périodes réservées d'un objet | 401 | oui (sans l'identité des emprunteurs) | oui |
| Voir les disponibilités suggérées (EVOL-005) | 401 | oui (dates seulement) | oui |
| Réserver | 401 | oui, à son nom (l'emprunteur vient du jeton) | **403** |

## Garanties de la base

Contrainte d'exclusion `excl_reservations_creneau` : `EXCLUDE USING gist (item_id WITH =, daterange(start_date, end_date, '[]') WITH &&)`. Deux réservations du même objet ne peuvent partager aucun jour, **même envoyées au même instant** : la seconde transaction attend la première, puis reçoit 409 (`test_reservations_simultanees_une_seule_reussit`). CHECK `end_date >= start_date`.

## Limites connues

- Pas d'annulation ni de modification (décision de l'équipe) ; pas d'acceptation par le propriétaire.
- Pas de durée maximale ni d'horizon maximal de réservation.
- Le message de confirmation s'affiche aussi pour qui ouvre le lien `?reservation=confirmee` sans avoir réservé (aucune donnée exposée).
- Le formulaire est affiché aussi au propriétaire, qui reçoit alors le refus 403 : le frontend ne connaît pas l'identité du propriétaire et n'en décide pas.
- Les suggestions (EVOL-005) peuvent être périmées entre leur lecture et l'envoi du formulaire : le 409 tranche. Le texte « 60 prochains jours » recopie la fenêtre du backend.
- La recherche (FEATURE-003) n'est pas filtrée par créneau : la disponibilité se voit sur l'annonce et se vérifie à la réservation.
- Notifications (EVOL-002) : livrées « au moins une fois » (doublon possible après une panne au mauvais moment) ; aucune notification pour les réservations antérieures à la migration 0007 ; la page de confirmation n'annonce pas l'e-mail.
- L'API tolère aussi un horodatage Unix ou `AAAA-MM-JJT00:00:00` comme date (pydantic) ; le formulaire envoie toujours `AAAA-MM-JJ`.
