# Revue du plan PLAN-EVOL-002 (et de la fiche EVOL-002)

- **Relecteur :** le sous-agent `reviewer` (lecture seule), lancé par l'agent le 2026-12-19. C'est la seule critique du plan demandée par l'équipe (« une revue ciblée du plan »). Ce n'est pas une revue par un pair.
- **Objet :** la première version de la fiche et du plan (avant tout code de production ; les tests de l'étape 1 étaient écrits pendant la revue).
- La critique est recopiée telle quelle ci-dessous. Les suites données par l'agent sont à la fin.

---

Revue ciblée de la fiche EVOL-002 et de PLAN-EVOL-002 (2026-12-19, sous-agent `reviewer`)

J'ai comparé la fiche et le plan au code existant : db.py, courriel.py, services, repositories et router des réservations, dependencies.py, main.py, config.py, conftest.py et test_architecture.py. Je n'ai rien relevé de critique. Les décisions de l'équipe ne sont pas remises en cause.

## Important

**I1 — T2, étape 3 : `FOR UPDATE` posé sur une jointure verrouille aussi `reservations`, `items` et `users`.**
- **Constat.** Le plan dit que le texte du message est construit « dans la même transaction (lecture de la réservation, de l'objet et des deux comptes, une requête) ». Si cette requête est celle qui porte `FOR UPDATE SKIP LOCKED`, PostgreSQL verrouille les lignes de toutes les tables jointes.
- **Conséquence.**
  - Un `POST /reservations` sur le même objet est bloqué, ou l'outbox le saute à tort. En effet, la vérification de la FK `items` pose un `FOR KEY SHARE` sur la ligne de l'objet, qui entre en conflit avec `FOR UPDATE`.
  - Une mise à jour d'un compte ou d'un objet peut aussi attendre. AC-8 ne serait vrai qu'en apparence.
- **Proposition.** Écrire `with_for_update(skip_locked=True, of=EmailOutbox)`, ou faire la sélection verrouillée sur `email_outbox` seule et la lecture du contenu dans une seconde requête sans verrou. Le dire dans T2 et ajouter un test : une transaction qui insère une réservation sur le même objet n'empêche pas la prise, et inversement.

**I2 — AC-2 (« l'écriture de l'outbox qui échoue annule la réservation ») : le test prévu ne prouve rien au niveau du service.**
- **Constat.** La fixture `session` ne valide ni n'annule rien. Seul `session_scope`, appelé via `get_db`, fait le rollback. Un test de service montre seulement que l'exception remonte.
- **Proposition.** Faire le test au niveau HTTP. Avec `client`, on remplace la fonction d'insertion de `repositories/outbox` par une version qui lève une erreur. Then : réponse non 201 (ou exception, selon `raise_server_exceptions`), et zéro ligne dans `reservations` et dans `email_outbox`, vérifié par une session neuve. Le test de service peut rester en plus, mais il ne suffit pas pour AC-2.

**I3 — Fiche, R4 (horloge) : l'affirmation est fausse, et le plan vise plusieurs instances.**
- **Constat.** « Le bail reste exclusif grâce au verrou de ligne et à la garde par numéro d'essai » est inexact :
  - le verrou de ligne disparaît au commit de « prendre », donc avant l'envoi ;
  - pendant l'envoi, seul `lease_until` protège la ligne. Il est calculé par l'horloge Python de l'instance A et comparé par celle de l'instance B ;
  - la garde T3 empêche seulement d'écrire un résultat périmé, pas un second envoi.
- **Conséquence.** Une horloge en retard ou en avance de plus de 60 s (cas WSL2 déjà observé) peut provoquer un double envoi. Le risque reste couvert par le « au moins une fois », mais la documentation le décrit mal.
- **Proposition (au choix, une seule ligne de plan).**
  - Corriger R4 et ADR-011 : l'exclusivité du bail suppose des horloges synchronisées ; sinon, un doublon est possible et accepté.
  - Ou calculer le bail avec l'horloge de la base (`now() + interval '60 s'`). Cela entre en conflit avec T7 (heure fixée dans les tests). La première option est donc la plus simple.

## Mineur

**m1 — T5 : `db.session_scope` est un générateur nu, pas un gestionnaire de contexte.**
- **Constat.** `get_db` l'utilise par `yield from`. Dans `reprise_outbox.py`, il faut `contextlib.contextmanager(session_scope)(get_session_factory())`. Un `with session_scope(...)` direct échouerait, et un `next()` sans fermeture ne validerait jamais.
- **Proposition.** Le préciser dans T5. Cela ne change pas la frontière transactionnelle.

**m2 — T2/T5 : blocage en tête de file.**
- **Constat.** Si « prendre » lève une exception sur une ligne (par exemple pendant la construction du texte), le rollback annule aussi `attempts += 1`. La même ligne, toujours première par `ORDER BY next_attempt_at, id`, est reprise à chaque passage, et toute l'outbox est bloquée. Le cas est peu probable (FK et NOT NULL), mais il n'est ni traité ni testé.
- **Proposition.** Construire le texte après le commit de la prise, dans une transaction de lecture séparée qui ne touche pas au bail. Ou au moins documenter le risque.
- **Même idée pour l'envoi.** Une exception autre qu'`EnvoiImpossible` pendant l'envoi interrompt le passage. La ligne attend alors l'expiration de son bail, et seule l'étape 1 de T2 l'abandonne au 5e essai. Nous proposons d'enregistrer toute exception de l'envoi comme un échec, journalisé avec l'identifiant seul.

**m3 — T7 : `next_attempt_at` dépend de `Maintenant`.**
- **Constat.** Les tests de l'API surchargent aujourd'hui `Aujourdhui`, pas `Maintenant`. Un test qui fixe l'un sans l'autre produit des dates incohérentes. Sans conséquence en production.
- **Proposition (simplification possible).** Mettre `server_default=now()` sur `next_attempt_at` et ne rien passer à `reserver`. Sinon, surcharger les deux dépendances dans les tests de l'API.

**m4 — T6 : temps d'arrêt.**
- **Constat.** À l'arrêt, le fil peut être au milieu d'un échange SMTP, jusqu'à environ 12 s. Le délai de 2 s ne borne pas non plus la résolution DNS de `SMTP_HOST`, comme pour la base (db.py).
- **Proposition.** Faire `join(timeout=…)` sur le fil démon dans le `lifespan`, et mentionner la résolution DNS dans R2.

## Points vérifiés, sans remarque

- La FK `email_outbox.reservation_id` sans `ON DELETE` est acceptable : aucune suppression de réservation ni d'objet n'existe.
- `_vider_les_tables` couvrira la nouvelle table, car elle passe par `Base.metadata`.
- Les services restent sans sqlalchemy ni fastapi, et le contrôle existant de `test_architecture.py` suffit.
- Le sujet du message est fixe et le destinataire est un `EmailStr` lu en base : pas d'injection d'en-tête.
- La garde T3 (`attempts` + `status`) est correcte : un succès tardif est accepté si personne n'a repris la ligne, et il est refusé dans le cas contraire.
- Chaque AC de 1 à 11 a au moins un test prévu. AC-2 est à compléter (voir I2).

---

## Suites données par l'agent (2026-12-19)

Toutes les remarques sont retenues ; le plan et la fiche sont modifiés, les passages concernés sont marqués [revue, …].

- **I1 :** la requête verrouillée ne porte que sur `email_outbox` (`FOR UPDATE OF email_outbox SKIP LOCKED`, sans jointure) ; le contenu est lu par une requête séparée, sans verrou. Test ajouté : une réservation non validée sur le même objet ne bloque pas la prise, et une prise non validée ne bloque pas une nouvelle réservation.
- **I2 :** AC-2 (échec de l'outbox) est testé par HTTP, avec vérification par une session neuve.
- **I3 :** option 1 retenue. R4 et ADR-011 disent que l'exclusivité du bail suppose des horloges à peu près synchronisées entre instances ; sinon, un doublon est possible et accepté (« au moins une fois »).
- **m1 :** `reprise_outbox.py` enveloppe `session_scope` avec `contextlib.contextmanager`.
- **m2 :** la prise ne fait que poser le bail (transaction 1) ; le texte est construit dans une transaction de lecture séparée ; toute exception pendant la construction ou l'envoi est enregistrée comme un échec (identifiant seul dans le journal).
- **m3 :** T7 conservé (heure en paramètre, cohérent avec EVOL-001) ; les tests qui lisent `next_attempt_at` par l'API fixent `Maintenant`.
- **m4 :** `join` borné à l'arrêt ; R2 mentionne la résolution DNS non bornée.
