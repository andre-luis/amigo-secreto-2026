# Documentação Técnica

Complementa [jornadas.md](./jornadas.md) e [estorias.md](./estorias.md).

## 1. Decisões de projeto

| Tema | Decisão |
|------|---------|
| Frontend | React + Vite + TypeScript, React Router |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 |
| Banco | **MySQL 8.4** (container na própria VPS, volume persistente), via SQLAlchemy + PyMySQL. Testes rápidos usam SQLite em memória; as migrations são validadas em MySQL real (`make test-mysql`). Mongo foi descartado por não combinar com SQLAlchemy. |
| Migrations | **Alembic**, aplicadas na inicialização do container (`alembic upgrade head`). O schema só muda por migration. |
| WhatsApp | Cloud API oficial da Meta, atrás da interface `MessageSender` |
| Admin | Sem login. Endereço secreto `/a/<segredo>` + header `X-Admin-Secret` na API |
| Idioma | pt-BR em toda a interface e mensagens |
| Deploy | VPS paga barata com Docker Compose: `db` (MySQL), `backend` e `caddy` (HTTPS automático + estáticos do frontend). Domínio próprio. |
| Participam do sorteio | Somente `confirmed` |
| Telefone | Só o número nacional (11 dígitos); `+55` é fixo na interface e adicionado no envio |

> Decisões confirmadas pelo dono do projeto: MySQL, WhatsApp Cloud API oficial, VPS com Docker Compose e domínio próprio. O DuckDNS pode ser usado só durante o desenvolvimento.

## 2. Arquitetura

```mermaid
flowchart LR
    subgraph Navegador
        FE[React SPA]
    end
    subgraph Servidor
        PX[Proxy HTTPS]
        API[FastAPI]
        DB[(MySQL)]
    end
    META[WhatsApp Cloud API]
    FE -->|/api| PX --> API --> DB
    API -->|templates| META
    META -->|webhook de status| API
```

### Estrutura de pastas

```
amigo-secreto/
├── docs/
├── backend/
│   ├── app/
│   │   ├── main.py            # criação do app, routers, CORS, tratamento de erros
│   │   ├── config.py          # Settings (pydantic-settings)
│   │   ├── database.py        # engine, sessão
│   │   ├── models.py          # modelos SQLAlchemy
│   │   ├── schemas.py         # schemas Pydantic
│   │   ├── errors.py          # AppError e handlers ({"error": {"code", "message"}})
│   │   ├── security.py        # segredo do admin, geração de tokens, rate limit
│   │   ├── phone.py           # normalização/validação/formatação de telefone
│   │   ├── services/
│   │   │   ├── draw.py        # algoritmo do sorteio (função pura)
│   │   │   ├── members.py     # cadastro, confirmação, exclusão, sorteio transacional, painel
│   │   │   └── messaging.py   # orquestra envios e message_log
│   │   ├── senders/
│   │   │   ├── base.py        # interface MessageSender e nomes dos templates
│   │   │   ├── console.py
│   │   │   ├── whatsapp_cloud.py
│   │   │   └── factory.py     # escolhe o sender por MESSAGE_SENDER
│   │   └── routers/
│   │       ├── public.py
│   │       ├── confirmations.py
│   │       ├── admin.py
│   │       └── webhooks.py
│   ├── alembic/
│   └── tests/
├── frontend/
│   └── src/ (pages, components, api, utils)
├── docker-compose.yml
└── .env.example
```

## 3. Modelo de dados

