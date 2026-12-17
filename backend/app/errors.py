"""Gestionnaires d'erreurs globaux de l'API (FEATURE-001, plan T4).

Chaque réponse a un corps FIXE ; chaque journal est une ligne fixe, sans exc_info : ni haché, ni
e-mail, ni URL ou mot de passe de base, ni valeur saisie (Q5 ; revue du plan, I1 et I5).
Seules les trois exceptions ci-dessous sont traitées : toute autre erreur (de programmation) reste
une 500 ordinaire, jamais déguisée en erreur métier.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.security.passwords import HacheIllisible

journal = logging.getLogger("gearshare.api")


async def hache_illisible(request: Request, exc: HacheIllisible) -> JSONResponse:
    """Haché stocké illisible : donnée corrompue, erreur interne distincte d'un mot de passe faux (AC-6, Q5)."""
    journal.error("hache_illisible : haché de mot de passe illisible en base (%s %s)", request.method, request.url.path)
    return JSONResponse({"detail": "Erreur interne"}, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


async def base_indisponible(request: Request, exc: OperationalError) -> JSONResponse:
    """Base injoignable : 503, jamais 500 (AC-16 ; CLAUDE.md). Le texte de l'erreur, qui peut contenir
    l'adresse de la base, n'est ni renvoyé ni journalisé."""
    journal.error("base_indisponible : la base de données ne répond pas (%s %s)", request.method, request.url.path)
    return JSONResponse({"detail": "Service indisponible"}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


async def donnees_invalides(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 sans la saisie : seulement loc, type et msg ; jamais input ni ctx (AC-3 ; revue du plan, I1)."""
    erreurs = [{"loc": e["loc"], "type": e["type"], "msg": e["msg"]} for e in exc.errors()]
    return JSONResponse(
        {"detail": jsonable_encoder(erreurs)}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
    )


def installer(app: FastAPI) -> None:
    app.add_exception_handler(HacheIllisible, hache_illisible)
    app.add_exception_handler(OperationalError, base_indisponible)
    app.add_exception_handler(RequestValidationError, donnees_invalides)
