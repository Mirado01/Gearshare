# ADR-015 — Révocation des jetons par version de compte (EVOL-006)

- **Date :** 2026-12-20
- **Statut :** **proposé par l'agent, non validé par l'équipe.** C'est une décision de sécurité structurante : elle révise une limite acceptée dans l'ADR-005 (« pas de révocation de jeton »). Aucune revue du `reviewer`.
- **Portée :** backend (colonne `users.token_version`, migration 0011, `app/security/tokens.py`, `app/dependencies.py`, route `PUT /users/me/password`) et frontend (page de changement). Aucun changement pour les jetons déjà émis.
- **Décisions liées :** ADR-005 (JWT sans état : **cette décision en révise un point précis**, voir ci-dessous), ADR-014 (le compteur d'essais est réutilisé), ADR-007 (le cookie de session est remplacé après le changement).
- **Cours :** séance 5, § 6.3, p. 10 (un JWT signé n'est pas chiffré, il expire ; la révocation est le point faible des JWT sans état).

## Contexte et problème

L'ADR-005 a accepté qu'un jeton reste valide jusqu'à son expiration, sans révocation. Conséquences constatées dans le code et la documentation (`pages_comptes.deconnexion`, `user-flows/gerer-son-compte.md`, constat C-3 de [`securite.md`](../securite.md)) : un jeton copié ou volé reste utilisable 30 minutes même si son propriétaire se déconnecte, et il n'existe **aucun moyen de changer de mot de passe**. Un étudiant dont le mot de passe a fuité n'a donc aucune action possible.

## Options envisagées

- **(a) Ne rien changer.** Aucun risque ; le problème reste entier.
- **(b) Liste noire de jetons** (table des jetons révoqués). Révocation précise, mais une table qui grossit, une lecture à chaque requête, et l'obligation de nettoyer les jetons expirés.
- **(c) Version de compte** : une colonne `token_version` ; chaque jeton porte la version à son émission ; un changement de mot de passe l'augmente. Tout jeton plus ancien est refusé. Une seule colonne, aucune table, la ligne du compte est déjà lue à chaque requête protégée.
- **(d) Horodatage `password_changed_at`** comparé à `iat`. `iat` n'a qu'une précision d'une seconde : un jeton émis dans la même seconde que le changement serait ambigu.
- **(e) Jetons très courts avec rafraîchissement.** Réduit la fenêtre sans la fermer ; ajoute un mécanisme de rafraîchissement entier.

## Décision (proposée)

Option **(c)**.

- `users.token_version` : entier NOT NULL, défaut 0, CHECK `>= 0` (invariant en base).
- Le jeton porte le claim `tv` **uniquement si la version est > 0**. Un jeton sans `tv` vaut version 0. Raison : tous les jetons déjà émis, et tous les tests existants qui comptaient les claims (`sub`, `iat`, `exp`), restent valables sans modification. Un `tv` qui n'est pas un entier ≥ 0 (booléen, texte, négatif) rend le jeton invalide.
- `get_current_user` refuse (401, même corps qu'avant) un jeton dont la version diffère de celle du compte. La comparaison est une **égalité** : un jeton « du futur » est refusé aussi.
- `PUT /users/me/password` (corps `current_password`, `new_password`) :
  - exige le mot de passe **actuel** (un jeton volé ne suffit pas à prendre le compte) ;
  - une erreur sur le mot de passe actuel **compte comme un échec de connexion** (même compteur, mêmes seuils, ADR-014) : sinon la route servirait à deviner le mot de passe sans limite ;
  - le nouveau mot de passe suit la règle de l'inscription (8 à 128 caractères) et doit différer de l'actuel ;
  - succès : nouveau haché argon2id et `token_version + 1` dans la même écriture (incrément fait par la base), compteur d'échecs supprimé, **nouveau jeton renvoyé** (200) ; tous les anciens, y compris celui de la requête, sont refusés ensuite ;
  - refus renvoyés, jamais levés (une exception annulerait l'échec compté).
- Frontend : page `/profil/mot-de-passe` (CSRF, PRG) ; le nouveau jeton remplace le cookie de session, le jeton anti-CSRF est renouvelé. Le frontend ne vérifie aucune règle.

## Ce que cette décision révise de l'ADR-005

La phrase « pas de révocation » reste vraie **pour la déconnexion** : se déconnecter n'efface que le cookie, et un jeton copié avant reste valable jusqu'à son expiration. Seul le **changement de mot de passe** révoque désormais. Étendre la révocation à la déconnexion (« me déconnecter partout ») serait une décision à part : elle coûterait un appel à l'API et une écriture à chaque déconnexion.

## Compromis et conséquences

- **Le jeton n'est plus entièrement « sans état »** : la version est comparée à la base à chaque requête. La ligne du compte était déjà lue, donc aucune requête supplémentaire.
- **Tout ou rien :** le changement déconnecte tous les appareils, y compris ceux de l'utilisateur légitime ; il se reconnecte avec le nouveau mot de passe. C'est voulu.
- **Mot de passe oublié : non traité.** Un étudiant qui a perdu son mot de passe ne peut toujours pas le réinitialiser (il faudrait un jeton envoyé par e-mail ; hors périmètre).
- **Déni de service :** quelqu'un qui détient un jeton valide peut verrouiller l'adresse en échouant 5 fois (même limite que la connexion, ADR-014).
- **Aucune notification par e-mail** du changement de mot de passe : utile contre une prise de compte silencieuse, non faite ici.
- **Migration 0011 :** additive (colonne avec défaut). Retour arrière : supprime la colonne ; aucune donnée de compte n'est perdue.