```mermaid
erDiagram
    MEMBER ||--o{ EXCLUSION : "não pode tirar"
    MEMBER ||--o{ EXCLUSION : "é excluído de"
    MEMBER ||--o| ASSIGNMENT : "sorteia (giver)"
    MEMBER ||--o| ASSIGNMENT : "é sorteado (receiver)"
    MEMBER ||--o{ MESSAGE_LOG : recebe
    APP_SETTINGS {
        int id PK
        bool list_frozen
        datetime draw_done_at
        datetime final_message_sent_at
    }
    MEMBER {
        int id PK
        string name
        string phone UK
        string gift_ideas
        string status
        string join_token UK
        string draw_token UK
        datetime created_at
        datetime confirmed_at
        datetime drawn_at
        datetime msg_sent_at
        datetime msg_accepted_at
    }
    EXCLUSION {
        int member_id PK
        int excluded_member_id PK
    }
    ASSIGNMENT {
        int giver_id PK
        int receiver_id UK
    }
    MESSAGE_LOG {
        int id PK
        int member_id FK
        string kind
        string status
        string provider_message_id
        string error
        datetime created_at
        datetime updated_at
    }
```

### Tabelas

**`member`**

| Coluna | Tipo | Regras |
|--------|------|--------|
| `id` | INTEGER PK | autoincremento |
| `name` | VARCHAR(80) | obrigatório |
| `phone` | CHAR(11) | **somente dígitos**, único; formato validado na camada de aplicação (seção 4) |
| `gift_ideas` | VARCHAR(300) | obrigatório |
| `status` | VARCHAR(16) | `presented`, `confirmed`, `drawed`, `msg_sent`, `msg_accepted`; padrão `presented`; `CHECK` com a lista |
| `join_token` | VARCHAR(64) | único, `secrets.token_urlsafe(32)`; link de confirmação do cadastro |
| `draw_token` | VARCHAR(64) | único, anulável até o sorteio; link de confirmação do amigo secreto |
| `created_at`, `confirmed_at`, `drawn_at`, `msg_sent_at`, `msg_accepted_at` | DATETIME (UTC) | marcos do fluxo |

**`exclusion`** — `(member_id, excluded_member_id)` como PK composta; ambas FK para `member` com `ON DELETE CASCADE`. Significa: `member_id` **não pode tirar** `excluded_member_id`. Direcional. A regra `member_id <> excluded_member_id` é validada na camada de serviço, não por `CHECK`: o MySQL proíbe `CHECK` em colunas usadas em FK com `ON DELETE CASCADE`.

**`assignment`** — `giver_id` PK (FK `member`), `receiver_id` único (FK `member`), `CHECK (giver_id <> receiver_id)`. A unicidade de ambos garante que o resultado é uma permutação (cada um tira exatamente um e é tirado por exatamente um). Sem `ON DELETE CASCADE`: a exclusão de membros é bloqueada após o sorteio.

**`app_settings`** — linha única (`id = 1`, criada na migração): `list_frozen`, `draw_done_at`, `final_message_sent_at`.

**`message_log`** — histórico dos envios.
- `kind`: `join_confirmation`, `draw_result`, `final`, `clue_request`, `clue_ack`, `clue_delivery`.
- `status`: `queued`, `sent`, `delivered`, `read`, `failed`.
- `provider_message_id` (id devolvido pela Meta; usado para casar o webhook), `error` (texto curto, sem dados sensíveis).

### Observações
- Datas em UTC, guardadas como `DATETIME` sem fuso; o frontend formata em `America/Sao_Paulo`.
- Charset `utf8mb4` no servidor e na conexão (acentos e emojis nas ideias de presente).
- O conteúdo do sorteio fica **só** em `assignment`. Nunca é devolvido por API nem escrito em log.

## 4. Telefone

- Frontend: prefixo `+55` fixo (fora do `input`), máscara `(99) 99999-9999`, placeholder `(11) 91234-5678`. O valor enviado à API contém só dígitos.
- Backend (`phone.py`): remove tudo que não for dígito; aceita exatamente 11; DDD entre 11 e 99; terceiro dígito igual a `9` (celular). Qualquer outro caso: `422` com `PHONE_INVALID`.
- Armazenamento: string de 11 dígitos, exemplo `11912345678`.
- Envio ao WhatsApp: `"55" + phone` (formato E.164 sem `+`).
- Exibição: `(11) 91234-5678`.

