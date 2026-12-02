# Jornadas — Amigo Secreto da Família

## 1. Visão geral

Aplicação web para o sorteio do amigo secreto de Natal da família, com comunicação via WhatsApp. Idioma da interface e das mensagens: **português do Brasil**.

### Atores

| Ator | Descrição | Acesso |
|------|-----------|--------|
| `family_member` | Pessoa da família que entra no sorteio. | Link público divulgado no grupo do WhatsApp; links pessoais (com token) recebidos por WhatsApp. |
| `admin` | Organizador (uma única pessoa). | Endereço não óbvio e secreto, conhecido só por ele. Não há login (decisão de projeto). |

### Status de um membro

```mermaid
stateDiagram-v2
    [*] --> presented: envia o formulário
    presented --> confirmed: clica no link de confirmação do cadastro
    confirmed --> drawed: sorteio realizado
    drawed --> msg_sent: mensagem do sorteio enviada
    msg_sent --> msg_accepted: clica no link de confirmação do amigo
    msg_accepted --> [*]
```

| Status | Significado |
|--------|-------------|
| `presented` | Preencheu o formulário; ainda não confirmou o WhatsApp. **Não participa do sorteio.** |
| `confirmed` | Confirmou o cadastro pelo link recebido. Participa do sorteio. |
| `drawed` | O sorteio foi feito e ele já tem um amigo secreto. |
| `msg_sent` | A mensagem com o resultado foi enviada ao WhatsApp dele. |
| `msg_accepted` | Clicou no link da mensagem do sorteio. |

### Estados globais da lista
- **Aberta:** qualquer pessoa pode se cadastrar.
- **Congelada:** ninguém mais pode se cadastrar. Congela-se pelo admin, ou automaticamente ao sortear.
- **Sorteada:** sorteio realizado; mudanças na lista ficam bloqueadas.

---

## 2. Jornada J1 — Entrada (family_member)

**Contexto:** o link do aplicativo foi publicado no grupo de WhatsApp da família.

```mermaid
sequenceDiagram
    actor M as family_member
    participant F as Frontend
    participant B as Backend
    participant W as WhatsApp
    M->>F: Abre o link
    F->>B: Consulta se a lista está congelada
    alt lista congelada
        F-->>M: Popup "As inscrições foram encerradas"
    else lista aberta
        M->>F: Preenche nome, WhatsApp e ideias de presente
        F->>B: Envia cadastro
        B->>W: Mensagem com link de confirmação
        F-->>M: "Você receberá uma mensagem no WhatsApp..."
        M->>W: Abre a mensagem e clica no link
        W->>F: Abre página de confirmação
        F->>B: Confirma cadastro
        F-->>M: Dados cadastrados + agradecimento + instrução de aguardar
    end
```

| Passo | Ação do usuário | Resposta do sistema |
|-------|-----------------|---------------------|
| 1 | Clica no link do grupo. | Mostra o formulário (nome, WhatsApp, ideias para o presente). |
| 2 | Preenche e clica em **Participar**. | Valida; cria o membro `presented`; envia a mensagem de confirmação. |
| 3 | — | Mostra página: "Você receberá uma mensagem no WhatsApp para confirmar sua participação." |
| 4 | Clica no link recebido no WhatsApp. | Muda o status para `confirmed` e mostra os dados informados, agradecimento e orientação de aguardar o sorteio. |

**Regras e variações**
- O campo WhatsApp mostra o prefixo fixo **+55**, uma máscara `(99) 99999-9999` e o placeholder de exemplo `(11) 91234-5678`. O usuário digita apenas DDD + número (11 dígitos).
- Se a lista estiver congelada, o botão **Participar** (ou o envio) exibe um popup avisando e nada é gravado.
- Se o número já estiver cadastrado como `presented`, o sistema atualiza os dados e reenvia a confirmação (cobre quem perdeu a mensagem). Se já estiver `confirmed` ou além, informa que o número já está cadastrado.
- Se o link de confirmação for aberto mais de uma vez, a página continua mostrando os dados normalmente (idempotente).
- Se o token do link for inválido, mostra a página "Link inválido ou expirado".
- Se o envio da mensagem falhar, o cadastro é mantido e o usuário vê uma mensagem pedindo para tentar novamente em instantes (o reenvio é feito pelo mesmo formulário).
- Quem se cadastra mas **não confirma** permanece `presented` e fica fora do sorteio.

