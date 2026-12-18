# Vérification — FEATURE-006 et MVP GearShare (2026-12-18)

Rapport rédigé par l'agent à partir de commandes réellement exécutées sur la branche `feature/laisser-un-avis` (`5b69d9c`). Ce n'est pas une validation : la validation finale revient à l'équipe.

## 1. Suites de tests (une exécution chacune, séparément)

| Suite | Commande | Résultat |
|---|---|---|
| Backend | `docker compose run --build --rm backend pytest -q --cov=app --cov-report=term-missing` | **412 passed** en 133,83 s ; couverture **99 %** (849 instructions, 2 non couvertes : `check_config.py:46`, `dependencies.py:69`, antérieures à F6) |
| Frontend | `docker compose run --build --rm --no-deps frontend pytest -q --cov=app --cov-report=term-missing` | **376 passed** en 10,09 s ; couverture **99 %** (8 non couvertes, dont `api_client.py:479` et `:493`, deux branches défensives de `lire_avis`, et `pages_materiel.py:148,150`, de FEATURE-004) |

La suite backend vise la base `*_test` seulement (garde-fou) et prend le verrou consultatif PostgreSQL ; aucune autre exécution ne tournait en parallèle. La couverture est un indicateur, sans seuil.

## 2. Démarrage Docker et migrations (clone neuf)

- Clone **local** de la branche dans un dossier temporaire ; `.env` copié de `.env.example` ; projet `gearshare-verif`, ports 18000 (API) et 18080 (frontend).
- `docker compose -p gearshare-verif up --build -d --wait` : `db`, `backend` et `frontend` **healthy** ; volume neuf, donc les migrations 0001 à 0005 sont appliquées au démarrage.
- `alembic current` → **`0005 (head)`**. Aller-retour de 0005 testé sur la base de test (`test_migration_0005_aller_retour`), une seule tête (`test_une_seule_tete_de_migration`).

## 3. Parcours de bout en bout (frontend réel + API réelle, sur le clone)

Script de l'agent (hors dépôt), qui parle au frontend comme un navigateur (cookies, jeton anti-CSRF, redirections non suivies) et à l'API par HTTP. **Une seule écriture SQL directe**, dans la base du **clone** : reculer les dates d'une réservation, car l'API refuse à juste titre toute réservation dans le passé (méthode prévue par le plan, revue du plan I3).

Première exécution interrompue par **une erreur du script** : il cherchait le jeton anti-CSRF sur `/historique`, qui n'a pas de formulaire quand aucun avis n'est possible. Le script lit désormais le jeton sur `/profil` (même cookie pour tout le navigateur) et utilise des e-mails uniques. Les sections 1 à 5 avaient réussi lors de cette première passe. Seconde exécution, complète :

```
    == 1. Inscription, connexion, déconnexion
    OK    inscription preteur 
    OK    connexion preteur 
    OK    profil preteur 
    OK    inscription emprunteur 
    OK    connexion emprunteur 
    OK    profil emprunteur 
    OK    inscription tiers 
    OK    connexion tiers 
    OK    profil tiers 
    OK    déconnexion 
    OK    reconnexion du tiers 
    OK    inscription en double refusée (409) 
    == 2. Publication
    OK    publication 
    OK    publication invalide (422) 
    == 3. Recherche et consultation
    OK    recherche trouve l'annonce 
    OK    recherche sans résultat 
    OK    annonce affichée, titre échappé 
    OK    annonce sans avis 
    == 4. Réservation
    OK    réservation confirmée 
    OK    créneau chevauchant refusé (409) 
    OK    réserver son propre objet refusé (403) 
    OK    seconde réservation (API, 201) 
    == 5. Historique
    OK    emprunteur : emprunt à venir avec e-mail du prêteur 
    OK    emprunteur : pas de formulaire d'avis (non terminé) 
    OK    prêteur : prêt avec e-mail de l'emprunteur 
    OK    tiers : historique vide 
    OK    isolation API (?user_id ignoré) 
    == 6. Avis
    OK    avis sur emprunt non terminé refusé (409) 
       SQL (base du clone) : UPDATE reservations SET start_date = current_date - 5, end_date = current_date - 3 WHERE id = 6; -> UPDATE 1 
    OK    dates reculées dans la base du clone 
    OK    formulaire d'avis proposé 
    OK    avis par un tiers refusé (403) 
    OK    avis par le prêteur refusé (403) 
    OK    note invalide refusée (422), saisie conservée 
    OK    avis déposé (303) 
    OK    confirmation et « Avis déposé » 
    OK    second avis refusé (409) 
    OK    annonce : moyenne et avis échappé 
    OK    annonce : aucune identité de l'auteur 
    OK    API : avis anonymes {'count': 1, 'average': 4.0, 'reviews': [{'id': 1, 'rating': 4, 'comment': 'Très bien <i>vraiment</i>.\nMerci.', 'created_at': '2026-12-18T10:11:20.425209Z'}]}
    == 7. Protections d'accès
    OK    401 sans jeton GET /users/me 
    OK    401 sans jeton GET /items 
    OK    401 sans jeton GET /items/2/reviews 
    OK    401 sans jeton POST /reviews 
    OK    401 sans jeton POST /reservations 
    OK    401 sans jeton GET /users/me/borrowings 
    OK    frontend sans session /historique → connexion 
    OK    frontend sans session /materiel/2 → connexion 
    OK    frontend sans session /materiel → connexion 
    OK    frontend sans session /profil → connexion 
    OK    POST avis sans CSRF → 403 
    
    BILAN : 50 / 50 contrôles réussis
```

