"""Point d'entrée de l'API GearShare.

Les routes sont regroupées en routers par domaine (cours p. 5) et incluses ici.
S2 : route de santé. FEATURE-001 : comptes (inscription) et authentification (connexion) ;
gestionnaires d'erreurs globaux dans app/errors.py. FEATURE-002 : objets à prêter (items). FEATURE-004 : réservations. FEATURE-006 : avis.
EVOL-002 : le lifespan démarre la tâche de reprise de l'outbox (notifications), si OUTBOX_ENABLED.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import errors, reprise_outbox
from app.en_tetes import EnTetesSecurite
from app.config import ReglagesOutbox
from app.routers import auth, health, items, reservations, reviews, users, verification


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Tâche de reprise de l'outbox pendant la vie de l'application (EVOL-002, AC-9). Seules les variables
    OUTBOX_* sont lues ici (jamais la configuration complète : EA-2) ; l'arrêt (join borné) ne bloque
    pas la boucle d'événements."""
    reglages = ReglagesOutbox()
    tache = None
    if reglages.outbox_enabled:
        tache = reprise_outbox.TacheDeReprise(reglages.outbox_poll_seconds)
        tache.demarrer()
    try:
        yield
    finally:
        if tache is not None:
            await asyncio.to_thread(tache.arreter)


app = FastAPI(title="GearShare API", lifespan=lifespan)
app.add_middleware(EnTetesSecurite)  # SEC-001 (ADR-013)
app.include_router(health.router)
app.include_router(users.router)
app.include_router(auth.router)
app.include_router(items.router)
app.include_router(reservations.router)
app.include_router(reviews.router)
app.include_router(verification.router)  # EVOL-001
errors.installer(app)
