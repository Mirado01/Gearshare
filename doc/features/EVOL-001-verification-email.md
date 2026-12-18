# EVOL-001 — Vérification de l'adresse e-mail par code (OTP)

- **Statut :** rédigée par l'agent le 2026-12-18 et implémentée **sans arrêt intermédiaire**, sur autorisation de l'équipe du 2026-12-18 (« une seule séquence : fiche, plan, critique, implémentation, tests, documentation, critique finale »). Les règles marquées *(équipe)* ont été décidées par l'équipe le 2026-12-18 (plan des évolutions, arbitrages A1 et A2). Les règles marquées *(agent)* sont des décisions techniques ou de détail prises par l'agent par délégation. Elles sont réversibles et **à relire lors de la validation finale**.
- **Nature :** évolution **facultative** au regard du cahier des charges (§ 2, § 8), retenue par l'équipe. Elle **révise** une décision validée de FEATURE-001 (§ 5 : « vérification de l'adresse e-mail » hors périmètre). Voir [ADR-010](../adr/ADR-010-verification-email.md).
- **Branche :** `feature/evol-001-verification-email`, créée depuis `main` `7e13480` (EVOL-005 fusionnée).
- **Décisions qui s'appliquent :**
  - [ADR-005](../adr/ADR-005-hachage-et-jwt.md) : argon2id, JWT ;
  - [ADR-007](../adr/ADR-007-session-frontend-et-csrf.md) : cookie de session, CSRF ;
  - [ADR-008](../adr/ADR-008-isolation-reseau-de-la-base.md) : réseaux Compose ;
  - [ADR-009](../adr/ADR-009-messages-d-erreur-precis.md) : messages précis ;
  - FEATURE-001 I6 : l'inscription révèle déjà qu'une adresse a un compte.
- **Cours :**
  - séance 5, § 6.1 à 6.6, p. 10-11 : authentification et autorisation, 401/403, `get_current_user` ;
  - séance 4, p. 9 : configuration par l'environnement (12-factor) ;
  - séance 6, § 7.4, p. 12 : modèle de fiche.

## 1. Problème et signal

**Problème :** n'importe qui peut créer un compte avec une adresse qui ne lui appartient pas, ou qui n'existe pas. L'adresse sert pourtant de contact entre prêteur et emprunteur (FEATURE-005 D3) et servira aux notifications (EVOL-002).

**Signal :** demande de l'équipe du 2026-12-18 (évolution facultative). **Aucun retour d'utilisateur ni aucun incident observé.**

## 2. Hypothèse et métrique

