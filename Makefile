SHELL := /bin/bash
# Carrega o .env para os comandos que rodam fora do Docker.
ENV := set -a; . ./.env; set +a;
BACKEND := cd backend &&

.PHONY: help dev up down logs db-shell migrate rollback migration check-migrations test test-mysql lint format

help:
	@echo "make dev                    sobe db + backend (com hot reload) em primeiro plano"
	@echo "make up | down | logs       sobe em segundo plano / derruba / acompanha logs"
	@echo "make migrate                aplica as migrations (alembic upgrade head)"
	@echo "make rollback               desfaz a última migration"
	@echo "make migration m=\"texto\"    gera nova migration (autogenerate) a partir dos modelos"
	@echo "make check-migrations       falha se modelos e migrations divergirem"
	@echo "make test                   testes rápidos (SQLite em memória)"
	@echo "make test-mysql             testa as migrations num MySQL real descartável"
	@echo "make lint | format          ruff + mypy / formata com ruff"
	@echo "make db-shell               abre o cliente mysql"

dev:
	docker compose up --build

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f backend

db-shell:
	docker compose exec db sh -c 'mysql -u"$$MYSQL_USER" -p"$$MYSQL_PASSWORD" "$$MYSQL_DATABASE"'

migrate:
	$(ENV) $(BACKEND) uv run alembic upgrade head

rollback:
	$(ENV) $(BACKEND) uv run alembic downgrade -1

migration:
	@test -n "$(m)" || (echo 'uso: make migration m="descrição"' && exit 1)
	$(ENV) $(BACKEND) uv run alembic revision --autogenerate -m "$(m)"
	@echo "Revise o arquivo gerado em backend/alembic/versions antes de commitar."

check-migrations:
	$(ENV) $(BACKEND) uv run alembic check

test:
	$(BACKEND) uv run pytest -q

# Cria (ou recria) um banco vazio `$MYSQL_DATABASE_test` e roda os testes marcados com `mysql`.
test-mysql:
	docker compose up -d --wait db
	$(ENV) docker compose exec -T db sh -c 'mysql -uroot -p"$$MYSQL_ROOT_PASSWORD" -e "DROP DATABASE IF EXISTS \`$${MYSQL_DATABASE}_test\`; CREATE DATABASE \`$${MYSQL_DATABASE}_test\`; GRANT ALL ON \`$${MYSQL_DATABASE}_test\`.* TO \"$$MYSQL_USER\"@\"%\";"'
	$(ENV) $(BACKEND) TEST_MYSQL_URL="$${DATABASE_URL/\/$${MYSQL_DATABASE}?/\/$${MYSQL_DATABASE}_test?}" uv run pytest -q

lint:
	$(BACKEND) uv run ruff check . && uv run ruff format --check . && uv run mypy app tests

format:
	$(BACKEND) uv run ruff format . && uv run ruff check --fix .
