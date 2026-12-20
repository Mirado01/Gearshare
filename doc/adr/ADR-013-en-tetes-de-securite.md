# ADR-013 — En-têtes de sécurité HTTP (SEC-001)

- **Date :** 2026-12-20
- **Statut :** **proposé par l'agent, non validé par l'équipe.** À relire avant d'être marqué « accepté ». Aucune revue du `reviewer` n'a été faite sur cette décision (voir `doc/securite.md`, § limites de la démarche).
- **Portée :** frontend (`app/en_tetes.py`, gabarits, CSS), backend (`app/en_tetes.py`), Dockerfiles. Aucune route, aucun contrat d'API et aucune règle métier ne change.
- **Décisions liées :** ADR-001 (le frontend ne contient aucune règle métier : ce middleware ne décide de rien), ADR-007 (cookie de session et CSRF : cet ADR est une couche de plus autour).
- **Cours :** séance 5, § 6.6, p. 11 (cookie `HttpOnly` / `SameSite` / `Secure`) : ces attributs protègent le cookie ; les en-têtes ci-dessous protègent la page qui le porte.

## Contexte et problème

L'audit de départ (`doc/securite.md`, constat C-1) a relevé qu'aucune réponse du site ni de l'API ne portait d'en-tête de sécurité. Les protections existantes sont bonnes (échappement automatique de Jinja2, CSRF par double soumission, cookie `HttpOnly`), mais elles reposent toutes sur « le code n'a pas de défaut ». Si une injection de HTML apparaissait un jour, rien n'empêcherait le script injecté de s'exécuter ou d'envoyer des données ailleurs. Le site pouvait aussi être encadré dans la page d'un autre site (clickjacking : faire cliquer sur « Réserver » sans le savoir).

## Options envisagées

- **(a) Ne rien changer**, tout en documentant la limite. Aucun coût, aucun risque de régression ; la défense reste à une seule couche.
- **(b) Middleware ASGI dans chaque service**, avec une politique CSP stricte (sans `unsafe-inline`). Il faut retirer deux styles en ligne des gabarits.
- **(c) Un reverse proxy** (nginx ou Caddy) devant les services, qui poserait les en-têtes. Plus propre pour HTTPS en production, mais c'est un 4e service obligatoire et un changement d'architecture que le cahier des charges ne demande pas.
- **(d) Bibliothèque tierce** (ex. `secure`). Une dépendance de plus pour une dizaine de lignes.

## Décision (proposée)

Option **(b)**. Un middleware ASGI pur par service, du même style que `LimiteCorps` (EVOL-003) : il complète chaque réponse sans jamais écraser un en-tête posé par une route.

| En-tête | Frontend | Backend | Ce qu'il empêche |
|---|---|---|---|
| `Content-Security-Policy` | `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'` | `default-src 'none'; frame-ancestors 'none'` (sauf `/docs`, `/redoc`) | script, style ou image venus d'ailleurs ; encadrement du site ; formulaire détourné |
| `X-Content-Type-Options` | `nosniff` | `nosniff` | un fichier pris pour un script |
| `X-Frame-Options` | `DENY` | `DENY` | clickjacking (anciens navigateurs) |
| `Referrer-Policy` | `same-origin` | `no-referrer` | fuite d'adresses de pages vers d'autres sites |
| `Permissions-Policy` | caméra, micro, position, paiement refusés | — | API du navigateur inutiles |
| `Cross-Origin-Opener/Resource-Policy` | `same-origin` | `same-site` (ressource) | isolement entre origines |
| `Cache-Control: no-store` | pages HTML sans règle propre | JSON sans règle propre | page de compte ou jeton conservés en cache |
| `Strict-Transport-Security` | seulement si `COOKIE_SECURE=true` | — | retour en HTTP en production |
| `--no-server-header` (uvicorn) | oui | oui | indice sur le serveur utilisé |

Détails retenus :
- **`img-src blob:`** : l'aperçu local d'une photo choisie (`apercu-photo.js`, EVOL-003) utilise `URL.createObjectURL`.
- **Aucun `unsafe-inline`.** Les deux seuls styles en ligne du site (`white-space: pre-line` dans `materiel.html`) deviennent la classe `.texte-multiligne`. Un test lit tous les gabarits et échoue si un script ou un style en ligne réapparaît.
- **`/docs` et `/redoc` sans CSP** côté backend : leurs pages Swagger chargent un script externe et un script en ligne qu'une CSP stricte bloquerait. Ces pages ne servent pas la production ; c'est une limite assumée, pas un oubli.
- **HSTS lié à `COOKIE_SECURE`** : on réutilise l'interrupteur existant « le site est servi en HTTPS », sans nouvelle variable.

## Raisons du choix

- L'option (b) ne demande aucune dépendance, aucun service et aucune variable ; elle reste dans la stack imposée.
- Elle est testable sans base ni réseau (tests du middleware).
- L'option (c) reste la bonne réponse le jour où HTTPS est ajouté ; elle ne contredit pas (b).

## Compromis et conséquences

- **Modification d'un test existant, signalée :** `frontend/tests/test_annonce.py` vérifiait la présence de `white-space: pre-line` dans la page (détail d'implémentation). Il vérifie maintenant la classe `texte-multiligne`, et un nouveau test vérifie que la règle CSS existe. Le comportement visible (retours à la ligne conservés) est inchangé. Ce n'est pas un test désactivé.
- Toute future fonctionnalité qui ajoute un script ou un style en ligne, ou charge une ressource externe, sera bloquée par le navigateur et par le test des gabarits : il faudra alors décider consciemment d'élargir la politique.
- La CSP ne remplace ni l'échappement ni le CSRF : c'est une couche de défense en profondeur.
- **Non vérifié par nous :** le rendu dans un vrai navigateur (la console doit rester sans violation CSP) ; voir `doc/securite.md`, § vérifications restantes.
