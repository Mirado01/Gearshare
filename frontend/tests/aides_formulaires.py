"""Aides des tests de formulaires (FEATURE-001, étapes 5 et 6). Pas de logique de production."""

import re

import httpx2

CHAMP_CSRF = re.compile(r'<input type="hidden" name="csrf" value="([^"]+)">')
JETON = "jeton.temoin.signe"


def jeton_csrf(client, chemin: str) -> str:
    """Affiche la page du formulaire (GET) et renvoie la valeur du champ caché anti-CSRF."""
    page = client.get(chemin)
    assert page.status_code == 200, page.status_code
    trouve = CHAMP_CSRF.search(page.text)
    assert trouve, "champ caché csrf absent"
    return trouve.group(1)


def set_cookies(reponse, nom: str) -> list[str]:
    """Lignes Set-Cookie de la réponse pour le cookie `nom`."""
    return [l for l in reponse.headers.get_list("set-cookie") if l.startswith(f"{nom}=")]


def repondre(statut: int, corps=None):
    """Fabrique de réponse pour BackendSimule."""
    return lambda requete: httpx2.Response(statut, json=corps if corps is not None else {"detail": "x"})


def selon_chemin(reponses: dict):
    """Fabrique de BackendSimule : une réponse par chemin appelé (FEATURE-004 : une page, plusieurs appels)."""
    return lambda requete: reponses[requete.url.path](requete)
