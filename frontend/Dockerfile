# Image du frontend GearShare (site web Python, rendu serveur).
FROM python:3.12-slim

# Pas de fichiers .pyc, journaux affichés immédiatement.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dépendances d'abord : cette couche reste en cache tant que les requirements ne changent pas.
# Une seule image sert à l'exécution et aux tests (requirements-dev inclut requirements) : choix de simplicité.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY . .

# L'application ne tourne pas en root dans le conteneur.
RUN useradd --create-home appuser
USER appuser

# EXPOSE documente le port ; c'est "ports:" dans Compose qui le publie sur l'hôte.
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
