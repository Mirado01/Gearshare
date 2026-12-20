"""En-têtes de sécurité du frontend (SEC-001 ; ADR-013).

Middleware ASGI pur, comme LimiteCorps : il ajoute des en-têtes à CHAQUE réponse HTTP (pages, fichiers
statiques, erreurs, relais d'images) sans rien décider et sans toucher au corps. Il ne remplace jamais
un en-tête déjà posé par une route (ex. « Cache-Control: private » du relais des photos) : il complète.

Ce que chaque en-tête empêche (cours, séance 5, §6.6, p. 11 : défense en profondeur autour du cookie) :
- Content-Security-Policy : un script, un style ou une image venus d'ailleurs que de notre domaine ne
  s'exécutent pas, même si une injection HTML passait un jour (la protection d'échappement de Jinja2
  reste la première ligne) ; `frame-ancestors 'none'` interdit d'encadrer le site (clickjacking) ;
  `form-action 'self'` empêche un formulaire injecté d'envoyer des données à un autre site ;
  `base-uri 'none'` empêche de détourner les liens relatifs.
- X-Content-Type-Options: nosniff : le navigateur ne devine pas qu'un fichier est un script.
- Referrer-Policy: same-origin : aucune adresse de page n'est transmise à un autre site.
- X-Frame-Options: DENY : même protection que frame-ancestors pour les anciens navigateurs.
- Permissions-Policy : le site n'a besoin ni de la caméra, ni du micro, ni de la position.
- Cross-Origin-Opener-Policy / Cross-Origin-Resource-Policy : isolent le site des autres origines.
- Cache-Control: no-store sur toute page HTML qui n'en déclare pas : une page de compte n'est pas
  conservée dans le cache du navigateur ni d'un intermédiaire (les routes qui le posaient déjà le gardent).
- Strict-Transport-Security : seulement si COOKIE_SECURE est vrai, c'est-à-dire derrière HTTPS ; envoyé
  en HTTP il serait ignoré, mais le poste de développement n'en reçoit jamais.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings

# `img-src blob:` : l'aperçu local d'une photo choisie (apercu-photo.js, URL.createObjectURL).
# Aucun `unsafe-inline` : les gabarits n'ont ni script ni style en ligne (vérifié par un test).
POLITIQUE_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

EN_TETES_FIXES = {
    "Content-Security-Policy": POLITIQUE_CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
# Un an, sous-domaines compris : durée usuelle recommandée une fois HTTPS en place.
HSTS = "max-age=31536000; includeSubDomains"


class EnTetesSecurite:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def envoyer(message: Message) -> None:
            if message["type"] == "http.response.start":
                en_tetes = MutableHeaders(scope=message)
                for nom, valeur in EN_TETES_FIXES.items():
                    if nom not in en_tetes:
                        en_tetes[nom] = valeur
                type_contenu = en_tetes.get("content-type", "")
                if type_contenu.startswith("text/html") and "cache-control" not in en_tetes:
                    en_tetes["Cache-Control"] = "no-store"
                if get_settings().cookie_secure and "strict-transport-security" not in en_tetes:
                    en_tetes["Strict-Transport-Security"] = HSTS
            await send(message)

        await self.app(scope, receive, envoyer)
