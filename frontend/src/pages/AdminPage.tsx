import { useCallback, useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ApiError, adminApi, type AdminList, type AdminMember } from '../api/client'
import { AdminActions } from '../components/AdminActions'
import { ExclusionsSelect } from '../components/ExclusionsSelect'
import { Layout } from '../components/Layout'
import { Modal } from '../components/Modal'
import { STATUS_LABELS } from '../components/statusLabels'
import { StatusBadge } from '../components/StatusBadge'
import { formatDateTime } from '../utils/date'
import { NotFoundPage } from './NotFoundPage'

const POLL_MS = 10_000

interface Confirmation {
  title: string
  message: string
  confirmLabel: string
  onConfirm: () => void
}

type Notice = { kind: 'ok' | 'error'; text: string }

export function AdminPage() {
  const { segredo = '' } = useParams()
  const admin = useMemo(() => adminApi(segredo), [segredo])
  const [data, setData] = useState<AdminList | null>(null)
  const [notFound, setNotFound] = useState(false)
  const [busy, setBusy] = useState(false)
  const [saving, setSaving] = useState<Set<number>>(new Set())
  const [notice, setNotice] = useState<Notice | null>(null)
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null)
  const [drawDone, setDrawDone] = useState(false)

  const load = useCallback(
    () =>
      admin
        .list()
        .then(setData)
        .catch((error: unknown) => {
          if (error instanceof ApiError && error.status === 404) setNotFound(true)
          // Falhas de rede no polling mantêm os dados anteriores na tela.
        }),
    [admin],
  )

  useEffect(() => {
    sessionStorage.setItem('admin-secret', segredo)
    void load()
    const timer = setInterval(() => void load(), POLL_MS)
    return () => clearInterval(timer)
  }, [load, segredo])

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setNotice(null)
    try {
      await action()
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : 'Algo deu errado.' })
    } finally {
      setBusy(false)
      await load()
    }
  }

  const saveExclusions = async (member: AdminMember, ids: number[]) => {
    setData((current) =>
      current && {
        ...current,
        members: current.members.map((m) => (m.id === member.id ? { ...m, excluded_ids: ids } : m)),
      },
    )
    setSaving((s) => new Set(s).add(member.id))
    try {
      await admin.setExclusions(member.id, ids)
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : 'Algo deu errado.' })
    } finally {
      setSaving((s) => {
        const next = new Set(s)
        next.delete(member.id)
        return next
      })
      await load()
    }
  }

  const reportSend = (label: string, sent: number, failed: number) =>
    setNotice({
      kind: failed > 0 ? 'error' : 'ok',
      text: `${label}: ${sent} enviadas, ${failed} falhas.`,
    })

  if (notFound) return <NotFoundPage />
  if (!data) {
    return (
      <Layout wide>
        <p role="status">Carregando…</p>
      </Layout>
    )
  }

  const { settings, members } = data
  const locked = settings.draw_done

  return (
    <Layout wide>
      <h1>Painel do organizador</h1>

      <div className="summary">
        <span className={`badge ${settings.list_frozen ? 'warn' : 'ok'}`}>
          {settings.list_frozen ? 'Lista congelada' : 'Lista aberta'}
        </span>
        {settings.draw_done && settings.draw_done_at && (
          <span className="badge ok">Sorteio realizado em {formatDateTime(settings.draw_done_at)}</span>
        )}
        {Object.entries(settings.counts).map(([status, count]) => (
          <span key={status} className="count">
            {STATUS_LABELS[status as keyof typeof STATUS_LABELS]}: <strong>{count}</strong>
          </span>
        ))}
      </div>

      <AdminActions
        settings={settings}
        busy={busy}
        onFreeze={() => run(async () => void (await admin.freeze()))}
        onUnfreeze={() => run(async () => void (await admin.unfreeze()))}
        onDraw={() =>
          setConfirmation({
            title: 'Sortear agora?',
            message: 'Depois do sorteio não será possível alterar a lista.',
            confirmLabel: 'Sortear',
            onConfirm: () =>
              void run(async () => {
                await admin.draw()
                setDrawDone(true)
              }),
          })
        }
        onSendDrawMessages={() =>
          void run(async () => {
            const result = await admin.sendDrawMessages()
            reportSend('Mensagens do sorteio', result.sent, result.failed)
          })
        }
        onSendFinal={() =>
          setConfirmation({
            title: 'Enviar confirmação final?',
            message: 'Todos os participantes receberão "Todos confirmaram, Viva!!!". Isso só pode ser feito uma vez.',
            confirmLabel: 'Enviar',
            onConfirm: () =>
              void run(async () => {
                const result = await admin.sendFinal()
                reportSend('Confirmação final', result.sent, result.failed)
              }),
          })
        }
      />

      {notice && (
        <p className={`notice ${notice.kind === 'ok' ? 'ok' : 'error-box'}`} role="status">
          {notice.text}
        </p>
      )}

      <p className="muted">
        “Não pode tirar” é direcional: impedir que A tire B não impede B de tirar A. A própria pessoa
        já é sempre excluída. {locked && 'Depois do sorteio a lista não pode mais ser alterada.'}
      </p>

      {members.length === 0 ? (
        <p>Ninguém se cadastrou ainda.</p>
      ) : (
        <table className="members">
          <thead>
            <tr>
              <th>Nome</th>
              <th>WhatsApp</th>
              <th>Ideias de presente</th>
              <th>Status</th>
              <th>Chat</th>
              <th>Cadastro</th>
              <th>Não pode tirar</th>
              <th>
                <span className="sr-only">Ações</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {members.map((member) => (
              <tr key={member.id}>
                <td data-label="Nome">{member.name}</td>
                <td data-label="WhatsApp">{member.phone_formatted}</td>
                <td data-label="Ideias" className="pre">
                  {member.gift_ideas}
                </td>
                <td data-label="Status">
                  <StatusBadge status={member.status} />
                  {member.failed_last_message && <span className="badge fail">Falha no envio</span>}
                </td>
                <td data-label="Chat">
                  {member.chat_open && member.chat_open_until ? (
                    <span className="badge ok" title="Pode receber mensagens de texto livre">
                      Aberto até {formatDateTime(member.chat_open_until)}
                    </span>
                  ) : (
                    <span className="badge">Fechado</span>
                  )}
                </td>
                <td data-label="Cadastro">{formatDateTime(member.created_at)}</td>
                <td data-label="Não pode tirar">
                  <ExclusionsSelect
                    member={member}
                    others={members.filter((m) => m.id !== member.id)}
                    disabled={locked}
                    saving={saving.has(member.id)}
                    onChange={(ids) => void saveExclusions(member, ids)}
                  />
                </td>
                <td>
                  <button
                    type="button"
                    className="btn danger"
                    disabled={locked || busy}
                    onClick={() =>
                      setConfirmation({
                        title: `Excluir ${member.name}?`,
                        message: 'Essa pessoa sairá da lista e das exclusões dos outros.',
                        confirmLabel: 'Excluir',
                        onConfirm: () => void run(() => admin.remove(member.id)),
                      })
                    }
                  >
                    Excluir
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {confirmation && (
        <Modal
          title={confirmation.title}
          onClose={() => setConfirmation(null)}
          actions={
            <>
              <button type="button" className="btn" onClick={() => setConfirmation(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="btn primary"
                onClick={() => {
                  const { onConfirm } = confirmation
                  setConfirmation(null)
                  onConfirm()
                }}
              >
                {confirmation.confirmLabel}
              </button>
            </>
          }
        >
          <p>{confirmation.message}</p>
        </Modal>
      )}

      {drawDone && (
        <Modal title="Sorteio realizado com sucesso!" onClose={() => setDrawDone(false)}>
          <p>Agora você já pode enviar as mensagens com o amigo secreto de cada pessoa.</p>
        </Modal>
      )}
    </Layout>
  )
}
