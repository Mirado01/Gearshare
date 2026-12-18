# Prompts des évolutions post-MVP — 2026-12-18

Prompts réellement envoyés à l'agent (Claude Code), recopiés tels quels, dans l'ordre.

## Prompt 1 — Demande d'analyse

> Je souhaite faire évoluer GearShare avant de considérer le MVP comme définitivement terminé.
>
> Les quatre évolutions souhaitées sont :
>
> 1. **Vérification des adresses email par OTP**
>    - À l'inscription, envoyer un code de vérification par email.
>    - Le compte doit être vérifié avant de pouvoir utiliser les fonctionnalités nécessitant une authentification.
>    - Prévoir expiration du code, limitation des tentatives et renvoi du code.
>    - Prévoir une solution SMTP ou un fournisseur d'emails configurable.
>
> 2. **Notifications par email**
>    - Envoyer des emails lors des événements importants liés aux réservations.
>    - Prévoir les notifications utiles pour les propriétaires et les emprunteurs.
>    - Éviter les notifications en double.
>
> 3. **Photos du matériel**
>    - Photo facultative lors de la publication.
>    - Aperçu avant publication.
>    - Affichage sur les résultats de recherche et les pages des annonces.
>    - Image par défaut en l'absence de photo.
>    - Validation des formats et tailles côté backend.
>
> 4. **Photo de profil**
>    - Photo facultative.
>    - Ajout, remplacement et suppression.
>    - Avatar par défaut en l'absence de photo.
>
> 5. **Suggestions de disponibilités**
>    - Afficher des créneaux disponibles sur la page d'une annonce.
>    - Calculer les suggestions à partir des réservations existantes.
>    - Permettre de sélectionner un créneau pour préremplir le formulaire.
>    - La disponibilité doit toujours être vérifiée au moment de la réservation.
>
> ### Règles importantes
>
> - Un utilisateur non vérifié ne peut pas utiliser les fonctionnalités nécessitant une authentification.
> - Conserver les règles métier déjà validées.
> - Ne pas casser les six fonctionnalités existantes.
> - Conserver l'identité visuelle actuelle.
> - Privilégier une solution simple, sécurisée et adaptée à un MVP.
> - Ne pas ajouter de dépendances sans justification.
>
> ### Travail demandé pour le moment
>
> Ne commence aucune implémentation.
>
> Analyse le projet existant, le cahier des charges, les fiches de fonctionnalités, les ADR, le journal et l'architecture.
>
> Prépare :
> - Les fiches de fonctionnalités proposées pour ces évolutions.
> - Les règles métier à définir.
> - Les dépendances entre fonctionnalités.
> - Les éventuelles migrations de base de données.
> - Les choix techniques nécessaires.
> - Les risques de régression.
> - Un ordre d'implémentation raisonnable.
> - Une estimation de la complexité.
>
> Signale les décisions qui nécessitent mon accord au lieu de les prendre arbitrairement.
>
> Respecte CLAUDE.md et évite les analyses ou revues redondantes.
>
> Ne modifie aucun code. Ne fais aucun push ni merge. Ne lance pas /retex.
>
> Présente-moi le plan avant toute implémentation.

## Prompt 2 — Décisions sur le plan v1

> Le plan est globalement validé dans son orientation.
>
> ### 1. Périmètre
>
> Je confirme les cinq fiches EVOL-001 à EVOL-005.
>
> Elles correspondent à quatre grands besoins :
> - Emails : vérification OTP et notifications.
> - Photos du matériel.
> - Photo de profil.
> - Suggestions de disponibilités.
>
> Ces évolutions sont facultatives par rapport au cahier des charges officiel, mais elles font partie des améliorations que je souhaite intégrer à la version enrichie du MVP.
>
> Je valide également la révision de la décision de FEATURE-001 concernant l'absence de vérification email. Cette nouvelle exigence doit être documentée clairement.
>
> ### 2. Règles métier validées
>
> **OTP :**
> - 6 chiffres.
> - Expiration après 10 minutes.
> - Maximum 5 tentatives.
> - Renvoi possible toutes les 60 secondes.
> - Chaque renvoi invalide l'ancien code.
> - Code stocké sous forme hachée.
> - Les comptes existants sont considérés comme vérifiés lors de la migration.
>
> Un utilisateur non vérifié ne peut pas accéder aux fonctionnalités nécessitant une authentification.
>
> **Notifications :**
> - Email à l'emprunteur et au propriétaire lors de la création d'une réservation.
> - Pas de rappels automatiques pour cette version.
> - Notification après dépôt d'un avis reportée.
>
> **Photos :**
> - Une photo facultative par annonce.
> - JPEG, PNG ou WebP.
> - 2 Mo maximum.
> - Validation réelle du contenu de l'image.
> - Une image par défaut en l'absence de photo.
>
> **Photo de profil :**
> - Facultative.
> - Ajout, remplacement et suppression.
> - Affichage sur la page du profil uniquement dans un premier temps.
>
> **Suggestions :**
> - Disponibilités calculées sur les 60 prochains jours.
> - Maximum 5 suggestions.
> - Dates inclusives.
> - Suggestions indicatives : la vérification finale de disponibilité reste obligatoire lors de la réservation.
>
> ### 3. Points à préciser dans le plan technique
>
> Avant de finaliser les plans d'implémentation, clarifie deux points :
>
> - La stratégie de reprise des emails en attente. BackgroundTasks seul ne garantit pas leur livraison après un arrêt du processus. Je souhaite une solution raisonnable pour le MVP, sans introduire une infrastructure disproportionnée.
> - Le stockage des images. Privilégie PostgreSQL et Pillow si cela reste raisonnable, avec une architecture cohérente pour les photos d'annonces et les avatars.
>
> Le petit script JavaScript pour l'aperçu des images est acceptable s'il reste limité à cette fonctionnalité et n'introduit aucune dépendance externe.
>
> ### 4. Suite du travail
>
> Mets à jour le plan proposé avec ces décisions et présente les éventuels derniers arbitrages nécessaires.
>
> Ne commence toujours pas l'implémentation.
>
> Respecte CLAUDE.md, ne modifie pas le code et ne fais aucun push ni merge. Ne lance pas /retex.

## Prompt 3 — Arbitrages A1 à A4

> Je valide les quatre recommandations :
>
> - A1 : envoi direct de l'OTP, sans outbox. Le code reste haché en base ; en cas d'échec d'envoi, l'utilisateur peut demander un renvoi.
> - A2 : Mailpit comme quatrième service Compose, réservé au développement.
> - A3 : routes séparées PUT/DELETE /items/{id}/photo. La publication reste en JSON et l'échec de l'ajout de photo ne bloque pas la création de l'annonce.
> - A4 : tâche périodique de reprise intégrée au backend.
>
> Pour l'outbox, veille simplement à ce que le mécanisme de réservation des e-mails empêche réellement deux processus de traiter la même ligne simultanément, y compris si plusieurs instances du backend fonctionnent. Documente clairement la limite des doublons possibles après un envoi SMTP suivi d'un arrêt.
>
> Tu peux maintenant considérer ces quatre arbitrages comme validés et passer à la première fiche EVOL-005, selon la démarche prévue. Ne commence aucune implémentation avant les validations prévues. Pas de nouvelle analyse générale du plan ni de vérifications supplémentaires sans problème concret.

Le prompt 4 est la commande `/fiche` lancée par l'agent pour EVOL-005, avec en argument le résumé des décisions ci-dessus.
