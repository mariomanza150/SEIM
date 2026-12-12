/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { formatDate, parseLocalDate, toDateOnlyString } from './formatters'

describe('date-only calendar helpers', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('parseLocalDate keeps YYYY-MM-DD on the same calendar day', () => {
    const date = parseLocalDate('2027-01-15')
    expect(date).not.toBeNull()
    expect(date.getFullYear()).toBe(2027)
    expect(date.getMonth()).toBe(0)
    expect(date.getDate()).toBe(15)
  })

  it('parseLocalDate returns null for missing values (not Unix epoch)', () => {
    expect(parseLocalDate(null)).toBeNull()
    expect(parseLocalDate(undefined)).toBeNull()
    expect(parseLocalDate('')).toBeNull()
  })

  it('formatDate does not shift date-only values (America/Mexico_City regression)', () => {
    const en = formatDate({ dateString: '2027-01-15', locale: 'en' })
    const es = formatDate({ dateString: '2027-01-15', locale: 'es' })
    expect(en).toMatch(/Jan/)
    expect(en).toMatch(/15/)
    expect(en).toMatch(/2027/)
    expect(es).toMatch(/15/)
    expect(es).toMatch(/2027/)
    // Must not roll back to January 14 (UTC-midnight parse bug).
    expect(en).not.toMatch(/\b14\b/)
    expect(es).not.toMatch(/\b14\b/)
  })

  it('avoids the UTC-midnight parse that shifts west-of-UTC timezones', () => {
    const local = parseLocalDate('2027-01-15')
    expect(local.getDate()).toBe(15)
    // Bare ISO date-only is UTC midnight; west-of-UTC local calendars see the prior day.
    const utcParsed = new Date('2027-01-15')
    if (utcParsed.getTimezoneOffset() > 0) {
      expect(utcParsed.getDate()).toBe(14)
      expect(formatDate({ dateString: '2027-01-15', locale: 'en' })).not.toBe(
        utcParsed.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' }),
      )
    }
  })

  it('toDateOnlyString slices API date-only and datetime values for input[type=date]', () => {
    expect(toDateOnlyString('2027-01-15')).toBe('2027-01-15')
    expect(toDateOnlyString('2027-01-15T00:00:00Z')).toBe('2027-01-15')
    expect(toDateOnlyString('')).toBe('')
    expect(toDateOnlyString(null)).toBe('')
  })

  it('formatDate returns fallback for missing values', () => {
    expect(formatDate({ dateString: '', fallback: '—' })).toBe('—')
    expect(formatDate({ dateString: null, fallback: 'N/A' })).toBe('N/A')
  })
})
