import type { MemberStatus } from '../api/client'

export const STATUS_LABELS: Record<MemberStatus, string> = {
  presented: 'Aguardando confirmação',
  confirmed: 'Confirmado',
  drawed: 'Sorteado',
  msg_sent: 'Mensagem enviada',
  msg_accepted: 'Amigo confirmado',
}
