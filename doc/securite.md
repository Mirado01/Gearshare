# Sécurité de GearShare — audit, mesures et limites

Document vivant, rédigé le 2026-12-20 à la demande de l'équipe (« revoir la sécurité sans changer les fonctionnalités, puis ajouter une ou deux évolutions pertinentes »). Il distingue ce que nous avons **constaté** dans le code, ce que nous avons **changé**, et ce que nous n'avons **pas pu vérifier**. Les décisions sont des **propositions de l'agent**, non validées par l'équipe tant que ce n'est pas écrit ici.

## 1. Méthode et limites de la démarche

- **Méthode :** lecture ciblée du code de sécurité : `config.py`, `security/`, `dependencies.py`, `routers/auth.py`, `routers/users.py`, `services/accounts.py`, `services/verification.py`, `schemas/users.py`, `errors.py`, `main.py` (backend) ; `main.py`, `session.py`, `config.py`, `limite_corps.py`, gabarits (frontend) ; `docker-compose.yml`, Dockerfiles, `.env.example`, `.gitignore`.
- **Ce n'est pas un audit exhaustif.** Les repositories d'objets, de réservations et d'avis, la recherche et les routes de photos n'ont pas été relus en entier pour cette revue ; leur sécurité repose sur les revues faites à l'époque (`doc/reviews/`).
- **Aucune revue indépendante** (sous-agent `reviewer`) n'a été faite sur ces changements : consigne reçue d'avancer seul. C'est un écart avec `CLAUDE.md`, à rattraper par une relecture humaine.
- **Environnement de vérification (réel, 2026-12-20) :** sur ce poste, la construction des images Docker échoue (`CERTIFICATE_VERIFY_FAILED` vers pypi.org : un composant du poste intercepte le HTTPS), et `pip` local échoue de la même façon. Nous n'avons pas désactivé la vérification TLS pour contourner. Conséquences :
  - **suite frontend** : exécutée en local sous Python 3.13, avec une copie du paquet pur Python `multipart` prise dans une autre installation (hors dépôt) : `637 passed` ;
  - **suite backend** : **non exécutée** (psycopg, argon2, PyJWT absents ; pas de base de test). Tout test backend de ce document est « écrit, non exécuté » tant que la ligne correspondante de la section 5 n'est pas cochée.

## 2. Ce qui est déjà solide (constaté dans le code)

| Sujet | Constat |
|---|---|
| Mots de passe | argon2id avec sel (`security/passwords.py`), jamais exposés (`UserRead` sans haché) |
| Jetons | HS256 seul accepté, `exp`/`iat`/`sub` exigés, clé ≥ 64 caractères issue de l'environnement, durée bornée à 24 h |
| Autorisation | compte tiré du jeton, jamais d'un identifiant client ; 401 uniformes sans indication de cause |
| Session du frontend | cookie `HttpOnly`, `SameSite=Lax`, `Secure` par défaut ; CSRF par double soumission en temps constant |
| Entrées | validation Pydantic ; erreurs 422 sans recopier la saisie ; aucun SQL concaténé (ORM) |
| Réseau | base sur un réseau Docker interne, jamais publiée ; ports publiés sur 127.0.0.1 |
| Conteneurs | utilisateur non root ; images à version figée |
| Fichiers | photos ré-encodées par Pillow (EXIF retirés), taille et pixels bornés, corps limité à 2 Mo + 64 Kio côté frontend |
| Secrets | `.env` ignoré par Git ; seul `.env.example` (valeurs de démonstration) est versionné |
| Vérification d'adresse | code à 6 chiffres haché, 5 essais, 10 min, renvoi toutes les 60 s |

## 3. Constats et suite donnée

| Id | Constat | Gravité (avis de l'agent) | Réponse | État |
|---|---|---|---|---|
| C-1 | Aucun en-tête de sécurité (CSP, `nosniff`, anti-encadrement, `no-store`, HSTS) ; l'en-tête `server: uvicorn` est visible | Moyenne : pas de défense en profondeur contre XSS et clickjacking | SEC-001, [ADR-013](adr/ADR-013-en-tetes-de-securite.md) | **Fait** (frontend vérifié ; backend écrit, non exécuté) |
| C-2 | Aucune limite d'essais à la connexion : un mot de passe peut être deviné sans frein (seule la vérification d'adresse a un compteur) | Haute pour un site public | à traiter (SEC-002) | **Non fait** |
| C-3 | Aucun moyen de changer de mot de passe, et un jeton volé reste valable jusqu'à son expiration (30 min par défaut) : pas de révocation | Moyenne | à traiter (EVOL-006) | **Non fait** |
| C-4 | Conteneurs sans `no-new-privileges`, sans `cap_drop`, système de fichiers modifiable | Basse à moyenne | à traiter | **Non fait** |
| C-5 | `JWT_SECRET` de démonstration publique dans `.env.example` ; rien n'empêche de le garder en production | Moyenne en production, nulle en développement | documenté seulement (`.env.example` le dit déjà) | **Limite connue** |
| C-6 | L'inscription révèle si une adresse existe (409) | Basse | déjà décidé et documenté (`accounts.authentifier`, revue F1-I6) ; non modifié car cela changerait le comportement | **Limite connue** |
| C-7 | Pas de HTTPS dans la pile (HTTP sur 127.0.0.1) | Normal en développement | HSTS et `Secure` déjà conditionnés à `COOKIE_SECURE` ; reverse proxy TLS à prévoir en production (hors périmètre) | **Limite connue** |

## 4. Mesures réalisées

### SEC-001 — en-têtes de sécurité (commit `security/en-tetes-http`)
Voir la fiche [`features/SEC-001-en-tetes-de-securite.md`](features/SEC-001-en-tetes-de-securite.md) et l'ADR-013. Comportement fonctionnel inchangé ; un seul test existant ajusté (justifié dans l'ADR).

## 5. Vérifications restantes pour l'équipe

- [ ] Faire fonctionner la construction Docker (ajouter le certificat de l'antivirus ou du proxy à Docker Desktop, ou construire hors de ce réseau), puis lancer `docker compose run --build --rm backend pytest -v` et coller la sortie dans le journal.
- [ ] `curl -sI http://127.0.0.1:8080/` et `curl -sI http://127.0.0.1:8000/users/me` : vérifier les en-têtes et l'absence de `server:`.
- [ ] Ouvrir le site dans un navigateur : console sans violation CSP ; aperçu de photo (publier, profil) fonctionnel.
