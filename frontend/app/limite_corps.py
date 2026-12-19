"""Borne de réception des requêtes du frontend (EVOL-003 ; revue du plan, I3).

Starlette analyse un formulaire multipart en entier (fichier écrit sur disque au-delà de 1 Mo) AVANT
d'appeler la route : sans borne, un envoi de plusieurs Go remplirait le conteneur, avant même le
contrôle CSRF. Ce middleware ASGI refuse en 413 toute requête dont le corps dépasse LIMITE_OCTETS,
annoncé par Content-Length (refus immédiat) ou compté pendant la réception (envoi par morceaux).

Ce n'est pas une règle métier : la plus grosse requête légitime est un formulaire de photo, dont la
taille est jugée par le backend (2 Mo, 413). La marge de 64 Kio couvre l'enveloppe multipart et les
autres champs ; un fichier entre 2 Mo et cette borne atteint le backend, qui le refuse.
"""

from pathlib import Path

from fastapi.templating import Jinja2Templates
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

LIMITE_OCTETS = 2 * 1024 * 1024 + 64 * 1024
_templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


class _Depassement(Exception):
    pass


class LimiteCorps:
    def __init__(self, app: ASGIApp, limite: int = LIMITE_OCTETS) -> None:
        self.app = app
        self.limite = limite

    async def _refuser(self, scope: Scope, receive: Receive, send: Send) -> None:
        reponse = _templates.TemplateResponse(Request(scope), "trop_volumineux.html", {}, status_code=413)
        reponse.headers["Connection"] = "close"  # le reste du corps n'est pas lu
        await reponse(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        longueur = dict(scope["headers"]).get(b"content-length", b"")
        if longueur.isdigit() and int(longueur) > self.limite:
            await self._refuser(scope, receive, send)
            return
        etat = {"recu": 0, "depasse": False, "envoye": False}

        async def recevoir() -> Message:
            message = await receive()
            if message["type"] == "http.request":
                etat["recu"] += len(message.get("body", b""))
                if etat["recu"] > self.limite:
                    etat["depasse"] = True
                    raise _Depassement()
            return message

        async def envoyer(message: Message) -> None:
            if etat["depasse"]:
                if etat["envoye"]:
                    raise _Depassement()  # réponse déjà commencée : interrompue (revue du code, m5)
                return  # la réponse de l'application (souvent un 400 d'analyse) est remplacée par le 413
            etat["envoye"] = True
            await send(message)

        try:
            await self.app(scope, recevoir, envoyer)
        except Exception:
            # Réponse déjà commencée : impossible d'envoyer le 413 ; l'exception remonte et le serveur
            # ferme la connexion, plutôt qu'une réponse tronquée présentée comme complète (m5).
            if not etat["depasse"] or etat["envoye"]:
                raise
        if etat["depasse"] and not etat["envoye"]:
            await self._refuser(scope, receive, send)