Journaux du backend du clone : 104 × 200, 13 × 201, 6 × 401, 4 × 403, 6 × 409, 3 × 422 ; **aucune 500** ni trace d'exception (backend et frontend).

Le clone a ensuite été démonté seul (`down -v --rmi local`, après un garde-fou qui ne listait que des conteneurs `gearshare-verif-*`). Le volume de travail `gearshare_pgdata` est intact ; aucune donnée de travail n'a été lue ni modifiée.

## 4. Les six fonctionnalités officielles

| Fonctionnalité (cahier des charges § 2) | Fiche | Backend | Frontend | Vérifiée de bout en bout |
|---|---|---|---|---|
| 1. Gérer son compte | FEATURE-001 | `POST /users`, `POST /auth/login`, `GET /users/me` | inscription, connexion, profil, déconnexion | section 1 |
| 2. Publier du matériel | FEATURE-002 | `POST /items`, `GET /items/{id}` | `/materiel/nouveau`, `/materiel/{id}` | section 2 |
| 3. Rechercher du matériel | FEATURE-003 | `GET /items?q=` | `/materiel?q=` | section 3 |
| 4. Réserver sur un créneau | FEATURE-004 | `POST /reservations`, `GET /items/{id}/reservations` | formulaire de l'annonce | section 4 |
| 5. Historique des prêts | FEATURE-005 | `GET /users/me/borrowings`, `/loans` | `/historique` | section 5 |
| 6. Avis après un emprunt | FEATURE-006 | `POST /reviews`, `GET /items/{id}/reviews` | formulaire de l'historique, partie « Avis » | section 6 |

## 5. Cohérence et protections

- **Frontend ↔ backend ↔ base :** le frontend n'appelle que l'API (`test_le_code_du_frontend_n_importe_aucun_acces_aux_donnees`, `test_la_configuration_du_frontend_n_a_aucune_variable_de_base`) ; la base n'est que sur le réseau interne `donnees` (ADR-008) ; les services n'importent ni SQLAlchemy ni FastAPI (`test_services_n_importent_ni_sqlalchemy_ni_fastapi`).
- **Accès :** 401 sans jeton sur les routes protégées, redirection vers la connexion sans session, 403 sans jeton anti-CSRF (section 7) ; 403 pour réserver son objet ou évaluer l'emprunt d'un autre.
- **Isolation :** historique d'un tiers vide, paramètre `?user_id` sans effet, avis publics sans identité.
- **Intégrité en base :** UNIQUE (e-mail sans casse, un avis par emprunt), clés étrangères, CHECK (titre, description, période, note, commentaire), contrainte d'exclusion des créneaux.

## 6. Limites restantes (connues et documentées)

- Jeton JWT non révocable à la déconnexion (ADR-005, ADR-007).
- Pas d'annulation de réservation, de clôture explicite d'un prêt, de modification d'avis (décisions de l'équipe F4 D3, F5 D2, F6 D4).
- Pas de pagination de l'historique ni des avis ; auteur d'un avis déductible par le propriétaire (F6, limites).
- « Emprunt terminé » vérifié par le service, pas par la base (dépend du jour).
- Pages d'erreur du framework encore en JSON pour les routes inconnues du frontend (runbook, « Ce qui reste à faire »).
- La pile de travail `gearshare` n'a pas été relancée : sa base passera à 0005 au prochain `docker compose up --build -d` après la fusion (migration additive).
