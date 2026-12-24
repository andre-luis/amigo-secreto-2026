# Estórias — MVP

Escopo das estórias a desenvolver. Jornadas em [jornadas.md](./jornadas.md); detalhes técnicos em [tecnica.md](./tecnica.md); itens futuros em [backlog.md](./backlog.md).

**Convenções:** `FM` = family_member, `ADM` = admin. Prioridade: P0 = necessário para o fluxo funcionar; P1 = importante; P2 = acabamento.

## Épicos

| Épico | Estórias |
|-------|----------|
| E0 Fundações | US-00, US-01 |
| E1 Entrada | US-10 a US-14 |
| E2 Gestão | US-20 a US-24 |
| E3 Sorteio | US-30 a US-32 |
| E4 Mensagens e confirmações | US-40 a US-44 |

Ordem sugerida de implementação: E0 → E1 → E2 → E3 → E4 (a US-40 pode ser feita junto com a E1, pois a E1 depende do envio de mensagem).

---

## E0 — Fundações

### US-00 — Esqueleto do projeto (P0)
**Como** desenvolvedor, **quero** a estrutura de backend, frontend e execução local, **para** começar a entregar estórias.
- Backend FastAPI + SQLAlchemy 2 + Alembic rodando; endpoint `GET /api/health`.
- Frontend React + Vite + TypeScript rodando, com roteamento e chamadas à API.
- `docker-compose.yml` sobe tudo; `.env.example` documenta as variáveis.
- Testes (`pytest`, `vitest`) executáveis por um comando.

### US-01 — Acesso secreto do admin (P0)
**Como** ADM, **quero** que o painel só abra em um endereço secreto, **para** que ninguém mais o encontre.
- Rota do frontend `/a/:segredo`; o segredo é enviado ao backend no header `X-Admin-Secret`.
- Toda rota `/api/admin/*` com segredo ausente ou errado responde `404`.
- Segredo definido pela variável `ADMIN_SECRET` (mínimo de 4 caracteres; um segredo curto é fácil de adivinhar, prefira um longo).
- Comparação em tempo constante.

---

## E1 — Entrada

### US-10 — Formulário de cadastro (P0)
**Como** FM, **quero** informar meus dados, **para** entrar no amigo secreto.
- Campos: nome, WhatsApp, ideias para o seu presente.
- Nome: 2 a 80 caracteres. Ideias: obrigatório, até 300 caracteres, com contador.
- WhatsApp: prefixo `+55` visível na frente do campo; máscara `(99) 99999-9999`; placeholder `(11) 91234-5678`; aceita colar com ou sem formatação.
- Validação no frontend e no backend: exatamente 11 dígitos, DDD válido (11 a 99), terceiro dígito `9`.
- Mensagens de erro em português.
- O banco guarda só os 11 dígitos.

### US-11 — Página "aguarde a mensagem" (P0)
**Como** FM, **quero** saber que vou receber uma mensagem, **para** não ficar sem saber o que fazer.
- Após o envio, uma página mostra: "Você receberá uma mensagem no WhatsApp para confirmar sua participação."
- Mostra o número informado (formatado) para conferência.
- Se o envio falhar, mostra a mensagem de erro e permite tentar de novo.

### US-12 — Confirmação do cadastro (P0)
**Como** FM, **quero** clicar no link recebido, **para** confirmar que o número é meu.
- O link abre `/confirmar/:token`; a página chama o backend (POST) ao carregar.
- Status passa de `presented` para `confirmed` e grava `confirmed_at`.
- A página mostra nome, WhatsApp e ideias, agradecimento e instrução de aguardar o sorteio.
- Idempotente: abrir de novo mostra a mesma página sem erro.
- Token inválido mostra "Link inválido ou expirado".
- Se o sorteio já foi realizado e o membro não estava `confirmed`, a página informa que o sorteio já aconteceu.

### US-13 — Bloqueio por lista congelada (P0)
**Como** ADM, **quero** que ninguém entre depois de congelada a lista.
- Ao abrir a página de cadastro, o frontend consulta `GET /api/public/status`.
- Com a lista congelada, o botão **Participar** abre um popup: "As inscrições estão encerradas." e não envia nada.
- O backend também recusa (`409 LIST_FROZEN`), mesmo que o frontend seja contornado.

### US-14 — Cadastro repetido (P1)
**Como** FM, **quero** poder reenviar meu cadastro, **para** receber a mensagem de novo se a perdi.
- Número já existente com `presented`: atualiza nome e ideias, gera novo token e reenvia.
- Número já existente com `confirmed` ou além: `409 PHONE_ALREADY_REGISTERED` com a mensagem "Este número já está cadastrado."

---

## E2 — Gestão

### US-20 — Listar membros (P0)
**Como** ADM, **quero** ver todos os membros e seus status.
- Tabela com nome, WhatsApp formatado, ideias, status (com cor), data de cadastro.
- Contadores por status e indicadores "lista congelada" / "sorteio realizado".
- Atualização automática (polling a cada 10 s).

### US-21 — Excluir membro (P0)
**Como** ADM, **quero** remover um membro.
- Botão com confirmação ("Excluir Fulano?").
- Remove também as exclusões em que ele aparece.
- Após o sorteio, a ação fica desabilitada e o backend responde `409 DRAW_ALREADY_DONE`.