## 5. Algoritmo do sorteio

### Entrada
- `participants`: ids dos membros `confirmed`.
- `forbidden[g]`: conjunto de ids que `g` não pode tirar (exclusões do banco restritas a `participants`).
- Parâmetros: `max_attempts` (padrão 10 000).

### Regra
Encontrar uma permutação `π` de `participants` tal que, para todo `g`: `π(g) ≠ g` e `π(g) ∉ forbidden[g]`.

### Método: amostragem com rejeição

1. `receivers = participants` copiado.
2. Embaralha `receivers` com `random.SystemRandom().shuffle` (fonte criptográfica do sistema).
3. Verifica se `receivers[i]` é permitido para `participants[i]` em todas as posições.
4. Se sim, retorna os pares. Se não, volta ao passo 2.
5. Após `max_attempts` falhas, levanta `DrawNotFound`.

**Por que atende "o mais aleatório possível":** cada tentativa é uma permutação uniforme; aceitar apenas as válidas dá uma distribuição **uniforme sobre todas as permutações válidas**. Não há viés por ordem de processamento (um erro comum em abordagens "um a um" com sorteio guloso).

**Complexidade:** sem restrições, cerca de `e ≈ 2,7` tentativas em média para permutações sem ponto fixo; cada tentativa custa `O(n)`. Com `n` na casa das dezenas e poucas exclusões, converge em poucas tentativas. Com muitas exclusões a chance de aceitação cai; nesse caso o erro `DRAW_NOT_FOUND` é devolvido e o admin ajusta as exclusões. Não há detecção prévia de impossibilidade (decisão do projeto).

### Pseudocódigo

```python
def draw(participants: list[int], forbidden: dict[int, set[int]],
         max_attempts: int = 10_000) -> dict[int, int]:
    rng = random.SystemRandom()
    receivers = list(participants)
    for _ in range(max_attempts):
        rng.shuffle(receivers)
        if all(r != g and r not in forbidden.get(g, ())
               for g, r in zip(participants, receivers)):
            return dict(zip(participants, receivers))
    raise DrawNotFound()
```

### Execução transacional
1. Abre transação e trava a configuração (`app_settings`); se `draw_done_at` já existe, responde `409`.
2. Seleciona membros `confirmed`; se menos de 2, responde `422 NOT_ENOUGH_MEMBERS`.
3. Carrega exclusões e executa `draw`.
4. Insere em `assignment`; para cada sorteado: `status = 'drawed'`, `drawn_at = agora`, `draw_token = token_urlsafe(32)`.
5. `app_settings.list_frozen = true`, `draw_done_at = agora`.
6. Commit. Qualquer exceção desfaz tudo.

### Testes obrigatórios
- Nunca devolve auto-sorteio nem par proibido (teste com milhares de execuções e exclusões aleatórias).
- O resultado é sempre uma permutação (todos tiram um e são tirados por um).
- Distribuição uniforme: em um caso pequeno (por exemplo, 4 pessoas e 1 exclusão), todas as permutações válidas aparecem em frequência similar (teste estatístico com tolerância).
- Caso impossível lança `DrawNotFound` (usar `max_attempts` pequeno no teste).
- Exclusões que apontam para quem não é `confirmed` são ignoradas.

## 6. Endpoints

Prefixo `/api`. Erros no formato `{"error": {"code": "...", "message": "..."}}` com mensagens em português.

### 6.1 Públicos

| Método e rota | Descrição | Resposta |
|---------------|-----------|----------|
| `GET /public/status` | Estado da lista | `{ "list_frozen": bool, "draw_done": bool }` |
| `POST /members` | Cadastra (ou reenvia se `presented`) | `201 { "phone_masked": "(11) 91234-5678" }` |
| `POST /confirmations/join/{token}` | Confirma cadastro (idempotente) | `200 { "name", "phone_formatted", "gift_ideas", "status" }` |
| `POST /confirmations/draw/{token}` | Confirma o amigo secreto (idempotente) | `200 { "name", "status" }` |

