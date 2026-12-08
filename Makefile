SHELL := /bin/bash
# Carrega o .env para os comandos que rodam fora do Docker.
ENV := set -a; . ./.env; set +a;
BACKEND := cd backend &&

.PHONY: help dev up down logs db-shell migrate rollback migration check-migrations test test-mysql lint format dev-frontend build-frontend deploy

help:
	@echo "make dev                    sobe db + backend (com hot reload) em primeiro plano"
	@echo "make up | down | logs       sobe em segundo plano / derruba / acompanha logs"
	@echo "make migrate                aplica as migrations (alembic upgrade head)"
	@echo "make rollback               desfaz a última migration"
	@echo "make migration m=\"texto\"    gera nova migration (autogenerate) a partir dos modelos"
	@echo "make check-migrations       falha se modelos e migrations divergirem"
	@echo "make test                   testes do backend (SQLite em memória) e do frontend"
	@echo "make test-mysql             testa as migrations num MySQL real descartável"
	@echo "make lint | format          ruff + mypy + oxlint + tsc / formata o backend"
	@echo "make dev-frontend           Vite em http://localhost:5173 (proxy da API)"
	@echo "make build-frontend         gera frontend/dist (usa Docker)"
	@echo "make deploy                 (na VPS) git pull + build do frontend + sobe os serviços"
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
	cd frontend && npm test --silent

# Cria (ou recria) um banco vazio `$MYSQL_DATABASE_test` e roda os testes marcados com `mysql`.
test-mysql:
	docker compose up -d --wait db
	$(ENV) docker compose exec -T db sh -c 'mysql -uroot -p"$$MYSQL_ROOT_PASSWORD" -e "DROP DATABASE IF EXISTS \`$${MYSQL_DATABASE}_test\`; CREATE DATABASE \`$${MYSQL_DATABASE}_test\`; GRANT ALL ON \`$${MYSQL_DATABASE}_test\`.* TO \"$$MYSQL_USER\"@\"%\";"'
	$(ENV) $(BACKEND) TEST_MYSQL_URL="$${DATABASE_URL/\/$${MYSQL_DATABASE}?/\/$${MYSQL_DATABASE}_test?}" uv run pytest -q

lint:
	$(BACKEND) uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
	cd frontend && npm run lint --silent && npx tsc -b

format:
	$(BACKEND) uv run ruff format . && uv run ruff check --fix .

# Servidor de desenvolvimento do frontend (proxy de /api para localhost:8000). Rode `make up` antes.
dev-frontend:
	cd frontend && npm install && npm run dev

# Gera frontend/dist num container Node (a VPS não precisa ter Node instalado). Compila numa cópia
# em /tmp, como o usuário atual, para não alterar o node_modules do host.
build-frontend:
	mkdir -p frontend/dist
	@# O Docker cria bind mounts ausentes como root; devolve a pasta ao usuário atual.
	docker run --rm -v "$$PWD/frontend/dist:/out" alpine chown -R "$$(id -u):$$(id -g)" /out
	$(ENV) docker run --rm --user "$$(id -u):$$(id -g)" -e HOME=/tmp \
		-e VITE_PRIVACY_URL="https://$$SITE_DOMAIN/privacidade/" \
		-v "$$PWD/frontend:/src:ro" -v "$$PWD/frontend/dist:/out" node:22-alpine \
		sh -c 'mkdir /tmp/build && cd /tmp/build && cp -r /src/. . && rm -rf node_modules dist \
			&& npm ci && npm run build && rm -rf /out/* && cp -r dist/. /out/'

# Na VPS: atualiza o código, gera o frontend e recria os serviços (as migrations rodam no backend).
deploy:
	git pull --ff-only
	$(MAKE) build-frontend
	docker compose -f docker-compose.prod.yml --env-file .env up -d --build