**Non renseignées** (choix de l'équipe pour EVOL-005, appliqué ici par cohérence ; à confirmer).

## 3. Utilisateurs

- **Nouvel étudiant :** il s'inscrit, reçoit un code par e-mail et le saisit pour activer son compte.
- **Étudiant déjà inscrit avant l'évolution :** il n'a rien à faire ; son compte est considéré comme vérifié *(équipe)*.

## 4. User stories et critères d'acceptation

- **US-1 :** en tant que nouvel étudiant, je veux recevoir un code par e-mail à l'inscription, afin de prouver que l'adresse m'appartient.
- **US-2 :** en tant qu'étudiant non vérifié, je veux pouvoir demander un nouveau code si je ne l'ai pas reçu ou s'il a expiré.
- **US-3 :** en tant qu'étudiant, je veux qu'un compte non vérifié ne puisse rien faire d'autre que se vérifier.

### Règles (fixées)

- **Code** *(équipe)* : 6 chiffres, tiré par `secrets` (générateur cryptographique), stocké **uniquement haché** (argon2id, primitive S5).
- **Validité** *(équipe)* : 10 minutes après l'envoi.
- **Tentatives** *(équipe)* : 5 au plus par code. Après la 5e tentative fausse, le code est inutilisable, même s'il est juste ensuite ; il faut en demander un nouveau.
- **Renvoi** *(équipe)* : au plus un toutes les 60 secondes. Un renvoi remplace le code : l'ancien ne vaut plus rien et le compteur de tentatives repart à zéro.
- **Usage unique** *(agent)* : une vérification réussie supprime le code et marque le compte vérifié. Le même code ne sert plus à rien.
- **Comptes existants** *(équipe)* : marqués vérifiés par la migration.
- **Accès** *(équipe)* : un compte non vérifié n'accède à **aucune** route protégée.
- **Envoi** *(équipe, A1 et A2)* : direct par SMTP, sans outbox ; en développement, Mailpit capture les messages.
- **Échec d'envoi** *(équipe ; détail agent)* :
  - à l'**inscription**, le compte est créé quand même (201) ; l'échec est journalisé sans le code ni l'adresse ; le code non envoyé est supprimé, et l'étudiant peut en demander un nouveau **immédiatement**, sans attendre 60 s [revue, I2] ;
  - lors d'un **renvoi**, la demande est annulée (503) : l'ancien code reste valable, et le délai de 60 s n'est pas consommé.
- **Confidentialité** : le code n'apparaît jamais dans une réponse de l'API, un journal, un message d'erreur ou une page ; seul l'e-mail le contient.

### API (backend)

- **AC-1 — Inscription.** Given une adresse libre, When `POST /users`, Then 201 `UserRead` (inchangé), le compte est **non vérifié**, une ligne de vérification existe (code haché, expiration = envoi + 10 min, 0 tentative) et **un** e-mail contenant un code de 6 chiffres est envoyé à l'adresse. Le code en clair n'est stocké nulle part en base.
- **AC-2 — Vérification réussie.** Given un compte non vérifié et son code valide, When `POST /email-verifications` `{"email","code"}`, Then 204, le compte est vérifié (`email_verified_at` renseigné) et la ligne de vérification est supprimée.
- **AC-3 — Code erroné.** Given un code valide, When un autre code de 6 chiffres est envoyé, Then 400 `{"detail":"Code incorrect"}`, le compteur augmente de 1 et le compte reste non vérifié.
- **AC-4 — Cinquième tentative.**
  - Given 4 tentatives fausses, When la 5e est fausse, Then 400 `{"detail":"Trop de tentatives : demandez un nouveau code"}`.
  - When le **bon** code est ensuite envoyé, Then la même réponse 400, et le compte reste non vérifié.
  - Given 4 tentatives fausses, When la 5e est **juste**, Then 204.
- **AC-5 — Code expiré.** Given un code envoyé il y a plus de 10 minutes, When il est envoyé, même juste, Then 400 `{"detail":"Code expiré : demandez un nouveau code"}`. Exactement 10 minutes après l'envoi, le code est encore accepté (borne incluse).
- **AC-6 — Code réutilisé ou compte déjà vérifié.** Given une vérification réussie, When le même code est renvoyé, Then 409 `{"detail":"Adresse e-mail déjà vérifiée"}`. Le même refus s'applique à un compte existant marqué vérifié par la migration.
- **AC-7 — Adresse inconnue.** When `POST /email-verifications` avec une adresse sans compte, Then 400 `{"detail":"Code incorrect"}`, comme pour un code faux.
- **AC-8 — Renvoi.**
  - Given un compte non vérifié dont le dernier envoi date d'au moins 60 s, When `POST /verification-codes` `{"email"}`, Then 202 `{"detail":"Si un compte non vérifié existe, un nouveau code a été envoyé"}`, un nouvel e-mail part, et **l'ancien code est refusé** (400 « Code incorrect »). Le compteur de tentatives et l'expiration repartent de zéro.
  - Pour une adresse inconnue ou un compte déjà vérifié : la même réponse 202, sans aucun envoi.
- **AC-9 — Renvoi trop rapide.** Given un envoi il y a moins de 60 s, When `POST /verification-codes`, Then 429 `{"detail":"Patientez avant de demander un nouveau code"}`, avec l'en-tête `Retry-After` (secondes restantes, au moins 1). Aucun envoi, et le code en cours reste valable. À exactement 60 s, le renvoi est accepté.
- **AC-10 — Échec SMTP.**
  - À l'inscription : 201, le compte existe (non vérifié), un avertissement est journalisé **sans le code ni l'adresse**, aucun code n'est conservé, et un renvoi **immédiat** est accepté (202, nouvel e-mail).
  - Au renvoi : 503 `{"detail":"Envoi du code impossible, réessayez plus tard"}`, l'ancien code reste valable, et le délai de 60 s n'est pas consommé : un nouvel essai immédiat est permis.
- **AC-11 — Connexion d'un compte non vérifié.**
  - Given un compte non vérifié, When `POST /auth/login` avec le **bon** mot de passe, Then 403 `{"detail":"Adresse e-mail non vérifiée"}`, et aucun jeton n'est émis.
  - Avec un mauvais mot de passe : le 401 habituel. L'état de vérification n'est donc révélé qu'à qui connaît le mot de passe.
- **AC-12 — Accès protégé sans vérification.** Given un jeton **valide** d'un compte non vérifié (session existante ; jeton forgé en test), When n'importe quelle route protégée est appelée (`GET /users/me`, `POST /items`, `GET /items`, `POST /reservations`, `GET /users/me/borrowings`, `POST /reviews`…), Then 403 `{"detail":"Adresse e-mail non vérifiée"}`, sans aucun effet. Sans jeton, ou avec un jeton invalide ou expiré, le 401 est inchangé.
- **AC-13 — Données invalides.**
  - Code absent, qui n'est pas une chaîne de **6 chiffres ASCII** (5 ou 7 chiffres, lettres, espaces, chiffres non ASCII), adresse mal formée, champ inconnu → 422.
  - Aucune tentative n'est comptée, et le code reçu n'est jamais recopié dans la réponse.
- **AC-14 — Concurrence.** Deux vérifications fausses simultanées comptent deux tentatives, et le compteur ne dépasse jamais 5 : la base le garantit par un CHECK, et le verrouillage par un `FOR UPDATE` sur le compte.
- **AC-15 — Base et migration.**
  - Migration 0006 :
    - `users.email_verified_at` (`TIMESTAMPTZ`, nullable) ;
    - tous les comptes existants sont marqués vérifiés ;
    - table `email_verifications` : `user_id`, clé primaire et clé étrangère vers `users` avec `ON DELETE CASCADE` ; `code_hash` ; `expires_at` ; `attempts` ; `sent_at` ; tout en `NOT NULL` ; CHECK `attempts BETWEEN 0 AND 5` ; CHECK `expires_at > sent_at`.
  - `downgrade` réversible : la table et la colonne sont supprimées.
- **AC-16 — Base indisponible.** → 503 `{"detail":"Service indisponible"}` sur les deux nouvelles routes.

### Frontend

- **AC-17 — Après l'inscription.** Succès → 303 vers `/verification`. L'adresse saisie préremplit le formulaire de vérification grâce à un cookie `HttpOnly` de courte durée, et non par l'URL, qui finirait dans les journaux. La page affiche « Saisissez le code de vérification reçu par e-mail. S'il n'arrive pas, demandez-en un nouveau. » ; elle ne promet pas qu'un code est parti, car l'envoi a pu échouer [revue, I2].
- **AC-18 — Page `/verification`.**
  - **Contenu :** un formulaire « Vérifier » (adresse, code, CSRF) et un formulaire « Recevoir un nouveau code » (adresse, CSRF).
  - **Vérification :**
    - 204 → 303 `/connexion?verifie=1`, qui affiche « Adresse vérifiée : vous pouvez vous connecter. ». Le cookie de préremplissage est effacé [revue, m6] ;
    - 400 et 409 → page réaffichée avec un message fixe par corps connu (ADR-009) ;
    - 422 → « Le code doit contenir 6 chiffres. » si le champ fautif est le code, « L'adresse e-mail n'est pas valide. » si c'est l'adresse [revue, m4] ;
    - autre 400 → message de secours.
  - **Renvoi :** 202 → 303 `/verification?renvoye=1` (« Si un compte non vérifié correspond à cette adresse, un nouveau code a été envoyé. ») ; 429 → « Patientez une minute avant de demander un nouveau code. » ; 503 de l'envoi → « L'envoi du code a échoué : réessayez dans quelques instants. ».
  - Le code saisi n'est **jamais** réaffiché.
- **AC-19 — Connexion d'un compte non vérifié.** API 403 « Adresse e-mail non vérifiée » → 303 vers `/verification?non_verifie=1` (« Votre adresse n'est pas encore vérifiée… »), adresse préremplie par le cookie, et aucune session posée.
- **AC-20 — Session d'un compte non vérifié.** Toute page qui appelle l'API avec une session et reçoit ce 403 → cookie de session effacé, puis 303 `/verification?non_verifie=1`. C'est un traitement central, et non page par page.
- **AC-21 — CSRF.** Les deux POST de `/verification` vérifient le jeton anti-CSRF d'abord : 403 sans appel à l'API.