`POST /members` — corpo: `{ "name": str, "phone": "11912345678", "gift_ideas": str }`.

Erros: `409 LIST_FROZEN`; `409 PHONE_ALREADY_REGISTERED`; `422 PHONE_INVALID` / `VALIDATION_ERROR`; `502 MESSAGE_SEND_FAILED` (cadastro mantido).

Erros das confirmações: `404 TOKEN_INVALID`; para `join`, `409 DRAW_ALREADY_DONE` quando um membro `presented` tenta confirmar depois do sorteio.

> **Por que POST nas confirmações?** O WhatsApp e outros apps fazem pré-visualização dos links com requisições GET. Se o GET confirmasse, a pré-visualização confirmaria sozinha. A página do frontend é que dispara o POST quando carregada em um navegador.

### 6.2 Admin

Todas exigem o header `X-Admin-Secret`. Segredo ausente ou incorreto: `404` sem corpo útil.

| Método e rota | Descrição | Resposta / erros |
|---------------|-----------|------------------|
| `GET /admin/members` | Lista membros e estado geral | `{ "settings": {list_frozen, draw_done, final_message_sent_at, can_send_final, counts}, "members": [{id, name, phone_formatted, gift_ideas, status, excluded_ids, created_at, failed_last_message}] }` |
| `DELETE /admin/members/{id}` | Remove membro | `204`; `409 DRAW_ALREADY_DONE`; `404` |
| `PUT /admin/members/{id}/exclusions` | Substitui as exclusões | corpo `{ "excluded_ids": [int] }`; `409 DRAW_ALREADY_DONE`; `422` se contiver o próprio id ou id inexistente |
| `POST /admin/list/freeze` | Congela | `200` settings |
| `POST /admin/list/unfreeze` | Descongela | `200`; `409 DRAW_ALREADY_DONE` |
| `POST /admin/draw` | Executa o sorteio | `200 { "drawn_count": n }`; `409 DRAW_ALREADY_DONE`; `422 NOT_ENOUGH_MEMBERS`; `422 DRAW_NOT_FOUND` |
| `POST /admin/messages/draw` | Envia (ou reenvia falhas) as mensagens do sorteio | `200 { "sent": n, "failed": n }`; `409 DRAW_NOT_DONE` |
| `POST /admin/messages/final` | Envia a confirmação final | `200 { "sent": n }`; `409 NOT_ALL_ACCEPTED`; `409 FINAL_ALREADY_SENT` |

**`can_send_final`** é verdadeiro quando existe sorteio e **todos** os membros sorteados estão `msg_accepted` e a confirmação final ainda não foi enviada.

**Reenvios:** `POST /admin/messages/draw` só trata quem ainda está `drawed` (quem falhou). `POST /admin/messages/final` pula quem já recebeu e só grava `final_message_sent_at` se não houve falha; com falhas devolve `{sent, failed}` e o admin clica de novo para reenviar só aos que faltam.

### 6.3 Webhook do WhatsApp

| Método e rota | Descrição |
|---------------|-----------|
| `GET /webhooks/whatsapp` | Verificação da Meta (`hub.mode`, `hub.verify_token`, `hub.challenge`). Compara com `WHATSAPP_VERIFY_TOKEN`. |
| `POST /webhooks/whatsapp` | Recebe status `sent`, `delivered`, `read`, `failed`. Valida a assinatura `X-Hub-Signature-256` com `WHATSAPP_APP_SECRET`. Atualiza `message_log` pelo `provider_message_id`. |

Os status do webhook são **informativos**: o `msg_sent` do membro é definido quando a API da Meta aceita o envio, e o `msg_accepted` quando o membro clica no link.

