import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CluesSection } from './CluesSection'

type Mine = { sent: string[]; received: string[]; can_receive: boolean }

function mockApi(initial: Mine, afterPost?: Mine) {
  let current = initial
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => {
    if (init?.method === 'POST') current = afterPost ?? current
    return new Response(JSON.stringify(current), { status: init?.method === 'POST' ? 201 : 200 })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => vi.unstubAllGlobals())

describe('CluesSection', () => {
  it('explica que as pistas recebidas dependem de mandar a própria', async () => {
    mockApi({ sent: [], received: [], can_receive: false })
    render(<CluesSection token="abc" />)
    expect(await screen.findByText(/assim que mandar a sua primeira pista/)).toBeInTheDocument()
  })

  it('envia a pista sem espaços nas pontas e mostra o aviso', async () => {
    const fetchMock = mockApi(
      { sent: [], received: [], can_receive: false },
      { sent: ['gosto de café'], received: [], can_receive: true },
    )
    const user = userEvent.setup()
    render(<CluesSection token="abc" />)
    await user.type(screen.getByLabelText(/Mande uma pista/), '  gosto de café ')
    await user.click(screen.getByRole('button', { name: 'Enviar pista' }))

    expect(await screen.findByText(/Pista enviada!/)).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(String(post[1]?.body))).toEqual({ text: 'gosto de café' })
    expect(screen.getByLabelText(/Mande uma pista/)).toHaveValue('')
  })

  it('não envia pista vazia', async () => {
    const fetchMock = mockApi({ sent: [], received: [], can_receive: false })
    const user = userEvent.setup()
    render(<CluesSection token="abc" />)
    await user.click(screen.getByRole('button', { name: 'Enviar pista' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Escreva a pista')
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('lista as pistas recebidas sem identificar o autor', async () => {
    mockApi({ sent: ['minha dica'], received: ['gosto de azul', 'sou do time A'], can_receive: true })
    render(<CluesSection token="abc" />)
    expect(await screen.findByText('gosto de azul')).toBeInTheDocument()
    expect(screen.getByText('sou do time A')).toBeInTheDocument()
    expect(screen.getAllByText('Seu amigo secreto escreveu isso:')).toHaveLength(2)
  })

  it('lista as pistas que eu enviei, separadas das recebidas', async () => {
    mockApi({ sent: ['minha dica 1', 'minha dica 2'], received: ['dica dele'], can_receive: true })
    render(<CluesSection token="abc" />)
    expect(await screen.findByText('minha dica 1')).toBeInTheDocument()
    expect(screen.getByText('minha dica 2')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Pistas que você enviou' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Pistas do seu amigo secreto' })).toBeInTheDocument()
    expect(screen.getByText('dica dele')).toBeInTheDocument()
  })

  it('depois de enviar, a pista aparece na lista de enviadas e o campo permite outra', async () => {
    mockApi(
      { sent: [], received: [], can_receive: false },
      { sent: ['primeira'], received: [], can_receive: true },
    )
    const user = userEvent.setup()
    render(<CluesSection token="abc" />)
    await user.type(await screen.findByLabelText(/Mande uma pista/), 'primeira')
    await user.click(screen.getByRole('button', { name: 'Enviar pista' }))
    expect(await screen.findByText('primeira')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Enviar pista' })).toBeEnabled()
  })
})