### Infrastructure

- **AC-22 — Mailpit et configuration.**
  - `docker compose up` démarre aussi `mailpit` (image figée `axllent/mailpit:v1.35.1`), sur le réseau `application`, avec l'interface web sur `127.0.0.1:${MAILPIT_PORT:-8025}`.
  - Le backend lit `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_STARTTLS`, et `SMTP_USERNAME`/`SMTP_PASSWORD` (facultatifs), validés par `check_config`. `.env.example` vise Mailpit. Aucun secret n'est versionné.
  - Vérification : une commande réelle, dont la sortie est collée.

## 5. Hors périmètre

- Mot de passe oublié, changement d'adresse, suppression des comptes jamais vérifiés.
- Limitation des tentatives de connexion (inchangé, FEATURE-001 § 5).
- Limitation globale des renvois par adresse ou par IP au-delà de 60 s (voir les limites).
- Lien de vérification cliquable (seul le code est prévu).
- Notifications (EVOL-002).
- Fournisseur d'e-mails par API HTTP : SMTP seulement, configurable.

## 6. Évaluation technique

- **Base :** migration 0006 (AC-15). Le `UPDATE` des comptes existants est fait **dans** la migration.
- **Métier :**
  - nouveau service `app/services/verification.py` (générer, vérifier, renvoyer) ;
  - `accounts.inscrire` démarre la vérification ;
  - `accounts.authentifier` refuse un compte non vérifié, avec une exception métier ;
  - « maintenant » est passé en paramètre (dépendance `Maintenant` que les tests fixent, comme `Aujourdhui`).
