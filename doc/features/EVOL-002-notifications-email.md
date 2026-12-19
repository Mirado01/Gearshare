# EVOL-002 — Notifications par e-mail à la confirmation d'une réservation

- **Statut :** rédigée par l'agent le 2026-12-19 et implémentée **sans arrêt intermédiaire**, sur autorisation de l'équipe du 2026-12-19 (prompt : `doc/agent/prompts/2026-12-19-evol-002.md`). Les règles marquées *(équipe)* ont été décidées par l'équipe (plan des évolutions du 2026-12-18, arbitrage A4 et exigence sur l'outbox ; prompt du 2026-12-19). Les règles marquées *(agent)* sont des décisions de détail prises par l'agent par délégation : réversibles, **à relire lors de la validation finale**.
- **État (2026-12-19) :** implémentée sur la branche, suites vertes, vérification de bout en bout faite ; revue du code recopiée dans [PR-EVOL-002-review](../reviews/PR-EVOL-002-review.md). **Non validée par l'équipe** : relecture humaine et fusion à faire.
- **Nature :** évolution **facultative** au regard du cahier des charges (§ 2, § 8), retenue par l'équipe. Elle complète FEATURE-004 (réserver) sans en changer le contrat HTTP.
- **Branche :** `feature/evol-002-notifications-email`, créée depuis `main` `2aab732` (EVOL-001 fusionnée).
- **Décisions qui s'appliquent :** [ADR-010](../adr/ADR-010-verification-email.md) (SMTP, Mailpit) ; FEATURE-004 (confirmation immédiate, pas d'annulation) ; FEATURE-005 D3 (chaque partie voit déjà l'adresse de l'autre dans son historique). Nouvelle décision : [ADR-011](../adr/ADR-011-outbox-notifications.md).
- **Cours :** séance 3, p. 8 (transaction, unité de travail) ; séance 4, p. 9 (configuration par l'environnement, couches) ; séance 6, § 7.4, p. 12 (modèle de fiche).

## 1. Problème et signal

**Problème :** une réservation est confirmée immédiatement (FEATURE-004), mais le propriétaire ne l'apprend qu'en consultant ses prêts, et l'emprunteur n'en garde aucune trace hors du site.

**Signal :** demande de l'équipe (évolutions post-MVP, 2026-12-18). **Aucun retour d'utilisateur ni incident observé.**

## 2. Hypothèse et métrique

**Non renseignées** (même choix qu'EVOL-005 et EVOL-001 ; à confirmer).

## 3. Utilisateurs

- **Emprunteur :** reçoit la confirmation de sa réservation.
- **Propriétaire :** est prévenu qu'un de ses objets a été réservé.

## 4. User stories et critères d'acceptation

- **US-1 :** en tant qu'emprunteur, je veux recevoir un e-mail quand ma réservation est confirmée, afin d'en garder la trace (objet, dates, contact du propriétaire).
- **US-2 :** en tant que propriétaire, je veux recevoir un e-mail quand un de mes objets est réservé, afin de préparer le prêt (dates, contact de l'emprunteur).

### Règles (fixées)

- **Événement** *(équipe)* : seulement la confirmation d'une réservation, c'est-à-dire sa création réussie (201). Pas de rappel, pas de fin d'emprunt, pas d'avis.
- **Destinataires** *(équipe)* : un e-mail à l'emprunteur, un au propriétaire.
- **Outbox** *(équipe)* : table `email_outbox` persistante. Les deux lignes sont écrites **dans la même transaction** que la réservation *(agent : pattern « outbox transactionnelle »)* : pas de réservation sans notification prévue, pas de notification pour une réservation refusée.
- **Envoi** *(équipe)* : par une tâche périodique du backend (pas de conteneur supplémentaire), avec la configuration SMTP d'EVOL-001.
- **Concurrence** *(équipe)* : un même message n'est jamais traité par deux processus en même temps, même avec plusieurs instances du backend : bail (« lease ») durable en base, pris avec `FOR UPDATE SKIP LOCKED`.
- **Garantie** *(équipe)* : au moins une fois. Un doublon reste possible si le processus s'arrête après l'envoi SMTP et avant l'enregistrement du succès.
- **Échec** *(équipe)* : un échec d'envoi n'annule jamais la réservation. *(agent)* Nouvel essai après 1, 5, 15 puis 60 minutes ; abandon après 5 essais, journalisé.
- **Contenu** *(agent)* : l'outbox ne stocke qu'une référence (type, réservation) ; le texte est construit à l'envoi. Objet fixe « Réservation confirmée — GearShare ». Corps en texte brut : titre de l'objet, dates (incluses), adresse de l'autre partie (déjà visible dans l'historique, FEATURE-005 D3).
- **Confidentialité** *(agent)* : les journaux ne citent que l'identifiant de la ligne d'outbox, jamais une adresse ni un contenu.

### Backend

- **AC-1 — Notifications prévues.** Given deux comptes vérifiés et l'objet du propriétaire, When l'emprunteur fait `POST /reservations` (201), Then deux lignes `email_outbox` existent pour cette réservation : `confirmation_emprunteur` et `confirmation_proprietaire`, statut `en_attente`, 0 essai, dues immédiatement. Réponse 201 inchangée.
- **AC-2 — Atomicité.** Given une réservation refusée (409, 403, 404, 422), Then aucune ligne d'outbox n'est créée. Given l'écriture de l'outbox qui échoue, Then la réservation n'est pas enregistrée non plus (même transaction).
- **AC-3 — Anti-doublon en base.** Une seconde ligne de même type pour la même réservation est refusée par la base (UNIQUE).
- **AC-4 — Envoi réussi.** Given deux lignes dues, When la reprise traite l'outbox, Then un e-mail part vers l'adresse de l'emprunteur et un vers celle du propriétaire, avec le titre, les dates et l'adresse de l'autre partie ; les lignes passent à `envoye` avec `sent_at`, sans bail.
- **AC-5 — Échec et nouvel essai.** Given un envoi qui échoue (SMTP injoignable), When la reprise traite la ligne, Then la réservation est intacte, la ligne reste `en_attente` sans bail, 1 essai, nouvel essai prévu 1 minute plus tard ; elle n'est pas reprise avant cette échéance.
- **AC-6 — Abandon.** Given une ligne à son 5e essai, When cet essai échoue, Then elle passe à `abandonne` et un `WARNING` est journalisé avec son seul identifiant.
- **AC-7 — Bail durable.** Given une ligne prise par un processus (bail validé en base, 60 s), When un autre processus cherche du travail avant l'expiration, Then il ne la prend pas. After expiration du bail (processus mort), Then elle est reprise ; le premier processus, s'il se réveille, ne peut plus écrire son résultat (garde par le numéro d'essai).
- **AC-8 — Pas de blocage entre instances.** Given une ligne verrouillée par une transaction non validée (prise en cours), When un autre processus cherche du travail, Then il ne l'attend pas (`SKIP LOCKED`) et prend la ligne suivante s'il y en a une.
- **AC-9 — Tâche périodique.** Au démarrage du backend, une tâche de fond traite l'outbox toutes les `OUTBOX_POLL_SECONDS` secondes (10 par défaut) ; une erreur (base ou SMTP indisponible) est journalisée et n'arrête pas la tâche ; elle s'arrête proprement avec l'application. `OUTBOX_ENABLED=false` la désactive (tests).
- **AC-10 — Configuration.** `OUTBOX_ENABLED` et `OUTBOX_POLL_SECONDS` sont validées par `check_config` (entier de 1 à 3600).
- **AC-11 — Migration 0007.** Crée la table avec ses contraintes ; le downgrade la supprime sans toucher aux réservations.

### Infrastructure (vérification réelle)

- **AC-12 — De bout en bout.** Sur une pile isolée : une réservation faite par le site produit deux e-mails dans Mailpit, un par partie. Mailpit arrêté : la réservation est confirmée, la ligne reste en attente ; Mailpit redémarré : l'e-mail part à l'essai suivant.

## 5. Hors périmètre

- Rappels, fin d'emprunt, notification d'avis *(équipe)*.
- Annulation (inexistante dans le MVP), préférences de notification, désabonnement.
- E-mails HTML, pièces jointes, calendrier (.ics).
- Interface d'administration de l'outbox ; purge des lignes envoyées (backlog).
- Passage de l'OTP d'EVOL-001 par l'outbox : exclu (arbitrage A1, code haché).

## 6. Évaluation technique

- **Base :** migration 0007, table `email_outbox` (§ plan, T1). Aucune donnée personnelle copiée.
- **Métier :** `services/notifications.py` (prévoir, prendre, enregistrer succès ou échec, texte des messages) ; `reservations.reserver` appelle `notifications.prevoir_confirmation`.
- **Données :** `repositories/outbox.py`.
- **Infrastructure :** `app/courriel.py` gagne un envoi générique (`envoyer_message`) qui réutilise la connexion SMTP existante ; `app/reprise_outbox.py` gère le fil de fond et les transactions courtes (via `session_scope`, frontière transactionnelle inchangée).
- **API :** aucune route ni aucun statut nouveau. Le frontend n'est pas modifié.
- **Risques :**
  - **R1 :** doublon (au moins une fois), accepté et documenté.
  - **R2 :** tâche bloquée par un SMTP lent : délai de 2 s par opération (EVOL-001), bail de 60 s > 6 × 2 s. La résolution DNS de `SMTP_HOST` n'est pas bornée par ce délai (même limite que pour la base, `db.py`) [revue, m4].
  - **R3 :** tests perturbés par la tâche : désactivée par la configuration des tests.
  - **R4 :** horloges [revue, I3]. Pendant l'envoi, seul le bail (`lease_until`) protège la ligne ; il est calculé par l'horloge de l'instance qui la prend et comparé par celle des autres. L'exclusivité suppose donc des horloges synchronisées à mieux que 60 s près ; un écart plus grand (recul d'horloge sous WSL2, journal EVOL-001) peut produire un doublon, couvert par la garantie « au moins une fois ». La garde par numéro d'essai empêche seulement d'écrire un résultat périmé.
- **Taille : M.**

## 7. Options et compromis (tranchés par l'agent, par délégation de l'équipe)

- **7.1 — Premier envoi.**
  - a) *(retenue)* uniquement par la tâche périodique (10 s) : un seul chemin d'envoi, plus simple à tester.
  - b) Envoi immédiat après le commit (`BackgroundTasks`) en plus de la reprise : quelques secondes gagnées, mais deux chemins concurrents à coordonner.
- **7.2 — Destinataire.**
  - a) *(retenue)* déduit de la réservation et du type (emprunteur ou propriétaire de l'objet) : aucune redondance en base.
  - b) Colonne `recipient_id` : explicite, mais redondante avec la réservation.
- **7.3 — Jeton du bail.**
  - a) *(retenue)* le numéro d'essai, incrémenté à chaque prise, sert de garde : aucune colonne en plus.
  - b) Un UUID par prise : équivalent, une colonne de plus.

## 8. MVP et itérations

- **MVP :** AC-1 à AC-12.
- **Backlog :** purge des lignes envoyées, notification d'avis, rappels (si l'équipe les décide un jour).

## 9. Questions ouvertes (pour la validation finale de l'équipe)

- Les décisions *(agent)* du § 4 et les options du § 7.
- Hypothèse et métrique laissées « non renseignées ».
