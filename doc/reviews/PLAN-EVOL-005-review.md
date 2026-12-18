# Revue du plan PLAN-EVOL-005 (et de la fiche EVOL-005)

- **Relecteur :** sous-agent `reviewer` (lecture seule), lancé par l'agent le 2026-12-18. Ce n'est pas une revue par un pair.
- **Objet :** `doc/features/EVOL-005-suggestions-de-disponibilites.md` et `doc/implementation-plans/PLAN-EVOL-005-suggestions-de-disponibilites.md`, dans leur première version.
- La critique est recopiée telle quelle ci-dessous. Les suites données par l'agent sont à la fin.

---

Revue critique de la fiche EVOL-005 et du plan PLAN-EVOL-005 (lecture seule, 2026-12-18)

Fichiers relus :
- /home/mirado/Projets/GearShare/doc/features/EVOL-005-suggestions-de-disponibilites.md
- /home/mirado/Projets/GearShare/doc/implementation-plans/PLAN-EVOL-005-suggestions-de-disponibilites.md

Code confronté au plan :
- backend/app/services/reservations.py, routers/reservations.py, repositories/reservations.py (`periodes_non_terminees`), schemas/reservations.py (`PeriodeRead`), dependencies.py (`get_aujourd_hui`)
- frontend/app/pages_materiel.py, api_client.py (`lire_periodes`, `_envoyer`), templates/materiel.html
- frontend/tests (`selon_chemin` dans aides_formulaires.py, test_annonce.py)
- backend/tests/test_api_reservations.py

Verdict : aucun point critique. Le découpage en couches est conforme à CLAUDE.md :
- fonction pure dans le service ;
- route sans règle ;
- aucune migration ;
- frontend sans calcul de dates.

Les statuts sont conformes : 404, 422, 401, 503, et pas de 403. Les tests sont prévus avant le code, et l'algorithme T2 est juste aux bornes si on l'applique littéralement, sauf l'ambiguïté signalée en I1. Les remarques ci-dessous portent sur des imprécisions qui peuvent produire un bug ou une traçabilité inexacte.

## Critique

Aucun.

## Important

**I1 — Pseudo-code T2 ambigu sur la dernière plage quand 5 plages sont déjà émises.**
- Constat : T2 dit « on s'arrête dès que c > J+59 ou que 5 plages sont émises. À la fin, [c, J+59] est émise si c ≤ J+59 ». Si la boucle s'arrête parce que 5 plages sont émises, c est en général ≤ J+59. Une lecture littérale émet alors une 6e plage. Le test AC-5 attraperait ce bug à condition d'avoir plus de 5 plages et de vérifier la longueur exacte. Mais le plan est la spécification : il doit être juste en lui-même.
- Emplacement : plan, T2, 3e puce.
- Proposition : ajouter la condition « et moins de 5 plages émises » à l'émission finale, ou plus simplement calculer toutes les plages puis renvoyer `[:maximum]` (60 jours au plus, coût nul). Dans `test_au_plus_cinq_plages_les_plus_proches`, vérifier le contenu exact des 5 plages, pas seulement `len == 5`, avec un cas où la 6e plage serait la plage finale [c, J+59].

**I2 — Les bornes exactes des tests AC-3 et AC-4 ne sont pas fixées, alors que le risque n° 1 (R1) est l'erreur d'un jour.**
- Constat : les noms des tests (`test_reservation_apres_la_fenetre_ignoree`, `test_reservation_couvrant_la_fin_de_fenetre`, `test_suggestions_ignore_reservation_terminee`…) ne disent pas quelles dates seront utilisées. Une réservation « après la fenêtre » à J+80, ou « terminée » à J-10, passerait même avec une erreur d'un jour.
- Emplacement : plan, étapes 1 et 2, liste des tests ; fiche AC-3.
- Proposition : imposer les valeurs aux bornes dans le plan.
  - Réservation commençant à J+59 → dernière plage …→ J+58.
  - Réservation commençant à J+60 → dernière plage …→ J+59 (ignorée).
  - Réservation en cours finissant à J → première plage J+1.
  - Réservation finie à J-1 → ignorée : test API, car c'est le filtre `end_date >= jour` du repository qui joue.
  - Plage d'un seul jour à la borne finale : réservation finie à J+58 → [J+59, J+59].
  - Plage d'un seul jour en J : réservation commençant à J+1 → [J, J].

  Ce sont exactement les endroits où un `<` remplace un `<=`. Il n'y a pas besoin de nouveaux tests : il suffit de préciser les données des tests prévus, plus éventuellement les deux plages d'un jour en J et en J+59.

