import type { MemberStatus } from '../api/client'
import { STATUS_LABELS } from './statusLabels'

export function StatusBadge({ status }: { status: MemberStatus }) {
  return <span className={`badge status-${status}`}>{STATUS_LABELS[status]}</span>
}
