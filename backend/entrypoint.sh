#!/bin/sh
# Aplica as migrations e sobe a API. Argumentos extras vão para o uvicorn (ex.: --reload).
set -e

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 "$@"
