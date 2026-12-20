"""Point d'entrée du frontend GearShare (application distincte du backend).

Le frontend présente les pages et appelle l'API REST ; il ne lit jamais la base
(cours, séance 4, §5.1, p. 8). Rendu serveur avec Jinja2 (séance 4, §5.2, p. 8).
FEATURE-001 : pages des comptes dans app/pages_comptes.py.
"""

from pathlib import Path

import httpx2
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api_client import BackendIndisponible, CompteNonVerifie, ReponseInattendue, get_api_client, verifier_api
from app.en_tetes import EnTetesSecurite
from app.limite_corps import LimiteCorps

app = FastAPI(title="GearShare — site web")
# EVOL-003 (revue du plan, I3) : aucune requête de plus de 2 Mo + 64 Kio n'est analysée.
app.add_middleware(LimiteCorps)
# SEC-001 (ADR-013) : en-têtes de sécurité sur toutes les réponses. Ajouté en dernier = le plus externe,
# donc aussi présent sur le 413 de LimiteCorps.
app.add_middleware(EnTetesSecurite)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
# Feuille de style de l'identité visuelle (feature/identite-visuelle) : fichiers statiques du frontend
# seul, sans session ni appel à l'API. StaticFiles vient de Starlette : aucune dépendance ajoutée.
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/health")
async def health() -> dict[str, str]:
    """Santé du frontend seul : aucun appel au backend (PLAN-SOCLE-S4, T4).

    `async def` sans entrée-sortie : servie par la boucle d'événements même si
    le pool de threads est occupé par des appels vers un backend figé (T9).
    """
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def accueil(request: Request, api: httpx2.Client = Depends(get_api_client)) -> HTMLResponse:
    """Page d'accueil : l'état de l'API vient d'un appel HTTP au backend (AC-11).

    `def` : le client synchrone s'exécute dans le pool de threads (T9).
    """
    verifier_api(api)
    return templates.TemplateResponse(request, "accueil.html", {})


@app.exception_handler(BackendIndisponible)
async def page_indisponible(request: Request, exc: BackendIndisponible) -> HTMLResponse:
    """Page 503 au contenu fixe, identique pour toutes les causes (AC-12, S4-R3).

    Seule BackendIndisponible est traitée ici : toute autre exception reste une 500.
    `async def` sans entrée-sortie : n'attend pas un thread libre si le pool est occupé (T9).
    """
    return templates.TemplateResponse(request, "erreur.html", {}, status_code=503)


@app.exception_handler(ReponseInattendue)
async def page_erreur_interne(request: Request, exc: ReponseInattendue) -> HTMLResponse:
    """Réponse de l'API hors contrat (500, statut inconnu, corps illisible) : page générique, 502
    (FEATURE-001, T12). La cause est déjà journalisée en une ligne fixe par le client d'API."""
    return templates.TemplateResponse(request, "erreur_interne.html", {}, status_code=502)


@app.exception_handler(CompteNonVerifie)
async def compte_non_verifie(request: Request, exc: CompteNonVerifie) -> RedirectResponse:
    """EVOL-001 (AC-20) : la session appartient à un compte dont l'adresse n'est pas vérifiée. Traitement
    central, pour toutes les pages : la session est effacée, et l'étudiant est envoyé vers la vérification."""
    from app import session  # import local : même module que les pages

    reponse = RedirectResponse("/verification?non_verifie=1", status_code=303)
    session.effacer_session(reponse)
    return reponse


# Import en fin de module : pages_comptes utilise `templates`, défini ci-dessus.
from app import pages_comptes, pages_historique, pages_materiel, pages_verification  # noqa: E402

app.include_router(pages_comptes.router)
app.include_router(pages_materiel.router)
app.include_router(pages_historique.router)
app.include_router(pages_verification.router)  # EVOL-001