### US-22 — Congelar e descongelar a lista (P0)
**Como** ADM, **quero** congelar a lista.
- Botão alterna entre **Congelar lista** e **Descongelar**.
- Descongelar só é possível antes do sorteio.
- Estado persistido; refletido na página pública (US-13).

### US-23 — Definir exclusões por membro (P0)
**Como** ADM, **quero** escolher quem cada pessoa não pode tirar.
- Em cada linha, um multiselect com os demais membros (não aparece a própria pessoa).
- Salva ao alterar (com indicação de "salvo").
- A relação é direcional: impedir que A tire B não impede B de tirar A. A tela deixa isso claro.
- Bloqueado após o sorteio.

### US-24 — Painel por estado (P1)
**Como** ADM, **quero** ver só os botões que fazem sentido no momento.
- Segue a tabela da seção 7 de [jornadas.md](./jornadas.md).

---

## E3 — Sorteio

### US-30 — Executar o sorteio (P0)
**Como** ADM, **quero** sortear, **para** definir os pares.
- Botão **Sortear**, com confirmação ("Depois do sorteio não será possível alterar a lista.").
- Participam apenas os membros `confirmed`; mínimo de 2.
- Respeita: ninguém tira a si mesmo e ninguém tira alguém de sua lista de exclusões (exclusões que apontam para quem não é `confirmed` são ignoradas).
- Algoritmo: embaralhamento aleatório com rejeição e limite de tentativas ([tecnica.md](./tecnica.md)).
- Operação atômica: ou grava todos os pares e muda todos os status para `drawed`, ou não grava nada.
- Congela a lista automaticamente.
- Só pode ser executado uma vez (`409 DRAW_ALREADY_DONE`).
- Sem resultado válido no limite de tentativas: `422 DRAW_NOT_FOUND` e mensagem "Não foi possível sortear com as exclusões atuais. Revise as exclusões e tente novamente."

### US-31 — Popup de sucesso e mudança de status (P0)
**Como** ADM, **quero** saber que o sorteio terminou.
- Popup "Sorteio realizado com sucesso!".
- Status dos sorteados passam a `drawed` na tabela.
- O botão **Sortear** é substituído por **Enviar mensagens**.

### US-32 — O admin não vê o resultado (P0)
**Como** FM, **quero** que o organizador não saiba quem tirei.
- Nenhuma rota devolve pares sorteados; nenhuma tela os mostra.
- Logs da aplicação não registram os pares.

---

## E4 — Mensagens e confirmações

### US-40 — Abstração de envio de mensagens (P0)
**Como** desenvolvedor, **quero** uma interface única de envio, **para** trocar de provedor e testar sem enviar de verdade.
- Interface `MessageSender` com implementações `ConsoleSender` (desenvolvimento/testes) e `WhatsAppCloudSender` (produção), escolhida por `MESSAGE_SENDER`.
- Cada envio grava um registro em `message_log` (tipo, status, id do provedor, erro).
- Falha do provedor não derruba a requisição: retorna erro tratado e registra.

### US-41 — Mensagem de confirmação de cadastro (P0)
**Como** FM, **quero** receber o link de confirmação no WhatsApp.
- Template `confirmar_cadastro` com nome e botão de link para `/confirmar/:token`.
- Enviado logo após o cadastro (US-10) e no reenvio (US-14).

### US-42 — Enviar mensagens do sorteio (P0)
**Como** ADM, **quero** disparar as mensagens do resultado.
- Botão **Enviar mensagens** disponível com o sorteio feito.
- Para cada membro `drawed`, envia o template `resultado_sorteio`: nome, amigo sorteado, ideias de presente do amigo e link `/amigo/:token`.
- Sucesso do provedor muda o status para `msg_sent` e grava `msg_sent_at`.
- Falhas ficam como `drawed` e visíveis no painel; botão **Reenviar falhas** refaz só essas.
- Ao final, o painel mostra "X enviadas, Y falhas".
- As ideias de presente são sanitizadas para as regras do WhatsApp (sem quebra de linha etc.).

### US-43 — Confirmar o amigo secreto (P0)
**Como** FM, **quero** confirmar que li minha mensagem.
- O link `/amigo/:token` chama o backend (POST) ao carregar.
- Status vai para `msg_accepted` e grava `msg_accepted_at`.
- A página mostra "Você já pode pensar no presente de seu amigo-secreto."
- Idempotente; token inválido mostra "Link inválido ou expirado".

### US-44 — Confirmação final (P0)
**Como** ADM, **quero** avisar a família quando todos confirmaram.
- O botão **Enviar confirmação final** só aparece quando todos os membros sorteados estão `msg_accepted`.
- Envia o template `confirmacao_final` ("Todos confirmaram, Viva!!!") a esses membros.
- Executa uma única vez; grava `final_message_sent_at` e desabilita o botão.
- O backend recusa (`409`) se a condição não for atendida ou se já foi enviada.

---

## Definição de pronto (para toda estória)
- Critérios de aceite atendidos e testados (automatizados nas regras de negócio e no algoritmo).
- Textos da interface em português do Brasil.
- Erros tratados com mensagem amigável.
- Documentação em `docs/` atualizada se algo mudou.
