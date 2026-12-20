# Sécurité de GearShare — audit, mesures et limites

Document vivant, rédigé le 2026-12-20 à la demande de l'équipe (« revoir la sécurité sans changer les fonctionnalités, puis ajouter une ou deux évolutions pertinentes »). Il distingue ce que nous avons **constaté** dans le code, ce que nous avons **changé**, et ce que nous n'avons **pas pu vérifier**. Les décisions sont des **propositions de l'agent**, non validées par l'équipe tant que ce n'est pas écrit ici.

## 1. Méthode et limites de la démarche

- **Méthode :** lecture ciblée du code de sécurité : `config.py`, `security/`, `dependencies.py`, `routers/auth.py`, `routers/users.py`, `services/accounts.py`, `services/verification.py`, `schemas/users.py`, `errors.py`, `main.py` (backend) ; `main.py`, `session.py`, `config.py`, `limite_corps.py`, gabarits (frontend) ; `docker-compose.yml`, Dockerfiles, `.env.example`, `.gitignore`.
- **Ce n'est pas un audit exhaustif.** Les repositories d'objets, de réservations et d'avis, la recherche et les routes de photos n'ont pas été relus en entier pour cette revue ; leur sécurité repose sur les revues faites à l'époque (`doc/reviews/`).
- **Aucune revue indépendante** (sous-agent `reviewer`) n'a été faite sur ces changements : consigne reçue d'avancer seul. C'est un écart avec `CLAUDE.md`, à rattraper par une relecture humaine.
- **Environnement de vérification (réel, 2026-12-20) :** sur ce poste, l'antivirus AVG (« Web/Mail Shield », analyse HTTPS) ré-signe le trafic avec son propre certificat racine : `pip install` dans la construction Docker échouait en `CERTIFICATE_VERIFY_FAILED`. Nous n'avons PAS désactivé la vérification TLS ni modifié l'antivirus. Contournement **local et non versionné** : le certificat racine d'AVG, déjà approuvé par Windows, est copié dans le contexte de construction et donné à `pip` (`PIP_CERT`) par `docker-compose.override.yml` et des `Dockerfile.local` exclus de Git (`.git/info/exclude`). Le `Dockerfile` du dépôt est inchangé et reste valable sur un poste sans interception. Résultats réels :
  - **suite backend** : `docker compose run --build --rm backend pytest` → `750 passed` (746 avant, 4 ajoutés) ;
  - **suite frontend** : d'abord exécutée en local sous Python 3.13 (`637 passed`) ; la commande Docker officielle n'a pas été relancée depuis.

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
| C-1 | Aucun en-tête de sécurité (CSP, `nosniff`, anti-encadrement, `no-store`, HSTS) ; l'en-tête `server: uvicorn` est visible | Moyenne : pas de défense en profondeur contre XSS et clickjacking | SEC-001, [ADR-013](adr/ADR-013-en-tetes-de-securite.md) | **Fait et vérifié** (tests backend et frontend verts ; en-têtes constatés sur la pile lancée) |
| C-2 | Aucune limite d'essais à la connexion : un mot de passe peut être deviné sans frein (seule la vérification d'adresse a un compteur) | Haute pour un site public | SEC-002, [ADR-014](adr/ADR-014-limitation-des-connexions.md) | **Fait et vérifié** (backend 771 passed, frontend 639 passed) ; seuils à valider par l'équipe |
| C-3 | Aucun moyen de changer de mot de passe, et un jeton volé reste valable jusqu'à son expiration (30 min par défaut) : pas de révocation | Moyenne | EVOL-006, [ADR-015](adr/ADR-015-revocation-des-jetons.md) | **Fait et vérifié** (backend 803 passed, frontend 653 passed) ; révoque seulement au changement de mot de passe, pas à la déconnexion |
| C-4 | Conteneurs sans `no-new-privileges`, sans `cap_drop`, système de fichiers modifiable | Basse à moyenne | SEC-003, [ADR-016](adr/ADR-016-durcissement-des-conteneurs.md) | **Fait et vérifié** (`no-new-privileges`, `cap_drop: ALL` sur backend et frontend ; `read_only` non fait, justifié) |
| C-5 | `JWT_SECRET` de démonstration publique dans `.env.example` ; rien n'empêche de le garder en production | Moyenne en production, nulle en développement | documenté seulement (`.env.example` le dit déjà) | **Limite connue** |
| C-6 | L'inscription révèle si une adresse existe (409) | Basse | déjà décidé et documenté (`accounts.authentifier`, revue F1-I6) ; non modifié car cela changerait le comportement | **Limite connue** |
| C-7 | Pas de HTTPS dans la pile (HTTP sur 127.0.0.1) | Normal en développement | HSTS et `Secure` déjà conditionnés à `COOKIE_SECURE` ; reverse proxy TLS à prévoir en production (hors périmètre) | **Limite connue** |

