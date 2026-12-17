"""Point d'entrée de l'API GearShare.

Les routes sont regroupées en routers par domaine (cours p. 5) et incluses ici.
S2 : route de santé. FEATURE-001 : comptes (inscription) et authentification (connexion) ;
gestionnaires d'erreurs globaux dans app/errors.py. FEATURE-002 : objets à prêter (items).
"""

from fastapi import FastAPI

from app import errors
from app.routers import auth, health, items, users

app = FastAPI(title="GearShare API")
app.include_router(health.router)
app.include_router(users.router)
app.include_router(auth.router)
app.include_router(items.router)
errors.installer(app)
