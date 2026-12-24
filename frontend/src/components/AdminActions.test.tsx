import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { AdminSettings } from '../api/client'
import { AdminActions } from './AdminActions'

const base: AdminSettings = {
  list_frozen: false,
  draw_done: false,
  draw_done_at: null,
  final_message_sent_at: null,
  can_send_final: false,
  counts: { presented: 0, confirmed: 3, drawed: 0, msg_sent: 0, msg_accepted: 0 },
  clues: {
    asked: 0,
    writers: 0,
    received: 0,
    delivered: 0,
    pending: 0,
  },
}

function show(
  overrides: Partial<AdminSettings>,
  counts: Partial<AdminSettings['counts']> = {},
  clues: Partial<AdminSettings['clues']> = {},
) {
  const settings = {
    ...base,
    ...overrides,
    counts: { ...base.counts, ...counts },
    clues: { ...base.clues, ...clues },
  }
  render(
    <AdminActions
      settings={settings}
      busy={false}
      onFreeze={vi.fn()}
      onUnfreeze={vi.fn()}
      onDraw={vi.fn()}
      onSendDrawMessages={vi.fn()}
      onSendFinal={vi.fn()}
    />,
  )
}

const names = () => screen.queryAllByRole('button').map((b) => b.textContent)

describe('AdminActions', () => {
  it('lista aberta e sem sorteio: congelar e sortear', () => {
    show({})
    expect(names()).toEqual(['Congelar lista', 'Sortear'])
  })

  it('lista congelada e sem sorteio: descongelar e sortear', () => {
    show({ list_frozen: true })
    expect(names()).toEqual(['Descongelar lista', 'Sortear'])
  })

  it('não deixa sortear com menos de 2 confirmados', () => {
    show({}, { confirmed: 1 })
    expect(screen.getByRole('button', { name: 'Sortear' })).toBeDisabled()
  })

  it('sorteado e sem mensagens enviadas: enviar mensagens', () => {
    show({ draw_done: true, list_frozen: true }, { confirmed: 0, drawed: 3 })
    expect(names()).toEqual(['Enviar mensagens'])
  })

  it('mensagens enviadas com falhas pendentes: reenviar falhas', () => {
    show({ draw_done: true }, { confirmed: 0, drawed: 1, msg_sent: 2 })
    expect(names()).toEqual(['Reenviar falhas'])
  })

  it('todos confirmaram o amigo: enviar confirmação final', () => {
    show({ draw_done: true, can_send_final: true }, { confirmed: 0, msg_accepted: 3 })
    expect(names()).toEqual(['Enviar confirmação final'])
  })

  it('confirmação final enviada: nenhum botão', () => {
    show({ draw_done: true, final_message_sent_at: '2026-12-20T15:00:00Z' }, { confirmed: 0, msg_accepted: 3 })
    expect(names()).toEqual([])
    expect(screen.getByRole('status')).toHaveTextContent('Confirmação final enviada em')
  })

  it('mostra o andamento das pistas depois do primeiro pedido', () => {
    show(
      { draw_done: true },
      { confirmed: 0, msg_sent: 3 },
      { asked: 3, writers: 2, received: 3, delivered: 1, pending: 2 },
    )
    expect(screen.getByText(/3 pessoa\(s\) já receberam o pedido, 2 escreveram/)).toBeInTheDocument()
  })

  it('não mostra o resumo de pistas antes de qualquer pedido', () => {
    show({ draw_done: true }, { confirmed: 0, msg_sent: 3 })
    expect(screen.queryByText(/Pistas:/)).not.toBeInTheDocument()
  })
})
