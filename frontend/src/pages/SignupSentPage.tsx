import { Link, useLocation } from 'react-router-dom'
import { Layout } from '../components/Layout'

export function SignupSentPage() {
  const phone = (useLocation().state as { phone?: string } | null)?.phone
  return (
    <Layout>
      <h1>Quase lá!</h1>
      <p>Você receberá uma mensagem no WhatsApp para confirmar sua participação.</p>
      {phone && (
        <p>
          Enviamos para <strong>+55 {phone}</strong>.
        </p>
      )}
      <p className="muted">
        Não chegou? Confira o número e <Link to="/">preencha o formulário de novo</Link> para
        receber outra mensagem.
      </p>
    </Layout>
  )
}