## 7. Segurança

Sem login de admin, por decisão do projeto. Medidas mínimas compatíveis:
- Segredo (`ADMIN_SECRET`, mínimo de 4 caracteres; o ideal é longo e aleatório), comparado com `hmac.compare_digest`.
- O segredo **não** vai em código nem no bundle do frontend; o admin o abre na URL e o frontend o guarda em `sessionStorage` (some ao fechar a aba).
- Respostas `404` (não `401/403`) para esconder a existência da área.
- Evitar que o segredo apareça em logs de acesso: ele trafega em header; a URL do frontend com o segredo é de arquivos estáticos, e o proxy deve suprimir `/a/` do log.
- HTTPS obrigatório.
- Tokens dos links com 256 bits de entropia, únicos; nunca ids sequenciais.
- Limite de requisições em `POST /members` por IP (padrão 10 por hora, `SIGNUP_RATE_LIMIT_PER_HOUR`), em memória no processo, para frear abuso e custo de mensagens. Atrás do Caddy usa o último IP do `X-Forwarded-For`; devolve `429 RATE_LIMITED`.
- CORS restrito à origem do frontend.
- Sanitização de entrada; React escapa a saída, sem `dangerouslySetInnerHTML`.
- Quem tem acesso direto ao banco consegue ver o sorteio; é um risco aceito.

## 8. WhatsApp

### 8.1 Interface

```python
class MessageSender(Protocol):
    def send_template(self, to_phone: str, template: str,
                            params: list[str], button_token: str | None = None) -> SendResult: ...

@dataclass
class SendResult:
    ok: bool
    provider_message_id: str | None = None
    error: str | None = None
```

- `ConsoleSender`: escreve a mensagem no log (sem pares sorteados em produção) e devolve sucesso. Usado em desenvolvimento e testes.
- `WhatsAppCloudSender`: `POST https://graph.facebook.com/{version}/{phone_number_id}/messages` com `Authorization: Bearer {token}`, via `httpx.Client` (síncrono, como os endpoints), timeout de 10 s e uma nova tentativa só em erros de rede. Erros da API viram `HTTP <status>, código <code>` em `message_log.error`, sem o texto da Meta (pode conter o número).

### 8.2 Templates (idioma `pt_BR`, categoria desejada: Utility)

| Nome | Variáveis | Texto sugerido | Botão (URL) |
|------|-----------|----------------|-------------|
| `confirmar_cadastro` | `{{1}}` nome | "Olá, {{1}}! Para confirmar sua participação no Amigo Secreto da Família, toque no botão abaixo." | `https://<domínio>/confirmar/{{1}}` (token) |
| `resultado_sorteio` | `{{1}}` nome, `{{2}}` amigo sorteado, `{{3}}` ideias de presente | "Olá, {{1}}! O sorteio foi feito. Seu amigo secreto é *{{2}}*. Ideias de presente: {{3}}. Toque no botão para confirmar que recebeu." | `https://<domínio>/amigo/{{1}}` (token) |
| `confirmacao_final` | `{{1}}` nome | "Olá, {{1}}! Todos confirmaram, Viva!!! 🎉" | — |

Observação: o texto exato do pedido final é **"Todos confirmaram, Viva!!!"**. Os templates começam e terminam com texto fixo, porque a Meta rejeita corpo que começa ou termina com variável. Ajustar o texto na aprovação, mantendo o sentido.

### 8.3 Sanitização das variáveis
Parâmetros de template não aceitam quebras de linha, tabulações nem mais de 4 espaços seguidos. Antes de enviar `gift_ideas`: troca `\n`, `\r`, `\t` por espaço, colapsa espaços repetidos, remove espaços nas pontas. O limite de 300 caracteres no cadastro mantém o corpo abaixo do limite de 1 024 da Meta.

