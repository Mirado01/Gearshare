# Image du frontend GearShare (site web Python, rendu serveur).
# Version mineure figée pour la reproductibilité (constatée le 2026-12-15).
FROM python:3.12.14-slim

# Pas de fichiers .pyc, journaux affichés immédiatement.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dépendances d'abord : cette couche reste en cache tant que les requirements ne changent pas.
# Une seule image sert à l'exécution et aux tests (requirements-dev inclut requirements) : choix de simplicité.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

# L'application ne tourne pas en root dans le conteneur ; elle possède /app
# (pytest et alembic doivent pouvoir y écrire en S2/S3).
RUN useradd --create-home appuser && chown appuser:appuser /app
COPY --chown=appuser:appuser . .
USER appuser

# EXPOSE documente le port ; c'est "ports:" dans Compose qui le publie sur l'hôte.
EXPOSE 8000
# Vérifie la configuration avant toute commande (S4-D5), puis exécute la commande.
ENTRYPOINT ["sh", "./entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
