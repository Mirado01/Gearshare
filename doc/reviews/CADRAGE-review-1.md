# Critique du reviewer — cadrage v1 (2026-12-15)

Sous-agent `reviewer`, lancé par l'agent principal sur le **brouillon** du premier rapport de cadrage (avant sa présentation à l'équipe). Texte recopié tel quel.

---

J'ai lu CLAUDE.md, le cahier des charges et `.claude/commands/*.md`. Pour le PDF, je me suis fié à tes extraits. Tes constats sur les commandes sont exacts : `fiche.md:7` cite la section 12, `demarrage.md:5` cite la section 16 et une « annexe », `bootstrap.md:14` et `demarrage.md:4` parlent de « 5 parcours », et `implementer.md:12` prévoit la review « d'un membre de l'équipe ».

**Critique**

1. **Le socle des TP (a) n'est pas tranché.** Si un code de TP existe ailleurs, reconstruire le socle est hors sujet, car l'évaluation porte sur les fonctionnalités ajoutées au socle. S'il n'existe pas, il faut un accord écrit pour que les 6 fonctionnalités deviennent le périmètre. C'est une question à poser à l'utilisateur avant l'étape 1, pas à classer comme simple « incohérence ».
2. **Des pistes facultatives sont devenues des exigences du MVP.** Le PDF (b) classe en facultatif « recherche filtrée » et « édition/archivage d'annonce ». Le MVP impose pourtant le filtre de disponibilité, la pagination, la modification et la désactivation d'objet. Il faut les marquer « option à valider ».
3. **Le parcours « Gérer une réservation » (c) devient vide.** Avec une confirmation immédiate et l'annulation hors MVP, il ne reste rien à documenter pour ce parcours. Il faut présenter 2 ou 3 options (acceptation/refus, annulation seule, ou parcours déclaré non couvert) : c'est le point d'arrêt n°3.
4. **Le statut `cancelled` existe sans aucun moyen d'annuler.** C'est une incohérence du modèle : soit on retire cette valeur, soit on inclut l'annulation.
5. **Le commit unique dans la dépendance cache la contrainte d'exclusion.** Si la violation n'apparaît qu'au commit, après le service, on ne peut pas la traduire proprement en 409 : on obtient un 500, ou une réponse déjà calculée en 201. Il faut un `flush()` dans le repository, une exception métier levée à ce moment-là, et le commit reste centralisé.

**Important**

6. **Des invariants ne sont garantis qu'en Python alors qu'ils sont exprimables en base :**
   - `reviews.author_id = borrower` : on peut supprimer `author_id` (il se déduit de la réservation), ou poser une FK composite `(reservation_id, author_id)` vers `UNIQUE(id, borrower_id)`.
   - Email normalisé : index unique sur `lower(email)` ou type `citext`.
   - `period` : NOT NULL, bornes non infinies, `CHECK (NOT isempty(period))`.
   - `status` : NOT NULL.
7. **Le choix `daterange` / `tstzrange` est structurant et reste laissé ouvert.** Il faut le soumettre comme option. Il décide des fuseaux horaires, de la granularité des créneaux et du sens de « créneau passé ».
8. **Des cas limites manquent :**
   - dates inversées ou égales (422) ;
   - créneau adjacent accepté ;
   - réservation d'un objet désactivé ;
   - désactivation d'un objet qui a des réservations futures ;
   - modification d'email en doublon (409) ;
   - changement de mot de passe sans l'ancien ;
   - liste vide, page hors bornes, `limit` maximal ;
   - avis sur une réservation non terminée ou d'autrui, et second avis (409).
9. **Testabilité de l'avis.** L'API interdit les créneaux passés, donc les tests doivent insérer des réservations passées par fixture en base. C'est à prévoir dans le plan.
10. **Les risques 401/403 sont incomplets :**
    - politique 403 ou 404 à décider une fois et à inscrire dans la matrice ;
    - JWT expiré côté frontend : un 401 du backend doit purger le cookie et rediriger vers la connexion ;
    - pas de révocation possible du JWT, donc la déconnexion supprime seulement le cookie (à documenter) ;
    - un utilisateur supprimé avec un jeton encore valide doit recevoir un 401.
11. **Le flux d'équipe (f) n'a pas de solution honnête tant que l'utilisateur est seul.** Proposer : sous-agent reviewer plus relecture humaine tracée, en précisant que ce n'est pas une review par un pair. Pour le premier commit sur `main`, il faut une autorisation explicite écrite dans le journal.
12. **L'étape 1 est trop grosse.** Elle doit être découpée. La Phase D de `/bootstrap` (une matrice d'autorisation testée ligne par ligne) n'a pas de sens avant les features : la matrice doit se construire au fil des features.

**Mineur**

13. **Rôles :** dire explicitement qu'il n'y a pas d'admin et que les « rôles » sont propriétaire/emprunteur par ressource. C'est une hypothèse à faire valider.
14. **`category` :** TEXT libre ou table, c'est une question ouverte. Si TEXT, poser un CHECK sur la liste des valeurs.
15. **Les FK n'ont pas de politique `ON DELETE`.** Proposer RESTRICT. La suppression de compte (« gérer son compte », RGPD) est un oubli à classer en option.
16. **Migrations :**
    - le `downgrade` doit retirer la contrainte d'exclusion, et ne pas forcément retirer `btree_gist` ;
    - l'application automatique au démarrage contredit « relue avant application », donc il faut documenter qui relit et quand ;
    - `depends_on: service_healthy` pour la base.
17. **CSRF :** SameSite=Lax ne protège pas un GET qui modifie des données. Imposer POST pour toute mutation côté frontend, déconnexion comprise.
18. **Énumération d'utilisateurs :** l'inscription renverra forcément un 409 sur un email déjà pris. C'est un compromis à documenter, pas un risque qu'on éliminera.
19. **Dépendances :** argon2-cffi et pwdlib sont à trancher dans un ADR, chacune avec sa justification.

L'ordre de la feuille de route est correct, recherche placée après réservation comprise, sous réserve des points 1 à 3.

---

## Suites données (par l'agent, dans le rapport v1 présenté à l'équipe)

- Intégrées : 1 (devenu la question Q1), 2, 3, 4, 5 (`flush()` dans le repository), 6, 7, 8 (partiellement, renvoyé aux fiches), 9, 10, 11, 12, 13, 15, 16, 17, 18, 19.
- Nuancées : 2 — la désactivation d'objet est recommandée malgré son statut facultatif (sinon un objet publié ne peut jamais être retiré) ; 17 — jeton CSRF gardé en option, SameSite=Lax + POST étant le niveau vu en cours.
