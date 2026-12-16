"""Point d'entrée du frontend GearShare (application distincte du backend).

Le frontend présente les pages et appelle l'API REST ; il ne lit jamais la base
(cours, séance 4, §5.1, p. 8). Les pages et le client d'API arrivent aux étapes
suivantes de PLAN-SOCLE-S4.
"""

from fastapi import FastAPI

app = FastAPI(title="GearShare — site web")


@app.get("/health")
async def health() -> dict[str, str]:
    """Santé du frontend seul : aucun appel au backend (PLAN-SOCLE-S4, T4).

    `async def` sans entrée-sortie : servie par la boucle d'événements même si
    le pool de threads est occupé par des appels vers un backend figé (T9).
    """
    return {"status": "ok"}
