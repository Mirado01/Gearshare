# Revue de la PR FEATURE-002 — Publier du matériel à prêter

- **Date :** 2026-12-17.
- **Objet :** `git diff main...feature/publier-materiel`, commits `15c8824` à `7580c79`.
- **Nature :** critique automatisée du sous-agent `reviewer`, en lecture seule. Ce n'est **pas** une review par un pair. Les suites ont été décidées par l'agent par délégation (demande de l'équipe du 2026-12-17) ; l'équipe fera la validation finale.
- **Contexte :** la revue a été lancée juste après l'étape 7 (vérification sur le clone), **avant** que l'agent ne l'ait consignée dans le journal et dans le § 7 du plan. C'est ce qui explique la remarque I1.

## Rapport du reviewer (recopié tel quel)

_Seule transformation : les titres sont décalés d'un niveau (`#` → `##`) pour s'imbriquer dans ce document ; le texte est inchangé._

## Revue de la PR FEATURE-002 « Publier du matériel à prêter » (`git diff main...feature/publier-materiel`, 15c8824..7580c79)

### Verdict

**Le code est bon à fusionner, mais la documentation doit d'abord être corrigée.**

- **Code :** je n'ai trouvé aucun défaut critique.
  - Le propriétaire vient toujours du jeton, et `extra="forbid"` est bien appliqué.
  - Le CSRF est vérifié en premier, l'échappement Jinja2 est en place et `no-store` est posé sur l'annonce.
  - Les couches sont respectées et il n'y a aucun `commit()` dispersé.
  - Les contraintes en base sont réelles et la migration 0003 est réversible.
- **Remarques de la revue du plan :** C1, I1, I2, I3 et m1 à m9 sont réellement traitées dans le code et les tests. Le tableau de suivi plus bas le montre point par point.
- **Ce qui bloque :** le problème important est un problème de traçabilité. La documentation affirme une vérification sur clone qui n'apparaît nulle part dans le journal. C'est le même type d'erreur que m10.

### Ce que j'ai vérifié par sonde, et ce que j'ai seulement lu

**Sondes.** J'ai monté des fichiers de test temporaires depuis `/tmp/claude-1000/s/603691637465/scratchpad/sonde/` avec `docker compose run --rm -v …`. Le backend a tourné sur la base isolée `gearshare_test`, le frontend avec `--no-deps` et un backend simulé.

- **Backend, `POST /items` :**
  - surrogate isolé `\ud800` dans le titre ou `\udfff` dans la description : **422** `string_unicode`. Pas de 500 : FastAPI décode le JSON avec pydantic ;
  - titre `\u200b` seul : 201. C'est la limite déjà documentée ;
  - description de 667 × `a\r\n` : 201 ;
  - `GET /items/1.0`, `/items/%2B1` et `/items/00001` : 200 ; `/items/1e0` : 422. C'est conforme à AC-6 reformulée.
- **Frontend :**
  - `titre=a%FFb` (UTF-8 invalide) : le frontend transmet `a\ufffdb`, puis réaffiche en 422 ;
  - `titre=a%00b` : l'API reçoit `"a\u0000b"`. Le 422 réaffiche le NUL dans `value=` ; c'est sans danger, le navigateur le remplace ;
  - `titre` en double : seule la dernière valeur est gardée ;
  - page annonce : API en 503 → page **503**, API en 500 → page **502** ;
  - `GET /materiel` et `GET /materiel/` : **405 en JSON**. C'est une limite déjà connue (« pages HTML pour les erreurs du framework », architecture.md).
- **Suite backend relancée après les sondes :** `217 passed in 57.21s`.
- **Incident de ma part.** Ma première sonde backend a laissé une connexion ouverte (`engine.connect()` sans `with`). Le `TRUNCATE` du démontage est resté bloqué, et le conteneur `gearshare-backend-run-0f2c543b13cd`, lancé par moi, a été tué par le `timeout`. Je l'ai arrêté avec `docker stop` (il a été supprimé avec lui, grâce à `--rm`). Les lignes laissées dans `gearshare_test` (1 compte, 2 objets) ont été vidées par `base_vide` lors de la suite complète. La pile `gearshare` et la base de travail n'ont pas été touchées.

**Lecture seule.**
- le diff complet : backend, frontend, tests et documents ;
- `pages_comptes.py`, `api_client.py`, `errors.py` et les deux `conftest.py` ;
- la fiche, le plan et la revue du plan ;
- le journal, pour les entrées de FEATURE-002.

### Remarques

#### Critique

Aucune.

#### Important

**I1 — La documentation affirme une vérification sur clone qui n'est tracée nulle part, et le suivi d'implémentation est vide**

- **Fichiers :**
  - `backend/alembic/versions/0003_items.py:19-20` : « Testé seulement sur la base de test et sur le clone de vérification » ;
  - `doc/architecture/backend-donnees.md`, ligne `0003_items` : « n'est exécuté que sur la base de test … et sur le clone de vérification » ;
  - `doc/runbook.md`, section `0003_items` : « … et sur un clone de vérification » ;
  - `doc/implementation-plans/PLAN-FEATURE-002-publier-du-materiel.md`, § 7 « Avancement » : tableau vide ;
  - `doc/agent/journal.md` : seule entrée de FEATURE-002, celle de la fiche et du plan.
- **Preuve (lecture) :**
  - la phrase de la migration figure dans le commit `0cdc2c0`, c'est-à-dire l'étape 1, alors que la vérification sur clone n'est prévue qu'à l'étape 7 du plan ;
  - `grep "verif\|clone" doc/agent/journal.md` ne renvoie que des entrées de FEATURE-001 (lignes 1847-1893) ;
  - aucune sortie réelle des étapes 1 à 6 n'est consignée : nombre de tests, montée et descente de 0003, aucun hash de commit dans « Avancement ».
- **Problème :** CLAUDE.md demande de ne jamais fabriquer de vérification, et de journaliser les vérifications réelles. Un enseignant lirait ici une descente testée sur clone qui n'a, à ce jour, laissé aucune trace. C'est le même défaut que m10 de la revue du plan : la mention précède le fait.
- **Correction proposée :**
  - réaliser réellement l'étape 7, puis consigner dans le journal les commandes et les sorties (montée et descente de 0003 sur le clone, suites, parcours) ;
  - remplir « Avancement » avec les hashes et les résultats réels ;
  - d'ici là, écrire dans la migration et les deux documents « prévu sur le clone de vérification (étape 7) », et non « testé ».

#### Mineur

**m1 — L'assertion « la saisie n'est pas recopiée » ne vérifie rien pour le cas NUL**
- **Fichier :** `backend/tests/test_api_items.py:458`.
- **Preuve (lecture, plus un test hors conteneur) :** un JSON n'écrit jamais un NUL brut, il l'échappe en `\u0000`. J'ai vérifié : `json.dumps({"a":"Per\x00ceuse"}, ensure_ascii=False)` donne `{"a": "Per\u0000ceuse"}`. La condition `"Per\u0000ceuse" not in reponse.text`, où la chaîne Python contient un vrai NUL, est donc toujours vraie, même si l'API recopiait la saisie dans `msg`. Le contrôle `set(erreur) == {"loc","type","msg"}` attrape un champ `input`, mais pas une saisie recopiée dans `msg`.
- **Correction :** chercher la forme échappée (`"Per\\u0000ceuse"`) ou un fragment comme `"Per"`. Mieux : vérifier que chaque `msg` ne contient ni le titre ni la description envoyés.

**m2 — AC-8 annonce 503 pour `POST` et `GET`, mais seul `POST` est testé**
- **Fichiers :** `doc/features/FEATURE-002-publier-du-materiel.md:70` ; `backend/tests/test_api_items.py:525-533`.
- **Problème :** le choix de m3 (un seul cas) est défendable, mais AC-8 dit encore « `POST /items` et `GET /items/{id}` ».
- **Correction :** reformuler AC-8 (« comme toute route, par le gestionnaire global ; vérifié sur `POST` »), ou ajouter un cas `GET` de deux lignes.

**m3 — La limite de 2 000 caractères est comptée sur les CRLF envoyés par le navigateur**
- **Fichiers :** `frontend/app/templates/publier.html:15` (textarea) ; `backend/app/schemas/items.py:251-255`.
- **Preuve :** sonde `crlf_2000`. Une textarea envoie chaque saut de ligne en `\r\n`, qui compte pour 2 caractères. Une description de moins de 2 000 caractères visibles mais avec beaucoup de lignes reçoit donc 422 avec le message générique. De plus, la base stocke des `\r\n`.
- **Correction :** en faire une décision explicite :
  - soit normaliser `\r\n` en `\n` dans l'API, ce qui est une transformation de format et non une règle métier du frontend ;
  - soit noter la limite dans la fiche (§ 6) et dans le parcours.

**m4 — L'espace insécable (NBSP) : la base est plus permissive que l'API, et ce n'est documenté nulle part**
- **Fichiers :** `backend/app/models/item.py:129-130` ; `doc/user-flows/publier-du-materiel.md` (« Limites connues ») ; fiche, AC-7.
- **Preuve (sonde du reviewer reprise dans la revue du plan) :** `U&'\00A0' ~ '[^[:space:]]'` est vrai. Un titre fait seulement de NBSP passe donc la contrainte CHECK par une écriture SQL directe, alors que pydantic le refuse. Il n'y a aucun risque de 500.
- **Correction :** une ligne dans les limites connues. AC-7 ne doit pas laisser entendre que tout blanc est refusé en base.

**m5 — `pages_materiel.py` importe quatre fonctions privées de `pages_comptes`**
- **Fichier :** `frontend/app/pages_materiel.py:16` (`MESSAGES, _formulaire, _refuse_csrf, _templates, _vers_la_connexion`).
- **Impact :** les pages du matériel dépendent des fonctions internes du module des comptes. Les fonctionnalités 3 à 6 vont multiplier ce couplage.
- **Correction :** quand la prochaine fonctionnalité en aura besoin, déplacer ces fonctions dans un module commun (par exemple `app/pages_communes.py`), sans changer leur comportement. Ce n'est pas bloquant ici.

**m6 — AC-5 : le propriétaire qui consulte sa propre annonce n'a pas de test**
- **Fichier :** `backend/tests/test_api_items.py:483-491`.
- **Problème :** seul le cas « un autre étudiant » est testé. AC-5 dit « propriétaire ou non ». C'est le même code, mais l'AC n'est couverte qu'à moitié.
- **Correction :** ajouter un `GET` avec `jeton` (le propriétaire), dans le même test ou à côté.

**m7 — Écarts de noms entre le plan et les tests du client frontend**
- **Fichier :** PLAN, étape 4 : `test_publier_statuts` et `test_lire_materiel_statuts`. Les noms réels sont `test_publier_refus_prevus` et `test_lire_materiel_refus_prevus`.
- **Problème :** la table AC → tests renvoie à « tests du client (étape 4) » sans les nommer.
- **Correction :** nommer les tests réels dans la table, comme c'est déjà fait pour AC-6 et AC-7.

### Suivi des remarques de la revue du plan (vérifié dans le code)

| Remarque | Statut | Où |
|---|---|---|
| C1 (NUL → 500) | traité | `schemas/items.py:236-241, 246-255` ; cas `titre_avec_nul` et `description_avec_nul` (mais voir m1 sur l'assertion) |
| I1 (CHECK) | traité | `~ '[^[:space:]]'` dans le modèle et dans la migration ; cas `\t\n` en base (`test_items_table.py:640`) |
| I2 (422 → 404 dans le frontend) | traité | `api_client.py:786` ; `test_annonce_absente_404[identifiant_refuse_par_l_api]` ; client `422_identifiant_hors_bigint` |
| I3 (session du formulaire) | traité | `pages_materiel.py:854` (`lire_profil`) ; `test_formulaire_session_refusee_efface_le_cookie` |
| m1, m5 | traités | AC-6 et AC-3 reformulées |
| m2 | traité | noms courts dans le modèle et `op.f` dans la migration ; `test_noms_des_contraintes_check`. Limite restante : seules les **expressions** de la migration sont testées en base ; celles du modèle ne le sont jamais. C'est acceptable. |
| m3, m4, m6, m7, m8, m9 | traités | un seul 503 ; pas de mode strict ; titre de 101 caractères en base ; ensemble exact des clés ; `pre-line` sans `|safe` ; `no-store` (testé) |
| m10 | traité pour le plan | mais le même défaut réapparaît dans la migration et la documentation : voir I1 ci-dessus |

### Points positifs

- **Sécurité :**
  - `owner_id` vient de `compte.id` dans le router, et non du corps ;
  - `owner_id` et `id` envoyés dans le corps donnent 422, et le test vérifie qu'aucune ligne n'est créée ;
  - un cookie mal formé n'est jamais placé dans un en-tête.
- **Base :**
  - FK nommée et testée (23503), CHECK testés par SQLSTATE et par nom de contrainte ;
  - index sur `owner_id` ;
  - la descente de 0003 est testée seule, avec un retour à `head` dans un `finally`.
- **Statuts :** aucune entrée n'a donné de 500 lors de mes sondes (NUL, surrogates, BIGINT, formes numériques variées). Le frontend traduit correctement 401, 404, 422, 503 et 500.
- **Couches :** le service n'importe ni SQLAlchemy ni FastAPI (test d'architecture en `rglob`). Le frontend ne contient aucune règle de longueur, et aucun attribut de validation HTML (testé).

## Suites données (agent, par délégation ; à valider par l'équipe)

| Remarque | Suite | Où |
|---|---|---|
| I1 | **Retenue, en partie juste.** L'étape 7 avait été exécutée juste avant la revue, mais n'était pas encore consignée. En revanche, la phrase « Testé … sur le clone de vérification » a bien été écrite dans la migration à l'étape 1, **avant** le fait : c'est une erreur de l'agent, de même nature que m10. Elle est devenue exacte à l'étape 7 ; nous la laissons et traçons l'erreur. | journal du 2026-12-17 (sorties réelles de l'étape 7) ; § 7 du plan rempli |
| m1 | Retenue : chaque `msg` est comparé à des fragments de la saisie ; l'assertion inopérante sur le NUL brut est retirée. **Vérifié par mutation** : un `errors.py` qui ajoute la saisie au message fait échouer 6 cas, dont les deux cas NUL. | `backend/tests/test_api_items.py` |
| m2 | Retenue : le test 503 couvre `POST /items` et `GET /items/1`. | `test_base_injoignable_503` |
| m3 | **Reportée, à arbitrer par l'équipe** : normaliser `\r\n` dans l'API modifierait la donnée stockée. La limite est documentée. | parcours, « Limites connues » |
| m4 | Retenue : la limite est documentée. | parcours, « Limites connues » |
| m5 | Reportée à la prochaine fonctionnalité qui aura besoin de ces fonctions : une refactorisation sans gain fonctionnel ici. | — |
| m6 | Retenue : le propriétaire consulte sa propre annonce. | `test_consulter_l_objet_d_un_autre` |
| m7 | Retenue : les tests du client sont nommés dans la table AC → tests. | plan, § 4 |
