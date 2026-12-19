FROM python:3.12.16-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements*.txt ./
RUN python -m pip install --no-cache-dir -r requirements-tooling.txt && python -m pip install --no-cache-dir -r requirements-production.txt
COPY backend/ ./
COPY chrome-extension/ /app/chrome-extension/
COPY tests/ /app/tests/
COPY scripts/ /app/scripts/
ENV PYTHONDONTWRITEBYTECODE=1 DJANGO_LOAD_DOTENV=false
CMD ["python", "-B", "manage.py", "test", "--noinput"]
