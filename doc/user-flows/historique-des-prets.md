# Parcours — Consulter son historique de prêts (FEATURE-005)

Fiche : [FEATURE-005](../features/FEATURE-005-historique-des-prets.md). Parcours du cours, « Gérer son compte » : « … → profil → historique et actions autorisées » (synthèse, p. 17).

## Parcours nominal

1. L'étudiant connecté clique sur « Mon historique » dans la navigation (`GET /historique`).
2. Le frontend lit `GET /users/me/borrowings`, puis `GET /users/me/loans`, avec son jeton.
3. La page affiche deux parties :
   - **Mes emprunts** : les réservations qu'il a faites, avec l'e-mail du propriétaire ;
   - **Mes prêts** : les réservations faites sur ses objets, avec l'e-mail de l'emprunteur.

   Chaque ligne donne le titre de l'objet (lien vers l'annonce), « du JJ/MM/AAAA au JJ/MM/AAAA » et le statut.
4. **Ordre** (D5) : réservations en cours, puis à venir (de la plus proche à la plus lointaine), puis terminées (de la plus récente à la plus ancienne).

## Statuts (D2)

Les statuts sont calculés par l'API à partir des dates. « Aujourd'hui » est la date de Paris, et les jours de début et de fin sont inclus.

| Statut | Condition |
|---|---|
| À venir | le début est après aujourd'hui |
| En cours | début ≤ aujourd'hui ≤ fin |
| Terminée | la fin est avant aujourd'hui |

Il n'existe ni annulation ni confirmation de retour. « Terminée » signifie donc que la période est passée.

## Erreurs

| Situation | Résultat |
|---|---|
| Aucun emprunt ou aucun prêt | « Vous n'avez encore rien emprunté. » ou « Aucune réservation sur vos objets. » (200) |
| Pas de session, ou cookie mal formé | 303 vers `/connexion` (pour un cookie mal formé, il est effacé) |
| Session refusée par l'API (401) | cookie effacé, 303 vers `/connexion` |
| API ou base indisponible | page 503 |
| Réponse hors contrat (statut inconnu, corps invalide) | page 502 |

## Autorisation

| Qui | Voit |
|---|---|
| Emprunteur | ses réservations, avec l'e-mail du propriétaire |
| Propriétaire | les réservations de ses objets, avec l'e-mail de l'emprunteur |
| Tout autre étudiant | rien de cette réservation (et les périodes anonymes sur l'annonce, FEATURE-004) |
| Non connecté | 401 (API) ou connexion (frontend) |

Les routes n'ont aucun paramètre d'utilisateur : le compte est toujours le titulaire du jeton. Aucun identifiant de compte n'est exposé.

## Limites (MVP)

- **Pas de pagination** (D6). Le volume d'un étudiant reste faible.
- **Pas de filtre ni de tri au choix.**
- **« Terminée » se déduit des dates :** il n'y a pas de clôture explicite d'un prêt (D2).

## Avis (FEATURE-006)

Depuis FEATURE-006, chaque emprunt porte deux indicateurs calculés par l'API (`has_review`, `can_review`) : la page propose le formulaire d'avis ou affiche « Avis déposé ». Parcours : [laisser-un-avis.md](laisser-un-avis.md). Les prêts sont inchangés.
