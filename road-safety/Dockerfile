# Official slim Python image, version pinned so the server runs exactly what was tested
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ROADSAFETY_HOME=/app
WORKDIR /app

# 1. install the package and its dependencies
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]"

# 2. settings and the input panel
COPY config ./config
COPY research/output/master_panel.csv ./research/output/master_panel.csv

# 3. run the whole pipeline at build time, so the image ships with a fresh Outlook
RUN roadsafety run

# 4. serve it; hosting platforms set $PORT, locally it defaults to 8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn roadsafety.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
