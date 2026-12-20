"""Table users : invariants garantis par la base (FEATURE-001, étape 1 ; AC-15, AC-2 partie base).

Les écritures passent par du SQL paramétré, sans le modèle ni le futur repository : on vérifie ici
ce que PostgreSQL garantit seul, même si le code Python se trompait (cours, § 8.2, p. 14).
"""

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

HACHE = "$argon2id$v=19$m=65536,t=3,p=4$c2VsLWRlLXRlc3Q$ZW1wcmVpbnRlLWRlLXRlc3Q"
INSERER = text("INSERT INTO users (email, password_hash) VALUES (:email, :hache)")


def _inserer(engine, email, hache=HACHE):
    with engine.begin() as connexion:
        connexion.execute(INSERER, {"email": email, "hache": hache})


def test_colonnes_users_non_nulles(engine):
    # Given / When la table users inspectée
    colonnes = {c["name"]: c for c in inspect(engine).get_columns("users")}
    # Then ses quatre colonnes d'origine existent et sont NOT NULL (AC-15) ; EVOL-001 ajoute
    # email_verified_at, seule colonne nullable (NULL = adresse non vérifiée)
    assert set(colonnes) == {"id", "email", "password_hash", "created_at", "email_verified_at", "token_version"}  # EVOL-006
    assert [n for n, c in colonnes.items() if c["nullable"]] == ["email_verified_at"]


def test_email_unique_sans_casse_en_base(engine, base_vide):
    # Given un compte « a@exemple.org »
    _inserer(engine, "a@exemple.org")

    # When on insère la même adresse avec une autre casse, sans passer par le code Python
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, "A@Exemple.ORG")

    # Then la base refuse, et c'est bien l'index d'unicité sans casse qui refuse (AC-2)
    assert erreur.value.orig.diag.constraint_name == "uq_users_email_lower"


def test_password_hash_obligatoire_en_base(engine, base_vide):
    # Given / When un compte sans haché (m7 de la revue PR S5)
    with pytest.raises(IntegrityError) as erreur:
        _inserer(engine, "b@exemple.org", hache=None)

    # Then refus NOT NULL sur password_hash (AC-15)
    assert erreur.value.orig.diag.column_name == "password_hash"


def test_created_at_renseignee_par_la_base(engine, base_vide):
    # Given / When un compte inséré sans date
    _inserer(engine, "c@exemple.org")

    # Then la base fournit la date de création
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT created_at FROM users")).scalar_one() is not None


@pytest.mark.parametrize("passage", ["premier", "second"])
def test_base_remise_a_zero_entre_tests(engine, base_vide, passage):
    # Given la même adresse insérée par deux tests successifs (T7)
    # When / Then le second ne voit pas le compte du premier : la base est vidée entre les tests
    _inserer(engine, "meme@exemple.org")
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT count(*) FROM users")).scalar_one() == 1


@pytest.fixture
def reste_d_une_execution_interrompue(engine):
    """Simule une ligne laissée par une exécution interrompue (Ctrl-C, conteneur tué) :
    écrite AVANT que base_vide ne s'installe (ordre des arguments du test)."""
    with engine.begin() as connexion:
        connexion.execute(
            text("INSERT INTO users (email, password_hash) VALUES ('reste@exemple.org', 'x')")
        )


def test_base_vide_au_debut_meme_apres_une_execution_interrompue(reste_d_une_execution_interrompue, base_vide, engine):
    # Given une ligne restée en base avant le test (revue de la PR, m2)
    # When le test commence (base_vide installée)
    # Then la table est vide : un test qui compte les lignes ne peut plus échouer à tort
    with engine.connect() as connexion:
        assert connexion.execute(text("SELECT count(*) FROM users")).scalar_one() == 0
