# ADR-011 — Notifications par e-mail : outbox transactionnelle et reprise dans le backend (EVOL-002)

- **Statut :** proposé par l'agent le 2026-12-19. Il est à valider par l'équipe lors de la relecture de la branche d'EVOL-002.
- **Décisions de l'équipe** (plan des évolutions du 2026-12-18, A4 et exigence sur l'outbox ; prompt du 2026-12-19) :
  - un e-mail à l'emprunteur et un au propriétaire quand une réservation est confirmée ; pas de rappel, pas de fin d'emprunt, pas d'avis ;
  - table `email_outbox` persistante ; tâche périodique dans le backend, sans conteneur worker ;
  - un même message jamais traité par deux processus en même temps, grâce à un bail durable ;
  - livraison « au moins une fois », doublon possible et documenté ; un échec d'envoi n'annule jamais une réservation ;
  - configuration SMTP et Mailpit d'EVOL-001 réutilisées ; pas de complexité disproportionnée.
- **Décisions de l'agent :** le reste, par délégation (fiche, § 7 ; plan, T1 à T9). Elles sont réversibles.

## Contexte et problème

Une réservation est confirmée immédiatement (FEATURE-004). Envoyer l'e-mail dans la requête lierait la réponse au serveur SMTP : lenteur, et surtout un choix impossible en cas d'échec (annuler une réservation valable, ou perdre la notification). Il faut donc découpler la réservation de l'envoi, sans perdre de notification ni en envoyer deux à la fois, avec plusieurs processus du backend possibles.

## Options envisagées

### 1. Où naît la notification

- **a. Outbox transactionnelle** *(retenue)* : deux lignes `email_outbox` écrites dans la transaction de la réservation. Pas de réservation sans notification prévue, aucune notification pour une réservation refusée.
- b. Envoi après le commit, sans trace en base : une panne entre le commit et l'envoi perd la notification.

### 2. Qui envoie

- **a. Fil de fond dans le processus du backend** (`app/reprise_outbox.py`), démarré par le `lifespan` *(retenue, A4)* : un passage au démarrage puis toutes les `OUTBOX_POLL_SECONDS` (10 s par défaut).
- b. Conteneur « worker » de la même image : écarté par l'équipe (un service de plus).
- c. Envoi immédiat par `BackgroundTasks` en plus de la reprise : quelques secondes gagnées, mais deux chemins d'envoi à coordonner (fiche, 7.1) : écarté.

### 3. Exclusivité

- **a. Bail en base + verrou de ligne** *(retenue)*. Une ligne à la fois :
  1. `SELECT … FOR UPDATE OF email_outbox SKIP LOCKED` (sans jointure : jamais de verrou sur la réservation, l'objet ou les comptes) ;
  2. `attempts += 1`, `lease_until = maintenant + 60 s`, puis **commit** ;
  3. lecture du contenu (sans verrou), envoi SMTP **hors transaction** ;
  4. résultat écrit avec la garde `id + attempts + status = 'en_attente'`.
  - Le verrou empêche deux prises simultanées ; le bail validé empêche une deuxième prise pendant l'envoi et libère la ligne si le processus meurt ; la garde empêche un processus en retard d'écraser le résultat d'un autre.
- b. Garder la transaction et le verrou ouverts pendant l'envoi SMTP : une connexion de base occupée par message, et une panne SMTP longue garde les verrous : écarté.
- c. Colonne « propriétaire » (nom d'instance) ou UUID de bail : équivalent à la garde par numéro d'essai, une colonne de plus : écarté.

### 4. Échecs

- Nouvel essai après 1, 5, 15 puis 60 minutes ; au 5e échec, `abandonne` et `WARNING` (identifiant seul). Toute exception de la rédaction ou de l'envoi compte comme un échec : une ligne défectueuse ne bloque pas la file. Une ligne dont le 5e essai n'a jamais abouti (processus mort) est abandonnée à l'expiration de son bail.

## Décision

Options 1a, 2a, 3a et 4. Schéma (migration 0007) : `kind` et `status` sous CHECK, `attempts` 0 à 5, `sent_at` si et seulement si `envoye`, bail seulement `en_attente`, UNIQUE (`reservation_id`, `kind`), index partiel des lignes en attente. L'outbox ne contient qu'une référence : le destinataire et le texte (titre, dates, adresse de l'autre partie, déjà visible dans l'historique, FEATURE-005 D3) sont construits à l'envoi. Objet du message fixe : aucun en-tête construit à partir d'une saisie.

## Conséquences et limites

- **Au moins une fois.** Un arrêt entre l'envoi SMTP et l'écriture du succès, ou une base perdue à ce moment, produit un second envoi après l'expiration du bail.
- **Horloges.** Le bail est calculé par l'horloge de l'instance qui prend la ligne et comparé par celle des autres : l'exclusivité suppose des horloges synchronisées à mieux que 60 s près. Sinon (recul d'horloge observé sous WSL2), un doublon est possible, couvert par la garantie « au moins une fois » (revue du plan, I3).
- **Fin de bail au 5e essai** (revue du code, m1) : si le dernier essai dure plus que le bail (base figée : aucun `statement_timeout`) puis réussit, un autre processus a pu marquer la ligne `abandonne` ; l'e-mail est parti mais la base dit « abandonné ». Très improbable (60 s contre 12 s de SMTP au pire), accepté.
- **Passage écourté** (revue du code, m3) : sous READ COMMITTED, `SKIP LOCKED` avec `LIMIT 1` peut ne rien renvoyer si la ligne de tête change entre l'instantané et le verrou ; le passage s'arrête et la ligne suivante part au passage suivant (10 s plus tard).
- **Arrêt** : le passage s'interrompt avant la ligne suivante ; `join` borné à 15 s et `stop_grace_period: 20s` dans Compose laissent finir l'envoi en cours. Un arrêt forcé peut couper un envoi : doublon possible ou ligne reprise après 60 s.
- **Heure par défaut** (revue du code, m6) : `reservations.reserver(..., maintenant=None)` retombe sur l'horloge réelle, comme `accounts.inscrire` (EVOL-001) ; la route passe toujours `Maintenant`. Assumé.
- **Délai.** Jusqu'à `OUTBOX_POLL_SECONDS` (10 s) entre la réservation et l'envoi dans le cas nominal.
- **Tests.** `OUTBOX_ENABLED=false` dans la suite : aucun fil de fond ; les tests appellent `traiter_dus()` avec une heure fixée.
- **Démarrage.** Le `lifespan` ne lit que les variables `OUTBOX_*` (classe `ReglagesOutbox`), pour que la configuration complète reste lue paresseusement (EA-2).
- **Backlog.** Purge des lignes envoyées ; supervision des lignes abandonnées (aujourd'hui : journal du backend).
