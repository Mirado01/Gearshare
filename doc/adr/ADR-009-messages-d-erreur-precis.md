# ADR-009 — Messages d'erreur précis à partir des erreurs structurées de l'API

- **Date :** 2026-12-18
- **Statut :** **accepté le 2026-12-18 par l'équipe** (voir « Validation de l'équipe » en fin de document). La demande (messages précis, exemples de textes) vient de l'équipe ; le **mécanisme** est une proposition de l'agent, implémentée sur la branche `feature/messages-et-navigation`, puis validée.
- **Décisions révisées :** plan de FEATURE-001, T4 (422 « ni `input` ni `ctx` ») et T10 (« message générique fixe par statut, aucune règle de l'API recopiée ») ; FEATURE-001 AC-11 et FEATURE-004 AC-12 (textes des messages). Les plans ne sont pas réécrits : ils sont historiques et renvoient ici.
- **Décisions inchangées :** FEATURE-004 AC-5 (corps fixe du 422 « passé ») ; FEATURE-001 AC-3 (le 422 ne contient ni le mot de passe ni le corps envoyé) ; limite I6 de FEATURE-001 (le 409 révèle qu'une adresse a un compte).

## Contexte

Après un refus, le frontend affichait un message générique par statut : « Données invalides : vérifiez les champs du formulaire. » pour un mot de passe trop court, ou « Dates invalides » pour quatre causes différentes. L'équipe demande des messages précis, adaptés aux règles **existantes** du backend, sans nouvelle règle, sans détail technique ni information sensible. Le frontend ne doit contenir aucune règle métier (CLAUDE.md).

Ce que l'API renvoyait déjà :
- un 422 de validation : une liste d'erreurs `{loc, type, msg}`, avec un `type` stable de pydantic (`string_too_short`, `value_error`…) mais sans la borne ;
- un 422 « passé » : un corps fixe (AC-5) ;
- les statuts 403 et 409, chacun propre à une cause.

## Options

- **(a) Bornes de longueur dans le 422, retenue.** Chaque erreur peut porter `ctx` réduit à `min_length` et `max_length` entiers. Le frontend lit le champ, le type et la borne, et construit « Le mot de passe doit contenir au moins 8 caractères. » sans connaître le 8.
  - Ajout compatible : les clés existantes ne changent pas.
  - Ces bornes figurent déjà dans `/openapi.json`.
- **(b) Codes d'erreur maison pour toutes les erreurs métier** (`{"detail": …, "code": "date_passee"}`). Plus explicite, mais cela modifie le corps figé par FEATURE-004 AC-5 et les réponses de toutes les routes : plus large que la demande.
- **(c) Le frontend recopie les bornes (8, 128).** C'est le plus simple, mais la règle serait dupliquée et pourrait diverger. Ce serait contraire à CLAUDE.md : à rejeter.

## Décision

- **Backend.** Option (a). `errors.py` ajoute `ctx` réduit aux seules bornes de longueur entières. Aucune autre clé de `ctx` n'est jamais renvoyée (motif, valeur, objet d'erreur), ni la saisie. Toutes les routes sont concernées : titre, description, commentaire et mot-clé de recherche ont aussi leur borne exposée. C'est sans risque, et le frontend ne s'en sert pas aujourd'hui.
- **Frontend (inscription).** Message choisi d'après le champ (dernier élément de `loc`) et le `type` ; la borne vient de l'API. Le `msg` de l'API, technique et en anglais, n'est jamais réaffiché. Une erreur non reconnue donne l'ancien message général.
- **Frontend (réservation).**
  - 409 → « Ce créneau chevauche une réservation existante. »
  - 403 → « Vous ne pouvez pas réserver votre propre matériel. »
  - 422 au corps **exactement égal** à celui d'AC-5 → « La date de début doit être aujourd'hui ou ultérieure. »
  - 422 dont une erreur a `loc ["body"]` et le type `value_error` → « La date de fin doit être identique ou postérieure à la date de début. ». Ce contrat est figé par `test_reserver_fin_avant_debut_seule_erreur_du_modele_entier`.
  - Tout autre 422 → « Veuillez vérifier les dates saisies. »
- **Frontend (doublon).** 409 → « Cette adresse e-mail possède déjà un compte. »

## Conséquences et compromis

- Le frontend ne juge toujours rien : il choisit un texte selon les codes reçus. Il reste un client robuste : un corps mal formé donne le message général, jamais une erreur.
- Deux messages de réservation **énoncent** la règle en clair (« aujourd'hui ou ultérieure », « identique ou postérieure »). Aucune décision n'est prise par le frontend, mais si la règle change, ces textes devront changer aussi.
- La reconnaissance du 422 « passé » repose sur l'égalité exacte avec le corps d'AC-5. Si ce texte change, le frontend affiche « Veuillez vérifier les dates saisies. » sans planter. Des renvois croisés sont écrits dans le code des deux côtés.
- Le message du 409 rend plus explicite une information déjà donnée : une adresse possède un compte. C'est la limite I6 de FEATURE-001, déjà acceptée.
- La connexion et la publication gardent leurs messages actuels : hors de la demande.

## Validation de l'équipe (2026-12-18)

L'équipe a validé l'ADR et les cinq points qui lui étaient soumis :

1. **Mécanisme accepté** : bornes de longueur dans le 422, message choisi par le frontend d'après les codes de l'API.
2. **Bornes renvoyées par toutes les routes** : accepté.
3. **Messages explicites de réservation** : validés, y compris les deux textes qui énoncent la règle de dates.
4. **Reconnaissance du 422 « passé » par égalité exacte** avec le corps d'AC-5 : acceptée **provisoirement**, avec le message de secours prévu (« Veuillez vérifier les dates saisies. ») si ce corps change. Un code d'erreur stable (option b) reste une évolution possible, non demandée à ce jour.
5. **Navigation** : « Mon profil » est le point d'entrée unique du compte ; l'accueil n'a plus de lien direct vers l'inscription. Validé.
