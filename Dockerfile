FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_RAW_DIR=/app/data/raw \
    DATA_PROCESSED_PATH=/app/data/processed/restaurants.parquet \
    DB_PATH=/app/data/processed/restaurants.duckdb

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY scripts ./scripts

RUN pip install --no-cache-dir -e . && \
    python scripts/build_dataset.py && \
    rm -rf /app/data/raw

EXPOSE 8000

CMD ["sh", "-c", "if [ ! -f \"$DB_PATH\" ]; then python scripts/build_dataset.py && rm -rf \"$DATA_RAW_DIR\"; fi && uvicorn src.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