**I3 — Le test 503 est mal tracé : fichier absent de l'étape et nom de test inexistant.**
- Constat : l'étape 2 annonce un ajout de cas au paramétrage de `test_api_reservations.py::test_base_injoignable_503`. Ce fichier n'est pas dans la liste « Fichiers » de l'étape 2, qui ne cite que `test_api_suggestions.py`. Et la traçabilité cite `test_suggestions_base_injoignable_503`, qui n'existera pas : ce sera un cas paramétré, par exemple `test_base_injoignable_503[GET-/items/1/suggestions]`.
- Emplacement : plan, étape 2, « Fichiers » et liste des tests ; section « Traçabilité », AC-8.
- Proposition : ajouter `backend/tests/test_api_reservations.py` aux fichiers de l'étape 2, et écrire dans la traçabilité le vrai nom avec son identifiant de paramètre. CLAUDE.md interdit de modifier un fichier hors plan sans le dire.

## Mineur

**m1 — Ce que renvoie le service ne correspond pas à `PeriodeRead.model_validate`.**
- Constat : d'après T1, `plages_libres` renvoie des couples. Le router existant fait `PeriodeRead.model_validate(r)`, avec `from_attributes=True`, sur des objets `Reservation`. Un tuple ne passera pas tel quel.
- Emplacement : plan, T1 et étape 2.
- Proposition : soit le service renvoie un petit dataclass gelé `Plage(start_date, end_date)` (cohérent avec `EntreeHistorique`, compatible `from_attributes`), soit le router construit `PeriodeRead(start_date=d, end_date=f)`. À fixer dans le plan pour éviter un ajustement à l'implémentation.

**m2 — Le contrôle d'existence de l'objet est dupliqué dans le service.**
- Constat : `suggestions(session, item_id, jour)` refait ce que fait déjà `periodes(session, item_id, jour)` : `ObjetIntrouvable`, puis `periodes_non_terminees`.
- Emplacement : plan, étape 1, « Changements ».
- Proposition : `suggestions` appelle `periodes(...)`, puis `plages_libres` sur les couples (start_date, end_date). Une seule règle, un seul endroit.

**m3 — AC-15 de la fiche contredit le plan sur les assertions modifiées.**
- Constat : AC-15 dit « sans modification de leurs assertions, à l'exception des doubles de l'API ». Or l'étape 4 modifie aussi une assertion : la liste exacte des requêtes de `test_annonce.py` (l. 24-25), qui doit inclure `/items/5/suggestions`. Le plan le reconnaît (R2), mais pas la fiche.
- Emplacement : fiche AC-15 ; plan, étape 4.
- Proposition : ajouter à AC-15 « … et la liste exacte des requêtes attendues dans `test_annonce.py` ». Vérification faite : `selon_chemin` lève une `KeyError` sur un chemin inconnu, et les quatre fichiers listés (test_annonce, test_reserver, test_avis, test_messages_precis) sont bien les seuls qui affichent la page d'annonce. La liste est donc complète.

**m4 — Les compteurs de tests de la traçabilité vont vieillir.**
- Constat : la traçabilité d'AC-15 cite les chiffres « 416 » et « 407 ». Ils seront faux dès l'étape 1.
- Emplacement : plan, traçabilité AC-15.
- Proposition : écrire « suites complètes existantes (n avant EVOL-005) », puis coller la sortie réelle à la fin.

