#!/bin/bash
set -e

echo "Running database migrations..."
alembic upgrade head

echo "Seeding database..."
python -m CrimsonRep.core.seed_data

echo "Starting application..."
exec uvicorn CrimsonRep.app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
