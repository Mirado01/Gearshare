"""Repositories : accès aux données uniquement, sans règle métier (cours, séance 4, §5.3, p. 9)."""

from sqlalchemy.orm import Session as SessionBD

# Type de la « session de base de données » que les services reçoivent et transmettent aux
# repositories sans jamais l'utiliser eux-mêmes : les services n'importent pas SQLAlchemy
# (FEATURE-001, revue du plan, I2 ; vérifié par tests/test_architecture.py).
__all__ = ["SessionBD"]
