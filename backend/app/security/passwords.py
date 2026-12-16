"""Hachage des mots de passe avec argon2id (AC-13 ; cours séance 5, §6.2, p. 10).

argon2-cffi tire un sel aléatoire à chaque hachage ; paramètres par défaut de la bibliothèque.
On ne récupère jamais le mot de passe : on vérifie qu'un mot de passe correspond au haché.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hacheur = PasswordHasher()


class HacheIllisible(Exception):
    """Le haché stocké n'est pas un haché argon2 lisible : donnée corrompue, pas un mot de passe faux.

    Décision T3 de l'équipe (2026-12-16). Le message est fixe : il ne contient jamais le haché.
    """

    def __init__(self) -> None:
        super().__init__("haché de mot de passe illisible")


def hash_password(mot_de_passe: str) -> str:
    """Renvoie le haché argon2id (avec sel) du mot de passe."""
    return _hacheur.hash(mot_de_passe)


def verify_password(mot_de_passe: str, hache: str) -> bool:
    """True si le mot de passe correspond au haché, False sinon.

    Lève HacheIllisible si le haché est illisible. VerifyMismatchError hérite de VerificationError :
    elle est donc interceptée en premier, seule à donner False (revue du plan S5, I5).
    """
    try:
        return _hacheur.verify(hache, mot_de_passe)
    except VerifyMismatchError:
        return False
    except (InvalidHashError, VerificationError) as erreur:
        raise HacheIllisible() from erreur
