import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { CluesSection } from '../components/CluesSection'
import { Layout } from '../components/Layout'
import { InvalidLink } from './InvalidLink'

type State = { kind: 'loading' } | { kind: 'ok' } | { kind: 'invalid' } | { kind: 'error'; message: string }

export function ConfirmDrawPage() {
  const { token = '' } = useParams()
  const [state, setState] = useState<State>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let active = true
    api
      .confirmDraw(token)
      .then(() => active && setState({ kind: 'ok' }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof ApiError && error.code === 'TOKEN_INVALID') setState({ kind: 'invalid' })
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
          <h1>Tudo certo! 🎅</h1>
          <p className="lead">Você já pode pensar no presente de seu amigo-secreto.</p>
          <CluesSection token={token} />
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
