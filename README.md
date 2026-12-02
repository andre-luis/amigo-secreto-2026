# Amigo Secreto da Família

Aplicação para o sorteio e a interação do amigo secreto de Natal da família, com envio de mensagens por WhatsApp (Cloud API oficial).

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, MySQL 8.4
- **Frontend:** React + Vite + TypeScript (em `frontend/`, ainda não criado)
- **Deploy:** Docker Compose numa VPS, com Caddy fazendo o HTTPS

A documentação do produto e a técnica estão em [`docs/`](./docs): [jornadas](./docs/jornadas.md), [estórias](./docs/estorias.md), [backlog](./docs/backlog.md) e [técnica](./docs/tecnica.md).

## Pré-requisitos

Docker com Compose, [uv](https://docs.astral.sh/uv/) e make.

## Primeiros passos

```bash
cp .env.example .env     # preencha as senhas e gere o ADMIN_SECRET (instruções no arquivo)
make up                  # sobe MySQL + backend; as migrations rodam na inicialização
curl http://localhost:8000/api/health
```

A documentação interativa da API fica em <http://localhost:8000/api/docs>.

## Comandos

| Comando | O que faz |
|---|---|
| `make dev` / `make up` / `make down` / `make logs` | Sobe (em primeiro ou segundo plano), derruba e acompanha os logs |
| `make migrate` | Aplica as migrations (`alembic upgrade head`) a partir do host |
| `make rollback` | Desfaz a última migration |
| `make migration m="descrição"` | Gera uma migration a partir dos modelos (revise o arquivo antes de commitar) |
| `make check-migrations` | Falha se os modelos e as migrations divergirem |
| `make test` | Testes rápidos (SQLite em memória) |
| `make test-mysql` | Testa upgrade/downgrade das migrations num MySQL real descartável (`<banco>_test`) |
| `make lint` / `make format` | ruff + mypy / formatação |
| `make db-shell` | Cliente `mysql` no container |

## Migrations (Alembic)

- Os modelos ficam em `backend/app/models.py`; as migrations em `backend/alembic/versions/`.
- O schema **só muda por migration**: o container aplica `alembic upgrade head` antes de subir a API, em dev e em produção.
- Fluxo para alterar o schema: edite o modelo, rode `make migration m="..."`, **revise** o arquivo gerado, rode `make migrate` e depois `make test-mysql`.
- Constraints e índices usam `naming_convention` (em `app/database.py`) para terem nomes estáveis.
- Cuidados específicos do MySQL: o `CHECK` não pode usar colunas de FK com `ON DELETE CASCADE`, e um índice que sustenta uma FK não pode ser dropado antes da tabela. O `make test-mysql` pega esses casos.

## Produção

```bash
cp .env.example .env     # na VPS; use senhas fortes, SITE_DOMAIN/APP_DOMAIN, PUBLIC_BASE_URL e CORS_ORIGINS de produção
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
```

O DNS dos dois domínios (`SITE_DOMAIN` e `APP_DOMAIN`, registros A) precisa apontar para a VPS e as portas 80/443 devem estar abertas: o Caddy obtém os certificados sozinho. O MySQL não publica portas.

- `SITE_DOMAIN` (`andreiasi.com.br`): site institucional e política de privacidade, HTML estático em `deploy/site/` (exigidos pela verificação de empresa da Meta).
- `APP_DOMAIN` (`amigosecreto2026.andreiasi.com.br`): o app. O frontend é servido a partir de `frontend/dist` e `/api` vai para o backend.
