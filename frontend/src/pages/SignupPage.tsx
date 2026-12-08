import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { Layout } from '../components/Layout'
import { Modal } from '../components/Modal'
import { PhoneInput } from '../components/PhoneInput'
import { phoneDigits, validatePhone } from '../utils/phone'

const MAX_IDEAS = 300

interface Errors {
  name?: string
  phone?: string
  gift_ideas?: string
  form?: string
}

export function SignupPage() {
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [ideas, setIdeas] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const [frozen, setFrozen] = useState(false)
  const [showFrozen, setShowFrozen] = useState(false)
  const [sending, setSending] = useState(false)

  useEffect(() => {
    api
      .publicStatus()
      .then((status) => setFrozen(status.list_frozen))
      .catch(() => undefined) // o backend também recusa; o popup aparece no envio
  }, [])

  const validate = (): Errors => {
    const found: Errors = {}
    const trimmed = name.trim()
    if (trimmed.length < 2 || trimmed.length > 80) found.name = 'Informe o nome (de 2 a 80 caracteres).'
    const phoneError = validatePhone(phoneDigits(phone))
    if (phoneError) found.phone = phoneError
    const trimmedIdeas = ideas.trim()
    if (trimmedIdeas.length === 0) found.gift_ideas = 'Conte algumas ideias de presente.'
    return found
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (frozen) {
      setShowFrozen(true)
      return
    }
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setSending(true)
    try {
      const result = await api.signup({ name: name.trim(), phone, gift_ideas: ideas.trim() })
      navigate('/cadastro-enviado', { state: { phone: result.phone_masked } })
    } catch (error) {
      if (error instanceof ApiError && error.code === 'LIST_FROZEN') {
        setFrozen(true)
        setShowFrozen(true)
      } else if (error instanceof ApiError && error.code === 'VALIDATION_ERROR') {
        setErrors({ ...error.fields, form: undefined })
      } else if (error instanceof ApiError && error.code === 'PHONE_INVALID') {
        setErrors({ phone: error.message })
      } else {
        setErrors({ form: error instanceof Error ? error.message : 'Algo deu errado.' })
      }
    } finally {
      setSending(false)
    }
  }

  return (
    <Layout>
      <h1>Vamos de amigo secreto?</h1>
      <p>Preencha seus dados para participar do amigo secreto de Natal da família.</p>

      <form onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="name">Nome</label>
          <input
            id="name"
            type="text"
            autoComplete="name"
            maxLength={80}
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={errors.name ? 'name-error' : undefined}
          />
          {errors.name && (
            <p id="name-error" className="error" role="alert">
              {errors.name}
            </p>
          )}
        </div>

        <PhoneInput value={phone} onChange={setPhone} error={errors.phone} />

        <div className="field">
          <label htmlFor="ideas">Ideias para o seu presente</label>
          <textarea
            id="ideas"
            rows={4}
            maxLength={MAX_IDEAS}
            value={ideas}
            onChange={(e) => setIdeas(e.target.value)}
            aria-invalid={errors.gift_ideas ? true : undefined}
            aria-describedby="ideas-counter"
          />
          <p id="ideas-counter" className="muted counter">
            {ideas.length}/{MAX_IDEAS}
          </p>
          {errors.gift_ideas && (
            <p className="error" role="alert">
              {errors.gift_ideas}
            </p>
          )}
        </div>

        {errors.form && (
          <p className="notice error-box" role="alert">
            {errors.form}
          </p>
        )}

        <button type="submit" className="btn primary block" disabled={sending}>
          {sending ? 'Enviando…' : 'Participar'}
        </button>
      </form>

      {showFrozen && (
        <Modal title="Inscrições encerradas" onClose={() => setShowFrozen(false)}>
          <p>As inscrições estão encerradas.</p>
        </Modal>
      )}
    </Layout>
  )
}
