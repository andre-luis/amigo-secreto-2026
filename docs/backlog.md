# Backlog — Pós-MVP

Itens que **não** fazem parte do MVP (ver [estorias.md](./estorias.md)). Só serão detalhados quando forem priorizados. As demais ideias levantadas na fase de descoberta foram **descartadas**.

Todos pressupõem o MVP concluído (sorteio feito, mensagens enviadas).

| # | Item | Valor | Esforço | Mudanças previstas no modelo |
|---|------|-------|---------|------------------------------|
| B1 | Chat anônimo com o amigo secreto | Alto | Alto | tabela `chat_message` |
| B2 | Pistas / charadas sobre o amigo secreto | Médio | Médio | tabela `clue` |
| B3 | Lista de desejos editável após o sorteio | Alto | Baixo | `member.gift_ideas` já existe; notificação nova |
| B4 | Lembretes automáticos | Alto | Médio | `event.date`, agendador, novos templates |
| B5 | Revelação no dia da troca | Médio | Médio | `app_settings.reveal_released_at`, `guess` |
| B6 | Galeria de fotos da festa | Médio | Alto | tabela `photo`, armazenamento de arquivos |
| B7 | Página do evento | Médio | Baixo | tabela `event` |
| B8 | Reenviar meu amigo secreto | Alto | Baixo | `message_log` já existe; endpoint novo |

## B1 — Chat anônimo com o amigo secreto
Cada participante tem dois canais: um com **quem ele tirou** (ele aparece com nome) e um com **quem o tirou** (anônimo, aparece como "Seu amigo secreto"). Permite perguntas como "qual seu tamanho de camisa?" sem revelar a identidade.
- Acesso por link com token pessoal (mesma ideia do token de sorteio).
- Notificação por WhatsApp quando chega mensagem nova (com limite de frequência, para não gerar custo/spam).
- O admin não tem acesso ao conteúdo.
- **Cuidados:** a identidade só pode ser inferida do banco, nunca da API; limite de tamanho da mensagem.

## B2 — Pistas / charadas
O participante escreve pistas sobre si mesmo (ex.: "gosto de café"); quem o tirou as vê aos poucos (liberadas pelo admin ou por data). Opcional e leve, complementa o B1.

## B3 — Lista de desejos editável
O participante atualiza suas "ideias de presente" depois do sorteio. Quem o tirou recebe notificação com o texto novo (template novo, reaproveitando a sanitização do MVP).
- Edição via link pessoal com token (o mesmo token de confirmação do cadastro pode servir).
- Limitar a frequência de notificações (ex.: agrupar alterações em até 1 mensagem por hora).

## B4 — Lembretes automáticos
Mensagens "faltam 7 dias", "faltam 2 dias", "amanhã é a troca", com data, local e valor sugerido do B7.
- Requer agendador (APScheduler no próprio processo, ou cron chamando um endpoint admin).
- Novos templates aprovados pela Meta.
- Respeitar apenas membros `msg_accepted`.

## B5 — Revelação no dia
O admin libera a revelação; cada participante tenta adivinhar quem o tirou e depois vê a resposta, com placar de acertos.
- Cada participante vê apenas **quem o tirou**, nunca o grafo completo.
- Palpites ficam gravados até a liberação.

## B6 — Galeria de fotos
Upload de fotos da festa por qualquer participante autenticado por token. Armazenamento em disco/volume ou bucket; limite de tamanho e de quantidade; miniaturas. Votação de "melhor presente" fica como extensão.

## B7 — Página do evento
Data, horário, endereço, o que levar, valor sugerido e botão "Adicionar ao calendário" (arquivo `.ics`). Editável pelo admin. Pré-requisito do B4.

## B8 — Reenviar meu amigo secreto
O participante informa seu WhatsApp e solicita novo envio da mensagem do sorteio caso a tenha perdido. O admin não vê o resultado.
- Limitar tentativas (ex.: 3 por dia por número) para evitar abuso e custo.
- Responder sempre com a mesma mensagem genérica, exista ou não o número (não revelar quem participa).
- Registrar em `message_log`.

## Sugestão de ordem
B3 → B8 → B7 → B4 → B1 → B2 → B5 → B6.
