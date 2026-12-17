"""Page « Mon historique » (FEATURE-005, étape 4 ; AC-9 à AC-12).

Page protégée en lecture, sans formulaire (donc sans CSRF propre) : mêmes mécanismes que /profil.
Le statut vient de l'API ; le frontend ne compare aucune date et ne fait que choisir un libellé
(AC-12). Session jugée par l'API : 401 → cookie effacé et connexion.
"""

import httpx2
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app import api_client, session
from app.api_client import Refus, get_api_client
from app.pages_comptes import _formulaire, _vers_la_connexion

router = APIRouter()

LIBELLES = {"a_venir": "À venir", "en_cours": "En cours", "terminee": "Terminée"}


@router.get("/historique", response_class=HTMLResponse)
def page_historique(request: Request, api: httpx2.Client = Depends(get_api_client)) -> Response:
    jeton = session.lire_session(request)
    if jeton is None:
        return _vers_la_connexion(effacer=False)
    emprunts = api_client.lire_emprunts(api, jeton)
    if emprunts is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    prets = api_client.lire_prets(api, jeton)
    if prets is Refus.SESSION_REFUSEE:
        return _vers_la_connexion(effacer=True)
    reponse = _formulaire(request, "historique.html", {"emprunts": emprunts, "prets": prets, "libelles": LIBELLES})
    reponse.headers["Cache-Control"] = "no-store"  # données personnelles
    return reponse
