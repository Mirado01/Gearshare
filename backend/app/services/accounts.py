"""Service des comptes : inscription, authentification, compte courant (FEATURE-001 ; cours, séance 5, §6.4, p. 10).

Règles métier ici, accès aux données dans app/repositories/users.py ; aucun import de SQLAlchemy
ni de FastAPI (CLAUDE.md, vérifié par tests/test_architecture.py). Primitives de S5 réutilisées
sans modification (ADR-005) : hash_password, verify_password, HacheIllisible.
"""

from datetime import UTC, datetime

from app.models.user import User
from app.repositories import SessionBD
from app.repositories import users as depot
from app.repositories.exceptions import EmailDejaPris
from app.security.passwords import hash_password, verify_password
from app.services import verification
from app.services.exceptions import CompteNonVerifie, EmailDejaUtilise, IdentifiantsInvalides


def inscrire(session: SessionBD, email: str, mot_de_passe: str, maintenant: datetime | None = None) -> User:
    """Crée le compte avec le haché argon2 du mot de passe ; EmailDejaUtilise si l'adresse est prise.

    Aucune lecture préalable « l'adresse existe-t-elle ? » : la base décide seule, ce qui couvre
    aussi deux inscriptions simultanées (plan, T2 ; risque F1-R1).
    EVOL-001 : le compte naît NON VÉRIFIÉ ; un code de vérification est émis et envoyé.
    """
    hache = hash_password(mot_de_passe)
    try:
        compte = depot.creer(session, email, hache)
    except EmailDejaPris as erreur:
        raise EmailDejaUtilise() from erreur
    verification.demarrer(session, compte, maintenant or datetime.now(UTC))
    return compte


def authentifier(session: SessionBD, email: str, mot_de_passe: str) -> User:
    """Renvoie le compte si l'adresse (sans casse) et le mot de passe correspondent.

    E-mail inconnu et mot de passe faux lèvent la même IdentifiantsInvalides (AC-5).
    Un haché illisible lève HacheIllisible (S5), qui n'est PAS un mot de passe faux (AC-6, Q5).
    Pas de haché factice pour l'e-mail inconnu : l'inscription révèle déjà les adresses (I6, T3 retiré).
    """
    compte = depot.par_email(session, email)
    if compte is None or not verify_password(mot_de_passe, compte.password_hash):
        raise IdentifiantsInvalides()
    # EVOL-001 (AC-11) : contrôlé APRÈS le mot de passe, pour ne révéler l'état qu'à son titulaire.
    exiger_verifie(compte)
    return compte


def exiger_verifie(compte: User) -> None:
    """EVOL-001 : un compte non vérifié n'accède à aucune route protégée (CompteNonVerifie → 403)."""
    if compte.email_verified_at is None:
        raise CompteNonVerifie()


def obtenir_compte(session: SessionBD, identifiant: int) -> User | None:
    """Compte d'identifiant donné, ou None s'il n'existe pas (la couche HTTP en fera un 401, AC-9)."""
    return depot.par_id(session, identifiant)
