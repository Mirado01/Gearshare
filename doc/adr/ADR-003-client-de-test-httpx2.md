# ADR-003 — `httpx2` comme client du TestClient (tests du backend)

- **Date :** 2026-12-15
- **Statut :** accepté. C'est une **décision humaine**, prise après une comparaison demandée à l'agent.
- **Portée :** uniquement `backend/requirements-dev.txt`, pour les tests. Le client HTTP du frontend sera décidé en S4.

## Contexte

Le `TestClient` de FastAPI (cours, p. 6) a besoin d'un client HTTP. Notre FastAPI 0.168.1 exige `starlette>=1.6.0`. Notre suite de tests fait échouer tout avertissement (`filterwarnings = error`, décision S2).

## Vérifications réalisées

Elles ont été exécutées le 2026-12-15 dans des conteneurs `python:3.12.14-slim`, avec `python -W error`.

- **Métadonnées de `fastapi==0.168.1` :** `starlette>=1.6.0`. L'extra officiel `standard` déclare **à la fois** `httpx>=0.23.0,<1.0.0` et `httpx2>=2.0.0`.
- **`httpx 0.29.0` avec starlette 1.6.0, 1.7.0, 1.8.0, 1.9.0 et 1.10.0 :** échec dans les cinq cas, avec `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`.
- **starlette 1.10.0 avec `httpx` 0.26.0, 0.27.2 et 0.28.1 :** même avertissement. `httpx` 0.23.0 n'a pas pu être installé ; la cause n'a pas été recherchée.
- **starlette 1.10.0 avec `httpx2` 2.18.1 :** statut 200, aucun avertissement.
- **Code source de `starlette/testclient.py` (1.10.0) :** il tente `import httpx2 as httpx` en premier, et ne se rabat sur `httpx` qu'en émettant l'avertissement.
- **Provenance (PyPI) :** `httpx2` a pour auteur Tom Christie (créateur de `httpx` et de starlette) ; son dépôt est `github.com/pydantic/httpx2`.

## Options

| Critère | `httpx` 0.29.0 | `httpx2` 2.18.1 |
|---|---|---|
| Compatibilité avec FastAPI 0.168.1 | Oui, par une voie **dépréciée** | Oui, par la voie recommandée |
| Avertissement | Oui ; la suite échouerait | Aucun |
| Ancienneté | Depuis 2019, 77 versions, statut « Beta » | Depuis mai 2026, 29 versions, statut « Production/Stable » |
| Paquets ajoutés | `httpcore`, `certifi`, `h11` | `httpcore2`, `truststore`, `h11` |

Une troisième option a été écartée : **garder `httpx` en ignorant l'avertissement** dans `pytest.ini`. Cela reviendrait à masquer une dépréciation dès le départ, contre l'objectif de `filterwarnings = error`. De plus, cette voie disparaîtra d'une future version de starlette.

## Décision

`httpx2==2.18.1` dans `backend/requirements-dev.txt`.

## Conséquences

- C'est la seule option compatible avec notre FastAPI qui fonctionne sans avertissement.
- Le projet est jeune et publie vite. L'épinglage exact nous protège, et toute montée de version sera volontaire.
- `truststore` (certificats du système) remplace `certifi`. C'est sans effet pour `TestClient`, qui n'ouvre pas de connexion réseau.