### 8.4 Configuração na Meta (resumo)
1. Conta Meta Business e app em developers.facebook.com com o produto WhatsApp.
2. Número de telefone dedicado (não pode estar no app WhatsApp normal).
3. Usuário de sistema com token permanente (`whatsapp_business_messaging`).
4. Cadastrar e aprovar os três templates.
5. Webhook apontando para `/api/webhooks/whatsapp` com o token de verificação.
6. Desenvolvimento: número de teste da Meta (até 5 destinatários verificados) ou `ConsoleSender`.

Custo estimado: com 30 pessoas, ~3 mensagens por pessoa, algo em torno de R$ 3 (valores de out/2026: utility R$ 0,035; marketing R$ 0,32 se reclassificado).

### 8.5 Chat e pistas (texto livre)

A Meta só aceita **texto livre** até 24h depois da última mensagem que o membro enviou ao número do app (a "janela"). Mensagens do app, mesmo templates, não abrem nem renovam a janela.

**Fluxo (automático, sem ação do admin)**
1. O membro manda qualquer mensagem ao número. O webhook (`messages`) grava `member.last_inbound_at`; o painel mostra **Aberto até …** ou **Fechado** (janela de 24h, com 2 min de margem). Reações não contam; números sem o 9º dígito (alguns DDDs) são casados pelo DDD + 8 dígitos.
2. Se o membro já foi sorteado e escreveu **depois do sorteio**, o worker responde na hora (ciclo de `CLUE_WORKER_INTERVAL_SECONDS`, padrão 5 s): "Mande uma pista para o seu amigo secreto…". Cada membro é acionado sozinho, sem esperar os outros. O envio grava `member.clue_request_sent_at`; falhas são tentadas de novo após 60 s, até 5 vezes.
3. Depois do pedido, **cada mensagem de texto** do membro vira uma linha em `clue` (`giver_id`, `receiver_id` tirado de `assignment`, `text`, `send_after = agora + CLUE_DELAY_SECONDS`). O "oi" e mensagens anteriores ao pedido, não-texto e reenvios do webhook (`provider_message_id` único) não viram pista.
4. O worker confirma ao autor ("Recebi sua pista!…", uma tentativa) e entrega ao destinatário "Seu amigo secreto escreveu isso: …" **quando as duas condições forem verdadeiras: passou o atraso (10 min) e o destinatário já enviou ao menos uma pista própria**, o que ocorrer depois. Se a janela dele estiver fechada, a pista espera até ele escrever de novo. Falha de envio: nova tentativa após 60 s, até 10 vezes. O estado fica no banco, então reiniciar o app não perde pistas.

**Privacidade:** o painel mostra só contadores (já acionados, escreveram, recebidas, entregues, na fila), nunca o texto nem quem escreveu para quem; logs registram só "pista registrada" e o tamanho dos textos. O autor não aparece na mensagem entregue.

**Atenção:** a política de privacidade em `deploy/site/` ainda não menciona o armazenamento das mensagens recebidas. O app Meta precisa entregar webhooks de mensagens reais (verifique mandando um "oi" e conferindo `POST /api/webhooks/whatsapp` no log; se não chegar, o app talvez precise ser publicado).

### 8.6 Pistas pelo site (não depende da Meta)

Alternativa às pistas por chat, que só funcionam para quem a Meta deixa escrever ao número (permissões aprovadas em App Review). Usa o link que o membro **já recebe** na mensagem do sorteio, `/amigo/<token>`: depois de confirmar o amigo, a página mostra um formulário de pista e a lista de pistas recebidas.