- **E-mail :** module `app/courriel.py` (infrastructure), avec `smtplib` de la bibliothèque standard, **aucune dépendance**. Délai de 2 s par opération SMTP (10 s à l'origine, réduit après la revue de la PR, I1). Les exceptions SMTP et réseau deviennent `EnvoiImpossible`. Le module est remplacé par un faux dans les tests (aucun envoi réel).
- **API :**
  - `POST /email-verifications` (204, 400, 409, 422) et `POST /verification-codes` (202, 429, 503, 422) ;
  - `get_current_user` refuse le non vérifié en 403 ;
  - `/auth/login` en 403.
- **Autorisation :** les deux nouvelles routes sont publiques (l'étudiant n'a pas encore de jeton) ; tout le reste est fermé au non vérifié.
- **Frontend :**
  - `pages_verification.py` ;
  - deux fonctions du client ;
  - exception `CompteNonVerifie` levée par le client sur le corps 403 exact, traitée par un gestionnaire de `main.py` (AC-20) ;
  - cookie de préremplissage.
- **Tests existants :** environ 35 créations de compte dans les tests du backend utilisent `accounts.inscrire` puis un jeton. Un utilitaire de test `inscrire_verifie` est ajouté, et ces appels l'utilisent ; seuls les tests propres à l'inscription gardent `inscrire`. Un faux expéditeur est installé pour **tous** les tests (fixture autouse), pour qu'aucun test ne tente un vrai envoi.
- **Risques :**
  - **R1 :** régression générale si un appel existant crée un compte non vérifié. Couvert : les suites complètes passent.
  - **R2 :** fuite du code dans un journal. Couvert : test `caplog` sur l'échec SMTP à l'inscription, avec un code connu (seul chemin qui journalise), et `grep` des journaux du backend lors de la vérification réelle (correction après la revue de la PR, m5).
  - **R3 — Énumération des adresses (limite connue)** [revue, I4] : l'inscription révèle déjà les adresses (FEATURE-001 I6). En plus :
    - la vérification révèle qu'un compte est **vérifié** (409, AC-6) ;
    - le renvoi révèle qu'un compte est **non vérifié** (429 ou 503).
    - Répondre « Code incorrect » à un compte vérifié supprimerait la première fuite : c'est un choix possible, à trancher par l'équipe à la validation finale.
  - **R4 — Force brute (limite connue)** [revue, I4] :
    - 5 essais par code et un code par minute au plus, soit environ 7 200 essais par jour sur l'adresse d'un tiers qu'un attaquant aurait inscrite ;
    - cela fait environ 0,7 % de réussite par jour et environ 19 % en 30 jours, pendant que le tiers reçoit un e-mail par minute ;
    - la limitation globale (par adresse ou par IP) est au backlog.
  - **R5 :** SMTP lent. Délai de 2 s par opération SMTP dans le backend ; le frontend attend jusqu'à 15 s pour l'inscription et le renvoi, pour ne pas afficher comme un échec une requête qui réussit (revue de la PR, I1) ; puis échec traité (AC-10).
  - **R6 :** `.env` existant sans `SMTP_*`. Les valeurs par défaut de Compose visent Mailpit, donc le démarrage reste possible.
- **Taille : L.**
  - Migration avec reprise des données.
  - Deux routes publiques sensibles.
  - Un contrôle transversal sur toutes les routes protégées.
  - Un nouveau service Compose.
  - Une page et un traitement central dans le frontend.
  - L'adaptation de nombreux tests existants.

## 7. Options et compromis (tranchés par l'agent, par délégation de l'équipe)

- **7.1 — Après la vérification.**
  - a) *(retenue)* 204, puis l'étudiant se connecte avec son mot de passe.
  - b) Connexion automatique (jeton renvoyé) : plus fluide, mais le code deviendrait un moyen de connexion sans mot de passe.
