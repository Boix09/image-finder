# Image Finder — interface web + serveur MCP (stdio) dans un conteneur
FROM python:3.12-slim

LABEL org.opencontainers.image.title="Image Finder"
LABEL org.opencontainers.image.description="Recherche et telechargement d'images, avec interface web"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    IMAGE_FINDER_WEB_ROOT=/data/images \
    IMAGE_FINDER_WEB_CONFIG=/data/web_config.json

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /data/images /data/.state

EXPOSE 8420
VOLUME ["/data"]

# Le mot de passe se fournit via IMAGE_FINDER_WEB_PASSWORD
ENTRYPOINT ["python", "web_app.py", "--host", "0.0.0.0", "--port", "8420", "--root", "/data/images", "--config", "/data/web_config.json"]
