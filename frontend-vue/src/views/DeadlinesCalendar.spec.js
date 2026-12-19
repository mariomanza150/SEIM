/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import DeadlinesCalendar from './DeadlinesCalendar.vue'
import api from '@/services/api'
import i18n, { setAppLocale } from '@/i18n'

vi.mock('@/services/api', () => ({
  default: { get: vi.fn() },
}))

vi.mock('@/composables/useToast', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn() }),
}))

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    canUseStaffReviewQueue: false,
  }),
}))

const mockPush = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mockPush }),
}))

describe('DeadlinesCalendar', () => {
  beforeEach(() => {
    localStorage.clear()
    setAppLocale('en')
    vi.clearAllMocks()
    api.get.mockImplementation((url) => {
      if (url === '/api/calendar/events/subscribe-token/') {
        return Promise.resolve({ data: { ics_url: 'https://example/ics', webcal_url: 'webcal://example' } })
      }
      if (url === '/api/saved-searches/') {
        return Promise.resolve({ data: { results: [] } })
      }
      if (url === '/api/calendar/events/') {
        return Promise.resolve({ data: [] })
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`))
    })
  })

  afterEach(() => {
    setAppLocale('en')
    localStorage.clear()
  })

  it('shows translated title and empty state', async () => {
    const wrapper = mount(DeadlinesCalendar, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    expect(wrapper.text()).toContain('Deadlines and calendar')
    expect(wrapper.find('[data-testid="calendar-empty"]').text()).toContain(
      'No events in this range with the current filters',
    )
    expect(wrapper.find('[data-testid="calendar-preset-name"]').attributes('placeholder')).toBe(
      i18n.global.t('calendarPage.presetNamePlaceholder'),
    )
  })

  it('shows imported Google events and a Google filter', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/api/calendar/events/subscribe-token/') {
        return Promise.resolve({ data: { ics_url: 'https://example/ics', webcal_url: 'webcal://example' } })
      }
      if (url === '/api/saved-searches/') {
        return Promise.resolve({ data: { results: [] } })
      }
      if (url === '/api/calendar/events/') {
        return Promise.resolve({
          data: [
            {
              id: 'google-g-ext',
              title: 'Office hours',
              start: '2026-09-01T10:00:00.000Z',
              source: 'google',
            },
          ],
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`))
    })
    const wrapper = mount(DeadlinesCalendar, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    expect(wrapper.find('[data-testid="calendar-show-google"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Office hours')
  })

  it('gives preset and event actions 44px touch targets', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/api/calendar/events/subscribe-token/') {
        return Promise.resolve({ data: { ics_url: 'https://example/ics', webcal_url: 'webcal://example' } })
      }
      if (url === '/api/saved-searches/') {
        return Promise.resolve({
          data: {
            results: [
              {
                id: 'preset-1',
                name: 'Fall deadlines with a particularly long preset title',
                is_default: false,
                query: {},
              },
            ],
          },
        })
      }
      if (url === '/api/calendar/events/') {
        return Promise.resolve({
          data: [
            {
              id: 'application-long',
              title: 'Application: Extremely long calendar event title that should wrap on phones',
              start: '2026-09-01T10:00:00.000Z',
            },
          ],
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`))
    })
    const wrapper = mount(DeadlinesCalendar, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()

    const apply = wrapper.get('[data-testid="calendar-preset-apply"]')
    const setDefault = wrapper.get('[data-testid="calendar-preset-default"]')
    const remove = wrapper.get('[data-testid="calendar-preset-delete"]')
    const eventBtn = wrapper.get('[data-testid="calendar-event-open"]')
    ;[apply, setDefault, remove, eventBtn].forEach((btn) => {
      expect(btn.classes()).toContain('calendar-tap-action')
    })
    expect(setDefault.attributes('aria-label')).toBe(i18n.global.t('calendarPage.presetSetDefaultAria'))
    expect(remove.attributes('aria-label')).toBe(i18n.global.t('calendarPage.presetRemoveAria'))
  })

  it('localizes application status slugs in event titles', async () => {
    api.get.mockImplementation((url) => {
      if (url === '/api/calendar/events/subscribe-token/') {
        return Promise.resolve({ data: { ics_url: 'https://example/ics', webcal_url: 'webcal://example' } })
      }
      if (url === '/api/saved-searches/') {
        return Promise.resolve({ data: { results: [] } })
      }
      if (url === '/api/calendar/events/') {
        return Promise.resolve({
          data: [
            {
              id: 'application-fulbright',
              title: 'Application: Fulbright Program (under_review) — apply by',
              status: 'under_review',
              start: '2026-09-17T00:00:00.000Z',
            },
            {
              id: 'application-e2e',
              title: 'Application: Vue E2E Test Program (draft) — program start',
              status: 'draft',
              start: '2026-09-17T00:00:00.000Z',
            },
          ],
        })
      }
      return Promise.reject(new Error(`Unexpected GET ${url}`))
    })
    const wrapper = mount(DeadlinesCalendar, {
      global: {
        plugins: [i18n],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()
    expect(wrapper.text()).toContain('Under review')
    expect(wrapper.text()).toContain('Draft')
    expect(wrapper.text()).not.toContain('under_review')
  })
})
