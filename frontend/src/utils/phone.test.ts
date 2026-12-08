import { describe, expect, it } from 'vitest'
import { maskPhone, phoneDigits, validatePhone } from './phone'

describe('phoneDigits', () => {
  it('mantém só os dígitos, no máximo 11', () => {
    expect(phoneDigits('(11) 91234-5678')).toBe('11912345678')
    expect(phoneDigits('119123456789999')).toBe('11912345678')
  })

  it('descarta o 55 colado antes do número', () => {
    expect(phoneDigits('+55 11 91234-5678')).toBe('11912345678')
  })
})

describe('maskPhone', () => {
  it('aplica a máscara progressivamente', () => {
    expect(maskPhone('')).toBe('')
    expect(maskPhone('1')).toBe('(1')
    expect(maskPhone('119')).toBe('(11) 9')
    expect(maskPhone('1191234')).toBe('(11) 91234')
    expect(maskPhone('11912345678')).toBe('(11) 91234-5678')
  })
})

describe('validatePhone', () => {
  it('aceita um celular válido', () => {
    expect(validatePhone('11912345678')).toBeNull()
  })

  it.each(['1191234567', '10912345678', '11812345678'])('recusa %s', (digits) => {
    expect(validatePhone(digits)).not.toBeNull()
  })
})
