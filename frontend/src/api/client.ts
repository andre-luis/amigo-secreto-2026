export type MemberStatus = 'presented' | 'confirmed' | 'drawed' | 'msg_sent' | 'msg_accepted'

export interface PublicStatus {
  list_frozen: boolean
  draw_done: boolean
}

export interface JoinConfirmation {
  name: string
  phone_formatted: string
  gift_ideas: string
  status: MemberStatus
}

export interface ClueStats {
  asked: number
  writers: number
  received: number
  delivered: number
  pending: number
}

export interface AdminSettings {
  list_frozen: boolean
  draw_done: boolean
  draw_done_at: string | null
  final_message_sent_at: string | null
  can_send_final: boolean
  counts: Record<MemberStatus, number>
  clues: ClueStats
}

export interface AdminMember {
  id: number
  name: string
  phone_formatted: string
  gift_ideas: string
  status: MemberStatus
  excluded_ids: number[]
  created_at: string
  failed_last_message: boolean
  chat_open: boolean
  chat_open_until: string | null
}

export interface AdminList {
  settings: AdminSettings
  members: AdminMember[]
}

export interface SendResult {
  sent: number
  failed: number
}

export interface MyClues {
  written: number
  received: string[]
  can_receive: boolean
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: Record<string, string>

  constructor(status: number, code: string, message: string, fields: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.code = code
    this.fields = fields
  }
}

const GENERIC = 'Algo deu errado. Tente novamente em instantes.'

async function request<T>(path: string, init: RequestInit = {}, adminSecret?: string): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  if (adminSecret) headers.set('X-Admin-Secret', adminSecret)

  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, 'NETWORK', 'Sem conexão. Verifique sua internet e tente novamente.')
  }

  if (response.status === 204) return undefined as T
  const body: unknown = await response.json().catch(() => null)
  if (response.ok) return body as T

  const error = (body as { error?: { code?: string; message?: string; fields?: Record<string, string> } })
    ?.error
  throw new ApiError(response.status, error?.code ?? 'UNKNOWN', error?.message ?? GENERIC, error?.fields)
}

const post = <T>(path: string, body?: unknown, secret?: string) =>
  request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }, secret)

export const api = {
  publicStatus: () => request<PublicStatus>('/public/status'),
  signup: (data: { name: string; phone: string; gift_ideas: string }) =>
    post<{ phone_masked: string }>('/members', data),
  confirmJoin: (token: string) => post<JoinConfirmation>(`/confirmations/join/${encodeURIComponent(token)}`),
  confirmDraw: (token: string) =>
    post<{ name: string; status: MemberStatus }>(`/confirmations/draw/${encodeURIComponent(token)}`),
}

export const cluesApi = {
  mine: (token: string) => request<MyClues>(`/clues/${encodeURIComponent(token)}`),
  write: (token: string, text: string) =>
    post<MyClues>(`/clues/${encodeURIComponent(token)}`, { text }),
}

export const adminApi = (secret: string) => ({
  list: () => request<AdminList>('/admin/members', {}, secret),
  remove: (id: number) => request<void>(`/admin/members/${id}`, { method: 'DELETE' }, secret),
  setExclusions: (id: number, excludedIds: number[]) =>
    request<{ excluded_ids: number[] }>(
      `/admin/members/${id}/exclusions`,
      { method: 'PUT', body: JSON.stringify({ excluded_ids: excludedIds }) },
      secret,
    ),
  freeze: () => post<AdminList>('/admin/list/freeze', undefined, secret),
  unfreeze: () => post<AdminList>('/admin/list/unfreeze', undefined, secret),
  draw: () => post<{ drawn_count: number }>('/admin/draw', undefined, secret),
  sendDrawMessages: () => post<SendResult>('/admin/messages/draw', undefined, secret),
  sendFinal: () => post<SendResult>('/admin/messages/final', undefined, secret),
})

export type AdminApi = ReturnType<typeof adminApi>
