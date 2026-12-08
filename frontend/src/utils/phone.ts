/** Só os dígitos digitados; um prefixo 55 colado junto com os 11 dígitos é descartado. */
export function phoneDigits(raw: string): string {
  let digits = raw.replace(/\D/g, '')
  if (digits.length > 11 && digits.startsWith('55')) digits = digits.slice(2)
  return digits.slice(0, 11)
}

/** Máscara (99) 99999-9999, aplicada progressivamente. */
export function maskPhone(raw: string): string {
  const d = phoneDigits(raw)
  if (d.length === 0) return ''
  if (d.length <= 2) return `(${d}`
  if (d.length <= 7) return `(${d.slice(0, 2)}) ${d.slice(2)}`
  return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
}

export function validatePhone(digits: string): string | null {
  if (digits.length !== 11) return 'Informe o DDD e o número com 9 dígitos.'
  const ddd = Number(digits.slice(0, 2))
  if (ddd < 11 || ddd > 99) return 'DDD inválido.'
  if (digits[2] !== '9') return 'O número do celular deve começar com 9.'
  return null
}
