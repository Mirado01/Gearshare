"""Point d'entrée de l'API GearShare.

Les routes sont regroupées en routers par domaine (cours p. 5) et incluses ici.
S2 : route de santé. FEATURE-001 : comptes (inscription) et authentification (connexion) ;
gestionnaires d'erreurs globaux dans app/errors.py. FEATURE-002 : objets à prêter (items). FEATURE-004 : réservations. FEATURE-006 : avis.
"""

from fastapi import FastAPI

from app import errors
from app.routers import auth, health, items, reservations, reviews, users, verification

app = FastAPI(title="GearShare API")
app.include_router(health.router)
app.include_router(users.router)
app.include_router(auth.router)
app.include_router(items.router)
app.include_router(reservations.router)
app.include_router(reviews.router)
app.include_router(verification.router)  # EVOL-001
errors.installer(app)
