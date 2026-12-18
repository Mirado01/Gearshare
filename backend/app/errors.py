"""Gestionnaires d'erreurs globaux de l'API (FEATURE-001, plan T4).

Chaque réponse a un corps FIXE ; chaque journal est une ligne fixe, sans exc_info : ni haché, ni
e-mail, ni URL ou mot de passe de base, ni valeur saisie (Q5 ; revue du plan, I1 et I5).
Seules les quatre exceptions ci-dessous sont traitées : toute autre erreur (de programmation) reste
une 500 ordinaire, jamais déguisée en erreur métier.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolEpuise  # PAS la TimeoutError intégrée à Python

from app.db import est_indisponibilite
from app.security.passwords import HacheIllisible

journal = logging.getLogger("gearshare.api")


async def hache_illisible(request: Request, exc: HacheIllisible) -> JSONResponse:
    """Haché stocké illisible : donnée corrompue, erreur interne distincte d'un mot de passe faux (AC-6, Q5)."""
    journal.error("hache_illisible : haché de mot de passe illisible en base (%s %s)", request.method, request.url.path)
    return JSONResponse({"detail": "Erreur interne"}, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


async def base_indisponible(request: Request, exc: OperationalError) -> JSONResponse:
    """Base réellement indisponible : 503, jamais 500 (AC-16 ; CLAUDE.md).

    Seules les OperationalError classées « indisponibilité » par db.est_indisponibilite (connexion
    perdue, ou connexion impossible) donnent 503. Les autres (verrou mortel, requête annulée, échec
    de sérialisation, verrou indisponible : base disponible) sont RELANCÉES et restent une 500
    ordinaire (décision de l'équipe du 2026-12-17, réserve d'ADR-004). L'épuisement du pool de
    connexions n'est pas une OperationalError : il a son propre gestionnaire, pool_epuise, ci-dessous.
    Le texte de l'erreur, qui peut contenir l'adresse de la base, n'est ni renvoyé ni journalisé."""
    if not est_indisponibilite(exc):
        raise exc
    journal.error("base_indisponible : la base de données ne répond pas (%s %s)", request.method, request.url.path)
    return JSONResponse({"detail": "Service indisponible"}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


# Message fixe d'une adresse refusée : email-validator recopie parfois le caractère fautif dans
# son message (« … invalid characters before the @-sign: ','. ») (revue de la PR, m4).
MESSAGE_EMAIL_INVALIDE = "Adresse e-mail invalide"


def _message(erreur: dict) -> str:
    """Message renvoyé pour une erreur : fixe pour une adresse refusée ; sinon celui de pydantic,
    qui ne cite pas la saisie pour nos champs (longueur, champ manquant, JSON invalide)."""
    if erreur["loc"] and erreur["loc"][-1] == "email" and erreur["type"] != "missing":
        return MESSAGE_EMAIL_INVALIDE
    return erreur["msg"]


async def pool_epuise(request: Request, exc: PoolEpuise) -> JSONResponse:
    """Pool de connexions épuisé : la base est indisponible pour cette requête, donc 503, jamais 500
    (CLAUDE.md ; revue de la PR, après m5).

    sqlalchemy.exc.TimeoutError n'est levée que par le pool, quand aucune connexion ne se libère dans
    le délai pool_timeout (SQLAlchemy 2.0.59 : pool/impl.py, seul endroit vérifié le 2026-12-17).
    La TimeoutError intégrée à Python, homonyme, n'est PAS interceptée : elle reste une 500.
    Ligne de journal distincte de base_indisponible, pour le dépannage ; le message du pool n'est
    ni renvoyé ni journalisé.
    """
    journal.error("pool_epuise : aucune connexion à la base disponible dans le pool (%s %s)", request.method, request.url.path)
    return JSONResponse({"detail": "Service indisponible"}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


# Seules clés de ctx renvoyées : les bornes de longueur, entières, qui viennent de nos schémas et non
# de la saisie. Elles permettent au frontend un message précis (« au moins 8 caractères ») sans
# recopier la règle (messages précis, 2026-12-18). Tout autre ctx (motif, erreur, valeur) reste caché.
BORNES_EXPOSEES = ("min_length", "max_length")


def _erreur(e: dict) -> dict:
    erreur = {"loc": e["loc"], "type": e["type"], "msg": _message(e)}
    ctx = e.get("ctx") or {}
    bornes = {cle: ctx[cle] for cle in BORNES_EXPOSEES if type(ctx.get(cle)) is int}
    if bornes:
        erreur["ctx"] = bornes
    return erreur


async def donnees_invalides(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 sans la saisie : loc, type et msg, plus ctx réduit aux bornes de longueur ; jamais input
    (AC-3 ; revue du plan, I1). Le msg d'une adresse refusée est remplacé par un texte fixe (revue de
    la PR, m4)."""
    erreurs = [_erreur(e) for e in exc.errors()]
    return JSONResponse(
        {"detail": jsonable_encoder(erreurs)}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
    )


def installer(app: FastAPI) -> None:
    app.add_exception_handler(HacheIllisible, hache_illisible)
    app.add_exception_handler(OperationalError, base_indisponible)
    app.add_exception_handler(PoolEpuise, pool_epuise)
    app.add_exception_handler(RequestValidationError, donnees_invalides)
