import { useId } from 'react'
import { maskPhone, phoneDigits } from '../utils/phone'

interface PhoneInputProps {
  /** Apenas os dígitos (DDD + número). */
  value: string
  onChange: (digits: string) => void
  error?: string | null
}

export function PhoneInput({ value, onChange, error }: PhoneInputProps) {
  const id = useId()
  const errorId = `${id}-error`
  return (
    <div className="field">
      <label htmlFor={id}>WhatsApp</label>
      <div className={`phone ${error ? 'invalid' : ''}`}>
        <span className="prefix" aria-hidden="true">
          +55
        </span>
        <input
          id={id}
          type="tel"
          inputMode="numeric"
          autoComplete="tel-national"
          placeholder="(11) 91234-5678"
          value={maskPhone(value)}
          onChange={(e) => onChange(phoneDigits(e.target.value))}
          aria-describedby={error ? errorId : undefined}
          aria-invalid={error ? true : undefined}
        />
      </div>
      {error && (
        <p id={errorId} className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
