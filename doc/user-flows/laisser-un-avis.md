# Parcours — Laisser un avis après un emprunt (FEATURE-006)

Fiche : [FEATURE-006](../features/FEATURE-006-laisser-un-avis.md). Parcours du cours, « Effectuer un emprunt et donner un avis » : « Suivi du prêt → clôture selon le processus retenu → dépôt d'un avis → consultation de l'évaluation » (synthèse, p. 17). Dans GearShare, la « clôture » est le statut **Terminée** de l'historique (FEATURE-005, D2) : la date de fin est passée (date de Paris).

## Déposer un avis (emprunteur)

1. L'étudiant ouvre « Mon historique » (`GET /historique`). Le frontend lit `GET /users/me/borrowings`, qui indique pour chaque emprunt `has_review` et `can_review`.
2. Sous un emprunt terminé et sans avis (`can_review`), un formulaire « Laisser un avis » propose une note de 1 à 5 et un commentaire facultatif. Un emprunt qui a déjà un avis affiche « Avis déposé ». Les autres emprunts et la partie « Mes prêts » n'affichent rien.
3. L'envoi (`POST /historique/emprunts/{id}/avis`, jeton anti-CSRF) appelle `POST /reviews` `{"reservation_id", "rating", "comment"}` avec le jeton. L'auteur est le titulaire du jeton ; l'objet est celui de la réservation.
4. Succès : redirection vers `/historique?avis=depose`, message « Merci : votre avis est enregistré. », la ligne affiche « Avis déposé ».

## Consulter les avis (tout étudiant connecté)

Sur la page de l'annonce `/materiel/{id}`, la partie « Avis » (lue par `GET /items/{id}/reviews`) affiche « Note moyenne : 4,5 / 5 (2 avis) », puis chaque avis : note, date du dépôt (heure de Paris) et commentaire. Sans avis : « Aucun avis pour le moment. ». **Aucune identité** n'est affichée.

## Règles (API)

| Situation | Réponse de l'API | Page |
|---|---|---|
| Emprunteur, emprunt terminé, pas encore d'avis | 201 | 303 → message de confirmation |
| Propriétaire de l'objet ou tiers | 403 | historique en 403, « Vous ne pouvez évaluer que vos propres emprunts. » |
| Emprunt en cours (y compris s'il finit aujourd'hui) ou à venir | 409 | historique en 409, message « Impossible de déposer cet avis … » |
| Avis déjà déposé pour cet emprunt | 409 (UNIQUE en base) | idem |
| Note absente ou hors de 1 à 5 ; commentaire vide, de plus de 1 000 caractères ou avec NUL | 422 | historique en 422, saisie conservée dans le formulaire concerné |
| Réservation inexistante | 404 | page 404 |
| Pas de session / session refusée | 401 | 303 `/connexion` (cookie effacé si refusé) |
| API ou base indisponible | 503 | page 503 |
| Réponse hors contrat | — | page 502 |

Un avis est **définitif** : ni modification ni suppression (D4). Deux emprunts du même objet donnent droit à deux avis.

## Limites (MVP)

- Le propriétaire peut déduire l'auteur d'un avis, puisqu'il voit l'e-mail et les dates de ses emprunteurs (« Mes prêts ») ; l'auteur reste anonyme pour les autres étudiants.
- Pas de délai maximal pour déposer un avis, pas de modération ni de réponse du propriétaire.
