import type { AdminMember } from '../api/client'

interface ExclusionsSelectProps {
  member: AdminMember
  others: AdminMember[]
  disabled: boolean
  saving: boolean
  onChange: (excludedIds: number[]) => void
}

/** Multiselect de quem `member` NÃO pode tirar (direcional). */
export function ExclusionsSelect({ member, others, disabled, saving, onChange }: ExclusionsSelectProps) {
  const selected = new Set(member.excluded_ids)
  const toggle = (id: number) => {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    onChange([...next].sort((a, b) => a - b))
  }

  const summary =
    selected.size === 0
      ? 'Ninguém'
      : others
          .filter((o) => selected.has(o.id))
          .map((o) => o.name)
          .join(', ')

  return (
    <details className="multiselect">
      <summary aria-label={`Quem ${member.name} não pode tirar: ${summary}`}>
        <span className="summary-text">{summary}</span>
        {saving && <span className="saving"> salvando…</span>}
      </summary>
      <fieldset disabled={disabled}>
        <legend className="sr-only">Quem {member.name} não pode tirar</legend>
        {others.length === 0 && <p className="muted">Não há outros membros.</p>}
        {others.map((o) => (
          <label key={o.id} className="check">
            <input type="checkbox" checked={selected.has(o.id)} onChange={() => toggle(o.id)} />
            {o.name}
          </label>
        ))}
      </fieldset>
    </details>
  )
}