## 4. Mesures réalisées

### SEC-001 — en-têtes de sécurité (commit `security/en-tetes-http`)
Voir la fiche [`features/SEC-001-en-tetes-de-securite.md`](features/SEC-001-en-tetes-de-securite.md) et l'ADR-013. Comportement fonctionnel inchangé ; un seul test existant ajusté (justifié dans l'ADR).

### SEC-002 — limitation des essais de connexion (branche `security/anti-force-brute`)
Voir la fiche [`features/SEC-002-limitation-des-connexions.md`](features/SEC-002-limitation-des-connexions.md) et l'ADR-014 : 5 échecs en 15 min → verrou de 15 min par adresse (429). Migration 0010. **Limite assumée :** déni de service ciblé possible sur une adresse connue (ADR-014). Pas de limite ajoutée sur l'inscription ni les renvois de code.

### EVOL-006 — changer son mot de passe, révocation des jetons (branche `feature/evol-006-mot-de-passe`)
Voir la fiche [`features/EVOL-006-changer-son-mot-de-passe.md`](features/EVOL-006-changer-son-mot-de-passe.md) et l'ADR-015 : colonne `users.token_version`, claim `tv`, migration 0011, route `PUT /users/me/password`, page `/profil/mot-de-passe`. Le mot de passe actuel est exigé et ses erreurs comptent dans le verrou de SEC-002. **Limites :** pas de « mot de passe oublié », pas d'e-mail de notification, la déconnexion ne révoque rien.

### SEC-003 — durcissement des conteneurs (branche `security/durcissement-conteneurs`)
Voir la fiche [`features/SEC-003-durcissement-des-conteneurs.md`](features/SEC-003-durcissement-des-conteneurs.md) et l'ADR-016. Vérifié par `/proc/1/status` dans les conteneurs et par les suites complètes (backend `803 passed`, frontend `653 passed`).

## 4 bis. Ce que nous n'avons PAS traité (à dire au professeur)

- Mot de passe oublié (réinitialisation par e-mail) ; e-mail d'alerte lors d'un changement de mot de passe.
- Limitation d'essais sur l'inscription et sur le renvoi de code (le renvoi est déjà limité à 1 par minute).
- Analyse des vulnérabilités des dépendances et des images de base (`pip-audit`, scan d'image) : non lancée.
- HTTPS : reverse proxy TLS à prévoir en production (C-7).
- Refus du `JWT_SECRET` de démonstration en production (C-5) : documenté seulement.
- Système de fichiers des conteneurs en lecture seule (ADR-016, option c).
- Aucune revue indépendante ni validation humaine de ces changements ; aucun test de mutation ni de concurrence.

## 5. Vérifications restantes pour l'équipe

- [x] Suite backend dans Docker : `750 passed` (2026-12-20).
- [x] `curl -sI` sur le frontend (`/health`) et le backend (`/users/me`) : en-têtes présents, aucun `server:` (2026-12-20).
- [x] SEC-002 : backend `771 passed`, frontend `639 passed` (2026-12-20).
- [x] EVOL-006 : backend `803 passed`, frontend `653 passed` (2026-12-20).
- [ ] EVOL-006 : valider la décision de révoquer au changement de mot de passe seulement (ADR-015) et décider du « mot de passe oublié ».
- [ ] SEC-002 : valider les seuils (5 essais / 15 min / 15 min) et le compromis de déni de service ciblé.
- [x] SEC-003 : conteneurs sans capacités, suites complètes vertes, parcours réel sur la pile (2026-12-20).
- [ ] Relecture et validation de SEC-001 à SEC-003 et EVOL-006 (ADR-013 à ADR-016) par l'équipe ; relecture par un pair.
- [ ] Ouvrir le site dans un navigateur : console sans violation CSP ; aperçu de photo (publier, profil) fonctionnel.
