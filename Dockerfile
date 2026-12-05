# One image runs the whole app: the API, the built interface and the BIRD databases.

# 1. Build the interface
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2. The API, which also serves the built interface
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Fetch the databases (about 800 MB to download, 1.4 GB on disk) and drop the archive in the same layer
COPY scripts/download_bird.py scripts/download_bird.py
RUN python scripts/download_bird.py && rm data/minidev.zip

COPY backend/ backend/
COPY --from=frontend /frontend/dist frontend/dist

# Run as a normal user; the model cache is the only folder the app writes to
RUN useradd --create-home --uid 1000 app && mkdir -p data/cache data/uploads && chown -R app:app data/cache data/uploads
USER app

WORKDIR /app/backend
EXPOSE 8000
# Hosts such as Render set PORT; 8000 is the default elsewhere
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
