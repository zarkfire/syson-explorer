# syntax=docker/dockerfile:1
FROM python:3.13-slim

ARG VERSION=dev
LABEL org.opencontainers.image.title="SysON Explorer" \
      org.opencontainers.image.description="Explorateur et analyseur de modeles SysML v2 (API REST SysON)" \
      org.opencontainers.image.source="https://github.com/zarkfire/syson-explorer" \
      org.opencontainers.image.version="${VERSION}"

WORKDIR /app

# SYSON_HOME : tout ce qui appartient a l'utilisateur (copies locales SQLite, configuration, logs, exports)
# vit dans /data, un volume, donc jamais dans la couche modifiable du conteneur.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    SYSON_HOME=/data

# Utilisateur non privilegie ; /data lui appartient AVANT la declaration du volume : un volume nomme neuf
# herite de ces droits (sinon l'ecriture des copies locales echouerait).
RUN adduser --disabled-password --gecos "" --uid 10001 appuser \
    && mkdir -p /data \
    && chown appuser:appuser /data

# Dependances d'execution aux versions exactes testees (constraints.txt) : build reproductible.
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

COPY --chown=appuser:appuser . .

USER appuser
VOLUME ["/data"]
EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)" || exit 1

# Le serveur ecoute sur toutes les interfaces DU CONTENEUR (necessaire pour la redirection de port) ;
# docker-compose.yml ne publie ce port que sur 127.0.0.1 de la machine hote.
CMD ["streamlit", "run", "app.py", \
     "--server.address=0.0.0.0", \
     "--server.port=8501", \
     "--server.fileWatcherType=none"]
