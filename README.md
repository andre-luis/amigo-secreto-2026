# Amigo Secreto da Família

Aplicação para o sorteio e a interação do amigo secreto de Natal da família, com envio de mensagens por WhatsApp (Cloud API oficial).

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, MySQL 8.4
- **Frontend:** React 19 + Vite + TypeScript, React Router (em `frontend/`)
- **Deploy:** Docker Compose numa VPS, com Caddy fazendo o HTTPS

A documentação do produto e a técnica estão em [`docs/`](./docs): [jornadas](./docs/jornadas.md), [estórias](./docs/estorias.md), [backlog](./docs/backlog.md) e [técnica](./docs/tecnica.md).

## Pré-requisitos

Docker com Compose, [uv](https://docs.astral.sh/uv/) e make.

## Primeiros passos

```bash
cp .env.example .env     # preencha as senhas e gere o ADMIN_SECRET (instruções no arquivo)
make up                  # sobe MySQL + backend; as migrations rodam na inicialização
curl http://localhost:8000/api/health
make dev-frontend        # outro terminal: http://localhost:5173
```

A documentação interativa da API fica em <http://localhost:8000/api/docs>. O painel do organizador abre em `http://localhost:5173/a/<ADMIN_SECRET>`.

**Em desenvolvimento nada é enviado ao WhatsApp:** o container local usa o `ConsoleSender` mesmo que o `.env` esteja com `MESSAGE_SENDER=whatsapp_cloud`. Os links de confirmação aparecem no log (`make logs`). Para enviar de verdade a partir do Compose local, use `DEV_MESSAGE_SENDER=whatsapp_cloud`.

## Comandos

| Comando | O que faz |
|---|---|
| `make dev` / `make up` / `make down` / `make logs` | Sobe (em primeiro ou segundo plano), derruba e acompanha os logs |
| `make migrate` | Aplica as migrations (`alembic upgrade head`) a partir do host |
| `make rollback` | Desfaz a última migration |
| `make migration m="descrição"` | Gera uma migration a partir dos modelos (revise o arquivo antes de commitar) |
| `make check-migrations` | Falha se os modelos e as migrations divergirem |
| `make test` | Testes do backend (SQLite em memória) e do frontend (Vitest) |
| `make test-mysql` | Testa upgrade/downgrade das migrations num MySQL real descartável (`<banco>_test`) |
| `make lint` / `make format` | ruff + mypy + oxlint + tsc / formatação do backend |
| `make dev-frontend` | Vite em <http://localhost:5173>, com proxy de `/api` para o backend |
| `make build-frontend` | Gera `frontend/dist` num container Node |
| `make deploy` | Na VPS: `git pull`, build do frontend e `docker compose -f docker-compose.prod.yml up -d --build` |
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
make deploy              # git pull + build do frontend + docker compose -f docker-compose.prod.yml up -d --build
```

Para enviar mensagens de verdade, o `.env` da VPS precisa de `MESSAGE_SENDER=whatsapp_cloud`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` e `WHATSAPP_APP_SECRET`, com os três templates (`confirmar_cadastro`, `resultado_sorteio`, `confirmacao_final`) aprovados na Meta. Sem `WHATSAPP_TOKEN` ou `WHATSAPP_PHONE_NUMBER_ID` o backend se recusa a subir. Depois de mudar o `.env`, recrie o container (`up -d --force-recreate backend`); `restart` não relê o arquivo.

O DNS dos dois domínios (`SITE_DOMAIN` e `APP_DOMAIN`, registros A) precisa apontar para a VPS e as portas 80/443 devem estar abertas: o Caddy obtém os certificados sozinho. O MySQL não publica portas.

- `SITE_DOMAIN` (`andreiasi.com.br`): site institucional e política de privacidade, HTML estático em `deploy/site/` (exigidos pela verificação de empresa da Meta).
- `APP_DOMAIN` (`amigosecreto2026.andreiasi.com.br`): o app. O frontend é servido a partir de `frontend/dist` e `/api` vai para o backend.
