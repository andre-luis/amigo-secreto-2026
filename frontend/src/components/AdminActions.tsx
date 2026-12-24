import type { AdminSettings } from '../api/client'
import { formatDateTime } from '../utils/date'

interface AdminActionsProps {
  settings: AdminSettings
  busy: boolean
  onFreeze: () => void
  onUnfreeze: () => void
  onDraw: () => void
  onSendDrawMessages: () => void
  onSendFinal: () => void
}

/** Botões conforme o estado (tabela da seção 7 de docs/jornadas.md). */
export function AdminActions({
  settings,
  busy,
  onFreeze,
  onUnfreeze,
  onDraw,
  onSendDrawMessages,
  onSendFinal,
}: AdminActionsProps) {
  const { counts, clues } = settings
  const notSent = counts.drawed
  const anySent = counts.msg_sent + counts.msg_accepted > 0

  if (!settings.draw_done) {
    return (
      <div className="actions">
        {settings.list_frozen ? (
          <button type="button" className="btn" onClick={onUnfreeze} disabled={busy}>
            Descongelar lista
          </button>
        ) : (
          <button type="button" className="btn" onClick={onFreeze} disabled={busy}>
            Congelar lista
          </button>
        )}
        <button
          type="button"
          className="btn primary"
          onClick={onDraw}
          disabled={busy || counts.confirmed < 2}
          title={counts.confirmed < 2 ? 'São necessários ao menos 2 membros confirmados.' : undefined}
        >
          Sortear
        </button>
      </div>
    )
  }

  const finalSent = settings.final_message_sent_at !== null
  const waiting = notSent === 0 && !settings.can_send_final && !finalSent

  return (
    <>
      {finalSent && (
        <p className="notice ok" role="status">
          Confirmação final enviada em {formatDateTime(settings.final_message_sent_at!)}.
        </p>
      )}
      <div className="actions">
        {notSent > 0 && (
          <button type="button" className="btn primary" onClick={onSendDrawMessages} disabled={busy}>
            {anySent ? 'Reenviar falhas' : 'Enviar mensagens'}
          </button>
        )}
        {settings.can_send_final && (
          <button type="button" className="btn primary" onClick={onSendFinal} disabled={busy}>
            Enviar confirmação final
          </button>
        )}
        {waiting && <p className="muted">Aguardando os membros confirmarem o amigo secreto.</p>}
      </div>
      {clues.asked > 0 && (
        <p className="muted">
          Pistas: {clues.asked} pessoa(s) já receberam o pedido, {clues.writers} escreveram,{' '}
          {clues.received} recebida(s), {clues.delivered} entregue(s), {clues.pending} na fila.
        </p>
      )}
    </>
  )
}
