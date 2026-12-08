import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SignupPage } from './SignupPage'

function mockApi(handler: (url: string, init?: RequestInit) => { status: number; body?: unknown }) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const { status, body } = handler(url, init)
    return new Response(body === undefined ? null : JSON.stringify(body), { status })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderPage() {
  return render(
    <MemoryRouter>
      <SignupPage />
    </MemoryRouter>,
  )
}

async function fillForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Nome'), 'Maria')
  await user.type(screen.getByLabelText('WhatsApp'), '11912345678')
  await user.type(screen.getByLabelText('Ideias para o seu presente'), 'livro')
}

afterEach(() => vi.unstubAllGlobals())

describe('SignupPage', () => {
  it('mostra o popup e não envia nada quando a lista está congelada', async () => {
    const fetchMock = mockApi((url) =>
      url.endsWith('/public/status')
        ? { status: 200, body: { list_frozen: true, draw_done: false } }
        : { status: 500 },
    )
    const user = userEvent.setup()
    renderPage()
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled())

    await fillForm(user)
    await user.click(screen.getByRole('button', { name: 'Participar' }))

    expect(await screen.findByRole('dialog', { name: 'Inscrições encerradas' })).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1) // só a consulta de status
  })

  it('mostra o popup quando o backend recusa com LIST_FROZEN', async () => {
    mockApi((url) =>
      url.endsWith('/public/status')
        ? { status: 200, body: { list_frozen: false, draw_done: false } }
        : { status: 409, body: { error: { code: 'LIST_FROZEN', message: 'As inscrições estão encerradas.' } } },
    )
    const user = userEvent.setup()
    renderPage()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: 'Participar' }))

    expect(await screen.findByRole('dialog', { name: 'Inscrições encerradas' })).toBeInTheDocument()
  })

  it('valida os campos antes de enviar', async () => {
    const fetchMock = mockApi(() => ({ status: 200, body: { list_frozen: false, draw_done: false } }))
    const user = userEvent.setup()
    renderPage()
    await user.type(screen.getByLabelText('WhatsApp'), '123')
    await user.click(screen.getByRole('button', { name: 'Participar' }))

    expect(await screen.findByText('Informe o nome (de 2 a 80 caracteres).')).toBeInTheDocument()
    expect(screen.getByText('Informe o DDD e o número com 9 dígitos.')).toBeInTheDocument()
    expect(screen.getByText('Conte algumas ideias de presente.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('aplica a máscara no campo de WhatsApp e envia só os dígitos', async () => {
    let sent: Record<string, string> | undefined
    mockApi((url, init) => {
      if (url.endsWith('/public/status'))
        return { status: 200, body: { list_frozen: false, draw_done: false } }
      sent = JSON.parse(String(init?.body))
      return { status: 201, body: { phone_masked: '(11) 91234-5678' } }
    })
    const user = userEvent.setup()
    renderPage()
    await fillForm(user)
    expect(screen.getByLabelText('WhatsApp')).toHaveValue('(11) 91234-5678')

    await user.click(screen.getByRole('button', { name: 'Participar' }))
    await vi.waitFor(() => expect(sent).toBeDefined())
    expect(sent).toEqual({ name: 'Maria', phone: '11912345678', gift_ideas: 'livro' })
  })
})
