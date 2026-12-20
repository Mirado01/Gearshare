"""SEC-001 (AC-1 à AC-6) : en-têtes de sécurité du frontend. Aucun appel réseau : /health et /static
n'appellent pas le backend ; le 404 est celui du routeur."""

import re
from pathlib import Path

import pytest

from app.config import get_settings
from app.en_tetes import EN_TETES_FIXES, POLITIQUE_CSP

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize("chemin", ["/health", "/static/gearshare.css", "/introuvable"],
                         ids=["json", "statique", "404"])
def test_en_tetes_presents_sur_chaque_reponse(client, chemin):
    # Given une réponse quelconque du frontend (JSON, fichier statique, erreur)
    # When elle est demandée
    reponse = client.get(chemin)
    # Then chaque en-tête fixe est présent avec sa valeur (AC-1)
    for nom, valeur in EN_TETES_FIXES.items():
        assert reponse.headers[nom] == valeur


def test_csp_sans_unsafe_et_sans_cadre(client):
    # Given la politique envoyée
    csp = client.get("/health").headers["content-security-policy"]
    # Then aucun « unsafe-* », aucune origine externe, et le site ne peut pas être encadré (AC-2)
    assert "unsafe" not in csp and "http" not in csp and "*" not in csp
    assert "frame-ancestors 'none'" in csp and "form-action 'self'" in csp and csp == POLITIQUE_CSP


def test_gabarits_sans_script_ni_style_en_ligne():
    # Given tous les gabarits, When on cherche du code en ligne, Then il n'y en a aucun (AC-3) :
    # sinon la CSP, sans « unsafe-inline », casserait la page.
    motif = re.compile(r"<style|style=|\son[a-z]+=|<script(?![^>]*\ssrc=)", re.IGNORECASE)
    for gabarit in (APP / "templates").glob("*.html"):
        assert not motif.search(gabarit.read_text(encoding="utf-8")), gabarit.name


def test_css_porte_la_regle_multiligne():
    # Given la classe qui remplace l'ancien style en ligne, Then la règle existe (comportement conservé)
    css = (APP / "static" / "gearshare.css").read_text(encoding="utf-8")
    assert re.search(r"\.texte-multiligne\s*\{\s*white-space:\s*pre-line", css)


def test_hsts_seulement_en_https(client, monkeypatch):
    # Given COOKIE_SECURE=false (développement en HTTP), Then pas de HSTS (AC-4)
    assert "strict-transport-security" not in client.get("/health").headers
    # Given COOKIE_SECURE=true (production en HTTPS), Then HSTS est envoyé (AC-4)
    monkeypatch.setenv("COOKIE_SECURE", "true")
    get_settings.cache_clear()
    assert client.get("/health").headers["strict-transport-security"].startswith("max-age=")


def test_cache_control_no_store_sur_les_pages_html_sans_ecraser_une_route(client):
    # Given une page HTML sans Cache-Control propre (erreur 404 du routeur renvoie du JSON : on
    # utilise la page d'erreur 413 de LimiteCorps, HTML), When elle est servie
    reponse = client.post("/connexion", content=b"x" * (2 * 1024 * 1024 + 64 * 1024 + 1))
    # Then no-store est ajouté, et les en-têtes de sécurité couvrent aussi ce refus (AC-5)
    assert reponse.status_code == 413
    assert reponse.headers["cache-control"] == "no-store"
    assert reponse.headers["x-frame-options"] == "DENY"


def test_une_route_garde_son_cache_control():
    # Given un en-tête déjà posé par la route, Then le middleware ne l'écrase pas (AC-6)
    from fastapi import FastAPI
    from fastapi.responses import Response
    from fastapi.testclient import TestClient

    from app.en_tetes import EnTetesSecurite

    mini = FastAPI()
    mini.add_middleware(EnTetesSecurite)

    @mini.get("/photo")
    def photo():
        return Response(b"x", media_type="text/html", headers={"Cache-Control": "private", "X-Frame-Options": "SAMEORIGIN"})

    reponse = TestClient(mini).get("/photo")
    assert reponse.headers["cache-control"] == "private"
    assert reponse.headers["x-frame-options"] == "SAMEORIGIN"
