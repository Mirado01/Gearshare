"""En-têtes de sécurité de l'API (SEC-001 ; ADR-013).

Middleware ASGI pur : complète chaque réponse sans écraser un en-tête déjà posé par une route (les
photos gardent leur « Cache-Control: private », EVOL-003). L'API ne sert que du JSON et des images :
- CSP « default-src 'none'; frame-ancestors 'none' » : une réponse de l'API ne peut rien charger ni
  être encadrée. Elle n'est PAS posée sur /docs et /redoc : leurs pages Swagger chargent un script
  externe et un script en ligne, qu'elle bloquerait (limite assumée, ADR-013) ;
- nosniff : une image ou un JSON n'est jamais interprété comme un script ;
- Cache-Control: no-store pour le JSON sans règle propre : un jeton ou un profil n'est pas mis en cache ;
- Referrer-Policy et X-Frame-Options : mêmes raisons que dans le frontend.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

CSP_API = "default-src 'none'; frame-ancestors 'none'"
CHEMINS_SANS_CSP = ("/docs", "/redoc")

EN_TETES_FIXES = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-site",
}


class EnTetesSecurite:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        chemin = scope["path"]
        avec_csp = not chemin.startswith(CHEMINS_SANS_CSP)

        async def envoyer(message: Message) -> None:
            if message["type"] == "http.response.start":
                en_tetes = MutableHeaders(scope=message)
                for nom, valeur in EN_TETES_FIXES.items():
                    if nom not in en_tetes:
                        en_tetes[nom] = valeur
                if avec_csp and "content-security-policy" not in en_tetes:
                    en_tetes["Content-Security-Policy"] = CSP_API
                if en_tetes.get("content-type", "").startswith("application/json") and "cache-control" not in en_tetes:
                    en_tetes["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, envoyer)
