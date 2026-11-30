# Non teste dans l'environnement de developpement : a valider chez toi.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8501
# Depuis un conteneur, une instance SysON locale se joint via http://host.docker.internal:8080
ENV SYSON_BASE_URL=http://host.docker.internal:8080
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
