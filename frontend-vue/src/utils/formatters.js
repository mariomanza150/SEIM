function titleCaseFromSnake(value) {
  return String(value || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function applicationProgramDisplayName(app) {
  if (!app) return ''
  return (app.program_name || app.program?.name || '').trim()
}

export function applicationHostInstitution(app) {
  if (!app) return ''
  const nested = typeof app.program === 'object' && app.program ? app.program.institution : ''
  return (app.host_institution_name || nested || '').trim()
}

export function applicationHostCountry(app) {
  if (!app) return ''
  const nested = typeof app.program === 'object' && app.program ? app.program.country : ''
  return (app.host_institution_country || nested || '').trim()
}

/**
 * Parse a calendar date (YYYY-MM-DD or YYYY-MM-DDTHH:mm:ss…) as a *local*
 * date, never via UTC midnight. Date-only API values must stay on the same
 * calendar day in America/Mexico_City (UTC−6) and other negative offsets.
 */
export function parseLocalDate(value) {
  // new Date(null) is Unix epoch — treat missing values as absent.
  if (value == null || value === '') return null
  const iso = String(value).match(/^(\d{4})-(\d{2})-(\d{2})(?:$|T)/)
  if (iso) return new Date(Number(iso[1]), Number(iso[2]) - 1, Number(iso[3]))
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

/** Normalize API / input values to a YYYY-MM-DD calendar date string. */
export function toDateOnlyString(value) {
  if (value == null || value === '') return ''
  if (value instanceof Date && !Number.isNaN(value.getTime())) {
    const y = value.getFullYear()
    const m = String(value.getMonth() + 1).padStart(2, '0')
    const d = String(value.getDate()).padStart(2, '0')
    return `${y}-${m}-${d}`
  }
  const raw = String(value).trim()
  const match = raw.match(/^(\d{4}-\d{2}-\d{2})/)
  return match ? match[1] : ''
}

export function applicationProgramDuration({ app, locale, fallback = '' }) {
  if (!app) return fallback
  const nested = typeof app.program === 'object' && app.program
    ? String(app.program.duration || '').trim()
    : ''
  if (nested) return nested
  const start = parseLocalDate(app.program_start_date)
  const end = parseLocalDate(app.program_end_date)
  if (!start || !end) return fallback
  const localeTag = locale === 'es' ? 'es' : 'en-US'
  const opts = { year: 'numeric', month: 'short', day: 'numeric' }
  return `${start.toLocaleDateString(localeTag, opts)} – ${end.toLocaleDateString(localeTag, opts)}`
}

export function applicationStatusBadgeClass(status) {
  const classes = {
    draft: 'bg-secondary',
    submitted: 'bg-info',
    under_review: 'bg-warning',
    approved: 'bg-success',
    nominated: 'bg-success',
    rejected: 'bg-danger',
    completed: 'bg-primary',
    waitlist: 'bg-secondary',
    cancelled: 'bg-dark',
    withdrawn: 'bg-dark',
  }
  return classes[status] || 'bg-secondary'
}

export const APPLICATION_STATUS_FILTER_VALUES = [
  'draft',
  'submitted',
  'under_review',
  'nominated',
  'waitlist',
  'approved',
  'rejected',
  'completed',
  'cancelled',
  'withdrawn',
]

/** Read a validated application status filter from a route query object. */
export function applicationStatusFromRouteQuery(query) {
  const raw = query?.status
  if (typeof raw !== 'string') return ''
  return APPLICATION_STATUS_FILTER_VALUES.includes(raw) ? raw : ''
}

export function formatApplicationStatus({ status, t, te, unknownKey = 'applicationDetailPage.status.unknown' }) {
  if (!status) return t(unknownKey)
  const key = `applicationDetailPage.status.${status}`
  if (typeof te === 'function' && te(key)) return t(key)
  return titleCaseFromSnake(status)
}

/** Localize `(under_review)` / `(Under Review)` in calendar application event titles. */
export function formatCalendarEventTitle({ title, status, t, te }) {
  const raw = String(title || '')
  const slug = APPLICATION_STATUS_FILTER_VALUES.includes(status)
    ? status
    : (raw.match(
        /\((draft|submitted|under_review|nominated|waitlist|approved|rejected|completed|cancelled|withdrawn)\)/i,
      ) || [])[1]?.toLowerCase()
  if (!slug) return raw
  const label = formatApplicationStatus({ status: slug, t, te })
  const human = titleCaseFromSnake(slug)
  return raw
    .replace(`(${slug})`, `(${label})`)
    .replace(`(${human})`, `(${label})`)
}

export function formatDate({ dateString, locale, fallback = 'N/A', month = 'short' } = {}) {
  if (!dateString) return fallback
  const date = parseLocalDate(dateString)
  if (!date) return fallback
  const localeTag = locale === 'es' ? 'es' : 'en-US'
  return date.toLocaleDateString(localeTag, {
    year: 'numeric',
    month,
    day: 'numeric',
  })
}

export function formatScorePoints(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return value == null ? '' : String(value)
  return n.toLocaleString('en-US', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  })
}

export function formatDateTime({ dateString, locale, fallback = 'N/A' }) {
  if (!dateString) return fallback
  const date = new Date(dateString)
  const localeTag = locale === 'es' ? 'es' : 'en-US'
  return date.toLocaleString(localeTag, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