- **7.2 — Statut du non vérifié sur une route protégée.**
  - a) *(retenue)* 403 « Adresse e-mail non vérifiée » : l'étudiant est authentifié, mais pas autorisé (CLAUDE.md : 403 interdit).
  - b) 401 : faux sens, et le frontend ne distinguerait pas ce cas d'une session expirée.
- **7.3 — Hachage du code.**
  - a) *(retenue)* argon2id (primitive S5, plan des évolutions validé).
  - b) HMAC-SHA256 avec une clé secrète : plus rapide et robuste si la base fuit seule, mais une clé de plus à gérer, et le plan validé prévoit argon2.
- **7.4 — Statut du renvoi trop rapide.**
  - a) *(retenue)* 429 + `Retry-After` (statut HTTP de la limitation de débit).
  - b) 409 : ce n'est pas un conflit sur la ressource.
- **7.5 — Préremplissage de l'adresse.**
  - a) *(retenue)* cookie `HttpOnly` de 30 min.
  - b) Paramètre d'URL : l'adresse finirait dans les journaux d'accès et l'historique.
  - c) Aucun préremplissage : l'étudiant ressaisit son adresse.

## 8. MVP et itérations

- **MVP :** AC-1 à AC-22.
- **Backlog :** limitation par IP, purge des comptes jamais vérifiés, lien de vérification.

## 9. Questions ouvertes (pour la validation finale de l'équipe)

- Les décisions *(agent)* de § 4 et les options du § 7.
- Hypothèse et métrique laissées « non renseignées ».
