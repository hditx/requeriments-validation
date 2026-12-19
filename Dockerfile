FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NLTK_DATA="/usr/local/share/nltk_data" \
    OLLAMA_URL="http://ollama:11434/api/generate" \
    OLLAMA_MODEL="llama3.1" \
    DATABASE_URL="postgresql+psycopg2://req_user:req_password@db:5432/req_validation"

WORKDIR /app

# Instalar dependencias del sistema necesarias
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt psycopg2-binary==2.9.9

# Descargar corpus semántico NLTK (WordNet + OMW) en ruta global y modelo spaCy en español (es_core_news_lg)
RUN mkdir -p "${NLTK_DATA}" && \
    python -c "import nltk; nltk.download('wordnet', download_dir='/usr/local/share/nltk_data', quiet=True); nltk.download('omw-1.4', download_dir='/usr/local/share/nltk_data', quiet=True)"
RUN python -m spacy download es_core_news_lg

COPY app/ ./app/
COPY tests/ ./tests/
COPY .antigravity/ ./.antigravity/
COPY pyproject.toml .

# Ejecutar toda la suite de pruebas (unitarias, integración, cumplimiento metodológico y E2E) durante el build
RUN DATABASE_URL="sqlite:///:memory:" pytest -v

RUN mkdir -p /app/data

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