- `POST /api/clues/{token}` (corpo `{ "text": "…" }`, 1 a 500 caracteres) grava uma linha em `clue` com `provider_message_id = "web:<uuid>"`. **Não há limite de pistas por membro**; só um freio contra abuso de 120 envios por hora por token (`429`).
- `GET /api/clues/{token}` devolve `{ sent[], received[], can_receive }`: as pistas que o membro escreveu e as que recebeu, só o que é dele. As pistas recebidas aparecem quando **passou o atraso** (`CLUE_DELAY_SECONDS`) **e** o membro já escreveu ao menos uma pista própria. O autor nunca é exposto. A página consulta a cada 30 s.
- Pistas do site e do chat compartilham a tabela `clue` e as mesmas regras; se a janela de chat do destinatário estiver aberta, o worker também entrega por WhatsApp.
- Limitação: o destinatário **não é avisado** de que chegou pista nova (não há template para isso); ele precisa abrir a página de novo.

## 9. Frontend

### Rotas

| Rota | Página |
|------|--------|
| `/` | Formulário de cadastro (+ popup de lista congelada) |
| `/cadastro-enviado` | "Você receberá uma mensagem no WhatsApp..." |
| `/confirmar/:token` | Confirmação do cadastro (chama `POST /confirmations/join/{token}`) |
| `/amigo/:token` | Confirmação do amigo secreto (chama `POST /confirmations/draw/{token}`) e pistas (seção 8.6) |
| `/a/:segredo` | Painel do admin |
| `*` | Página 404 |

### Componentes principais
- `PhoneInput`: prefixo `+55`, máscara e placeholder; emite apenas dígitos.
- `ConfirmDialog` / `Modal`: popups (lista congelada, sorteio concluído, confirmações).
- `MembersTable`: linhas com `StatusBadge`, `ExclusionsSelect` (multiselect) e botão excluir.
- `AdminActions`: botões conforme o estado (tabela de [jornadas.md](./jornadas.md), seção 7).
- Cliente HTTP único em `api/`, que injeta `X-Admin-Secret` nas chamadas de admin e traduz erros em mensagens em português.
- Painel com polling a cada 10 s (`setInterval` com limpeza ao desmontar ou `react-query`).

### UX
- Layout responsivo, mobile-first (a maior parte dos acessos vem do celular via WhatsApp).
- Tema natalino leve, com contraste adequado e foco visível.
- Todos os estados de carregamento e erro tratados.

## 10. Configuração (variáveis de ambiente)

| Variável | Descrição | Exemplo |
|----------|-----------|---------|
| `DATABASE_URL` | Conexão SQLAlchemy (no Compose é montada apontando para o host `db`) | `mysql+pymysql://user:senha@db:3306/amigo_secreto?charset=utf8mb4` |
| `ADMIN_SECRET` | Segredo do admin (≥ 4 caracteres; o ideal é longo e aleatório) | gerado com `python -c "import secrets; print(secrets.token_urlsafe(24))"` |
| `PUBLIC_BASE_URL` | Base dos links enviados por WhatsApp | `https://amigosecreto2026.andreiasi.com.br` |
| `CORS_ORIGINS` | Origens permitidas | `https://amigosecreto2026.andreiasi.com.br` |
| `MESSAGE_SENDER` | `console` ou `whatsapp_cloud` | `console` |
| `WHATSAPP_TOKEN` | Token de acesso da Cloud API | — |
| `WHATSAPP_PHONE_NUMBER_ID` | Id do número remetente | — |
| `WHATSAPP_API_VERSION` | Versão da Graph API | `v21.0` |
| `WHATSAPP_VERIFY_TOKEN` | Token de verificação do webhook | — |
| `WHATSAPP_APP_SECRET` | Para validar a assinatura do webhook | — |
| `DRAW_MAX_ATTEMPTS` | Limite de tentativas do sorteio | `10000` |
| `CLUE_DELAY_SECONDS` | Atraso entre receber e entregar uma pista | `600` |
| `CLUE_WORKER_INTERVAL_SECONDS` | Intervalo do worker (pedido e entrega de pistas) | `5` |
| `CLUE_WORKER_ENABLED` | Liga o worker de entrega de pistas | `true` |
| `SIGNUP_RATE_LIMIT_PER_HOUR` | Cadastros por hora por IP | `10` |
| `VITE_PRIVACY_URL` | (build do frontend) link da política de privacidade no rodapé; `make build-frontend` define a partir de `SITE_DOMAIN` | `https://andreiasi.com.br/privacidade/` |
| `DEV_MESSAGE_SENDER` | (só `docker-compose.yml` de dev) sender do container local; padrão `console`, ignora o `MESSAGE_SENDER` do `.env` | `whatsapp_cloud` |
| `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` | Credenciais do container MySQL | — |
| `SITE_DOMAIN` | Domínio do site institucional e da política de privacidade (Caddy) | `andreiasi.com.br` |
| `APP_DOMAIN` | Domínio do app (Caddy) | `amigosecreto2026.andreiasi.com.br` |
| `LOG_LEVEL` | Nível de log | `INFO` |

