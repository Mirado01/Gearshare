"""Point d'entrée de l'API GearShare.

Les routes sont regroupées en routers par domaine (cours p. 5) et incluses ici.
S2 : seule la route de santé existe (PLAN-SOCLE-001).
"""

from fastapi import FastAPI

from app.routers import health

app = FastAPI(title="GearShare API")
app.include_router(health.router)