**m5 — « 60 » écrit en dur dans le frontend.**
- Constat : le message « Aucune disponibilité dans les 60 prochains jours. » recopie un paramètre métier (`FENETRE_SUGGESTIONS`). Ce n'est pas une règle exécutée, mais si la fenêtre change dans le backend, le texte devient faux sans qu'aucun test ne casse.
- Emplacement : fiche AC-11 ; plan, étape 4.
- Proposition : accepter la duplication en le documentant d'une ligne (choix d'affichage), ou formuler le message sans chiffre. Pas d'autre mécanisme.

**m6 — `test_reservation_preremplie_suit_le_chemin_existant` n'apporte presque rien.**
- Constat : le POST ne sait pas que les dates viennent d'un préremplissage. Ce test refait un test existant de test_reserver.py. Ce n'est pas faux, mais la valeur ajoutée est faible.
- Emplacement : plan, étape 4.
- Proposition : le garder comme test d'enchaînement (GET avec `?debut&fin`, extraction des `value`, POST de ces valeurs, 303), pour qu'il vérifie vraiment le passage du lien à la réservation. Sinon, le retirer et relier AC-13 aux tests existants de test_reserver.py.

## Points vérifiés sans remarque

- T2 aux bornes, avec la correction I1 : J inclus ; réservation commençant à J (pas de plage vide, car `debut > c` est faux) ; réservation en cours rognée (`c = max(c, fin+1)`) ; réservations adjacentes (pas de plage vide) ; jour unique entre deux réservations ; réservation au-delà de J+59 (plage [c, J+59], puis c > J+59) ; fenêtre entièrement réservée (`[]`).
- Le service est robuste même pour une période terminée passée à la fonction pure.
- AC-9 : les tests de l'API fixent `get_aujourd_hui` sur 2030 (test_api_reservations.py l. 22 et 29). Une implémentation fondée sur l'horloge réelle échouerait donc. Un seul test daté suffit.
- AC-14 : `_envoyer` transforme déjà un 503 en `BackendIndisponible`, et les statuts inattendus donnent un 502. Le contrat de `lire_suggestions` est cohérent avec `lire_periodes`.
- R3 : `value="{{ saisie.debut }}"` est échappé par l'autoéchappement de Jinja2, y compris les guillemets. Le test `"><script>` prévu est suffisant.
- Les liens de suggestion sont construits à partir de dates renvoyées par l'API, et non à partir d'une saisie : aucune injection dans l'URL.

---

## Suites données (agent, 2026-12-18)

Toutes les remarques sont intégrées ; aucune n'est écartée.

- **I1, intégrée** (plan, T2) : toutes les plages de la fenêtre sont calculées, puis `[:maximum]` est renvoyé. Le test AC-5 vérifie le contenu exact des 5 plages, dans un cas où la 6e serait la plage finale.
- **I2, intégrée** (plan, étapes 1 et 2, et traçabilité) : les dates aux bornes sont imposées dans les données des tests, comme proposé. Deux tests sont ajoutés pour les plages d'un seul jour en J et en J+59.
- **I3, intégrée** (plan, étape 2 et traçabilité) : `backend/tests/test_api_reservations.py` est ajouté aux fichiers de l'étape 2, et le test est tracé sous son nom paramétré.
- **m1, intégrée** (plan, T1) : le dataclass gelé `Plage(start_date, end_date)` est validé par `PeriodeRead.model_validate`.
- **m2, intégrée** (plan, étape 1) : `suggestions` appelle `periodes(...)`.
- **m3, intégrée** (fiche, AC-15) : la phrase est précisée. **C'est une correction d'une fiche déjà validée, à confirmer par l'équipe.**
- **m4, intégrée** (plan, traçabilité AC-15) : les chiffres sont remplacés par « suites complètes existantes », et la sortie réelle sera collée à la fin.
- **m5, intégrée par la première option** (plan, T4) : le texte validé d'AC-11 est conservé, et la duplication du « 60 » est documentée comme un choix d'affichage. Nous ne changeons pas un texte validé par l'équipe sans son accord.
- **m6, intégrée** (plan, étape 4) : le test devient un enchaînement complet (GET avec `?debut&fin`, extraction des `value`, POST, 303).
