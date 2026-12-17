"""Service des comptes : inscription, authentification, compte courant (FEATURE-001 ; cours, séance 5, §6.4, p. 10).

Règles métier ici, accès aux données dans app/repositories/users.py ; aucun import de SQLAlchemy
ni de FastAPI (CLAUDE.md, vérifié par tests/test_architecture.py). Primitives de S5 réutilisées
sans modification (ADR-005) : hash_password, verify_password, HacheIllisible.
"""

from app.models.user import User
from app.repositories import SessionBD
from app.repositories import users as depot
from app.repositories.exceptions import EmailDejaPris
from app.security.passwords import hash_password, verify_password
from app.services.exceptions import EmailDejaUtilise, IdentifiantsInvalides


def inscrire(session: SessionBD, email: str, mot_de_passe: str) -> User:
    """Crée le compte avec le haché argon2 du mot de passe ; EmailDejaUtilise si l'adresse est prise.

    Aucune lecture préalable « l'adresse existe-t-elle ? » : la base décide seule, ce qui couvre
    aussi deux inscriptions simultanées (plan, T2 ; risque F1-R1).
    """
    hache = hash_password(mot_de_passe)
    try:
        return depot.creer(session, email, hache)
    except EmailDejaPris as erreur:
        raise EmailDejaUtilise() from erreur


def authentifier(session: SessionBD, email: str, mot_de_passe: str) -> User:
    """Renvoie le compte si l'adresse (sans casse) et le mot de passe correspondent.

    E-mail inconnu et mot de passe faux lèvent la même IdentifiantsInvalides (AC-5).
    Un haché illisible lève HacheIllisible (S5), qui n'est PAS un mot de passe faux (AC-6, Q5).
    Pas de haché factice pour l'e-mail inconnu : l'inscription révèle déjà les adresses (I6, T3 retiré).
    """
    compte = depot.par_email(session, email)
    if compte is None or not verify_password(mot_de_passe, compte.password_hash):
        raise IdentifiantsInvalides()
    return compte


def obtenir_compte(session: SessionBD, identifiant: int) -> User | None:
    """Compte d'identifiant donné, ou None s'il n'existe pas (la couche HTTP en fera un 401, AC-9)."""
    return depot.par_id(session, identifiant)
