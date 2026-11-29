FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY CrimsonRep ./CrimsonRep
COPY alembic ./alembic
COPY alembic.ini start.sh ./

RUN pip install --no-cache-dir . \
    && chmod +x start.sh \
    && useradd --create-home --uid 10001 appuser

USER appuser

EXPOSE 8000

CMD ["./start.sh"]
