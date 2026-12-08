import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

const PRIVACY_URL = import.meta.env.VITE_PRIVACY_URL as string | undefined

export function Layout({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/">🎄 Amigo Secreto da Família</Link>
      </header>
      <main className={wide ? 'card wide' : 'card'}>{children}</main>
      {PRIVACY_URL && (
        <footer>
          <a href={PRIVACY_URL}>Política de Privacidade</a>
        </footer>
      )}
    </div>
  )
}
