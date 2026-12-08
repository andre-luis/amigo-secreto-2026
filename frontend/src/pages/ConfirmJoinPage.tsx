import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ApiError, api, type JoinConfirmation } from '../api/client'
import { Layout } from '../components/Layout'
import { InvalidLink } from './InvalidLink'

type State =
  | { kind: 'loading' }
  | { kind: 'ok'; data: JoinConfirmation }
  | { kind: 'invalid' }
  | { kind: 'draw-done' }
  | { kind: 'error'; message: string }

export function ConfirmJoinPage() {
  const { token = '' } = useParams()
  const [state, setState] = useState<State>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let active = true
    api
      .confirmJoin(token)
      .then((data) => active && setState({ kind: 'ok', data }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof ApiError && error.code === 'TOKEN_INVALID') setState({ kind: 'invalid' })
        else if (error instanceof ApiError && error.code === 'DRAW_ALREADY_DONE')
          setState({ kind: 'draw-done' })
        else setState({ kind: 'error', message: error instanceof Error ? error.message : 'Erro.' })
      })
    return () => {
      active = false
    }
  }, [token, attempt])

  if (state.kind === 'invalid') return <InvalidLink />

  return (
    <Layout>
      {state.kind === 'loading' && <p role="status">Confirmando…</p>}

      {state.kind === 'ok' && (
        <>
          <h1>Obrigado por participar, {state.data.name}! 🎁</h1>
          <p>Sua participação está confirmada. Estes são os dados que você informou:</p>
          <dl>
            <dt>Nome</dt>
            <dd>{state.data.name}</dd>
            <dt>WhatsApp</dt>
            <dd>+55 {state.data.phone_formatted}</dd>
            <dt>Ideias de presente</dt>
            <dd className="pre">{state.data.gift_ideas}</dd>
          </dl>
          <p>
            Agora é só aguardar o sorteio. Você receberá uma mensagem no WhatsApp com o seu amigo
            secreto.
          </p>
        </>
      )}

      {state.kind === 'draw-done' && (
        <>
          <h1>O sorteio já aconteceu</h1>
          <p>Infelizmente as inscrições foram encerradas antes da sua confirmação.</p>
        </>
      )}

      {state.kind === 'error' && (
        <>
          <h1>Não foi possível confirmar</h1>
          <p role="alert">{state.message}</p>
          <button type="button" className="btn primary" onClick={() => setAttempt((n) => n + 1)}>
            Tentar de novo
          </button>
        </>
      )}
    </Layout>
  )
}
