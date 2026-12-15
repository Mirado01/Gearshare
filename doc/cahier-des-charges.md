# Cahier des charges — GearShare

## 1. Présentation du projet

GearShare est une plateforme de prêt de matériel entre étudiants.

Elle permet aux étudiants de publier du matériel qu'ils souhaitent prêter, de rechercher des équipements disponibles, de réserver du matériel sur un créneau et de suivre leurs prêts et emprunts.

## 2. Fonctionnalités officielles

Le projet doit permettre aux utilisateurs de :

1. Gérer leur compte.
2. Publier du matériel à prêter.
3. Rechercher du matériel disponible.
4. Réserver du matériel sur un créneau.
5. Consulter leur historique de prêts.
6. Laisser un avis après un emprunt.

Aucune fonctionnalité supplémentaire ne sera considérée comme obligatoire sans justification et validation.

## 3. Architecture cible obligatoire

L'application doit respecter une architecture en trois services indépendants :

- Frontend : application Python.
- Backend : API REST développée avec FastAPI.
- Base de données : PostgreSQL.

Le frontend communique exclusivement avec le backend par HTTP/JSON.

Le backend est le seul composant autorisé à accéder à la base de données.

Les trois services doivent être conteneurisés et orchestrés avec Docker Compose.

Un seul `docker compose up` doit permettre de démarrer l'ensemble de l'application.

## 4. Stack technique imposée

| Composant | Technologie |
|---|---|
| Langage | Python 3.12+ |
| Backend | FastAPI |
| ORM | SQLAlchemy 2.0 |
| Migrations | Alembic |
| Base de données | PostgreSQL 17 |
| Frontend | Python |
| Authentification | JWT |
| Sécurité des mots de passe | Hachage sécurisé |
| Tests | pytest |
| Conteneurisation | Docker et Docker Compose |

Cette stack ne doit pas être remplacée sans autorisation explicite.

## 5. Exigences de qualité

Le projet doit présenter :

- Une architecture claire et maintenable.
- Une séparation des responsabilités entre frontend, backend et base de données.
- Une gestion sécurisée de l'authentification et des autorisations.
- Des tests des cas nominaux et des cas d'erreur.
- Une gestion cohérente des données et des erreurs.
- Une documentation technique suffisante.
- Un démarrage reproductible depuis un nouveau clonage du dépôt.

## 6. Exigences relatives à l'utilisation de l'agent IA

L'agent IA doit être utilisé comme assistant de développement, sous contrôle humain.

Chaque fonctionnalité suit un processus de validation :

1. Rédaction de la fiche fonctionnelle.
2. Analyse technique.
3. Élaboration du plan d'implémentation.
4. Validation humaine du plan.
5. Implémentation progressive.
6. Exécution des tests.
7. Review indépendante.
8. Corrections.
9. Validation humaine finale.

Les décisions techniques importantes doivent être justifiées et documentées.

Les prompts significatifs, plans, reviews, erreurs rencontrées, corrections et validations humaines doivent être conservés dans la documentation du projet.

Aucune trace ne doit être inventée ou reconstruite comme si elle était authentique.

## 7. Principes de développement

- Développer progressivement, fonctionnalité par fonctionnalité.
- Ne pas générer toute l'application en une seule demande.
- Vérifier chaque étape avant de poursuivre.
- Associer les critères d'acceptation à des tests.
- Ne pas désactiver un test pour faire passer artificiellement la validation.
- Ne pas effectuer de fusion Git sans validation humaine.
- Documenter les choix, les compromis et les difficultés.

## 8. Périmètre et évolutions

La priorité est de réaliser correctement les fonctionnalités officielles.

Toute fonctionnalité supplémentaire devra être justifiée par sa valeur, son coût et son impact sur la complexité du projet, puis validée humainement.

## 9. Référence pédagogique

La synthèse du cours est conservée dans :

`doc/sources/synthese_cours_developpement_gearshare.pdf`

Elle constitue la référence pédagogique et technique complémentaire de ce cahier des charges.