---

## 3. Jornada J2 — Gestão dos membros (admin)

**Acesso:** `https://<domínio>/a/<segredo>`.

| Passo | Ação do admin | Resposta do sistema |
|-------|---------------|---------------------|
| 1 | Abre a página secreta. | Lista os membros: nome, WhatsApp, ideias, status, seletor de exclusões. Mostra contadores por status e o estado da lista. |
| 2 | Clica em **Excluir** ao lado de um membro e confirma. | Remove o membro e as exclusões ligadas a ele. |
| 3 | Clica em **Congelar lista**. | A lista passa a congelada; novos cadastros são recusados com o popup da jornada J1. |
| 4 | Clica em **Descongelar** (se o sorteio ainda não foi feito). | A lista volta a aceitar cadastros. |

**Regras**
- A página é atualizada automaticamente a cada poucos segundos (polling) para refletir confirmações.
- Depois do sorteio não é possível excluir membros nem alterar exclusões (isso invalidaria o resultado).
- O admin **nunca vê** quem tirou quem.
- Endereço errado devolve "não encontrado", como se a página não existisse.

---

## 4. Jornada J3 — Sorteio (admin)

| Passo | Ação do admin | Resposta do sistema |
|-------|---------------|---------------------|
| 1 | Em cada linha, escolhe no multiselect quem aquela pessoa **não pode tirar**. | Grava as exclusões na hora. A própria pessoa já é sempre excluída automaticamente. |
| 2 | Clica em **Sortear**. | Considera só membros `confirmed`. Congela a lista. Executa o sorteio. |
| 3 | — | Popup "Sorteio realizado com sucesso!". Os membros sorteados passam a `drawed`. O botão vira **Enviar mensagens**. |
| 4 | Clica em **Enviar mensagens**. | Envia a cada membro `drawed` a mensagem com o amigo sorteado, as ideias de presente dele e o link de confirmação. Status passa a `msg_sent`. |
| 5 | Se algum envio falhar, clica em **Reenviar falhas**. | Reenvia apenas para quem ainda está `drawed`. |

**Regras**
- O sorteio respeita duas restrições: ninguém tira a si mesmo; ninguém tira alguém da própria lista de exclusões.
- Dentro dessas restrições, o resultado é o mais aleatório possível (ver [tecnica.md](./tecnica.md), seção do algoritmo).
- O sorteio só pode ser feito uma vez. Se não for encontrado um resultado válido dentro do limite de tentativas, o sistema mostra um erro e nada é gravado; o admin ajusta as exclusões e tenta de novo.
- É preciso ao menos 2 membros `confirmed`.

---

## 5. Jornada J4 — Confirmação do amigo secreto (family_member)

| Passo | Ação do usuário | Resposta do sistema |
|-------|-----------------|---------------------|
| 1 | Recebe no WhatsApp: o amigo secreto, as ideias de presente dele e o link de confirmação. | — |
| 2 | Clica no link. | Muda o status para `msg_accepted` e mostra: **"Você já pode pensar no presente de seu amigo-secreto."** |

**Regras**
- Abrir o link de novo mostra a mesma página (idempotente).
- A página não repete o nome do amigo sorteado; essa informação fica só na mensagem do WhatsApp (ver B8 no [backlog](./backlog.md) para reenvio).

---

## 6. Jornada J5 — Confirmação final (admin → todos)

| Passo | Ação | Resposta |
|-------|------|----------|
| 1 | Todos os sorteados chegam a `msg_accepted`. | O painel exibe o botão **Enviar confirmação final**. |
| 2 | O admin clica no botão. | Envia a todos os membros que participaram: **"Todos confirmaram, Viva!!!"**. |
| 3 | — | O botão fica desabilitado e mostra a data/hora do envio. A ação não pode ser repetida. |

---

## 7. Resumo do painel do admin por estado

| Estado | Botões disponíveis |
|--------|--------------------|
| Lista aberta, sem sorteio | Congelar lista · Sortear · Excluir membro · Editar exclusões |
| Lista congelada, sem sorteio | Descongelar · Sortear · Excluir membro · Editar exclusões |
| Sorteado, mensagens não enviadas | Enviar mensagens |
| Mensagens enviadas, nem todos confirmaram | Reenviar falhas (quando houver) |
| Todos `msg_accepted` | Enviar confirmação final |
| Confirmação final enviada | Nenhum (apenas consulta) |
