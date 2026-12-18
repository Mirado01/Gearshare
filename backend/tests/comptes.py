"""Utilitaire de test (EVOL-001) : un compte prêt à l'emploi, donc VÉRIFIÉ.

Depuis EVOL-001, `accounts.inscrire` crée un compte non vérifié, qui n'accède à aucune route protégée.
Les tests qui ont seulement besoin d'un compte utilisable passent par ici ; ceux qui testent
l'inscription ou la vérification gardent `accounts.inscrire`.
"""

from datetime import UTC, datetime

from app.repositories import users
from app.services import accounts


def inscrire_verifie(session, email: str, mot_de_passe: str):
    compte = accounts.inscrire(session, email, mot_de_passe)
    users.marquer_verifie(session, compte, datetime.now(UTC))
    return compte