`.env` nunca é versionado; apenas `.env.example`.

## 11. Testes e qualidade

- **Backend:** `pytest` com SQLite em memória (rápido), `ConsoleSender` e cliente `httpx`/`TestClient`. As migrations são testadas em um MySQL real e descartável (`make test-mysql`): `upgrade head`, comparação com os modelos e `downgrade base`. Cobrir: validação de telefone, fluxo completo de status, congelamento, exclusões, sorteio (seção 5), regras do `can_send_final`, idempotência das confirmações, `404` do admin.
- **Frontend:** `vitest` + Testing Library para `PhoneInput` (máscara e dígitos), formulário, popup de congelado e painel por estado.
- **Ponta a ponta (opcional):** Playwright com o fluxo cadastro → confirmação → sorteio → mensagens → confirmação final, usando `ConsoleSender`.
- Lint/format: `ruff` e `mypy` (backend); `eslint` e `prettier` (frontend).

## 12. Deploy e operação

- `docker-compose.yml` (desenvolvimento): `db` (MySQL, porta só em `127.0.0.1`) e `backend` com hot reload.
- `docker-compose.prod.yml`: `db` sem portas publicadas, `backend` (imagem `prod`, usuário não-root) e `caddy` (HTTPS automático, configurado em `deploy/Caddyfile`). O Caddy serve dois hosts: `SITE_DOMAIN` (HTML estático de `deploy/site/`: página institucional e `/privacidade/`, exigidos pela verificação da Meta) e `APP_DOMAIN` (estáticos de `frontend/dist` e proxy de `/api`).
- Migrações executadas na inicialização do container (`alembic upgrade head`, em `backend/entrypoint.sh`).
- **Deploy:** na VPS, `make deploy` (`git pull`, `make build-frontend` e `docker compose -f docker-compose.prod.yml up -d --build`). O frontend é compilado num container Node descartável, então a VPS não precisa de Node. O Caddy serve `frontend/dist` direto do disco, sem reinício a cada build.
- **Envios em massa:** um lock em memória impede dois envios simultâneos (`409 SEND_IN_PROGRESS`); por isso o backend deve rodar com **um único processo** uvicorn (como no `entrypoint.sh`). O mesmo vale para o rate limit.
- **Backup:** `mysqldump` periódico para armazenamento externo enquanto o evento estiver ativo.
- Hospedagem escolhida: VPS paga barata, que pode ser desligada após o Natal.
- Após o evento, apagar o banco e desligar o ambiente.

## 13. Pontos em aberto
- Aprovação dos templates pela Meta (pode levar de minutos a horas; fazer antes do desenvolvimento do envio real).
- Registrar o domínio e apontar o DNS para a VPS (feito: `andreiasi.com.br`; falta os registros A).
- Política de privacidade publicada em `https://andreiasi.com.br/privacidade/` (fonte em `deploy/site/`); conferir o texto antes de submeter o app à Meta.
- Se o texto da confirmação final deve ser exatamente "Todos confirmaram, Viva!!!" (a Meta pode exigir ajuste, ver seção 8.2).
