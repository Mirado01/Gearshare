"""Point d'entrée du frontend GearShare (application distincte du backend).

S1 : application FastAPI sans aucune route. Les pages (Jinja2) et le client d'API
sont créés en S4, après leurs tests (PLAN-SOCLE-001). Le frontend ne lira jamais la base.
"""

from fastapi import FastAPI

app = FastAPI(title="GearShare — site web")
