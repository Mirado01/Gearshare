"""Point d'entrée de l'API GearShare.

S1 : application FastAPI sans aucune route. La première route (/health) est créée en S2,
après son test (PLAN-SOCLE-001).
"""

from fastapi import FastAPI

app = FastAPI(title="GearShare API")
