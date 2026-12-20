# ADR-016 — Durcissement des conteneurs applicatifs (SEC-003)

- **Date :** 2026-12-20
- **Statut :** **proposé par l'agent, non validé par l'équipe.** Aucune revue du `reviewer`.
- **Portée :** `docker-compose.yml` seulement (services `backend` et `frontend`). Aucun code applicatif, aucun test pytest ajouté ou modifié.
- **Décisions liées :** ADR-008 (isolation réseau de la base : même logique de défense en profondeur, au niveau du conteneur).
- **Cours :** séance 3, conteneurisation (Dockerfile, Compose) ; principe du moindre privilège.

## Contexte et problème

Constat C-4 de [`securite.md`](../securite.md) : les deux conteneurs applicatifs tournent déjà sous un utilisateur non root (`appuser`, uid 1000), mais gardent les capacités Linux que Docker accorde par défaut et pourraient en gagner par un binaire setuid. Si un attaquant exécutait du code dans le conteneur, ces possibilités élargiraient ce qu'il peut faire.

## Options envisagées

- **(a) Ne rien changer.** Aucun risque de régression.
- **(b) `no-new-privileges` et `cap_drop: ALL`** sur `backend` et `frontend`. Les deux services n'ont besoin d'aucune capacité : ils écoutent sur le port 8000 (> 1024, sans `NET_BIND_SERVICE`) sous un utilisateur déjà non root.
- **(c) (b) plus `read_only: true`** (système de fichiers en lecture seule) avec des `tmpfs`. Le plus protecteur, mais pytest écrit son cache dans `/app` et le projet transforme les avertissements en erreurs (`filterwarnings = error`) : un `PytestCacheWarning` ferait échouer la suite. Les tests et l'exécution partagent la même définition de service.
- **(d) Appliquer aussi à `db` et `mailpit`.** L'image PostgreSQL démarre en root pour initialiser le volume puis abandonne ses privilèges : lui retirer des capacités la casserait. Mailpit est un outil de développement.

## Décision (proposée)

Option **(b)**, sur `backend` et `frontend` uniquement :

```yaml
security_opt:
  - no-new-privileges:true
cap_drop:
  - ALL
```

L'option (c) est écartée **pour l'instant** (coût de test supérieur au gain à ce stade, voir ci-dessus) et notée comme suite possible : séparer la définition des tests de celle de l'exécution rendrait `read_only` possible.

## Vérification réelle (2026-12-20)

- `docker compose config -q` : valide.
- Pile reconstruite : `backend`, `frontend`, `db`, `mailpit` tous `healthy`.
- Dans chaque conteneur applicatif, `/proc/1/status` : `CapEff: 0000000000000000`, `CapBnd: 0000000000000000`, `NoNewPrivs: 1`, et `id -u` = 1000.
- `docker inspect` : `SecurityOpt=[no-new-privileges:true]`, `CapDrop=[ALL]`.
- Parcours réel sur la pile (inscription, code lu dans Mailpit, vérification, connexion, changement de mot de passe, verrou) : voir le journal.
- Suites complètes sous ces restrictions : résultats dans la fiche SEC-003.

## Compromis et conséquences

- Si une future fonctionnalité exige une capacité (ex. écouter sur un port < 1024), le conteneur échouera au démarrage avec un message explicite : il faudra la rajouter volontairement (`cap_add`).
- `no-new-privileges` n'empêche pas une faille de l'application elle-même ; c'est une couche contre l'élévation de privilèges **après** une compromission.
- Ne remplace pas : mise à jour des images de base, analyse des dépendances (non faite, voir `securite.md`).
