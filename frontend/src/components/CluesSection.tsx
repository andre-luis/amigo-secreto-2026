import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ApiError, cluesApi, type MyClues } from '../api/client'

const MAX = 500
const POLL_MS = 30_000

export function CluesSection({ token }: { token: string }) {
  const [clues, setClues] = useState<MyClues | null>(null)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [justSent, setJustSent] = useState(false)

  const load = useCallback(
    () =>
      cluesApi
        .mine(token)
        .then(setClues)
        .catch(() => undefined), // falha de rede no polling mantém o que já está na tela
    [token],
  )

  useEffect(() => {
    void load()
    const timer = setInterval(() => void load(), POLL_MS)
    return () => clearInterval(timer)
  }, [load])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (text.trim().length === 0) {
      setError('Escreva a pista antes de enviar.')
      return
    }
    setSending(true)
    setError(null)
    try {
      setClues(await cluesApi.write(token, text.trim()))
      setText('')
      setJustSent(true)
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : 'Algo deu errado.')
    } finally {
      setSending(false)
    }
  }

  return (
    <section className="clues" aria-labelledby="clues-title">
      <h2 id="clues-title">Pistas</h2>

      <form onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="clue">Mande uma pista para o seu amigo secreto</label>
          <textarea
            id="clue"
            rows={3}
            maxLength={MAX}
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-describedby="clue-counter"
          />
          <p id="clue-counter" className="muted counter">
            {text.length}/{MAX}
          </p>
        </div>
        {error && (
          <p className="notice error-box" role="alert">
            {error}
          </p>
        )}
        {justSent && (
          <p className="notice ok" role="status">
            Pista enviada! Ela chegará ao seu amigo em alguns minutos, sem o seu nome. Você pode
            mandar quantas quiser.
          </p>
        )}
        <button type="submit" className="btn primary" disabled={sending}>
          {sending ? 'Enviando…' : 'Enviar pista'}
        </button>
      </form>

      <h3>Pistas que você enviou</h3>
      {clues === null && <p className="muted">Carregando…</p>}
      {clues !== null && clues.sent.length === 0 && (
        <p className="muted">Você ainda não enviou nenhuma pista. Pode mandar quantas quiser.</p>
      )}
      {clues !== null && clues.sent.length > 0 && (
        <ul className="clue-list sent">
          {clues.sent.map((clue, index) => (
            <li key={index} className="pre">
              {clue}
            </li>
          ))}
        </ul>
      )}

      <h3>Pistas do seu amigo secreto</h3>
      {clues !== null && !clues.can_receive && (
        <p className="muted">
          Você receberá as pistas de quem tirou você assim que mandar a sua primeira pista.
        </p>
      )}
      {clues !== null && clues.can_receive && clues.received.length === 0 && (
        <p className="muted">
          Ainda não chegou nenhuma pista. Esta página atualiza sozinha; volte a ela mais tarde.
        </p>
      )}
      {clues !== null && clues.received.length > 0 && (
        <ul className="clue-list">
          {clues.received.map((clue, index) => (
            <li key={index} className="pre">
              <span className="muted">Seu amigo secreto escreveu isso:</span> {clue}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
