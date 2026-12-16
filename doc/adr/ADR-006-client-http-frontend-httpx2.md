# ADR-006 — `httpx2` seul comme client HTTP du frontend (S4-D2)

- **Date :** 2026-12-16
- **Statut :** **accepté le 2026-12-16**. C'est une **décision humaine** (S4-D2), prise après une sonde technique réelle demandée à l'agent.
- **Portée :** le frontend uniquement : son client d'API vers le backend et le `TestClient` de FastAPI de ses tests. Le backend n'est pas concerné (ADR-003 inchangé).
- **Fiche :** [SOCLE-S4](../features/SOCLE-S4-frontend-accueil.md), décision S4-D2.
- **Trace de la sonde :** `doc/agent/journal.md`, entrée « S4 : fiche validée et sonde technique de S4-D2 » du 2026-12-16.
- **Note de numérotation :** ADR-005 reste réservé à l'ADR « hachage et JWT » de S5, comme l'annoncent ADR-004 et PLAN-SOCLE-001. Cet ADR prend donc le numéro 006.

## Contexte

En S4, le frontend doit appeler `GET /health` du backend avec un délai d'attente, et ses tests doivent simuler le backend en injectant un transport dans le client (cours, séance 2, §3.6, p. 6 : simuler une dépendance externe, pas ce que l'on vérifie). Ses tests utilisent aussi le `TestClient` de FastAPI, sous `filterwarnings = error` (décision S2).

ADR-003 a établi, pour le backend, que le `TestClient` de starlette 1.10.0 importe `httpx2` en priorité et émet un avertissement de dépréciation avec `httpx`. Il réservait le choix du client du frontend à S4 (revue PR S2, point 1).

## Options

- **Option A :** `httpx2==2.18.1` seul, pour le client d'API **et** pour le `TestClient`.
- **Option B :** `httpx==0.29.0` pour le client d'API, `httpx2==2.18.1` pour le `TestClient`.

## Vérification réelle (sonde du 2026-12-16)

**Méthode.** Deux images jetables construites à partir de l'image `gearshare-frontend:latest` (Python 3.12.14, FastAPI 0.168.1, starlette 1.10.0), une par option, avec `pip install` puis `pip check`. Un même script de sonde exécuté dans chacune avec `python -W error`, client synchrone. Les images ont été supprimées ensuite ; les scripts n'ont pas été versionnés (voir « Limites »).

**Versions résolues.**

| Paquet | Option A | Option B |
|---|---|---|
| `httpx2` / `httpcore2` | 2.18.1 / 2.18.1 | 2.18.1 / 2.18.1 |
| `httpx` / `httpcore` | absents | 0.29.0 / 1.0.9 |
| Autres ajouts | `h11` 0.16.0, `idna` 3.22, `truststore` 0.10.5 | les mêmes, plus `certifi` 2026.11.20 |
| `pip check` | « No broken requirements found. » | « No broken requirements found. » |

`httpx2` 2.18.1 et `httpx` 0.29.0 étaient les dernières versions publiées (`pip index versions`).

**Contrôles communs, réussis par les deux options (14 sur 14, aucun avertissement sous `-W error`) :**

- `MockTransport` : réponses 200, 500 et 503 avec les corps JSON du backend de S3b, statut et JSON exacts, URL appelée `GET http://backend:8000/health` ;
- `raise_for_status()` sur 503 : `HTTPStatusError` ;
- redirection 307 non suivie par défaut ; corps 200 non JSON : `JSONDecodeError` (sous-classe de `ValueError`) ;
- connexion refusée (`127.0.0.1:1`) : `ConnectError` en 0,03 à 0,04 s ;
- serveur qui accepte sans répondre, délai d'attente de 1 s : `ReadTimeout` en 1,01 s ;
- adresse muette `192.0.2.1`, délai d'attente de 1 s : `ConnectTimeout` en 1,01 s ;
- ces exceptions ont une classe commune, `TransportError` (sous `RequestError` et `HTTPError`) ; une exception levée depuis un `MockTransport` remonte telle quelle ;
- `TestClient` de FastAPI : **ces résultats viennent d'une application de test jouet écrite pour la sonde, et non du frontend réel**, qui n'existe pas encore. Cette application d'une route appelle le backend simulé et répond 200 si le backend répond 200, 503 si le backend répond 500, 503, ou refuse la connexion. Ils montrent que le client et le `TestClient` fonctionnent ensemble ; ils ne valident ni AC-11, ni AC-12, ni les choix S4-D3 et S4-D4. Dans les deux images, `starlette.testclient` utilise le module `httpx2`.

**Risque reproduit avec l'option B :**

- les exceptions des deux bibliothèques sont distinctes : `httpx.ConnectError is httpx2.ConnectError` vaut `False`, et `isinstance(httpx.ConnectError(...), httpx2.TransportError)` vaut `False`. Une route qui utilise le client `httpx` mais intercepte `httpx2.TransportError` laisse passer l'erreur : dans l'application de test jouet, la réponse a été **500 « Internal Server Error »** au lieu de 503 ;
- les transports ne sont pas interchangeables : un client `httpx` avec un `MockTransport` de `httpx2` échoue sur une `AssertionError` sans message (`httpx/_client.py`, ligne 1016 : `assert isinstance(response.stream, SyncByteStream)`).

## Décision

**Option A : `httpx2==2.18.1` seul**, pour le client d'API du frontend et pour le `TestClient` de FastAPI.

Raisons (validées par nous) :

- une seule hiérarchie d'exceptions à intercepter ;
- un seul écosystème de transports pour les tests ;
- le risque concret de confusion a été reproduit avec l'option B (500 au lieu de 503) ;
- cohérence avec ADR-003 : même bibliothèque et même version que les tests du backend.

## Conséquences

- `frontend/requirements*.txt` recevra `httpx2==2.18.1` lors de l'implémentation de S4 (non fait par cet ADR), avec une justification dans le message de commit.
- Le client d'API du frontend intercepte `httpx2.TransportError` (et non une classe de `httpx`). Le traitement exact des statuts et des corps inattendus dépend de S4-D3 et S4-D4, **non tranchées** à ce jour.
- Les tests du frontend simulent le backend avec `httpx2.MockTransport`.
- `httpx` n'est pas installé dans le frontend : un `import httpx` par erreur échoue tout de suite, au lieu d'introduire une seconde hiérarchie d'exceptions.

## Risque résiduel et limites

- **Jeunesse de `httpx2`** : projet publié depuis mai 2026 (ADR-003). Une sonde ne mesure pas la maturité d'un projet. L'épinglage exact limite le risque : toute montée de version sera volontaire, vérifiée par la suite de tests. L'option B gardait l'avantage de l'ancienneté de `httpx` ; nous l'avons jugé moins important que le risque de confusion reproduit.
- **Portée de la sonde** : application jouet, pas le vrai frontend ; client synchrone seul (le client asynchrone n'a pas été testé) ; le délai de connexion vers `192.0.2.1` dépend du réseau (ici, adresse ignorée).
- **Reproductibilité** : les scripts de la sonde étaient dans un dossier temporaire hors du dépôt ; ils ne sont pas versionnés. Les commandes et les sorties sont recopiées dans le journal.
